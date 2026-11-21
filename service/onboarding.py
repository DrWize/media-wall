"""Resumable first-run setup; provider secrets remain in the settings store."""
import copy
import hashlib
import re
import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from service.settings import ENTITY_RE, NODE_RE, check_fields, validate_settings


PLAYBACK_KINDS = ('media', 'sonos', 'apple_tv')


def playback_kind(value, fallback='media'):
    """Normalize inherited empty/unknown playback types without guessing a device."""
    return value if value in PLAYBACK_KINDS else fallback


def device_type(player, hint=None):
    """Descriptive discovery category; never changes the playback kind."""
    if player.get('kind') in ('sonos', 'apple_tv'):
        return player['kind']
    hint = hint or {}
    identity = ' '.join(str(value or '') for value in (
        player.get('entity'), player.get('label'), hint.get('manufacturer'), hint.get('model'))).lower()
    return 'chromecast' if re.search(r'chromecast|google[\s_-]*cast', identity) else 'other'


def progress(settings):
    saved = settings.get('onboarding')
    if saved is not None:
        model = copy.deepcopy(saved)
        for player in model['players']:
            player['kind'] = playback_kind(player.get('kind'))
            player.setdefault('device_type', device_type(player))
        model.setdefault('active_tab', ('connections', 'organize', 'displays')[model['stage'] - 1])
        if model['completed'] and not settings['displays']:
            model.update(completed=False, adding_display=False, stage=3, active_tab='displays')
        elif (settings['displays'] and not model['completed'] and not model.get('adding_display')
              and not model.get('editing_display_id') and not model.get('display_draft')):
            model.update(completed=True, adding_display=False, stage=3, active_tab='displays')
        return model
    players, associations = [], []
    for source in settings['media']['sources']:
        occupied = False
        for slot in ('music', 'video'):
            player = source.get(slot)
            if player:
                players.append({'entity': player['entity'], 'label': source['label'],
                                'kind': playback_kind(player.get('kind'), 'sonos' if slot == 'music' else 'media'),
                                'source_id': source['id'] if not occupied else source['id'][:48] + '-' + hashlib.sha256(player['entity'].encode()).hexdigest()[:12],
                                'legacy_source_id': source['id'], 'preferences': copy.deepcopy(player),
                                'enabled': True, 'home_id': 'home', 'room_id': '', 'available': False})
                occupied = True
        if source.get('music') and source.get('video'):
            associations.append({'tv': source['video']['entity'], 'speaker': source['music']['entity']})
    return {'stage': 1, 'active_tab': 'displays' if settings['displays'] else 'base',
            'completed': bool(settings.get('admin') and settings['displays']), 'adding_display': False,
            'homes': [{'id': 'home', 'name': 'My home', 'timezone': 'Europe/Stockholm'}],
            'rooms': [], 'players': players, 'associations': associations, 'display_draft': {}}


def required(settings):
    model = progress(settings)
    return not model['completed'] or bool(model.get('adding_display') or model.get('editing_display_id'))


def public_progress(store):
    result = progress(store.snapshot())
    for player in result['players']:
        player.pop('preferences', None)
    public = store.public()
    for player in result['players']:
        player.setdefault('device_type', device_type(player))
    return {**result, 'connections': public['connections'], 'displays': public['displays'],
            'active_source_ids': [source['id'] for source in public['sources']],
            'base': {'username': public['username'], 'clock_format': public['weather']['clock_format']}}


