# ESP32 hostname delay investigation — 2026-10-06

The measured four-second delay is hostname resolution, specifically waiting
for an unavailable IPv6/AAAA answer for `nowplaying_7.local`. The evidence
points to an interaction between the panel's mDNS responder and the
Docker Desktop/Windows resolver path. Direct IPv4 HTTP is fast. This run
does not establish a hardware, Wi-Fi stability, or rendering fault.

## Live measurements

Read-only queries were run from the running Media Wall container and Windows.
No service restart, panel reboot, firmware flash or network/settings change
was performed.

| Probe | Result |
| --- | --- |
| Container IPv4-only lookup | 8–84 ms across samples; `192.168.1.230` |
| Container combined IPv4/IPv6 lookup | Approximately 4.001 seconds |
| Docker DNS `127.0.0.11`, A | 13 ms, successful |
| Docker DNS `127.0.0.11`, AAAA | 3.975 seconds, NXDOMAIN |
| Docker upstream `192.168.65.7`, A / AAAA | 16 ms / 3.974 seconds |
| AdGuard and router, A / AAAA for the panel | 1–5 ms, NXDOMAIN |
| Docker A / AAAA for `example.com` | Approximately 8 ms each, successful |
| Container combined lookup of `homeassistant.local` | 6 ms, IPv4 and IPv6 addresses |
| Panel `/sd/status` through hostname | 4.004–4.053 seconds, HTTP 200 |
| Same endpoint through IPv4, same Host header | 13–48 ms, HTTP 200 |
| Existing PanelSession, cold / warm | 3.971 seconds / 11–16 ms |

The container resolver forwards through `127.0.0.11` to the Docker Desktop
host resolver at `192.168.65.7`. Direct LAN DNS servers do not have this
`.local` record. Their fast NXDOMAIN responses do not identify them as the
source of the delay. `.local` uses link-local multicast DNS, so the absence
of an ordinary LAN DNS record is not by itself a fault.

## Panel-side mDNS evidence

Direct multicast queries from the active Ethernet interface received replies
from the panel at `192.168.1.230:5353`. An A query returned its IPv4 address
in 200 ms. An AAAA query returned in 92 ms, but contained only an A record,
with no AAAA or NSEC negative-answer record. Legacy unicast-response probes
showed the same record behavior in 165/265 ms.

Thus the panel is not taking four seconds to respond. However, its responder
does not explicitly communicate the absence of IPv6 in these observed
answers. RFC 6762 section 6.1 describes missing-AAAA timeouts and the NSEC
mechanism for avoiding them. This is a plausible contributor to the host
resolver's wait; the exact internal Docker/Windows retry behavior was not
packet-captured and should not be assigned to one component conclusively.

The local build uses openHASP's ESPmDNS integration and a Tasmota Arduino
ESP32 framework package version 2.0.14. That identifies the dependency to
investigate, but does not prove which library implementation causes the
observed response or that upgrading it would fix the issue.

## Existing mitigation and next step

`service/panel_http.py` caches resolved addresses for 300 seconds and
invalidates on connection failure. It currently calls `getaddrinfo` without
a family restriction, then prefers IPv4 after that call completes. Therefore
it still waits for AAAA on a cold lookup; the cache mitigates repeated delays
rather than repairing discovery.

The narrow next improvement is to try an IPv4-only lookup first for panel
HTTP, retaining an IPv6 fallback when no IPv4 address exists, the original
Host header, cache invalidation and no automatic replay of writes. This
investigation measured IPv4-only resolution successfully but did not change
production code. A firmware mDNS fix is a separate, broader option requiring
dependency investigation and regression testing.

Evidence: `.local/runtime/dns-deepdive-20261006.json`,
`dns-deepdive-host-20261006.json`, `dns-deepdive-comparison-20261006.json`,
`dns-deepdive-mdns-interface-20261006.json` and
`dns-deepdive-mdns-multicast-20261006.json`. The initial unbound multicast
probe timed out; explicit Ethernet-interface probes supersede that result.

Sources: [RFC 6762 section 6.1](https://www.rfc-editor.org/rfc/rfc6762.html#section-6.1),
[Docker DNS services](https://docs.docker.com/engine/network/#dns-services),
[Docker Desktop networking](https://docs.docker.com/desktop/features/networking/).

## Deployed fix — 2026-10-06

At the user's request, panel HTTP now resolves IPv4 first and tries IPv6
only when IPv4 resolution fails or returns no addresses. Host headers,
five-minute caching, failure invalidation and no automatic replay of writes
are retained; HTTPS keeps its existing transport.

All 158 Python tests pass, including IPv6-only fallback, empty results,
cache expiry, failed-upload handling and unchanged HTTPS/literal-IP routing.
Compose validates. The service was rebuilt and recreated; deployed source
matches the local SHA-256 and saved settings SHA-256 is unchanged. The
authenticated panel state is ready and live data is fresh.

Five independent cold caches resolved IPv4 in 1.8–30.9 ms; complete status
requests took 11.8–105.7 ms and returned HTTP 200. Warm status requests took
10.4–19.5 ms. A control combined lookup still took 4.0014 seconds, confirming
that the service bypasses the problematic missing-AAAA wait.

One initial post-restart status request took 2.2413 seconds, so endpoint
latency is not guaranteed by the DNS fix. Its DNS stage was not separately
instrumented; no cause is assigned to that outlier. The follow-up measurement
separated resolution from total HTTP time and passed all five DNS checks.
This fixes Media Wall's HTTP path, not the underlying firmware mDNS behavior
or resolution for other applications. No firmware flash or LAN DNS change
was needed.

Evidence: `.local/runtime/ipv4-dns-verification-20261006.json`,
`ipv4-dns-startup-verification-20261006.json` and
`ipv4-dns-recovery-20261006.json`.
Rollback image: `media-wall:before-ipv4-dns-20261006`.

## Local DNS migration — 2026-10-06

Verified UniFi client `esp32-7touch` / hostname `nowplaying_7`, on the shared
LAN at `192.168.1.230`. Enabled Fixed IP Address for that existing address
and saved it. Added an enabled AdGuard DNS rewrite
`nowplaying-7.home.arpa` → `192.168.1.230`. No mDNS proxy was needed.

Windows using its configured AdGuard DNS server resolves A correctly; AAAA
returns no address in 1.7 ms. Docker's combined lookup took 17.8 ms and the
panel status HTTP request took 12.3 ms. The saved Media Wall panel URL is
now `http://nowplaying-7.home.arpa`. Public settings comparison and the
private settings hash with only that URL normalized confirm no other
settings changes, including credentials and display access tokens.

The requested panel reboot recovered ready in about 33.4 seconds with fresh
live data. The first capture caught Connecting to Home Assistant during
content restoration; a later inspected 480 × 800 capture confirms Nothing
playing and Waiting for an active media source. This is API/capture evidence,
not direct physical observation or a mains power-cycle test.

A copy of actual cached artwork (289,342 bytes) uploaded through the new
hostname in 0.8699 seconds, committed in 0.4206 seconds, and read back
byte-identically. Only the unique probe files were removed afterwards;
original artwork and the index were retained.

Android verification is pending at the user's request. Existing `.local`
advertisement remains available. Rollback of the URL is
`http://nowplaying_7.local`; the reservation and rewrite are individually
reversible through their respective UIs.

Evidence: `.local/runtime/home-arpa-*.json`,
`home-arpa-unifi-reservation-20261006.png`,
`home-arpa-adguard-rewrite-20261006.png` and
`home-arpa-panel-final-20261006.png`.
