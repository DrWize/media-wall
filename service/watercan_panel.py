"""Native page-3 plant rows and SD thumbnails, isolated from media storage."""
from service.settings import display_feature_enabled
import hashlib
import json
import re
import time

from service.timing import measure, elapsed
from service.sd_storage import SDArtworkStore, SDStorageError
from service.watercan import status_text
from service.native_style import STATUS_COLORS


class PlantSDStore(SDArtworkStore):
    # sd-v1 only accepts its existing /poster folders. These root-level names
    # are excluded by the media store's managed() predicate.
    INDEX = '/poster/plants-index.json'
    MAX_ITEMS = 128

    @staticmethod
    def managed(path):
        return bool(re.fullmatch(r'/poster/plant-[0-9a-f]{16}\.png', path or ''))

    def load(self):
        super().load()
        self.visible = set(self.index.get('screensaver', []))

    def prepare_page(self, photos):
        if not self.loaded:
            self.load()
        targets = {'/poster/plant-' + hashlib.sha256(data).hexdigest()[:16] + '.png': data for data in photos.values()}
        self.last_cache = {path: path in self.files for path in targets}
        protected = self.visible | set(targets)
        for path, data in targets.items():
            if path in self.files:
                continue
            status = self.status()
            while len(self.index['items']) >= self.MAX_ITEMS or int(status['used']) + len(data) + self.RESERVE > int(status['total'])*8//10:
                eligible = [item for item in self.index['items'].values() if item['path'] not in protected]
                if not eligible:
                    raise SDStorageError('SD thumbnail storage limit reached')
                victim = min(eligible, key=lambda item: item.get('last_displayed', 0))
                self.remove(victim['path']); self.save_index(); status = self.status()
            self.write_verified(path, data)
            self.index['items'][path] = {'path': path, 'size': len(data), 'last_displayed': self.clock(),
                                         'sha256': hashlib.sha256(data).hexdigest()}
            self.save_index()
        return {entity: '/poster/plant-' + hashlib.sha256(data).hexdigest()[:16] + '.png' for entity, data in photos.items()}

    def mark_visible(self, paths):
        paths = set(paths)
        if paths != self.visible:
            self.visible = paths
            self.index['screensaver'] = sorted(paths)
            for item in self.index['items'].values():
                if item['path'] in paths:
                    item['last_displayed'] = self.clock()
            self.save_index()


