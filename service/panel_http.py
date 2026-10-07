"""Reuse resolved HTTP panel addresses without changing saved display URLs."""
import ipaddress
import socket
import threading
import time
from urllib.parse import urlsplit, urlunsplit

import requests
from requests.structures import CaseInsensitiveDict


class AddressCache:
    def __init__(self, ttl=300, resolver=socket.getaddrinfo, clock=time.monotonic):
        self.ttl, self.resolver, self.clock = ttl, resolver, clock
        self.entries = {}
        self.lock = threading.Lock()

    def resolve(self, host, port):
        key = (host, port)
        with self.lock:
            entry = self.entries.get(key)
            if entry and self.clock() < entry[1]:
                return entry[0]
            address = None
            # A combined lookup waits for missing AAAA answers on some .local
            # resolver paths even when IPv4 is already available. Ask for IPv4
            # first; IPv6-only panels still have a separate fallback.
            for family in (socket.AF_INET, socket.AF_INET6):
                try:
                    addresses = self.resolver(host, port, family=family, type=socket.SOCK_STREAM)
                except OSError:
                    continue
                if addresses:
                    address = addresses[0][4][0]
                    break
            if address is None:
                raise requests.ConnectionError('Panel address resolution failed') from None
            self.entries[key] = (address, self.clock() + self.ttl)
            return address

    def invalidate(self, host, port):
        with self.lock:
            self.entries.pop((host, port), None)


_addresses = AddressCache()


class PanelSession(requests.Session):
    def __init__(self, addresses=None):
        super().__init__()
        self.addresses = addresses if addresses is not None else _addresses

    def request(self, method, url, **kwargs):
        parsed = urlsplit(url)
        # HTTPS retains normal hostname/certificate/SNI handling. Native HTTP
        # panels are the measured slow path; literal addresses need no lookup.
        if parsed.scheme != 'http' or not parsed.hostname or parsed.username:
            return super().request(method, url, **kwargs)
        try:
            ipaddress.ip_address(parsed.hostname)
            return super().request(method, url, **kwargs)
        except ValueError:
            pass
        port = parsed.port or 80
        address = self.addresses.resolve(parsed.hostname, port)
        netloc = '[' + address + ']' if ':' in address else address
        if parsed.port is not None:
            netloc += ':' + str(port)
        routed = urlunsplit(parsed._replace(netloc=netloc))
        headers = CaseInsensitiveDict(kwargs.get('headers') or {})
        headers.setdefault('Host', parsed.netloc)
        kwargs['headers'] = headers
        try:
            return super().request(method, routed, **kwargs)
        except (requests.ConnectionError, requests.Timeout):
            # Do not replay uploads or orientation writes. The existing panel
            # retry path resolves afresh on its next attempt after reboot/DHCP.
            self.addresses.invalidate(parsed.hostname, port)
            raise
