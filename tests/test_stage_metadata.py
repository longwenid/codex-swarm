"""Workflow ownership must stay explicit and scoped to the monitored chat."""
import concurrent.futures
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen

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


class ManagedDashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.sessions = self.work / 'sessions'
        self.day = self.sessions / '2026/11/28'
        self.day.mkdir(parents=True)
        self.export = self.work / 'latest.json'
        self.config = self.work / 'plan.json'
        self.session('root')
        self.addCleanup(self.stop_dashboards)

    def session(self, name, parent=None, cwd=None):
        meta = {'id': name, 'cwd': str(cwd or self.work), 'parent_thread_id': parent,
                'agent_path': '/root/' + name if parent else '/root'}
        data = dict(type='session_meta', timestamp='2026-11-28T00:00:00Z', payload=meta)
        file = self.day / (name + '.jsonl')
        file.write_text(json.dumps(data) + '\n')
        return file

    def stop_dashboards(self):
        for path in self.work.glob('work/swarm/board-bus/*/dashboards/*/runtime.json'):
            try:
                os.kill(json.loads(path.read_text())['pid'], signal.SIGTERM)
            except ProcessLookupError:
                pass

    def invoke(self, *options, success=True):
        cmd = [sys.executable, str(Path(board_module.__file__)), 'start', '--runtime-file',
               str(self.export), '--sessions-dir', str(self.sessions), *options]
        result = subprocess.run(cmd, cwd=self.work, capture_output=True, text=True,
                                env={**os.environ, 'CODEX_THREAD_ID': 'root'})
        if not success:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, '')
            return json.loads(result.stderr)['error']
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(set(receipt), {'url', 'registration'})
        return receipt

    def plan(self):
        def task(name, stage):
            return {'id': name, 'stage': stage, 'owner': name, 'brief': 'initial', 'reads': [],
                    'read_only': True, 'acceptance': ['verified']}
        plan = {'goal': 'review', 'stages': [{'id': key, 'title': key} for key in ['first', 'next', 'old']],
                'tasks': [task('root', 'first'), task('worker', 'next'), task('removed', 'old')]}
        self.config.write_text(json.dumps(plan))
        return plan

    def config_file(self, receipt):
        with urlopen(receipt['url'] + 'api/state?brief=1', timeout=4) as response:
            return Path(json.load(response)['sharedBoard']['membersFile'])

    def test_concurrent_launch_plan_revision_and_window_isolation(self):
        plan = self.plan()
        self.export.write_text('{')  # partial optional receipt from an interrupted caller
        with concurrent.futures.ThreadPoolExecutor() as pool:
            results = list(pool.map(lambda i: self.invoke('--plan', 'plan.json'), range(3)))
        initial = results[0]
        self.assertEqual(results, [initial] * 3)
        self.assertEqual(initial['registration'], {'status': 'registered', 'plannedOwners': 3})
        self.assertEqual(len(list(self.work.rglob('runtime.json'))), 1)
        old_runtime = self.export.read_text()
        settings = self.config_file(initial)
        live = json.loads(settings.read_text())
        live['members']['/root/worker'].update(employment='dismissed', taskId='manual', stageId='first')
        live['members']['/root/new'] = {'stageId': 'custom'}
        live['stages'].append({'id': 'custom', 'title': 'live'})
        settings.write_text(json.dumps(live))
        self.assertEqual(self.invoke('--plan', 'plan.json'), initial)
        self.assertEqual(json.loads(settings.read_text()), live)
        plan['tasks'][1]['brief'] = 'revised'
        plan['stages'].pop(2)
        plan['tasks'].pop()
        self.config.write_text(json.dumps(plan))
        self.assertEqual(self.invoke('--plan', 'plan.json')['registration']['plannedOwners'], 2)
        revised = json.loads(settings.read_text())
        self.assertEqual(revised['members']['/root/worker'], {'stageId':'first','brief':'revised',
                                                              'employment':'dismissed','taskId':'manual'})
        self.assertNotIn('/root/removed', revised['members'])
        self.assertIn('/root/new', revised['members'])
        self.assertEqual([st['id'] for st in revised['stages']], ['first', 'next', 'custom'])
        with (self.day / 'root.jsonl').open('a') as f:
            f.write(json.dumps({'type':'event_msg','timestamp':'2026-11-28T01:00:00Z',
                                'payload':{'type':'task_started'}}) + '\n')
        fresh = self.invoke()
        self.assertNotEqual(initial['url'], fresh['url'])
        self.assertEqual(fresh['registration'], {'status':'pending'})
        self.assertNotEqual(settings, self.config_file(fresh))
        self.export.write_text(old_runtime)
        self.assertEqual(self.invoke(), fresh)
        self.assertEqual(json.loads(settings.read_text()), revised)

    def test_first_named_event_run_claims_the_early_board_and_old_run_cannot_take_roster(self):
        self.plan()
        args = ['--source', 'events', '--usage', 'events', '--thread-id', 'root']
        events = self.work / 'work/swarm/events.jsonl'
        early = self.invoke(*args, '--plan', 'plan.json')
        # An old untagged root still has the same dashboard.
        def member(ident, run, ts):
            record = {'type':'member','id':ident,'ts':ts}
            if ident != 'root':
                record['parent'] = 'root'
            if run:
                record.update(rootId='root', runId=run)
            with events.open('a') as stream:
                stream.write(json.dumps(record) + '\n')
        member('root', None, '2026-11-28T00:00:00Z')
        self.assertEqual(self.invoke(*args), early)
        member('root', 'first', '2026-11-28T00:01:00Z')
        member('one', 'first', '2026-11-28T00:01:01Z')
        self.assertEqual(self.invoke(*args), early)
        first_file = self.config_file(early)
        member('root', 'second', '2026-11-28T00:02:00Z')
        member('two', 'second', '2026-11-28T00:02:01Z')
        later = self.invoke(*args)
        self.assertNotEqual(later['url'], early['url'])
        self.assertEqual(later['registration'], {'status':'pending'})
        self.assertEqual(self.invoke(*args, '--event-run', 'first'), early)
        busdir = first_file.parents[2]
        active = json.loads((busdir / 'dashboard-active.json').read_text())
        self.assertEqual(active['eventRun'], 'second')
        self.assertEqual({m['id'] for m in json.loads((busdir / 'roster.json').read_text())}, {'root','two'})
        member('root', 'delayed-history', '2026-11-27T00:01:00Z')
        member('old', 'delayed-history', '2026-11-27T00:01:01Z')
        self.assertEqual(self.invoke(*args), later)
        self.invoke(*args, '--event-run', 'delayed-history')
        self.assertEqual(json.loads((busdir / 'dashboard-active.json').read_text())['eventRun'], 'second')
        self.assertEqual({m['id'] for m in json.loads((busdir / 'roster.json').read_text())}, {'root','two'})
        events.rename(events.with_suffix('.archived'))
        member('root', 'rotated-history', '2026-11-26T00:01:00Z')
        member('earlier', 'rotated-history', '2026-11-26T00:01:01Z')
        self.invoke(*args, '--event-run', 'rotated-history')
        active = json.loads((busdir / 'dashboard-active.json').read_text())
        self.assertEqual(active['eventRun'], 'second')
        self.assertEqual(active['eventStartedAt'], board_module.timestamp('2026-11-28T00:02:00Z'))
        self.assertEqual({m['id'] for m in json.loads((busdir / 'roster.json').read_text())}, {'root','two'})

    def test_rejects_invalid_plan_nonroot_wrong_workspace_and_date(self):
        self.config.write_text('{"tasks":[]}')
        self.assertIn('计划校验失败', self.invoke('--plan', 'plan.json', success=False))
        self.session('child', 'root')
        self.assertIn('主会话', self.invoke('--thread-id', 'child', success=False))
        self.session('elsewhere', cwd=self.work.parent)
        self.assertIn('工作区', self.invoke('--thread-id', 'elsewhere', success=False))
        self.assertTrue(self.invoke('--since', 'not-a-date', success=False))
        self.assertEqual(list(self.work.rglob('runtime.json')), [])


