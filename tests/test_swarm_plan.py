import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import swarm_plan as plan  # noqa: E402


def good():
    return {
        'goal': 'ship feature',
        'stages': [{'id': 'design', 'title': '方案'}, {'id': 'build', 'title': '实现'}, {'id': 'verify', 'title': '复核'}],
        'tasks': [
            {'id': 'd', 'stage': 'design', 'owner': 'architect', 'brief': 'design', 'read_only': True, 'reads': [], 'acceptance': ['spec written']},
            {'id': 'a', 'stage': 'build', 'owner': 'alice', 'brief': 'api', 'writes': ['src/api'], 'reads': [], 'depends_on': ['d'], 'acceptance': ['tests pass']},
            {'id': 'b', 'stage': 'build', 'owner': 'bob', 'brief': 'ui', 'writes': ['src/ui'], 'reads': [], 'depends_on': ['d'], 'acceptance': ['renders']},
            {'id': 'r', 'stage': 'verify', 'owner': 'rita', 'role': 'reviewer', 'brief': 'review', 'reviews': ['a', 'b'],
             'depends_on': ['a', 'b'], 'acceptance': ['signed off']},
        ],
    }


class PlanTests(unittest.TestCase):
    def test_valid_plan_has_waves_and_members(self):
        errors, _, layers = plan.validate(good())
        self.assertEqual(errors, [])
        self.assertEqual(layers, [['d'], ['a', 'b'], ['r']])
        out = plan.members_file(good(), 't1')
        self.assertEqual(out['members']['/root/alice']['stageId'], 'build')
        self.assertEqual(out['stages'][1]['members'], ['/root/alice', '/root/bob'])

    def test_role_labels_are_optional_public_names(self):
        p = good()
        p['tasks'][1]['roleLabel'] = ' 接口实现 '
        p['tasks'][3]['roleLabel'] = '回归复核'
        self.assertEqual(plan.validate(p)[0], [])
        output = plan.members_file(p, 't1')['members']
        self.assertEqual(output['/root/alice']['roleLabel'], '接口实现')
        self.assertEqual(output['/root/rita']['roleLabel'], '回归复核')
        self.assertNotIn('roleLabel', output['/root/bob'])

        for invalid in (None, '', ' ' * 40, 'a' * 41, '多行\n职责'):
            with self.subTest(roleLabel=invalid):
                p['tasks'][1]['roleLabel'] = invalid
                self.assertTrue(any('roleLabel' in error for error in plan.validate(p)[0]))

    def test_parallel_write_overlap_rejected(self):
        p = good(); p['tasks'][2]['writes'] = ['src/api/routes']
        self.assertTrue(any('parallel' in e for e in plan.validate(p)[0]))

    def test_reviewer_must_be_independent_and_cover_writers(self):
        p = good(); p['tasks'][3]['owner'] = 'alice'
        self.assertTrue(any('independent' in e for e in plan.validate(p)[0]))
        p = good(); p['tasks'][3]['reviews'] = ['a']
        self.assertTrue(any('no independent reviewer' in e for e in plan.validate(p)[0]))

    def test_cycle_missing_acceptance_unknown_stage(self):
        p = good(); p['tasks'][0]['depends_on'] = ['r']
        self.assertTrue(any('cycle' in e for e in plan.validate(p)[0]))
        p = good(); p['tasks'][1]['acceptance'] = []
        self.assertTrue(any('acceptance' in e for e in plan.validate(p)[0]))
        p = good(); p['tasks'][1]['stage'] = 'nope'
        self.assertTrue(any('not declared' in e for e in plan.validate(p)[0]))


