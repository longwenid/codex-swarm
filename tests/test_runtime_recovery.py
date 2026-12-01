"""Regression tests for native telemetry, durable dispatch and bounded handoffs."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from textwrap import dedent
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from swarm_batch import usage
from swarm_board import Board, DashboardServer, dashboard_receipt
from swarm_bus import Bus, MAX_JOURNAL_READ


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.sessions = self.workspace / 'sessions'
        self.day = self.sessions / '2026/11/28'
        self.day.mkdir(parents=True)
        self.roster = [{'id': 'r', 'path': '/root', 'parentId': None},
                       {'id': 'lead', 'path': '/root/lead', 'parentId': 'r'},
                       {'id': 'worker', 'path': '/root/lead/worker', 'parentId': 'lead'}]
        self.bus = Bus(self.workspace, 'r')

    def row(self, sec, kind, payload):
        return {'timestamp': f'2026-11-28T00:00:{sec:02d}Z', 'type': kind, 'payload': payload}

    def session(self, ident, parent, sec, rows=(), **fields):
        meta = dict(id=ident, parent_thread_id=parent, agent_path='/root/' + ident, **fields)
        path = self.day / (ident + '.jsonl')
        path.write_text(''.join(json.dumps(r) + '\n' for r in [self.row(sec, 'session_meta', meta), *rows]))
        return path

    def response(self, sec, rid, n):
        counts = dict(input_tokens=n, cached_input_tokens=0, output_tokens=0, reasoning_output_tokens=0)
        return self.row(sec, 'token_usage_record', dict(response_id=rid, usage=counts))

    def snapshot(self, sec, n):
        counts = dict(input_tokens=n, cached_input_tokens=0, output_tokens=0, reasoning_output_tokens=0)
        return self.row(sec, 'event_msg', dict(type='token_count', info=dict(total_token_usage=counts,
                                                                           last_token_usage=counts)))

    def test_dashboard_ready_returns_clickable_link_before_dispatch(self):
        self.session('r', None, 0)
        since = '2026-11-28T00:00:00Z'
        board = Board(self.sessions, 'r', since, self.workspace)
        board.refresh()
        with DashboardServer(('127.0.0.1', 0), board) as server:
            worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            worker.start()
            try:
                address = f'http://127.0.0.1:{server.server_port}/'
                runtime = self.workspace / 'runtime.json'
                receipt_info = {'url': address, 'threadId': 'r', 'since': board.state['since']}
                runtime.write_text(json.dumps(receipt_info), encoding='utf-8')
                version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
                result = subprocess.run(
                    [sys.executable, str(ROOT / 'scripts/swarm_board.py'), 'ready',
                     '--runtime-file', str(runtime), '--thread-id', 'r', '--since', since,
                     '--ui-version', version],
                    capture_output=True, encoding='utf-8', timeout=5, check=True)
                self.assertEqual(json.loads(result.stdout), {
                    **receipt_info, 'members': 1, 'stages': 0, 'uiVersion': version,
                    'link': f'[查看 Swarm 工作流看板]({address})',
                })
                self.bus.dashboard_members_file.write_text(json.dumps({
                    'threadId': 'r',
                    'stages': [{'id': 'build', 'title': 'Build'}, {'id': 'review', 'title': 'Review'}],
                }), encoding='utf-8')
                board.refresh()
                updated = dashboard_receipt(runtime, 'r')
                self.assertEqual((updated['url'], updated['stages'], updated['members']), (address, 2, 1))

                with self.assertRaisesRegex(ValueError, f'看板界面版本为 {version}'):
                    dashboard_receipt(runtime, 'r', ui_version='0.0.0')
                with self.assertRaisesRegex(ValueError, '目标时间范围'):
                    dashboard_receipt(runtime, 'r', '2026-11-28T00:00:01Z')
                with self.assertRaisesRegex(ValueError, '目标会话'):
                    dashboard_receipt(runtime, 'another')

                runtime.write_text(json.dumps({**receipt_info, 'threadId': 'another'}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, '运行中的看板'):
                    dashboard_receipt(runtime, 'another')

                runtime.write_text(json.dumps(receipt_info), encoding='utf-8')
                server.asset = self.workspace / 'missing.html'
                with self.assertRaisesRegex(ValueError, '页面不可用'):
                    dashboard_receipt(runtime, 'r')
            finally:
                server.shutdown()
                worker.join(timeout=5)

    def test_dashboard_ready_rejects_a_remote_runtime_address(self):
        runtime = self.workspace / 'runtime.json'
        runtime.write_text(json.dumps({'url': 'http://example.test:80/', 'threadId': 'r',
                                       'since': '2026-11-28T00:00:00+00:00'}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '本机 HTTP'):
            dashboard_receipt(runtime, 'r')

    def test_tree_window_and_native_source_variants(self):
        start = self.row(10, '', {})['timestamp']
        self.session('r', None, 0, [self.response(9, 'old', 100), self.snapshot(11, 100)])
        self.session('lead', 'r', 1)
        duplicate = self.response(14, 'second', 50)
        self.session('worker', 'lead', 2, [self.response(13, 'first', 80), duplicate, duplicate])
        self.session('inactive', 'r', 3)
        for source in ['compact', 'review', 'memory_consolidation']:
            self.session(source, None, 1, source={'subagent': source})
        board = Board(self.sessions, 'r', start, self.workspace)
        board.refresh()
        self.assertEqual({m['id'] for m in board.state['members']}, {'r', 'lead', 'worker'})
        totals = board.state['totals']
        self.assertEqual((totals['turns'], totals['inputTokens'], totals['usageEstimated']), (2, 130, False))
        board.refresh()
        self.assertEqual(board.state['totals'], totals)

    def test_mixed_log_coverage_and_snapshot_estimate(self):
        start, end = [self.row(t, '', {})['timestamp'] for t in [10, 20]]
        a = self.session('r', None, 0, [self.response(13, 'one', 30), self.snapshot(14, 30)])
        b = self.session('lead', 'r', 2, [self.snapshot(14, 40)])
        idle = self.session('worker', 'lead', 3)
        result = usage([str(a), str(b), str(idle)], start, end)
        self.assertFalse(result['reliable'])
        self.assertFalse(result['ok'])
        self.assertEqual((result['responses'], result['input']), (1, 30))
        self.assertEqual([row['status'] for row in result['coverage']], ['responses', 'snapshot_only', 'no_activity'])
        board = Board(self.sessions, 'r', start, self.workspace)
        board.refresh()
        self.assertTrue(board.state['totals']['usageEstimated'])
        self.assertEqual(board.state['totals']['inputTokens'], 70)
        with a.open('a') as stream:
            stream.write(json.dumps(self.snapshot(15, 60)) + '\n')
        self.assertEqual(usage([str(a)], start, end)['coverage'][0]['status'], 'partial')

    def bridge(self, owner, *args, success=True):
        command = [sys.executable, str(ROOT / 'scripts/swarm_dispatch.py'), '--workspace', str(self.workspace),
                   '--thread-id', 'r', '--owner', owner, *args]
        result = subprocess.run(command, capture_output=True, text=True)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_dashboard_downloads_handoff_note_and_attachment(self):
        artifact = self.workspace / 'draft.txt'
        artifact.write_bytes(b'draft bytes\n')
        event = self.bus.publish('human', 'Review the draft', ['worker'], [artifact], self.roster)
        board = Board(self.sessions, 'r', workspace=self.workspace)
        with DashboardServer(('127.0.0.1', 0), board) as server:
            worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            worker.start()
            client = HTTPConnection(*server.server_address, timeout=3)
            try:
                base = f"/api/board/file/{event['id']}"
                client.request('GET', f'{base}/note')
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), 'text/plain; charset=utf-8')
                self.assertIn(b'Review the draft', response.read())

                client.request('GET', f'{base}/0')
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), 'application/octet-stream')
                self.assertEqual(response.read(), artifact.read_bytes())

                client.request('GET', f'{base}/1')
                response = client.getresponse()
                self.assertEqual(response.status, 404)
                response.read()
            finally:
                client.close()
                server.shutdown()
                worker.join()

    def test_failed_notifications_survive_restart_backoff_and_do_not_rewake_receipts(self):
        event = self.bus.publish('human', 'handoff', ['worker'], [], self.roster)
        args = ['--event', event['id'], '--target', 'worker']
        jobs = json.dumps([dict(eventId=event['id'], targetId='worker')])
        notices = self.bus.root / 'notifications.json'
        for attempt in range(1, 4):
            owner = str(attempt)
            reserved = self.bridge(owner, 'reserve', '--jobs', jobs)['pending']
            self.assertEqual(len(reserved), 1)
            self.assertEqual(reserved[0]['route'], dict(kind='relay', nextHopId='lead',
                                                        nextHopPath='/root/lead', directParentId='lead'))
            self.assertFalse(self.bridge(owner, 'reserve', '--jobs', jobs)['pending'])
            self.bridge(owner, 'mark', *args, '--status', 'error')
            self.assertFalse(self.bridge(owner, 'check', '--jobs', jobs)['pending'])
            self.bridge(owner, 'stop')
            data = json.loads(notices.read_text())
            entry = data[event['id'] + ':worker']
            self.assertEqual(entry['attempts'], attempt)
            entry['at'] = self.row(0, '', {})['timestamp'].replace('2026', '2000')
            self.bus._atomic(notices, data)
        self.assertFalse(self.bridge('new', 'check', '--jobs', jobs)['pending'])
        for status in ['unknown', 'accepted']:
            self.bridge('operator', 'retry-notice', *args)
            self.assertTrue(self.bridge('new', 'reserve', '--jobs', jobs)['pending'])
            self.bridge('operator', 'retry-notice', *args, success=False)
            self.bridge('new', 'mark', *args, '--status', status)
            self.assertFalse(self.bridge('new', 'check', '--jobs', jobs)['pending'])
        self.bus.ack(event['id'], 'worker', 'dispatched')
        self.bus.ack(event['id'], 'worker', 'received')
        self.bridge('operator', 'retry-notice', *args, success=False)
        self.assertFalse(self.bus.pending_wakes())

    def test_existing_queue_survives_both_history_limits_and_status_transitions(self):
        first = self.bus.publish('human', 'old handoff', ['worker', 'lead'], [], self.roster, 'legacy')
        self.bus.ack(first['id'], 'lead', 'received')
        # Build a pre-index journal with real public posts. The old delivery must
        # survive both the byte cap and the row cap on its first indexed read.
        for i in range(2001):
            self.bus.publish('human', 'public-' + str(i) + ' ' + 'x' * 4200, [], [], self.roster)
        self.assertGreater(self.bus.journal.stat().st_size, MAX_JOURNAL_READ)
        self.assertNotIn(first['id'], {row['id'] for row in self.bus.events(limit=2000)})
        # A previous release indexed the whole journal for pending deliveries,
        # but died before writing this sender's client receipt.
        next((self.bus.root / 'clients').iterdir()).unlink()
        with sqlite3.connect(self.bus.root / 'pending.sqlite3') as legacy:
            legacy.execute('DROP TABLE published_clients')
            legacy.execute('DELETE FROM cursor')
            legacy.execute('INSERT OR IGNORE INTO pending VALUES (?)', (first['id'],))
            legacy.execute('INSERT INTO cursor VALUES (1, ?)', (self.bus.journal.stat().st_size,))
        new_bus = Bus(self.workspace, 'r')
        retry = new_bus.publish('human', 'old handoff', ['worker', 'lead'], [], self.roster, 'legacy')
        self.assertEqual(retry['id'], first['id'])
        self.assertEqual(retry['delivery']['lead']['status'], 'received')
        self.assertEqual([(j['eventId'], j['targetId']) for j in new_bus.pending_wakes()], [(first['id'], 'worker')])
        self.assertEqual(new_bus.inbox('worker', ident=first['id'])['events'][0]['status'], 'queued')
        self.assertEqual(len(new_bus.inbox('worker')['events']), 10)
        self.assertEqual(len(new_bus.inbox('worker', after=first['id'], limit=2)['events']), 2)
        new_bus.ack(first['id'], 'worker', 'error')
        self.assertFalse(new_bus.pending_wakes())
        new_bus.ack(first['id'], 'worker', 'queued')
        self.assertEqual(len(self.bus.pending_wakes()), 1)
        new_bus.ack(first['id'], 'worker', 'received')
        self.assertFalse(self.bus.pending_wakes())

    def test_committed_handoff_survives_process_death_before_client_receipt(self):
        # Terminate the writer at the old crash window with no Python cleanup.
        script = dedent('''
            import json, os, sys
            sys.path.insert(0, sys.argv[1])
            from swarm_bus import Bus
            bus = Bus(sys.argv[2], 'r')
            save = bus._atomic
            def crash_before_receipt(path, value):
                if path.parent == bus.root / 'clients':
                    os._exit(37)
                save(path, value)
            bus._atomic = crash_before_receipt
            bus.publish('human', 'handoff', ['worker'], ['draft.txt'], json.loads(sys.argv[3]), 'same')
        ''')
        source = self.workspace / 'draft.txt'
        source.write_text('original')
        stopped = subprocess.run([sys.executable, '-c', script, str(ROOT / 'scripts'),
                                  str(self.workspace), json.dumps(self.roster)], timeout=10)
        self.assertEqual(stopped.returncode, 37)
        first, = self.bus.events()
        source.unlink()  # Retries must return the original attachment snapshot.

        def retry(_):
            bus = Bus(self.workspace, 'r')
            return bus.publish('human', 'handoff', ['worker'], ['draft.txt'], self.roster, 'same')['id']

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(retry, range(2))), [first['id']] * 2)
        self.assertEqual([e['id'] for e in self.bus.events()], [first['id']])
        self.assertEqual([j['eventId'] for j in self.bus.pending_wakes()], [first['id']])
        self.assertEqual(self.bus.read_handoff_file(first['id'], 0), b'original')
        other = self.bus.publish('lead', 'independent', ['worker'], [], self.roster, 'same')
        self.assertNotEqual(other['id'], first['id'])

    def test_partial_tail_does_not_hide_the_next_committed_event(self):
        before = self.bus.publish('human', 'before', ['worker'], [], self.roster)
        self.bus.pending_wakes()  # An existing pending cursor precedes the torn bytes.
        with self.bus.journal.open('ab') as stream:
            stream.write(b'{"kind":"submission","text":"\xe4')
        restarted = Bus(self.workspace, 'r')
        after = restarted.publish('human', 'after', ['worker'], [], self.roster, 'after')
        retry = restarted.publish('human', 'after', ['worker'], [], self.roster, 'after')
        self.assertEqual(retry['id'], after['id'])
        ids = [before['id'], after['id']]
        self.assertEqual([e['id'] for e in restarted.events()], ids)
        self.assertEqual([e['id'] for e in restarted.inbox('worker')['events']], ids)
        self.assertEqual([j['eventId'] for j in restarted.pending_wakes()], ids)

    def test_complete_json_tail_missing_newline_is_recovered_before_key_lookup(self):
        first = self.bus.publish('human', 'public note', [], [], self.roster, 'same')
        next((self.bus.root / 'clients').iterdir()).unlink()
        self.bus.journal.write_bytes(self.bus.journal.read_bytes()[:-1])
        retry = Bus(self.workspace, 'r').publish('human', 'public note', [], [], self.roster, 'same')
        self.assertEqual(retry['id'], first['id'])
        self.assertEqual([e['id'] for e in self.bus.inbox()['events']], [first['id']])
        self.assertEqual(self.bus.pending_wakes(), [])

    def test_delayed_host_result_finishes_only_its_reserved_attempt(self):
        event = self.bus.publish('human', 'handoff', ['worker'], [], self.roster)
        jobs = json.dumps([dict(eventId=event['id'], targetId='worker')])
        args = ['--event', event['id'], '--target', 'worker']
        self.bridge('first', 'reserve', '--jobs', jobs)
        lease_path = self.bus.root / 'bridge.json'
        lease = json.loads(lease_path.read_text())
        lease['at'] = '2000-01-01T00:00:00Z'
        self.bus._atomic(lease_path, lease)
        self.assertFalse(self.bridge('next', 'check', '--jobs', jobs)['pending'])
        self.bridge('next', 'mark', '--reserved', *args, '--status', 'error', success=False)
        self.bridge('first', 'mark', '--reserved', *args, '--status', 'error')
        self.bridge('operator', 'retry-notice', *args)
        self.assertTrue(self.bridge('next', 'reserve', '--jobs', jobs)['pending'])
        self.bridge('first', 'mark', '--reserved', *args, '--status', 'accepted', success=False)

    def test_two_thousand_pending_targets_preserve_order_after_partial_drain(self):
        ids = [self.bus.publish('human', str(i), ['worker'], [], self.roster)['id'] for i in range(2005)]
        self.assertEqual([j['eventId'] for j in self.bus.pending_wakes(include_text=False)], ids)
        for ident in ids[:8]:
            self.bus.ack(ident, 'worker', 'received')
        restarted = Bus(self.workspace, 'r')
        self.assertEqual([j['eventId'] for j in restarted.pending_wakes(include_text=False)], ids[8:])
        self.assertEqual([j['eventId'] for j in restarted.pending_wakes(event_ids=[ids[0], ids[-1]])], ids[-1:])

    def test_scoped_config_survives_legacy_writer_and_restart(self):
        for ident in ['a', 'b']:
            self.session(ident, None, 0)
            self.session(ident + 'w', ident, 1)
        start = self.row(0, '', {})['timestamp']
        a, b = [Board(self.sessions, ident, start, self.workspace) for ident in ['a', 'b']]
        legacy = self.workspace / 'work/swarm/dashboard-members.json'
        def config(ident):
            return dict(threadId=ident, members={ident + 'w': dict(employment='dismissed')})
        legacy.write_text(json.dumps(config('a')))
        a.refresh()
        legacy.write_text(json.dumps(config('b')))
        b.refresh()
        a = Board(self.sessions, 'a', start, self.workspace)
        a.refresh()
        self.assertEqual(a.state['totals']['dismissed'], 1)
        Path(a.state['sharedBoard']['membersFile']).write_text(json.dumps(dict(threadId='a', members={})))
        a.refresh()
        b.refresh()
        self.assertEqual([a.state['totals']['dismissed'], b.state['totals']['dismissed']], [0, 1])
