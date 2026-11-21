"""A fixed display-scoped transport. Never accepts browser-supplied URLs."""
import asyncio
import base64
import re
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientTimeout

from .const import PROTOCOL


class CompanionError(Exception):
    """A redacted error safe to expose in the HA UI."""


class InvalidAuth(CompanionError):
    pass


class IncompatibleEngine(CompanionError):
    pass


def parse_display_link(value):
    try:
        parsed = urlsplit(str(value).strip())
        parts = parsed.path.strip('/').split('/')
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or
                parsed.username or parsed.password or parsed.query or parsed.fragment or
                len(parts) != 4 or parts[:2] != ['wall', 'pair'] or
                not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', parts[2]) or
                not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', parts[3])):
            raise ValueError
        parsed.port  # Validate the port without exposing the supplied URL.
        return {'url': f'{parsed.scheme}://{parsed.netloc}',
                'display_id': parts[2], 'token': parts[3]}
    except (ValueError, TypeError):
        raise CompanionError('Invalid display link') from None


class EngineClient:
    def __init__(self, session, data):
        self.session = session
        self.data = data
        self.info = None

    async def request(self, operation, **params):
        if operation not in ('info', 'state', 'artwork'):
            raise CompanionError('Unsupported operation')
        allowed = {'state': {'selected', 'next'}, 'artwork': {'source'}, 'info': set()}[operation]
        if set(params) - allowed:
            raise CompanionError('Unsupported parameter')
        url = self.data['url'] + '/api/companion/' + self.data['display_id'] + '/' + operation
        try:
            async with self.session.get(url, params=params, allow_redirects=False,
                                        headers={'Authorization': 'Bearer ' + self.data['token']},
                                        timeout=ClientTimeout(total=8)) as response:
                if response.status in (401, 403):
                    raise InvalidAuth('Display access expired or was replaced')
                if response.status != 200:
                    raise CompanionError('Engine operation unavailable')
                limit = 8 * 1024 * 1024 if operation == 'artwork' else 1024 * 1024
                body = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    body.extend(chunk)
                    if len(body) > limit:
                        raise CompanionError('Engine response too large')
                if operation == 'artwork':
                    if response.content_type != 'image/png' or not body.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise CompanionError('Invalid artwork response')
                    return {'content_type': 'image/png', 'content': base64.b64encode(body).decode('ascii')}
                import json
                result = json.loads(body)
                if not isinstance(result, dict):
                    raise ValueError
                return result
        except (ClientError, asyncio.TimeoutError, ValueError, UnicodeDecodeError):
            raise CompanionError('Cannot connect to the engine') from None

    async def validate(self):
        info = await self.request('info')
        capabilities = info.get('capabilities')
        if (info.get('protocol') != PROTOCOL or
                info.get('display_id') != self.data['display_id'] or
                not re.fullmatch(r'[a-f0-9]{32}', str(info.get('installation_id', ''))) or
                not isinstance(capabilities, list) or
                any(not isinstance(item, str) for item in capabilities) or
                not {'media_state', 'media_artwork'} <= set(capabilities)):
            raise IncompatibleEngine('Unsupported engine version')
        self.info = info
        return info