class WatercanPanel:
    def __init__(self, owner, state):
        self.owner, self.state = owner, state
        self.views = {}
        self.values = {}
        self.stores = {}

    def view(self, display):
        return self.views.setdefault(display['name'], {'active': False, 'page': 0, 'operation': None})

    def active(self, display):
        return self.view(display)['active']

    def reset(self, display):
        self.values.pop(display['name'], None)
        self.stores.pop(display['name'], None)
        if self.active(display):
            self.begin(display)
            self.owner.command(display, 'page', 3)

    def begin(self, display):
        # A panel reset can reload blank saved rows while this controller still
        # has their old values cached. Re-send every row on each page visit.
        self.values.pop(display['name'], None)
        operation = self.owner.live_state.operations.page('panel', display.get('id', display['name']), display['name'], 'panel')
        self.view(display)['operation'] = operation
        self.view(display)['cache'] = {}
        self.owner.live_state.operations.selected(operation, 'panel:' + display.get('id', display['name']))
        self.owner.command(display, 'render_begin', json.dumps({'id': operation}))

    def event(self, display, topic):
        if not display_feature_enabled(display, 'plants'):
            return False
        event = topic.rsplit('/', 1)[-1]
        view = self.view(display)
        if event == 'p1b18':
            view['active'] = True
            self.begin(display)
            self.owner.show_overlay(display, True, page=3)
        elif event == 'p3b60':
            view['active'] = False
            operation = view.get('operation')
            if operation:
                self.owner.live_state.operations.finish(operation, 'panel:' + display.get('id', display['name']), 'cancelled')
            profile = self.owner.current_profiles.get(display['name'])
            if profile:
                self.owner.render(display, self.owner.display_source(display), profile)
            self.owner.command(display, 'page', 1)
            self.owner.show_overlay(display, True)
        elif event in ('p3b61', 'p3b62'):
            view['page'] = max(0, view['page'] + (-1 if event == 'p3b61' else 1))
            self.begin(display)
            self.owner.show_overlay(display, True, page=3, mode='controls')
        elif event == 'p3b64':
            self.owner.show_overlay(display, True, page=2)
            return True
        elif event in ('p3b0', 'p3b1', 'p3b2', 'p3b3', 'p3b9', 'p3b63', 'p3b66') or re.fullmatch(r'p3b(?:[1-3][0-9]|4[0-9])', event):
            self.owner.show_overlay(display, True, page=3)
            return True
        else:
            return False
        profile = self.owner.current_profiles.get(display['name'])
        if profile:
            self.render(display, profile)
        return True

    def render(self, display, profile):
        if not self.active(display):
            return
        started = time.perf_counter()
        snapshot = self.state.snapshot()
        plants = snapshot['plants']; view = self.view(display)
        count = max(1, (len(plants)+9)//10)
        count_changed = view.get('count', 1) != count
        view['count'] = count
        view['page'] = min(view['page'], count-1)
        if count_changed:
            self.owner.show_overlay(display, self.owner.overlay.get(display['name'], False), reset_timer=False)
        rows = plants[view['page']*10:(view['page']+1)*10]
        name = display['name']
        store = self.stores.setdefault(name, PlantSDStore(self.owner.session, display['url']))
        photos = {p['entity_id']: self.state.image(p['entity_id']) for p in rows}
        photos = {entity: data for entity, data in photos.items() if data}
        storage_error = False
        try:
            # Log SD work only when photos need loading/writing, avoiding idle noise.
            needs_sd = not store.loaded or any('/poster/plant-' + hashlib.sha256(data).hexdigest()[:16] + '.png' not in store.files for data in photos.values())
            if needs_sd:
                with measure('plants.sd_prepare', operation_id=view.get('operation'), display=name, photos=len(photos)):
                    paths = store.prepare_page(photos)
            else:
                paths = store.prepare_page(photos)
        except SDStorageError:
            paths = {}; storage_error = True
        for path, hit in getattr(store, 'last_cache', {}).items():
            view.setdefault('cache', {}).setdefault(path, hit)
        complete = not snapshot['connecting'] and all(p.get('thumbnail_status', 'ready') != 'pending' for p in rows)
        if complete and view.get('operation'):
            self.owner.live_state.operations.prepared_page(view['operation'], 'panel:' + display.get('id', display['name']))
        if snapshot['connecting']:
            notice = 'Connecting to Home Assistant'
        elif snapshot['stale']:
            stamp = time.strftime('%H:%M', time.localtime(snapshot['last_success']))
            notice = 'Showing last known status - ' + stamp
        elif not plants:
            notice = 'No plants found'
        else:
            warnings = sum(p['severity'] == 'warning' for p in plants)
            notice = f'{warnings} plants need attention - Page {view["page"]+1}/{count}'
        if storage_error:
            notice += ' - Photos unavailable (SD)'
        desired = [{'page': 3, 'id': 2, 'text': notice},
                   {'page': 3, 'id': 61, 'enabled': view['page'] > 0},
                   {'page': 3, 'id': 62, 'enabled': view['page'] < count-1}]
        for i in range(10):
            plant = rows[i] if i < len(rows) else None
            for offset in range(4):
                item = {'page': 3, 'id': 10+i*4+offset, 'hidden': plant is None}
                if plant:
                    if offset == 0:
                        item['src'] = ('S:' + paths[plant['entity_id']]) if plant['entity_id'] in paths else ''
                        item['hidden'] = plant['entity_id'] not in paths
                    else:
                        item['text'] = str(plant['number']) if offset == 1 else plant['name'] if offset == 2 else status_text(plant)
                        item['text_color'] = STATUS_COLORS[plant['severity']] if offset == 3 else '#ffffff'
                desired.append(item)
        cache = self.values.setdefault(name, {})
        updates = []
        for item in desired:
            key = item['id']
            changed = {field: value for field, value in item.items() if field in ('page', 'id') or cache.get(key, {}).get(field) != value}
            if len(changed) > 2:
                updates.append(changed)
        if updates:
            with measure('plants.panel_commands', operation_id=view.get('operation'), display=name, objects=len(updates)):
                # Match layout/weather batches: eight row updates can exceed
                # openHASP's JSON capacity and leave the entire batch unapplied.
                for index in range(0, len(updates), 4):
                    self.owner.command(display, 'json', json.dumps(updates[index:index+4], ensure_ascii=False))
            for item in desired:
                cache[item['id']] = item
        if not storage_error:
            store.mark_visible(paths.values())
        operation = view.get('operation')
        if operation and complete:
            target = 'panel:' + display.get('id', display['name'])
            if self.owner.live_state.operations.awaiting_submission(operation, target):
                hits = sum(view.get('cache', {}).values())
                misses = len(view.get('cache', {})) - hits
                degraded = storage_error or snapshot['stale'] or any(p.get('thumbnail_status') in ('placeholder', 'failed') for p in rows)
                self.owner.commit_render(display, operation, 3, hits=hits, misses=misses, degraded=degraded, images=['S:' + path for path in set(paths.values())])
                # Render commit verifies the currently visible page and its images in firmware.
        if updates or storage_error:
            elapsed('plants.card_to_panel_submitted', started, display=name, plants=len(rows), storage_error=storage_error)
