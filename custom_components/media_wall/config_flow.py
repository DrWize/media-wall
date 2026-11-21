"""English UI setup using a private display link, never an Admin login."""
import probatio as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .client import CompanionError, EngineClient, IncompatibleEngine, InvalidAuth, parse_display_link
from .const import DOMAIN


class MediaWallConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _configure(self, step, user_input=None):
        errors = {}
        if user_input:
            try:
                data = parse_display_link(user_input['display_link'])
                info = await EngineClient(async_get_clientsession(self.hass), data).validate()
                identity = info['installation_id'] + ':' + data['display_id']
                if step in ('reconfigure', 'reauth_confirm'):
                    entry = self._get_reconfigure_entry() if step == 'reconfigure' else self._get_reauth_entry()
                    if identity != entry.unique_id:
                        return self.async_abort(reason='different_display')
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                await self.async_set_unique_id(identity)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info['display_name'], data=data)
            except InvalidAuth:
                errors['base'] = 'invalid_auth'
            except IncompatibleEngine:
                errors['base'] = 'incompatible_engine'
            except CompanionError:
                errors['base'] = 'cannot_connect'
        return self.async_show_form(step_id=step, errors=errors, data_schema=vol.Schema({
            vol.Required('display_link'): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        }))

    async def async_step_user(self, user_input=None):
        return await self._configure('user', user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._configure('reconfigure', user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._configure('reauth_confirm', user_input)
