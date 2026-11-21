"""Only public companion health/version data; never URLs or grants."""
from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass, entry):
    client = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    return {'loaded': bool(client),
            'protocol': client.info.get('protocol') if client else None,
            'service_version': client.info.get('service_version') if client else None}
