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
            {'id': 'd', 'stage': 'design', 'owner': 'architect', 'brief': 'design', 'read_only': True, 'acceptance': ['spec written']},
            {'id': 'a', 'stage': 'build', 'owner': 'alice', 'brief': 'api', 'writes': ['src/api'], 'depends_on': ['d'], 'acceptance': ['tests pass']},
            {'id': 'b', 'stage': 'build', 'owner': 'bob', 'brief': 'ui', 'writes': ['src/ui'], 'depends_on': ['d'], 'acceptance': ['renders']},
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


if __name__ == '__main__':
    unittest.main()