def discover(settings):
    """Read entities and optional HA area/manufacturer suggestions without changing HA."""
    ha = settings['connections']['home_assistant']
    headers = {'Authorization': 'Bearer ' + ha.get('token', '')}
    response = requests.get(ha['url'].rstrip('/') + '/api/states', headers=headers, timeout=8)
    response.raise_for_status()
    states = response.json()
    if not isinstance(states, list):
        raise ValueError('Home Assistant returned invalid player data')
    suggestions, timezone = {}, None
    warning = ''
    try:
        template = """{% set ns = namespace(items=[]) %}{% for s in states.media_player %}
{% set ns.items = ns.items + [{'entity': s.entity_id, 'area_id': area_id(s.entity_id),
'area_name': area_name(s.entity_id), 'manufacturer': device_attr(s.entity_id, 'manufacturer'),
'model': device_attr(s.entity_id, 'model')}] %}{% endfor %}{{ ns.items | to_json }}"""
        areas = requests.post(ha['url'].rstrip('/') + '/api/template', headers=headers,
                              json={'template': template}, timeout=8)
        areas.raise_for_status()
        suggestions = {item['entity']: item for item in areas.json()}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        warning = 'Room suggestions could not be loaded. You can organize rooms manually.'
    try:
        config = requests.get(ha['url'].rstrip('/') + '/api/config', headers=headers, timeout=8)
        config.raise_for_status()
        timezone = config.json().get('time_zone')
        if timezone:
            ZoneInfo(timezone)
    except (requests.RequestException, ValueError, TypeError, AttributeError, ZoneInfoNotFoundError):
        timezone = None
    players = []
    for state in states:
        entity = state.get('entity_id', '')
        if not ENTITY_RE.fullmatch(entity) or not entity.startswith('media_player.'):
            continue
        attrs = state.get('attributes') or {}
        hint = suggestions.get(entity, {})
        identity = ' '.join(str(value or '') for value in (entity, hint.get('manufacturer'), hint.get('model'))).lower()
        kind = 'sonos' if 'sonos' in identity else 'apple_tv' if 'apple' in identity or 'appletv' in identity else 'media'
        player = {'entity': entity, 'label': str(attrs.get('friendly_name') or entity),
                        'kind': kind, 'available': state.get('state') not in ('unavailable', 'unknown'),
                        'area_id': hint.get('area_id') or '', 'area_name': hint.get('area_name') or '',
                        'manufacturer': str(hint.get('manufacturer') or attrs.get('manufacturer') or '')[:100],
                        'model': str(hint.get('model') or attrs.get('model') or '')[:100]}
        player['device_type'] = device_type(player, {key: hint.get(key) or attrs.get(key) for key in ('manufacturer', 'model')})
        players.append(player)
    return {'players': players, 'timezone': timezone, 'warning': warning}


def merge_discovery(store, discovered):
    with store.lock:
        settings = store.snapshot()
        model = progress(settings)
        if model['active_tab'] == 'base':
            model['active_tab'] = 'connections'
        previous = {p['entity']: p for p in model['players']}
        for player in model['players']:
            player['available'] = False
        for found in discovered['players']:
            room_id = ''
            if found['area_id']:
                room_id = 'ha-' + hashlib.sha256(found['area_id'].encode()).hexdigest()[:12]
                if not any(r['id'] == room_id for r in model['rooms']):
                    model['rooms'].append({'id': room_id, 'name': found['area_name'] or found['area_id'], 'home_id': model['homes'][0]['id']})
            if found['entity'] in previous:
                existing = previous[found['entity']]
                existing['available'] = found['available']
                existing['kind'] = found['kind'] if found['kind'] != 'media' else playback_kind(existing.get('kind'))
                existing['device_type'] = found.get('device_type', device_type(found))
                for key in ('area_id', 'area_name', 'manufacturer', 'model'):
                    existing[key] = found.get(key, '')
            else:
                model['players'].append({**found, 'enabled': True, 'home_id': model['homes'][0]['id'], 'room_id': room_id,
                                        'source_id': 'player-' + hashlib.sha256(found['entity'].encode()).hexdigest()[:16]})
        if discovered.get('timezone') and not model.get('timezone_suggested'):
            model['homes'][0]['timezone'] = discovered['timezone']
            model['timezone_suggested'] = True
        settings['onboarding'] = model
        store.save(settings)
    return public_progress(store)


