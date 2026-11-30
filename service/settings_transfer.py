"""Portable administrator settings, separate from full recovery archives."""
import base64
import binascii
import copy
from pathlib import Path
from tempfile import TemporaryDirectory

from service.channel_logos import ChannelLogos
from service.onboarding import _validate_model
from service.settings import validate_settings

FORMAT = 'media-wall-portable-settings'
CONNECTIONS_FORMAT = 'media-wall-api-connections'
MAX_BYTES = 16 * 1024 * 1024
FIELDS = ('connections', 'service', 'media', 'displays', 'plants', 'weather', 'display_menu', 'onboarding')
SECRETS = {'home_assistant': ('token', ('url',)), 'mqtt': ('password', ('host', 'port', 'username')),
           'plex': ('token', ('server_url',)), 'tmdb': ('token', ())}


def portable(settings, include_secrets=False):
    result = {key: copy.deepcopy(settings[key]) for key in FIELDS if key in settings}
    if 'connections' in result:
        original = result['connections']
        result['connections'] = {}
        for provider, (field, identity) in SECRETS.items():
            allowed = (*identity, field) if include_secrets else identity
            record = original.get(provider, {})
            result['connections'][provider] = {key: record[key] for key in allowed if key in record}
    for display in result.get('displays', []):
        display.pop('web_token', None)
    if 'onboarding' in result:
        model = result['onboarding']
        model.update(adding_display=False, display_draft={})
        model.pop('editing_display_id', None)
    return result


def export_settings(store, logos, include_secrets):
    with store.lock, logos.lock:
        assets = []
        for record in logos.records().values():
            path = logos._path(record)
            assets.append({'kind': record['kind'], 'value': record['value'],
                           'image': base64.b64encode(path.read_bytes()).decode('ascii')})
        return {'format': FORMAT, 'version': 1, 'settings': portable(store.snapshot(), include_secrets),
                'logos': assets}


def export_connections(store):
    connections = portable(store.snapshot(), include_secrets=True).get('connections', {})
    return {'format': CONNECTIONS_FORMAT, 'version': 1, 'connections': {
        provider: values for provider, values in connections.items()
        if values.get(SECRETS[provider][0])
    }}


def import_connections(server, document, apply=False):
    connections = document.get('connections')
    if (set(document) != {'format', 'version', 'connections'}
            or type(document.get('version')) is not int or document['version'] != 1
            or not isinstance(connections, dict) or not connections
            or not connections.keys() <= SECRETS.keys()):
        raise ValueError('Choose a supported API connections export with saved credentials.')
    store = server.settings
    with server.display_mutation_lock, store.lock:
        previous = store.snapshot()
        candidate = copy.deepcopy(previous)
        for provider, values in connections.items():
            secret, identity = SECRETS[provider]
            if (not isinstance(values, dict) or not values.keys() <= {*identity, secret}
                    or not isinstance(values.get(secret), str) or not values[secret].strip()
                    or any(key in values and (type(values[key]) is not (int if key == 'port' else str))
                           for key in identity)):
                raise ValueError('Invalid API connection in export.')
            current = candidate['connections'][provider]
            current.update(values)
        candidate = validate_settings(candidate)
        if apply:
            store.save(candidate)
            try:
                if server.on_apply:
                    server.on_apply()
            except Exception:
                store.save(previous)
                if server.on_apply:
                    server.on_apply()
                raise
        return {'providers': sorted(connections)}


def import_settings(server, document, apply=False):
    if isinstance(document, dict) and document.get('format') == CONNECTIONS_FORMAT:
        return import_connections(server, document, apply)
    if (not isinstance(document, dict) or document.get('format') != FORMAT
            or type(document.get('version')) is not int or document['version'] != 1
            or not isinstance(document.get('settings'), dict)
            or not isinstance(document.get('logos'), list) or len(document['logos']) > 64):
        raise ValueError('Choose a supported Media Wall settings export.')
    store, logos = server.settings, server.channel_logos
    with TemporaryDirectory(dir=store.root) as directory:
        staged = ChannelLogos(Path(directory))
        for asset in document['logos']:
            try:
                staged.upload(asset['kind'], asset['value'], base64.b64decode(asset['image'], validate=True))
            except (KeyError, TypeError, binascii.Error):
                raise ValueError('Invalid custom logo in settings export.') from None
        with server.display_mutation_lock, store.lock, logos.lock:
            previous = store.snapshot()
            try:
                incoming = portable(document['settings'], include_secrets=True)
                candidate = {key: value for key, value in previous.items() if key not in FIELDS}
                candidate.update(incoming)
                missing = []
                for provider, (field, identity) in SECRETS.items():
                    old = previous.get('connections', {}).get(provider, {})
                    new = candidate.setdefault('connections', {}).setdefault(provider, {})
                    if field in new and not isinstance(new[field], str):
                        raise ValueError('Invalid connection credential in settings export.')
                    same = all(old.get(key) == new.get(key) for key in identity)
                    if field not in new and same and field in old:
                        new[field] = old[field]
                    if 'client_id' in old:
                        new['client_id'] = old['client_id']
                    if not new.get(field) and (not identity or new.get(identity[0])):
                        missing.append(provider)
                current_displays = {item['id']: item for item in previous['displays']}
                for display in candidate.get('displays', []):
                    current = current_displays.get(display.get('id'))
                    if current and current.get('web_token'):
                        display['web_token'] = current['web_token']
                if 'onboarding' in candidate:
                    _validate_model(candidate['onboarding'])
                candidate = validate_settings(candidate)
            except (AttributeError, KeyError, TypeError, OverflowError):
                raise ValueError('Invalid settings structure in export.') from None
            if apply:
                old_logos = logos.records()
                new_logos = staged.records()
                logos.root.mkdir(parents=True, exist_ok=True)
                # The old image files remain available until the new index and settings are committed.
                for record in new_logos.values():
                    source, destination = staged._path(record), logos._path(record)
                    if not destination.exists():
                        source.replace(destination)
                try:
                    logos._save(new_logos)
                    store.save(candidate)
                    if server.on_apply:
                        server.on_apply()
                except Exception:
                    logos._save(old_logos)
                    if store.snapshot() != previous:
                        store.save(previous)
                    if server.on_apply:
                        server.on_apply()
                    raise
            return {'displays': len(candidate['displays']), 'players': len(candidate['media']['sources']),
                    'logos': len(staged.records()), 'missing_credentials': missing}