class BriefVerifyTests(unittest.TestCase):
    def test_brief_is_compact_and_references_packet(self):
        text = plan.brief_text(good(), 'a')
        self.assertIn('work/swarm/packet.md', text)
        self.assertIn('src/api', text)
        self.assertIn('work/swarm/reports/a.md', text)
        self.assertLess(len(text), 600)

    def test_brief_points_to_packet_rules_originals_and_search_index(self):
        text = plan.brief_text(good(), 'a')
        self.assertIn('含成员约定', text)
        self.assertIn('extract work/swarm/plan.json --task a', text)
        self.assertLess(len(text), 600)
        p = good(); p['tasks'][1]['reads'] = ['/x/spec.md#L1-L10']
        text = plan.brief_text(p, 'a')
        self.assertIn('work/swarm/materials/a.sources.json', text)
        self.assertIn('完整读取原件', text)
        p['tasks'][3]['reads'] = ['spec.md']
        self.assertIn('work/swarm/materials/r.sources.json', plan.brief_text(p, 'r'))
        self.assertNotIn('清单外取证', plan.brief_text(p, 'r'))
        p['profiles'] = {'executor': 'swarm-executor'}
        self.assertIn('档案：subagent_type=swarm-executor', plan.brief_text(p, 'a'))
        self.assertNotIn('档案：', plan.brief_text(p, 'r'))

    def test_verify_flags_stage_mismatch_unplanned_and_dismissed(self):
        state = {'members': [
            {'id': 'r', 'isRoot': True},
            {'id': 'u1', 'name': 'alice', 'path': '/root/alice', 'stageId': 'design', 'employment': 'employed'},
            {'id': 'u2', 'name': 'zed', 'path': '/root/zed', 'stageId': 'build', 'employment': 'employed'},
            {'id': 'u3', 'name': 'bob', 'path': '/root/bob', 'stageId': 'build', 'employment': 'dismissed'},
        ]}
        problems, notes = plan.verify(good(), state)
        text = '\n'.join(problems)
        self.assertIn('stage', text)
        self.assertIn('zed is not in the plan', text)
        self.assertIn('dismissed', text)
        self.assertTrue(any('architect' in n for n in notes))

    def test_verify_ok_when_plan_matches(self):
        state = {'members': [{'id': 'r', 'isRoot': True}] + [
            {'id': k, 'name': k, 'path': '/root/' + k, 'stageId': s, 'employment': 'employed'}
            for k, s in (('architect', 'design'), ('alice', 'build'), ('bob', 'build'), ('rita', 'verify'))]}
        self.assertEqual(plan.verify(good(), state), ([], []))