def _validate_model(model):
    if not isinstance(model['stage'], int) or isinstance(model['stage'], bool) or model['stage'] not in (1, 2, 3):
        raise ValueError('Invalid setup stage')
    home_ids, room_ids, player_ids = set(), set(), set()
    for collection, keys, seen in ((model['homes'], {'id', 'name', 'timezone'}, home_ids),
                                   (model['rooms'], {'id', 'name', 'home_id'}, room_ids)):
        if not isinstance(collection, list):
            raise ValueError('Homes and rooms must be lists')
        for item in collection:
            check_fields(item, keys, 'home or room')
            if not NODE_RE.fullmatch(str(item.get('id', ''))) or item['id'] in seen or not str(item.get('name', '')).strip():
                raise ValueError('Homes and rooms need unique IDs and names')
            seen.add(item['id'])
    if not home_ids:
        raise ValueError('Add at least one home')
    for home in model['homes']:
        try:
            ZoneInfo(home['timezone'])
        except (KeyError, ValueError, TypeError, ZoneInfoNotFoundError):
            raise ValueError('Choose a valid home timezone') from None
    for room in model['rooms']:
        if room.get('home_id') not in home_ids:
            raise ValueError('Choose a home for every room')
    if not isinstance(model['players'], list) or not isinstance(model['associations'], list):
        raise ValueError('Players and associations must be lists')
    for player in model['players']:
        if player['entity'] in player_ids or not ENTITY_RE.fullmatch(player['entity']) or not player['entity'].startswith('media_player.'):
            raise ValueError('Invalid or duplicate player')
        player_ids.add(player['entity'])
        if player.get('kind') not in ('media', 'sonos', 'apple_tv') or not isinstance(player.get('enabled'), bool):
            raise ValueError('Invalid player type or selection')
        if player['home_id'] not in home_ids or (player.get('room_id') and player['room_id'] not in room_ids):
            raise ValueError('Choose a valid home and room for every player')
        if player.get('room_id') and next(r['home_id'] for r in model['rooms'] if r['id'] == player['room_id']) != player['home_id']:
            raise ValueError('The player room must belong to its home')
    speakers = set()
    for association in model['associations']:
        check_fields(association, {'tv', 'speaker'}, 'TV audio association')
        if association.get('tv') not in player_ids or association.get('speaker') not in player_ids or association['tv'] == association['speaker'] or association['speaker'] in speakers:
            raise ValueError('Choose a distinct TV and speaker for each association')
        speakers.add(association['speaker'])
    draft = model['display_draft']
    check_fields(draft, {'name', 'target', 'home_id', 'room_id', 'source_ids', 'follow_room', 'node', 'url', 'clock_timezone', 'setup_step', 'media_selections', 'modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity', 'weather_location_name', 'weather_timezone'}, 'display draft')
    if 'setup_step' in draft and (type(draft['setup_step']) is not int or draft['setup_step'] not in (1, 2, 3, 4)):
        raise ValueError('Invalid screen setup step')
    if 'media_selections' in draft:
        selections = draft['media_selections']
        check_fields(selections, {'video', 'music'}, 'screen media selections')
        ids = {p['source_id'] for p in model['players']}
        for slot in ('video', 'music'):
            values = selections.get(slot)
            if not isinstance(values, list) or any(not isinstance(i, str) or i not in ids for i in values) or len(set(values)) != len(values):
                raise ValueError('Choose discovered players for Video and Music')
        assigned = draft.get('source_ids', [])
        if not isinstance(assigned, list) or any(not isinstance(i, str) for i in assigned) or set(assigned) != set(selections['video'] + selections['music']):
            raise ValueError('Screen media selections must match its selected players')


