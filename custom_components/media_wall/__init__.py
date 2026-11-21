"""HA-authenticated bridge to the standalone Media Wall engine."""
from pathlib import Path

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import CompanionError, EngineClient, IncompatibleEngine, InvalidAuth
from .const import DOMAIN


async def async_setup(hass, config):
    hass.data.setdefault(DOMAIN, {})
    websocket_api.async_register_command(hass, handle_list)
    websocket_api.async_register_command(hass, handle_request)
    static = Path(__file__).parent / 'frontend'
    if not (static / 'renderer.js').is_file():
        raise ConfigEntryNotReady('Install the built companion package')
    await hass.http.async_register_static_paths([StaticPathConfig('/media-wall', str(static), False)])
    return True


async def async_setup_entry(hass, entry):
    client = EngineClient(async_get_clientsession(hass), entry.data)
    try:
        await client.validate()
    except InvalidAuth as error:
        raise ConfigEntryAuthFailed(str(error)) from None
    except (CompanionError, IncompatibleEngine) as error:
        raise ConfigEntryNotReady(str(error)) from None
    hass.data[DOMAIN][entry.entry_id] = client
    return True


async def async_unload_entry(hass, entry):
    hass.data[DOMAIN].pop(entry.entry_id, None)
    return True


@websocket_api.websocket_command({'type': 'media_wall/list'})
@websocket_api.async_response
async def handle_list(hass, connection, msg):
    connection.send_result(msg['id'], [{'entry_id': key, 'name': client.info['display_name']}
                                       for key, client in hass.data[DOMAIN].items()])


@websocket_api.websocket_command({
    vol.Required('type'): 'media_wall/request',
    vol.Required('entry_id'): str,
    vol.Required('operation'): vol.In(('state', 'artwork')),
    vol.Optional('selected', default=''): str,
    vol.Optional('next', default=False): bool,
    vol.Optional('source', default=''): str,
})
@websocket_api.async_response
async def handle_request(hass, connection, msg):
    client = hass.data[DOMAIN].get(msg['entry_id'])
    if not client:
        connection.send_error(msg['id'], 'unavailable', 'Display unavailable')
        return
    try:
        params = ({'selected': msg['selected'], 'next': '1' if msg['next'] else '0'}
                  if msg['operation'] == 'state' else {'source': msg['source']})
        result = await client.request(msg['operation'], **params)
    except InvalidAuth:
        connection.send_error(msg['id'], 'invalid_auth', 'Display access expired or was replaced')
        return
    except CompanionError:
        connection.send_error(msg['id'], 'unavailable', 'Display unavailable. Retrying…')
        return
    connection.send_result(msg['id'], result)
