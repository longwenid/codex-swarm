"""Workflow ownership must stay explicit and scoped to the monitored chat."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('swarm_board', Path(__file__).resolve().parents[1] / 'scripts/swarm_board.py')
board_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_module)


def members():
    return [dict(id='root', path='/root', isRoot=True, brief=''),
            dict(id='author', path='/root/author', isRoot=False, brief=''),
            dict(id='reviewer', path='/root/reviewer', isRoot=False, brief='')]


class StageMetadataTests(unittest.TestCase):
    def test_explicit_ownership_empty_stage_and_legacy_briefs(self):
        rows = members()
        stages = board_module.assign_stages(rows, {
            'stages': [{'id': 'design', 'title': '方案', 'members': ['/root/author', 'reviewer']},
                       {'id': 'delivery', 'title': '交付'}],
            'members': {'author': '旧格式简报', '/root/reviewer': {'brief': '复核交付', 'stageId': 'delivery'}}})
        self.assertEqual([s['id'] for s in stages], ['design', 'delivery'])
        self.assertEqual(stages[0]['memberIds'], ['author'])
        self.assertEqual(stages[1]['memberIds'], ['reviewer'])
        self.assertEqual(rows[1]['brief'], '旧格式简报')
        self.assertNotIn('stageId', rows[0])
        self.assertEqual(rows[2]['stageTitle'], '交付')

    def test_unassigned_and_malformed_metadata(self):
        for config in ({}, {'stages': None, 'members': []},
                       {'stages': [None, {'id': []}, {'id': 'a'}, {'id': 'a'}],
                        'members': {'author': {'stageId': ['invalid']}}}):
            with self.subTest(config=config):
                rows = members()
                stages = board_module.assign_stages(rows, config)
                self.assertEqual(rows[1]['stageTitle'], '待分配环节')
                self.assertEqual(stages[-1]['memberIds'], ['author', 'reviewer'])

    def test_dismissal_is_explicit_and_keeps_history(self):
        rows = members()
        rows[1]['status'] = 'completed'
        stages = board_module.assign_stages(rows, {'members': {
            'root': {'employment': 'dismissed'},
            'reviewer': {'employment': 'dismissed', 'brief': '保留历史任务'}
        }})
        self.assertEqual(rows[0]['employment'], 'employed')
        self.assertEqual(rows[1]['employment'], 'employed')
        self.assertEqual(rows[2]['employment'], 'dismissed')
        self.assertEqual(rows[2]['brief'], '保留历史任务')
        self.assertEqual(stages[0]['memberIds'], ['author'])
        no_team = members()[1:]
        stages = board_module.assign_stages(no_team, {'members': {
            'author': {'employment': 'dismissed'}, 'reviewer': {'employment': 'dismissed'}
        }})
        self.assertEqual(stages, [])

    def test_chat_scope_refresh_and_live_config_reload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sessions = root / 'sessions'
            session_day = sessions / '2026/11/28'
            session_day.mkdir(parents=True)
            for ident, parent, path in [('root', None, '/root'), ('author', 'root', '/root/author')]:
                meta = {'id': ident, 'parent_thread_id': parent, 'agent_path': path, 'cwd': temp}
                row = {'type': 'session_meta', 'timestamp': '2026-11-28T00:00:00Z', 'payload': meta}
                (session_day / f'{ident}.jsonl').write_text(json.dumps(row) + '\n')
            config_path = root / 'work/swarm/dashboard-members.json'
            config_path.parent.mkdir(parents=True)
            config_path.write_text(json.dumps({'threadId': 'other', 'stages': [{'id': 'foreign'}]}))
            board = board_module.Board(sessions, 'root', '2026-11-27T00:00:00Z', temp)
            board.refresh()
            self.assertEqual([s['id'] for s in board.state['stages']], ['__unassigned__'])
            config_path.write_text(json.dumps({'threadId': 'root', 'stages': [{'id': 'build', 'members': ['author']}],
                                               'members': {'/root/author': {'roleLabel': '接口实现'}}}))
            board.refresh()
            self.assertEqual(board.state['stages'][0]['memberIds'], ['author'])
            self.assertEqual(board.state['members'][1]['stageId'], 'build')
            self.assertEqual(board.brief_state()['members'][1]['roleLabel'], '接口实现')
            roster = json.loads((board.bus.root / 'roster.json').read_text())
            self.assertEqual((roster[1]['id'], roster[1]['name'], roster[1]['path']), ('author', 'author', '/root/author'))
            self.assertNotIn('roleLabel', roster[1])
            config_path.write_text(json.dumps({'threadId': 'root', 'members': {'author': {'employment': 'dismissed'}}}))
            board.refresh()
            self.assertEqual(board.state['totals']['employed'], 1)
            self.assertEqual(board.state['totals']['dismissed'], 1)
            self.assertEqual([m['id'] for m in json.loads((board.bus.root / 'roster.json').read_text())], ['root'])
            config_path.write_text(json.dumps({'threadId': 'root', 'stages': []}))
            board.refresh()
            self.assertEqual(board.state['members'][1]['stageId'], '__unassigned__')
            self.assertNotIn('roleLabel', board.state['members'][1])


if __name__ == '__main__':
    unittest.main()