def save_progress(store, data, test_connection):
    check_fields(data, {'action', 'stage', 'connections', 'players', 'homes', 'rooms', 'associations', 'display_draft', 'tab', 'base', 'display_id'}, 'onboarding')
    action = data.get('action', 'save')
    if action not in ('save', 'next', 'back', 'finish', 'add_display', 'edit_display', 'cancel_display', 'navigate', 'apply'):
        raise ValueError('Invalid setup action')
    with store.lock:
        settings = store.candidate_from_public({'connections': data.get('connections', {})})
        model = progress(settings)
        old_stage = model['stage']
        if data.get('stage', old_stage) != old_stage:
            raise ValueError('Setup changed in another window. Reload to continue.')
        if 'base' in data:
            check_fields(data['base'], {'clock_format'}, 'base setup')
            settings['weather'].update(data['base'])
        for key in ('homes', 'rooms', 'associations', 'display_draft'):
            if key in data:
                model[key] = copy.deepcopy(data[key])
        if 'homes' in data:
            model['timezone_suggested'] = True
        if 'players' in data:
            known = {p['entity']: p for p in model['players']}
            if not isinstance(data['players'], list):
                raise ValueError('Players must be a list')
            submitted = set()
            for changes in data['players']:
                check_fields(changes, {'entity', 'enabled', 'label', 'kind', 'home_id', 'room_id'}, 'player')
                entity = changes.get('entity')
                if not isinstance(entity, str) or entity not in known or entity in submitted:
                    raise ValueError('Discover players before selecting them')
                submitted.add(entity)
                known[entity].update(changes)
        _validate_model(model)
        if action == 'navigate':
            tab = data.get('tab')
            if tab not in ('base', 'connections', 'organize', 'displays'):
                raise ValueError('Choose a valid system tab')
            target_stage = {'base': 1, 'connections': 1, 'organize': 2, 'displays': 3}[tab]
            if not model['completed'] and target_stage > 1:
                if not any(p['enabled'] for p in model['players']):
                    raise ValueError('Connect Home Assistant and select at least one media player first')
                test_connection(settings, 'home_assistant')
            model.update(active_tab=tab, stage=target_stage)
        elif action == 'apply':
            if not model['completed']:
                raise ValueError('Finish your first display before applying system changes')
            test_connection(settings, 'home_assistant')
            _sync_sources(settings, model)
            validate_settings(settings)
        elif action == 'back':
            model['stage'] = max(1, old_stage - 1)
            model['active_tab'] = 'base' if old_stage == 1 else ('connections', 'organize')[old_stage - 2]
        elif action == 'cancel_display':
            model['display_draft'] = {}
            model['adding_display'] = False
            model.pop('editing_display_id', None)
            if not model['completed']:
                model.update(stage=2, active_tab='organize')
        elif action in ('add_display', 'edit_display'):
            if not model['completed']:
                raise ValueError('Finish your first display before adding another')
            model['stage'] = 3
            model['active_tab'] = 'displays'
            model['display_draft'] = {}
            model['adding_display'] = action == 'add_display'
            model.pop('editing_display_id', None)
            if action == 'edit_display':
                display = next((d for d in settings['displays'] if d['id'] == data.get('display_id')), None)
                if display is None:
                    raise ValueError('Choose an existing display')
                model['editing_display_id'] = display['id']
                model['display_draft'] = {key: copy.deepcopy(display[key]) for key in
                    ('name', 'target', 'home_id', 'room_id', 'source_ids', 'follow_room', 'node', 'url', 'clock_timezone', 'media_selections', 'modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity', 'weather_location_name', 'weather_timezone') if key in display}
                model['display_draft'].setdefault('target', 'esp32' if display['type'] == 'esp32' else 'browser')
                model['display_draft'].setdefault('home_id', model['homes'][0]['id'])
                if model['display_draft'].get('source_ids') is None:
                    model['display_draft']['source_ids'] = [p['source_id'] for p in model['players'] if p['enabled']]
                else:
                    selected = model['display_draft']['source_ids']
                    model['display_draft']['source_ids'] = [p['source_id'] for p in model['players']
                        if p['enabled'] and (p['source_id'] in selected or p.get('legacy_source_id') in selected)]
        elif action == 'next':
            if model['active_tab'] == 'base':
                model['active_tab'] = 'connections'
            else:
                if old_stage == 1:
                    if not any(p['enabled'] for p in model['players']):
                        raise ValueError('Connect Home Assistant and select at least one media player first')
                    test_connection(settings, 'home_assistant')
                model['stage'] = min(3, old_stage + 1)
                model['active_tab'] = ('connections', 'organize', 'displays')[model['stage'] - 1]
        elif action == 'finish':
            if old_stage != 3:
                raise ValueError('Complete Connections and Organize before creating a display')
            if 'setup_step' in model['display_draft'] and model['display_draft']['setup_step'] != 4:
                raise ValueError('Complete the screen setup steps before creating a screen')
            test_connection(settings, 'home_assistant')
            _activate(settings, model)
            model['completed'] = True
            model['adding_display'] = False
            model['active_tab'] = 'displays'
            model.pop('editing_display_id', None)
        settings['onboarding'] = model
        store.save(settings)
    return public_progress(store)


def _sync_sources(settings, model):
    players = [p for p in model['players'] if p['enabled']]
    if not players:
        raise ValueError('Select at least one media player')
    suppressed = {a['speaker'] for a in model['associations']}
    sources = []
    current = {p['entity']: p for source in settings['media']['sources']
               for slot in ('music', 'video') if (p := source.get(slot))}
    for player in players:
        preferences = copy.deepcopy(player.get('preferences') or {})
        if player['entity'] in current:
            if 'plex_client_id' in current[player['entity']]:
                preferences['plex_client_id'] = current[player['entity']]['plex_client_id']
            else:
                preferences.pop('plex_client_id', None)
        preferences.update(entity=player['entity'], kind=player['kind'], suppress_tv_audio=player['entity'] in suppressed)
        sources.append({'id': player['source_id'], 'label': player['label'] or player['entity'],
                        'home_id': player['home_id'], 'room_id': player.get('room_id', ''),
                        'music' if player['kind'] == 'sonos' else 'video': preferences})
    ids = {s['id'] for s in sources}
    replacements = {}
    for player in players:
        if player.get('legacy_source_id'):
            replacements.setdefault(player['legacy_source_id'], []).append(player['source_id'])
    for display in settings['displays']:
        if display.get('home_id') not in {h['id'] for h in model['homes']}:
            display['home_id'] = model['homes'][0]['id']
            display['room_id'] = ''
        if display.get('room_id') and not any(r['id'] == display['room_id'] and r['home_id'] == display['home_id'] for r in model['rooms']):
            display['room_id'] = ''
        if display.get('follow_room'):
            display['source_ids'] = [s['id'] for s in sources if s['home_id'] == display.get('home_id') and s['room_id'] == display.get('room_id', '')]
        if display.get('source_ids'):
            expanded = [replacement for old in display['source_ids'] for replacement in replacements.get(old, [old]) if replacement in ids]
            if not expanded:
                raise ValueError('Existing displays must keep at least one selected player')
            display['source_ids'] = list(dict.fromkeys(expanded))
        elif display.get('follow_room'):
            raise ValueError('Existing displays must keep at least one selected player')
    settings['media']['sources'] = sources
    return sources


