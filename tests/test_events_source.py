"""The host-neutral event feed must drive the board without any Codex session logs."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


board_module, events_module = load('swarm_board'), load('swarm_events')


def emit(file, *argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return events_module.main(['--file', str(file), *map(str, argv)])


class EventSourceTests(unittest.TestCase):
    def make(self, folder):
        file = Path(folder) / 'events.jsonl'
        emit(file, 'member', '--id', 'root', '--role', 'coordinator', '--model', 'any-model')
        emit(file, 'member', '--id', 'alice', '--parent', 'root', '--name', 'alice', '--role', 'worker', '--brief', 'api')
        emit(file, 'member', '--id', 'rita', '--parent', 'root', '--name', 'review-rita', '--role', 'verifier')
        emit(file, 'status', '--id', 'alice', '--status', 'working', '--task', 'writing api')
        emit(file, 'message', '--id', 'alice', '--to', 'root', '--kind', 'result', '--text', 'done: /abs/report.md')
        emit(file, 'usage', '--id', 'alice', '--input', 1200, '--cached', 800, '--output', 300, '--turns', 2)
        emit(file, 'status', '--id', 'rita', '--status', 'completed')
        return file

    def state(self, board):
        board.refresh()
        return board.state

    def test_members_status_posts_and_usage_come_from_events(self):
        with tempfile.TemporaryDirectory() as folder:
            file = self.make(folder)
            board = board_module.EventBoard(file, 'root', None, None)
            state = self.state(board)
            by_id = {m['id']: m for m in state['members']}
            self.assertEqual(state['source'], '宿主事件流')
            self.assertTrue(by_id['root']['isRoot'])
            self.assertEqual(by_id['alice']['status'], 'working')
            self.assertEqual(by_id['alice']['currentTask'], 'writing api')
            self.assertEqual(by_id['alice']['inputTokens'], 1200)
            self.assertEqual(by_id['alice']['turns'], 2)
            self.assertEqual(by_id['alice']['parentId'], 'root')
            self.assertEqual(by_id['rita']['role'], 'verifier')
            self.assertEqual(by_id['rita']['status'], 'completed')
            kinds = {p['kind'] for p in state['posts']}
            self.assertIn('result', kinds)
            self.assertTrue(any(e['target'] == 'root' and e['source'] == 'alice' for e in state['edges']))

    def test_incremental_reads_and_truncation(self):
        with tempfile.TemporaryDirectory() as folder:
            file = self.make(folder)
            board = board_module.EventBoard(file, 'root', None, None)
            self.state(board)
            emit(file, 'status', '--id', 'alice', '--status', 'error', '--task', 'tool failed')
            state = self.state(board)
            self.assertEqual({m['id']: m for m in state['members']}['alice']['status'], 'error')
            file.write_text('', encoding='utf-8')
            emit(file, 'member', '--id', 'bob', '--parent', 'root', '--name', 'bob')
            ids = {m['id'] for m in self.state(board)['members']}
            self.assertEqual(ids, {'root', 'bob'})

    def test_unknown_sender_gets_a_member_and_bad_rows_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'events.jsonl'
            file.write_text('not json\n{"type":"status","id":"ghost","status":"working"}\n{"type":"status","status":"working"}\n', encoding='utf-8')
            board = board_module.EventBoard(file, 'root', None, None)
            ids = {m['id']: m for m in self.state(board)['members']}
            self.assertEqual(ids['ghost']['parentId'], 'root')

    def test_helper_validates_input(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'e.jsonl'
            self.assertEqual(emit(file, 'message', '--id', 'a'), 2)
            self.assertEqual(emit(file, 'usage', '--id', 'a', '--input', -1), 2)
            self.assertFalse(file.exists())


class WrapAndSourceTests(unittest.TestCase):
    def read(self, file):
        return [json.loads(line) for line in Path(file).read_text(encoding='utf-8').splitlines()]

    def test_wrap_reports_completed_and_keeps_exit_code(self):
        import sys
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'e.jsonl'
            code = emit(file, 'wrap', '--id', 'w', '--task', 'say hi', '--', sys.executable, '-c', 'print(1)')
            rows = self.read(file)
            self.assertEqual(code, 0)
            self.assertEqual([r['status'] for r in rows if r['type'] == 'status'], ['working', 'completed'])
            self.assertTrue(any(r['type'] == 'message' and r['kind'] == 'result' for r in rows))

    def test_wrap_reports_error_exit_code(self):
        import sys
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'e.jsonl'
            code = emit(file, 'wrap', '--id', 'w', '--no-message', '--', sys.executable, '-c', 'raise SystemExit(3)')
            statuses = [r for r in self.read(file) if r['type'] == 'status']
            self.assertEqual(code, 3)
            self.assertEqual(statuses[-1]['status'], 'error')
            self.assertIn('3', statuses[-1]['task'])

    def test_wrap_without_command_and_missing_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'e.jsonl'
            self.assertEqual(emit(file, 'wrap', '--id', 'w'), 2)
            self.assertEqual(emit(file, 'wrap', '--id', 'w', '--', 'definitely-not-a-real-binary-xyz'), 127)

    def test_usage_source_marks_provider_versus_estimate(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'e.jsonl'
            emit(file, 'member', '--id', 'root')
            emit(file, 'member', '--id', 'a', '--parent', 'root', '--name', 'a')
            emit(file, 'member', '--id', 'b', '--parent', 'root', '--name', 'b')
            emit(file, 'usage', '--id', 'a', '--input', 10, '--output', 2, '--turns', 1, '--source', 'provider')
            emit(file, 'usage', '--id', 'b', '--input', 10, '--output', 2, '--turns', 1)
            board = board_module.EventBoard(file, 'root', None, None)
            board.refresh()
            by_id = {m['id']: m for m in board.state['members']}
            self.assertEqual(by_id['a']['usageSource'], 'responses')
            self.assertEqual(by_id['b']['usageSource'], 'estimate')


if __name__ == '__main__':
    unittest.main()
