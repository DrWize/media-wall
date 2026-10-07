"""Correlated page/movie timing; all server intervals use one monotonic clock."""
import threading
import time
import uuid
from service.timing import write_record


class Operations:
    TIMEOUT = 30
    MAX_OPERATIONS = 512

    def __init__(self, clock=time.perf_counter, sink=write_record):
        self.clock, self.sink = clock, sink
        self.lock = threading.RLock()
        self.items, self.movies, self.active = {}, {}, {}

    def _new(self, kind, source=None, signature=None, operation_id=None, started=None):
        self.expire()
        if len(self.items) >= self.MAX_OPERATIONS:
            oldest = next(iter(self.items))
            self._cancel(oldest, 'cancelled')
            self.items.pop(oldest)
            self.active = {k: v for k, v in self.active.items() if v != oldest}
            self.movies = {k: v for k, v in self.movies.items() if v != oldest}
        key = operation_id or uuid.uuid4().hex
        self.items[key] = {'kind': kind, 'source': source, 'signature': signature,
                           'start': self.clock() if started is None else started, 'ready': None, 'targets': {},
                           'hits': 0, 'misses': 0, 'closed': False}
        return key

    def movie(self, source, entity, signature, displays, started=None):
        with self.lock:
            key = (source, entity)
            previous = self.movies.get(key)
            if previous and previous in self.items and self.items[previous]['signature'] == signature:
                return previous, False
            if previous:
                self._cancel(previous, 'cancelled')
            operation = self._new('movie', source, signature, started=started)
            self.movies[key] = operation
            for display in displays:
                if display.get('source_ids') is None or source in display['source_ids']:
                    self.target(operation, 'panel:' + display.get('id', display['name']), display['name'], 'panel')
            return operation, True

    def inactive(self, source, entity):
        with self.lock:
            old = self.movies.pop((source, entity), None)
            if old:
                self._cancel(old, 'cancelled')

    def ready(self, operation, cached):
        with self.lock:
            item = self.items.get(operation)
            if item and item['ready'] is None:
                item['ready'] = self.clock()
                item['hits' if cached else 'misses'] += 1

    def page(self, scope, client, display, origin, operation_id=None):
        with self.lock:
            active_key = (scope, client, 'page')
            if operation_id in self.items:
                return operation_id if self.active.get(active_key) == operation_id else None
            old = self.active.get(active_key)
            if old and old in self.items and not self.items[old]['closed']:
                self._cancel(old, 'cancelled')
            operation = self._new('page', operation_id=operation_id)
            self.active[active_key] = operation
            self.target(operation, scope + ':' + client, display, origin)
            return operation

    def target(self, operation, target, display, origin):
        with self.lock:
            item = self.items.get(operation)
            if not item or item['closed']:
                return False
            item['targets'].setdefault(target, {'display': display, 'origin': origin,
                                                'selected': None, 'submitted': None, 'done': False})
            return True

    def selected(self, operation, target):
        with self.lock:
            item = self.items.get(operation)
            state = item and item['targets'].get(target)
            if state and not state['done'] and state['selected'] is None:
                state['selected'] = self.clock()

    def prepared_page(self, operation, target):
        with self.lock:
            item = self.items.get(operation)
            state = item and item['targets'].get(target)
            if state and item['kind'] == 'page' and item['ready'] is None:
                item['ready'] = self.clock()
                state['selected'] = item['ready']

    def submitted(self, operation, target, hits=0, misses=0):
        with self.lock:
            item = self.items.get(operation)
            state = item and item['targets'].get(target)
            if state and not state['done'] and state['submitted'] is None:
                state['submitted'] = self.clock()
                state['hits'], state['misses'] = hits, misses
                return True
            return False

    def awaiting_submission(self, operation, target):
        with self.lock:
            item = self.items.get(operation)
            state = item and item['targets'].get(target)
            return bool(state and not state['done'] and state['submitted'] is None and not item['closed'])

    def finish(self, operation, target, outcome, browser_seconds=None, browser_preparation=None):
        if not isinstance(operation, str):
            return False
        with self.lock:
            item = self.items.get(operation)
            state = item and item['targets'].get(target)
            if not state or state['done'] or item['closed']:
                return False
            if state['origin'] == 'panel' and outcome == 'ready' and state['submitted'] is None:
                return False
            now = self.clock()
            if outcome in ('ready', 'degraded') and now - item['start'] >= self.TIMEOUT:
                outcome = 'timed_out'
            state['done'] = True
            ready = item['ready'] if item['ready'] is not None else now
            selected = state['selected']
            submitted = state['submitted']
            record = {'event': 'movie.total' if item['kind'] == 'movie' else 'plants.page_total',
                      'operation_id': operation, 'seconds': round(now - item['start'], 4),
                      'outcome': outcome, 'display': state['display'], 'origin': state['origin'],
                      'preparation_seconds': round(max(0, ready-item['start']), 4),
                      'selection_wait_seconds': round(max(0, (now if selected is None else selected)-ready), 4),
                      'render_report_seconds': round(max(0, now-selected), 4) if selected is not None else 0,
                      'confirmation_wait_seconds': round(max(0, now-submitted), 4) if submitted is not None else 0,
                      'cache_hits': item['hits'] + state.get('hits', 0),
                      'cache_misses': item['misses'] + state.get('misses', 0)}
            if state['origin'] == 'browser':
                record['instance'] = target.rsplit(':', 1)[-1]
            if item['source']:
                record['source'] = item['source']
            if browser_seconds is not None:
                record['browser_seconds'] = round(browser_seconds, 4)
                if item['kind'] == 'page':
                    record['seconds'] = round(browser_seconds, 4)
                    if browser_preparation is not None:
                        record['preparation_seconds'] = round(browser_preparation, 4)
                        record['render_report_seconds'] = round(max(0, browser_seconds-browser_preparation), 4)
            self.sink(record)
            return True

    def _cancel(self, operation, outcome):
        item = self.items.get(operation)
        if item and not item['closed']:
            for target in list(item['targets']):
                self.finish(operation, target, outcome)
            item['closed'] = True

    def expire(self):
        with self.lock:
            for key, item in list(self.items.items()):
                if not item['closed'] and self.clock() - item['start'] >= self.TIMEOUT:
                    self._cancel(key, 'timed_out')

    def cancel_pending(self):
        with self.lock:
            for key in list(self.items):
                self._cancel(key, 'cancelled')
            self.movies.clear()

    def owns(self, operation, source_ids=None):
        with self.lock:
            item = self.items.get(operation)
            return bool(item and item['kind'] == 'movie' and not item['closed']
                        and (source_ids is None or item['source'] in source_ids))