def _activate(settings, model):
    draft = model['display_draft']
    if draft.get('target') not in ('browser', 'ha', 'windows', 'esp32'):
        raise ValueError('Choose a display type')
    if not str(draft.get('name', '')).strip():
        raise ValueError('Name your display')
    home = next((h for h in model['homes'] if h['id'] == draft.get('home_id')), None)
    if not home or (draft.get('room_id') and not any(r['id'] == draft['room_id'] and r['home_id'] == home['id'] for r in model['rooms'])):
        raise ValueError('Choose a valid display home and room')
    if 'setup_step' in draft and not draft.get('room_id'):
        raise ValueError('Choose a room for this screen')
    timezone = draft.get('clock_timezone') or home['timezone']
    try:
        ZoneInfo(timezone)
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise ValueError('Choose a valid display clock timezone') from None
    sources = _sync_sources(settings, model)
    ids = {s['id'] for s in sources}
    assigned = draft.get('source_ids')
    if draft.get('follow_room'):
        assigned = [s['id'] for s in sources if s['home_id'] == home['id'] and s['room_id'] == draft.get('room_id', '')]
    if not isinstance(assigned, list) or not assigned or any(not isinstance(i, str) or i not in ids for i in assigned):
        raise ValueError('Choose at least one enabled player for this display')
    previous = next((d for d in settings['displays'] if d['id'] == model.get('editing_display_id')), None)
    if model.get('editing_display_id') and not previous:
        raise ValueError('This display no longer exists. Reload to continue.')
    display = {**(previous or {}), 'id': previous['id'] if previous else secrets.token_hex(8), 'name': draft['name'].strip(), 'type': 'esp32' if draft['target'] == 'esp32' else 'web',
               'source_ids': assigned, 'modules': copy.deepcopy((previous or {}).get('modules', ['media'])), 'home_id': home['id'], 'room_id': draft.get('room_id', ''),
               'follow_room': bool(draft.get('follow_room')), 'target': draft['target'], 'clock_timezone': timezone}
    for key in ('modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity', 'weather_location_name', 'weather_timezone'):
        if key in draft:
            display[key] = copy.deepcopy(draft[key])
    if 'media_selections' in draft:
        display['media_selections'] = copy.deepcopy(draft['media_selections'])
    if display['type'] == 'esp32':
        display.update(node=draft.get('node', ''), url=draft.get('url', ''))
    if previous:
        settings['displays'] = [display if d['id'] == previous['id'] else d for d in settings['displays']]
    else:
        settings['displays'].append(display)
    model['last_display_id'] = display['id']
    validate_settings(settings)


def preview_media(store, live_state):
    """Read selected playback with the shared engine; never start panel/MQTT workers."""
    from service.app import DisplayService
    from service.media import select_source
    settings = store.snapshot()
    model = progress(settings)
    settings['displays'] = []
    model.pop('editing_display_id', None)
    model['display_draft']['name'] = 'Setup preview'
    model['display_draft']['target'] = 'browser'
    _activate(settings, model)
    assigned = settings['displays'][-1]['source_ids']
    config = store.effective_config()
    config['displays'] = []
    config['media'] = {'sources': [s for s in settings['media']['sources'] if s['id'] in assigned]}
    worker = DisplayService(config, store.root, live_state)
    sources, failures = [], 0
    try:
        for source in config['media']['sources']:
            try:
                playing = worker.fetch_source(source)
                if playing:
                    playing = worker.resolve_artwork(playing)
                    worker.cache_live_artwork(playing)
                    sources.append(playing)
            except (requests.RequestException, OSError, ValueError):
                failures += 1
        live_state.update(sources, stale=bool(failures))
        safe = live_state.snapshot()
        return {**safe, 'selected': select_source(safe['sources'])}
    finally:
        live_state.operations.cancel_pending()
        worker.media_session.close()
        worker.session.close()
