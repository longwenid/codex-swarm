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


if __name__ == '__main__':
    unittest.main()