class ConversationTests(unittest.TestCase):
    def test_credential_fields_mask_only_recognizable_values(self):
        source = 'api_key="test value" Password: example! Authorization: Bearer fake-credential'
        self.assertEqual(board_module.public_text(source),
                         'api_key=[已遮盖] Password: [已遮盖] Authorization: Bearer [已遮盖]')
        self.assertEqual(board_module.public_text('basic testing，核对 token 总量 25'), 'basic testing，核对 token 总量 25')

    def test_window_participants_paging_and_visible_content(self):
        with tempfile.TemporaryDirectory() as temp:
            board = board_module.Board(temp, 'root', '2026-11-28T00:00:00Z')
            board.state = {'members': [{'id': i} for i in ('root','worker','other')], 'posts': []}
            for ident in ('root', 'worker', 'other'):
                path = '/root' if ident == 'root' else '/root/' + ident
                board.sessions[ident] = board_module.Session({'id':ident, 'parent':None if ident == 'root' else 'root',
                    'path':path, 'at':'2026-11-28T00:00:00Z'}, board.since)
            def consume(ident, payload, at='2026-11-28T01:00:00Z'):
                session = board.sessions[ident]
                session.offset += 1
                session.consume({'timestamp':at,'type':'response_item','payload':payload})
            def message(text, role='assistant', phase='commentary'):
                return {'type':'message','role':role,'phase':phase,'content':[{'type':'output_text' if role=='assistant' else 'input_text','text':text}]}

            consume('worker',message('previous'), '2026-11-27T14:00:00Z')
            consume('worker',message('<environment_context>hidden</environment_context>', 'user'))
            consume('worker',message('system content', 'developer'))
            consume('worker',message('hidden thought', phase='analysis'))
            consume('worker',{'type':'reasoning','summary':['private']})
            consume('other',message('unrelated'))
            consume('worker',message('visible request Authorization: Bearer harmless-example', 'user'))
            full = '长' * 5300
            consume('worker',message(full,phase='final_answer'))
            for name, target, text in [('collaboration.send_message','worker','incoming'),
                                       ('followup_task','/root/worker','gAAAAAopaque')]:
                consume('root',{'type':'function_call','name':name,'arguments':json.dumps({'target':target,'message':text})})
            # Large tool activity windows must leave the member's conversation available.
            for _ in range(510):
                consume('worker',{'type':'function_call','name':'exec','arguments':'{}'})
            first = board.conversation_page('worker',limit=2)
            rest = board.conversation_page('worker',before=first['next'])
            rows = first['messages'] + rest['messages']
            self.assertEqual({r['text'] for r in rows}, {'visible request Authorization: Bearer [已遮盖]',full,'incoming',''})
            self.assertEqual(len(rows),4)
            self.assertIsNone(rest['next'])
            self.assertTrue(next(r for r in rows if r.get('encrypted'))['to'] == ['worker'])
            self.assertEqual(next(r for r in rows if r.get('speaker') == 'user')['from'], 'human')
            with self.assertRaises(KeyError):
                board.conversation_page('../other')
            consume('root',{'type':'function_call','name':'collaboration.wait_agent','arguments':'{}'})
            self.assertEqual(board.sessions['root'].member['status'], 'waiting')


if __name__ == '__main__':
    unittest.main()
