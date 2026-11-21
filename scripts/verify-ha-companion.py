"""Clean-HA acceptance. Run only inside the dedicated companion test container.

Synthetic credentials and responses stay in its ignored private config.
"""
import asyncio
import base64
import json
from pathlib import Path
import secrets
import sys

import aiohttp


async def main():
    if not Path('/.dockerenv').exists() or not Path('/fixtures/pairing.json').exists():
        sys.exit('Requires the isolated companion acceptance container.')
    mode = sys.argv[1] if len(sys.argv) > 1 else 'initial'
    base = 'http://127.0.0.1:8123'
    private = Path('/config/acceptance-auth.json')
    async with aiohttp.ClientSession() as session:
        for attempt in range(40):
            try:
                async with session.get(base + '/api/onboarding', timeout=aiohttp.ClientTimeout(total=1)):
                    break
            except aiohttp.ClientError:
                if attempt == 39:
                    raise RuntimeError('Clean HA did not become ready') from None
                await asyncio.sleep(0.5)
        async def api(method, path, data=None, authenticated=True, expected=200):
            headers = {'Authorization': 'Bearer ' + auth['access_token']} if authenticated else {}
            async with session.request(method, base + path, json=data, headers=headers) as response:
                assert response.status == expected, (path, response.status)
                if response.content_type != 'application/json':
                    return {}
                return await response.json()
        if not private.exists():
            user = await api('POST', '/api/onboarding/users', {
                'name': 'Synthetic acceptance', 'username': 'fixture',
                'password': secrets.token_urlsafe(32), 'language': 'en', 'client_id': base}, authenticated=False)
            async with session.post(base + '/auth/token', data={
                'grant_type': 'authorization_code', 'code': user['auth_code'], 'client_id': base}) as response:
                assert response.status == 200
                auth = await response.json()
            private.write_text(json.dumps(auth))
            private.chmod(0o600)
        else:
            auth = json.loads(private.read_text())
        link = json.loads(Path('/fixtures/pairing.json').read_text())['link']
        await api('GET', '/api/config/config_entries/entry', authenticated=False, expected=401)
        if mode == 'initial':
            flow = await api('POST', '/api/config/config_entries/flow', {'handler': 'media_wall'})
            assert flow['type'] == 'form' and flow['step_id'] == 'user'
            result = await api('POST', '/api/config/config_entries/flow/' + flow['flow_id'], {'display_link': link})
            assert result['type'] == 'create_entry', result.get('errors')
            entries = await api('GET', '/api/config/config_entries/entry')
            entry = next(item for item in entries if item['domain'] == 'media_wall')
            auth['entry_id'] = entry['entry_id']
            private.write_text(json.dumps(auth))
            duplicate = await api('POST', '/api/config/config_entries/flow', {'handler': 'media_wall'})
            result = await api('POST', '/api/config/config_entries/flow/' + duplicate['flow_id'], {'display_link': link})
            assert result['type'] == 'abort' and result['reason'] == 'already_configured'
        elif mode == 'reconfigure':
            flow = await api('POST', '/api/config/config_entries/flow', {
                'handler': 'media_wall', 'show_advanced_options': False,
                'entry_id': auth['entry_id'], 'type': 'reconfigure'})
            assert flow['type'] == 'form', list(flow)
            result = await api('POST', '/api/config/config_entries/flow/' + flow['flow_id'], {'display_link': link})
            assert result['type'] == 'abort' and result['reason'] == 'reconfigure_successful', result.get('reason')
        elif mode == 'unload':
            await api('DELETE', '/api/config/config_entries/entry/' + auth['entry_id'])
        async with session.ws_connect(base + '/api/websocket') as websocket:
            assert (await websocket.receive_json())['type'] == 'auth_required'
            await websocket.send_json({'type': 'auth', 'access_token': auth['access_token']})
            assert (await websocket.receive_json())['type'] == 'auth_ok'
            counter = 0
            async def ws(command):
                nonlocal counter
                counter += 1
                await websocket.send_json({'id': counter, **command})
                return await websocket.receive_json(timeout=10)
            displays = await ws({'type': 'media_wall/list'})
            for _ in range(10):
                if displays.get('result') or mode == 'unload':
                    break
                await asyncio.sleep(0.5)
                displays = await ws({'type': 'media_wall/list'})
            if mode == 'unload':
                assert displays['result'] == []
                print('Clean HA: entry unload removes bridge access.')
                return
            assert displays['success'], displays.get('error')
            assert displays['result'][0]['entry_id'] == auth['entry_id']
            assert 'token' not in json.dumps(displays)
            command = {'type': 'media_wall/request', 'entry_id': auth['entry_id'], 'operation': 'state'}
            state = await ws(command)
            if mode in ('unavailable', 'revoked'):
                assert not state['success']
                assert state['error']['code'] == ('invalid_auth' if mode == 'revoked' else 'unavailable')
                print('Clean HA: ' + mode + ' access produces a redacted bridge error.')
                return
            assert state['success'], state.get('error')
            assert [s['id'] for s in state['result']['sources']] == ['fixture']
            assert state['result']['selected']['title'] == 'Across the Islands'
            assert link.split('/')[-1] not in json.dumps(state)
            artwork = await ws({**command, 'operation': 'artwork', 'source': 'fixture'})
            assert artwork['success'], artwork.get('error')
            assert base64.b64decode(artwork['result']['content']).startswith(b'\x89PNG\r\n\x1a\n')
            for patch in ({'source': 'other', 'operation': 'artwork'}, {'operation': 'settings'},
                          {'url': 'http://arbitrary.test'}, {'entry_id': 'unpaired'}):
                rejected = await ws({**command, **patch})
                assert not rejected['success']
            print('Clean HA: config flow, paired state/PNG artwork, display boundaries and fixed-operation allowlist passed (' + mode + ').')


asyncio.run(main())
