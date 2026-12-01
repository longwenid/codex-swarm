"""Delta pushes must reconstruct exactly the snapshot the server would have sent in full."""
import copy
import importlib.util
import json
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('swarm_board', ROOT / 'scripts/swarm_board.py')
board_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_module)


def apply_delta(state, delta):
    """Python mirror of applyDelta() in assets/board.html."""
    assert delta['base'] == state.get('revision')
    nxt = {**state, **delta['set']}
    for key in delta.get('unset', []):
        nxt.pop(key, None)
    by_id = {m['id']: m for m in state['members']}
    for member in delta['members']['upsert']:
        by_id[member['id']] = member
    nxt['members'] = [by_id[i] for i in delta['members']['order'] if i in by_id]
    posts = delta['posts']
    nxt['posts'] = posts['full'] if 'full' in posts else state['posts'][posts['drop']:] + posts['add']
    if 'edges' in delta:
        nxt['edges'] = delta['edges']
    nxt['revision'] = delta['revision']
    return nxt


def snapshot(n_posts=3, status='working', extra=None):
    state = {'version': 1, 'runId': 'r', 'updatedAt': 't0', 'totals': {'members': 2, 'active': 1},
             'members': [{'id': 'root', 'isRoot': True, 'status': 'waiting', 'inputTokens': 1},
                         {'id': 'a', 'isRoot': False, 'status': status, 'inputTokens': 5}],
             'posts': [{'id': f'p{i}', 'at': f't{i}', 'text': 'x' * 40} for i in range(n_posts)],
             'edges': [{'source': 'root', 'target': 'a', 'count': 1}], 'warnings': ['w']}
    state.update(extra or {})
    return state


class DeltaTests(unittest.TestCase):
    def roundtrip(self, old, new):
        old = {**old, 'revision': 1}
        delta = board_module.make_delta({k: v for k, v in old.items() if k != 'revision'}, new, 1, 2)
        applied = apply_delta(old, delta)
        self.assertEqual(applied, {**new, 'revision': 2})
        return delta

    def test_status_change_only_sends_the_changed_member(self):
        delta = self.roundtrip(snapshot(), snapshot(status='completed', extra={'updatedAt': 't1'}))
        self.assertEqual([m['id'] for m in delta['members']['upsert']], ['a'])
        self.assertEqual(delta['posts'], {'drop': 0, 'add': []})
        self.assertNotIn('edges', delta)
        self.assertEqual(delta['set'], {'updatedAt': 't1'})

    def test_new_posts_are_appended_and_old_ones_trimmed(self):
        old, new = snapshot(5), snapshot(5)
        new['posts'] = old['posts'][2:] + [{'id': 'p5', 'at': 't5', 'text': 'n'}, {'id': 'p6', 'at': 't6', 'text': 'n'}]
        delta = self.roundtrip(old, new)
        self.assertEqual(delta['posts']['drop'], 2)
        self.assertEqual([p['id'] for p in delta['posts']['add']], ['p5', 'p6'])

    def test_out_of_order_or_unrelated_posts_fall_back_to_full_list(self):
        old, new = snapshot(3), snapshot(3)
        new['posts'] = [{'id': 'zz', 'at': 't', 'text': 'q'}] + old['posts']
        self.assertIn('full', self.roundtrip(old, new)['posts'])
        new['posts'] = []
        self.assertIn('full', self.roundtrip(old, new)['posts'])

    def test_removed_members_edges_and_keys(self):
        old = snapshot(extra={'sharedBoard': {'x': 1}})
        new = snapshot()
        new['members'] = new['members'][:1]
        new['edges'] = []
        delta = self.roundtrip(old, new)
        self.assertEqual(delta['members']['order'], ['root'])
        self.assertEqual(delta['unset'], ['sharedBoard'])
        self.assertEqual(delta['edges'], [])

    def test_delta_is_much_smaller_than_a_full_snapshot_for_a_big_board(self):
        old = snapshot(500)
        new = copy.deepcopy(old)
        new['posts'] = old['posts'][1:] + [{'id': 'p500', 'at': 't500', 'text': 'x' * 40}]
        new['members'][1]['status'] = 'completed'
        delta = self.roundtrip(old, new)
        self.assertLess(len(json.dumps(delta)), 0.1 * len(json.dumps(new)))