class BoardBriefTests(unittest.TestCase):
    def test_brief_state_drops_posts_and_edges(self):
        import importlib.util, threading
        spec = importlib.util.spec_from_file_location('swarm_board', Path(__file__).resolve().parents[1] / 'scripts/swarm_board.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        board = module.Board.__new__(module.Board)
        board.condition = threading.Condition()
        board.state = {'version': 1, 'runId': 'x', 'members': [{'id': 'a', 'name': 'n', 'status': 'working', 'inputTokens': 9}],
                       'posts': [{'id': 'p'}] * 50, 'edges': [{'a': 1}] * 50, 'stages': [], 'totals': {'members': 1},
                       'sharedBoard': {'enabled': True, 'pending': 0, 'membersFile': 'f', 'bridge': {'status': 'offline'}}}
        brief = board.brief_state()
        self.assertNotIn('posts', brief)
        self.assertNotIn('edges', brief)
        self.assertNotIn('inputTokens', brief['members'][0])
        self.assertEqual(brief['sharedBoard']['bridge'], 'offline')


class SoloTests(unittest.TestCase):
    def test_solo_downgrades_independence_but_keeps_other_rules(self):
        p = good(); p['tasks'][3]['owner'] = 'alice'; p['tasks'][3]['reviews'] = ['a']
        errors, warnings, layers = plan.validate(p)
        self.assertTrue(errors)
        errors, warnings, layers = plan.validate(p, solo=True)
        self.assertEqual(errors, [])
        self.assertTrue(any('solo' in w for w in warnings))
        p['tasks'][1]['acceptance'] = []
        self.assertTrue(any('acceptance' in e for e in plan.validate(p, solo=True)[0]))

    def test_cli_prints_serial_order(self):
        import contextlib, io, json, tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'plan.json'
            path.write_text(json.dumps(good()), encoding='utf-8')
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = plan.main(['check', str(path), '--solo'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(buffer.getvalue())['order'], ['d', 'a', 'b', 'r'])


class InitTests(unittest.TestCase):
    def test_init_writes_a_plan_that_passes_check_and_refuses_overwrite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            out, packet = Path(folder) / 'plan.json', Path(folder) / 'packet.md'
            created = plan.init_files('ship it', None, out, packet)
            errors, warnings, layers = plan.validate(created)
            self.assertEqual(errors, [])
            self.assertEqual(layers, [['spec'], ['build'], ['review']])
            text = packet.read_text(encoding='utf-8')
            self.assertIn('## 共同背景', text)
            self.assertIn('## review', text)
            with self.assertRaises(ValueError):
                plan.init_files('again', None, out, packet)
            plan.init_files('again', ['a:一', 'b'], out, packet, force=True)
            self.assertEqual([s['id'] for s in plan.load(out)['stages']], ['a', 'b'])
            self.assertEqual(plan.validate(plan.load(out))[0], [])

    def test_init_cli_reports_error_for_bad_stage(self):
        import contextlib, io, tempfile
        with tempfile.TemporaryDirectory() as folder:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = plan.main(['init', '--goal', 'g', '--stages', ':x', '--out', str(Path(folder) / 'p.json'), '--packet-out', str(Path(folder) / 'k.md')])
            self.assertEqual(code, 2)


class ReadingScopeTests(unittest.TestCase):
    """The reading scope of a writing executor is data the gate can check; reviewers stay unrestricted."""

    def test_writing_executor_must_declare_reads(self):
        p = good(); del p['tasks'][1]['reads']
        self.assertTrue(any('must declare reads' in e for e in plan.validate(p)[0]))
        p = good(); p['tasks'][1]['reads'] = 'src/api'
        self.assertTrue(any('reads must be a list' in e for e in plan.validate(p)[0]))
        errors, warnings, _ = plan.validate(good())
        self.assertEqual(errors, [])
        self.assertTrue(any('reads is empty' in w for w in warnings))
        p = good(); del p['tasks'][0]['reads']
        self.assertEqual([e for e in plan.validate(p)[0] if 'reads' in e], [])

    def test_reads_paths_and_ranges_are_checked_except_upstream_products(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'spec.md'
            source.write_text('a\nb\nc\n', encoding='utf-8')
            p = good(); p['tasks'][1]['reads'] = [str(source) + '#L2-L3']
            self.assertEqual(plan.validate(p)[0], [])
            p['tasks'][1]['reads'] = [str(source) + '#L2-L9']
            self.assertTrue(any('exceeds' in e for e in plan.validate(p)[0]))
            p['tasks'][1]['reads'] = [str(Path(folder) / 'missing.md')]
            self.assertTrue(any('does not exist' in e for e in plan.validate(p)[0]))
            p['tasks'][1]['reads'] = ['spec#x-y']
            self.assertTrue(any('reads entry must be' in e for e in plan.validate(p)[0]))
            # A path under an upstream task's writes is checked when the source list is prepared.
            p = good(); p['tasks'][0].pop('read_only'); p['tasks'][0]['writes'] = ['docs']
            p['tasks'][1]['reads'] = [str(Path(folder) / 'docs' / 'spec.md')]
            self.assertEqual([e for e in plan.validate(p)[0] if 'reads' in e], [])

    def test_profile_must_be_installed_before_dispatch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            p = good(); p['profiles'] = {'executor': 'swarm-executor'}
            self.assertTrue(any("profile 'swarm-executor' is not installed" in e for e in plan.validate(p, workspace=folder)[0]))
            agents = Path(folder) / '.zcode' / 'agents'
            agents.mkdir(parents=True)
            (agents / 'swarm-executor.md').write_text('name: swarm-executor\n', encoding='utf-8')
            self.assertFalse(any('not installed' in e for e in plan.validate(p, workspace=folder)[0]))
            p['profiles'] = ['swarm-executor']
            self.assertTrue(any('profiles must map' in e for e in plan.validate(p, workspace=folder)[0]))

    def test_verify_summarises_the_skill_scope_log(self):
        import contextlib, io, json, os, tempfile
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / plan.MATERIALS_DIR / 'a.scope.log'
            log.parent.mkdir(parents=True)
            log.write_text('2026-12-01T00:00:00\t3\t2\t9\t1200\t9\tcomplete\n'
                           + json.dumps({'hits': 65, 'output': 'a.extract-2.json'}) + '\n', encoding='utf-8')
            previous = os.getcwd()
            os.chdir(folder)
            try:
                problems, notes = plan.verify(good(), {'members': [{'id': 'r', 'isRoot': True}]})
            finally:
                os.chdir(previous)
            self.assertIn('task a: 2 search call(s), 65 hits in complete indexes', '\n'.join(notes))


class PacketRulesTests(unittest.TestCase):
    """Members only read the brief and the packet, so the rules that bind them live in the packet."""

    def test_packet_template_prefills_member_rules_and_check_warns_without_them(self):
        import contextlib, io, json, tempfile
        stages = [{'id': i, 'title': t} for i, t in plan.SKELETON_STAGES]
        text = plan.packet_template(plan.skeleton('ship it', stages))
        self.assertIn('## 共同背景', text)
        self.assertIn('- 成员约定：', text)
        self.assertIn('报告落盘后必须回信正文', text)
        self.assertIn('不整份重写', text)
        with tempfile.TemporaryDirectory() as folder:
            created = plan.skeleton('ship it', stages)
            path, packet = Path(folder) / 'plan.json', Path(folder) / 'packet.md'
            path.write_text(json.dumps(created), encoding='utf-8')
            packet.write_text('# 任务包\n\n## 共同背景\n\n目标：ship it\n', encoding='utf-8')
            created['packet'] = str(packet)
            path.write_text(json.dumps(created), encoding='utf-8')
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = plan.main(['check', str(path)])
            self.assertEqual(code, 0)
            self.assertTrue(any('成员约定' in w for w in json.loads(buffer.getvalue())['warnings']))
            packet.write_text(text, encoding='utf-8')
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = plan.main(['check', str(path)])
            self.assertEqual(code, 0)
            self.assertFalse(any('成员约定' in w for w in json.loads(buffer.getvalue())['warnings']))


class AgentProfileTests(unittest.TestCase):
    def test_agents_installs_profiles_and_only_replaces_its_own_files(self):
        import contextlib, io, json, tempfile, unittest.mock
        with tempfile.TemporaryDirectory() as folder:
            agents = Path(folder) / '.zcode' / 'agents'
            agents.mkdir(parents=True)
            (agents / 'swarm-executor.md').write_text('name: swarm-executor\n', encoding='utf-8')
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = plan.main(['agents', '--workspace', folder])
            self.assertEqual(code, 0)
            out = json.loads(buffer.getvalue())
            self.assertEqual(len(out['skipped']), 1)
            self.assertEqual(len(out['installed']), 1)
            self.assertEqual((agents / 'swarm-executor.md').read_text(encoding='utf-8'), 'name: swarm-executor\n')
            self.assertIn('reopen the session', out['next'])
            with contextlib.redirect_stdout(io.StringIO()):
                plan.main(['agents', '--workspace', folder, '--force'])
            installed = (agents / 'swarm-executor.md').read_text(encoding='utf-8')
            self.assertIn(plan.PROFILE_MARKER, installed)
            self.assertIn('tools: [Bash, Read, Edit, Write, WebFetch, WebSearch, TodoWrite]', installed)
            self.assertNotIn('thoughtLevel', installed)
            with contextlib.redirect_stdout(io.StringIO()):
                plan.main(['agents', '--workspace', folder, '--no-agents-md'])
            self.assertIn('injectAgentsMd: false', (agents / 'swarm-reviewer.md').read_text(encoding='utf-8'))
            self.assertNotIn('Edit', (agents / 'swarm-reviewer.md').read_text(encoding='utf-8').split('tools: [')[1].split(']')[0])
            with unittest.mock.patch.object(plan.Path, 'home', return_value=Path(folder) / 'home'):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = plan.main(['agents', '--scope', 'user', '--workspace', folder])
            self.assertEqual(code, 0)
            self.assertTrue((Path(folder) / 'home' / '.zcode' / 'agents' / 'swarm-executor.md').is_file())
            self.assertFalse((Path(folder) / 'home' / '.zcode' / 'agents' / 'swarm-executor.md').read_text(encoding='utf-8').count('# ') != 1)


if __name__ == '__main__':
    unittest.main()