class SseTests(unittest.TestCase):
    def test_second_revision_arrives_as_delta_and_late_joiners_get_full_state(self):
        class Fake:
            pass
        board = board_module.Board.__new__(board_module.Board)
        board.condition, board.closed = threading.Condition(), threading.Event()
        board.revision, board.digest, board.state_json, board.delta_json, board.state = 0, '', '{}', None, {}
        first = snapshot(300)
        board.revision, board.state = 1, first
        board.state_json = json.dumps({**first, 'revision': 1})
        second = copy.deepcopy(first)
        second['posts'] = first['posts'][1:] + [{'id': 'pn', 'at': 'tn', 'text': 'n'}]
        board.revision, board.state = 2, second
        board.state_json = json.dumps({**second, 'revision': 2})
        board.delta_json = json.dumps(board_module.make_delta(first, second, 1, 2))
        server = board_module.DashboardServer(('127.0.0.1', 0), board)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            def first_event(path):
                with urllib.request.urlopen(f'http://127.0.0.1:{server.server_address[1]}{path}', timeout=5) as stream:
                    name = stream.readline().decode().strip()
                    return name, stream.readline().decode()
            name, data = first_event('/api/events')
            self.assertEqual(name, 'event: state')
            self.assertEqual(json.loads(data[len('data: '):])['revision'], 2)
        finally:
            board.closed.set()
            server.shutdown()
            server.server_close()


class LiveDeltaTests(unittest.TestCase):
    def test_live_event_board_streams_state_then_delta_that_matches_full_state(self):
        import tempfile
        spec2 = importlib.util.spec_from_file_location('swarm_events', ROOT / 'scripts/swarm_events.py')
        events = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(events)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'events.jsonl'
            for row in ({'type': 'member', 'id': 'root'}, {'type': 'member', 'id': 'a', 'parent': 'root', 'name': 'a'}):
                events.append(file, {'ts': '2026-01-01T00:00:00+00:00', **row})
            # Pad the board so the delta is clearly smaller than the full snapshot.
            for i in range(60):
                events.append(file, {'type': 'message', 'id': 'a', 'text': 'padding message %d ' % i + 'x' * 80, 'ts': '2026-01-01T00:00:01+00:00'})
            board = board_module.EventBoard(file, 'root', None, None)
            board.refresh()
            server = board_module.DashboardServer(('127.0.0.1', 0), board)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            threading.Thread(target=board.watch, daemon=True).start()
            try:
                url = f'http://127.0.0.1:{server.server_address[1]}'
                stream = urllib.request.urlopen(url + '/api/events', timeout=15)

                def next_event():
                    name = None
                    while True:
                        line = stream.readline().decode()
                        if line.startswith('event:'):
                            name = line.split(':', 1)[1].strip()
                        elif line.startswith('data:') and name:
                            return name, json.loads(line[5:])

                name, state = next_event()
                self.assertEqual(name, 'state')
                events.append(file, {'type': 'status', 'id': 'a', 'status': 'completed', 'task': 'finished'})
                name, payload = next_event()
                self.assertEqual(name, 'delta')
                rebuilt = apply_delta(state, payload)
                full = json.load(urllib.request.urlopen(url + '/api/state', timeout=5))
                self.assertEqual(rebuilt, full)
                self.assertEqual({m['id']: m['status'] for m in full['members']}['a'], 'completed')
                stream.close()
            finally:
                board.closed.set()
                with board.condition:
                    board.condition.notify_all()
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
