import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import swarm_materials as mat  # noqa: E402

OUTLINE = '# 总纲\n\nintro\n\n## 第一节\nalpha one\nalpha two\n\n## 第二节\nbeta one\n\n### 细目\nbeta two\n'


def workspace(folder):
    root = Path(folder)
    (root / 'docs').mkdir()
    (root / 'docs' / 'outline.md').write_text(OUTLINE, encoding='utf-8')
    (root / 'docs' / 'notes.txt').write_text('alpha note\nnothing here\n', encoding='utf-8')
    (root / 'work' / 'swarm' / 'out').mkdir(parents=True)
    (root / 'work' / 'swarm' / 'out' / 'spec.md').write_text('upstream line\n', encoding='utf-8')
    plan = {
        'goal': 'g', 'packet': 'work/swarm/packet.md', 'stages': [{'id': 's', 'title': 't'}], 'sourceRoots': ['docs'],
        'tasks': [
            {'id': 'up', 'stage': 's', 'owner': 'root', 'role': 'executor', 'writes': ['work/swarm/out'], 'reads': [], 'acceptance': ['x'], 'brief': 'b'},
            {'id': 'a', 'stage': 's', 'owner': 'u', 'role': 'executor', 'writes': ['out'], 'reads': ['docs/outline.md#L5-L7'], 'depends_on': ['up'],
             'acceptance': ['x'], 'brief': 'b'},
            {'id': 'r', 'stage': 's', 'owner': 'v', 'role': 'reviewer', 'reviews': ['a'], 'depends_on': ['a'], 'acceptance': ['x'], 'brief': 'b'},
        ],
    }
    (root / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
    return root, plan


class MapTests(unittest.TestCase):
    def test_map_reports_sizes_and_sections_without_the_body(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _ = workspace(folder)
            structure = mat.file_map(root / 'docs' / 'outline.md', root)
            self.assertEqual(structure['path'], 'docs/outline.md')
            self.assertEqual([s['heading'] for s in structure['sections']], ['L1 总纲', 'L5 第一节', 'L9 第二节', 'L12 细目'])
            self.assertEqual([s['lines'] for s in structure['sections']], [[1, 14], [5, 8], [9, 14], [12, 14]])
            self.assertEqual(structure['sections'][1]['chars'], len('## 第一节') + len('alpha one') + len('alpha two'))
            self.assertNotIn('alpha one', json.dumps(structure))


class MaterialsTests(unittest.TestCase):
    def test_slices_carry_source_line_numbers_and_respect_the_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            result = mat.materials(plan, 'a', root)
            text = (root / 'work' / 'swarm' / 'materials' / 'a.md').read_text(encoding='utf-8')
            self.assertIn('## docs/outline.md L5-L7', text)
            self.assertIn('5\t## 第一节\n6\talpha one\n7\talpha two\n', text)
            self.assertEqual((result['lines'], result['blocks']), (3, 1))
            plan['tasks'][1]['reads'] = ['docs/outline.md']
            with self.assertRaises(ValueError) as caught:
                mat.materials(plan, 'a', root, max_chars=50)
            self.assertIn('above the budget', str(caught.exception))
            self.assertEqual(len(mat.materials(plan, 'a', root, max_chars=50, allow_large=True)['files']), 1)
            plan['tasks'][1]['read_budget_chars'] = 10
            with self.assertRaises(ValueError):
                mat.materials(plan, 'a', root)
            self.assertEqual(len(mat.materials(plan, 'a', root, allow_large=True)['files']), 1)

    def test_large_slices_are_sharded_and_upstream_products_are_checked_when_slicing(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            (root / 'docs' / 'big.md').write_text('\n'.join(f'line {i} ' + 'x' * 60 for i in range(1, 400)), encoding='utf-8')
            plan['tasks'][1]['reads'] = ['docs/big.md']
            result = mat.materials(plan, 'a', root, shard_chars=8000)
            self.assertGreater(len(result['files']), 1)
            first = Path(result['files'][0]).read_text(encoding='utf-8')
            self.assertIn('# a 切片 1/', first)
            self.assertLessEqual(len(first), 8000 + 400)
            self.assertIn('1\tline 1 ', first)
            plan['tasks'][1]['reads'] = ['work/swarm/out/missing.md']
            with self.assertRaises(ValueError) as caught:
                mat.materials(plan, 'a', root)
            self.assertIn('upstream products', str(caught.exception))

    def test_reviewers_get_a_map_instead_of_slices(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan['tasks'][2]['reads'] = ['docs/outline.md']
            result = mat.materials(plan, 'r', root)
            self.assertEqual([Path(f).name for f in result['files']], ['r-map.md'])
            text = (root / 'work' / 'swarm' / 'materials' / 'r-map.md').read_text(encoding='utf-8')
            self.assertIn('L5 第一节 L5-L8', text)
            self.assertNotIn('alpha one', text)
            self.assertEqual(mat.materials(plan, 'up', root)['files'], [])

    def test_keywords_produce_first_pass_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan['tasks'][1]['keywords'] = ['beta']
            result = mat.materials(plan, 'a', root)
            self.assertEqual(result['evidence']['hits'], 2)
            self.assertTrue(Path(result['evidence']['output']).is_file())


class ExtractTests(unittest.TestCase):
    def test_hits_are_bounded_de_duplicated_across_calls_and_logged(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            out = root / 'work' / 'swarm' / 'materials'
            # The plan's sourceRoots are searched, listed or not, so evidence outside reads still has a channel.
            first = mat.extract(plan, 'a', ['alpha', '# comment'], None, root)
            self.assertEqual((first['hits'], first['returned']), (3, 3))
            self.assertIn('## docs/notes.txt L1-L3', first['content'])
            self.assertIn('## docs/outline.md L4-L9', first['content'])
            self.assertIn('6\talpha one', first['content'])
            self.assertTrue((out / 'a.extract-1.md').is_file())
            second = mat.extract(plan, 'a', ['alpha', 'beta'], None, root)
            self.assertEqual((second['hits'], second['returned']), (2, 2))
            self.assertNotIn('alpha one', second['content'])
            self.assertIn('## docs/outline.md L8-L14', second['content'])
            log = (out / 'a.scope.log').read_text(encoding='utf-8').strip().split('\n')
            self.assertEqual(len(log), 2)
            self.assertEqual(log[1].split('\t')[3:6], ['2', str(second['chars']), '2'])
            state = json.loads((out / 'a.extract-state.json').read_text(encoding='utf-8'))
            self.assertEqual(state['calls'], 2)
            self.assertEqual(state['returned']['docs/notes.txt'], [1])
            self.assertEqual(state['returned']['docs/outline.md'], [6, 7, 10, 13])
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            capped = mat.extract(plan, 'a', ['alpha', 'beta'], None, root, max_hits=1)
            self.assertEqual((capped['hits'], capped['returned'], capped['truncated']), (5, 1, True))
            # the first hit of `capped` is already on record, so `tight` only sees the two remaining alpha lines
            tight = mat.extract(plan, 'a', ['alpha'], None, root, max_chars=10)
            self.assertEqual((tight['returned'], tight['truncated']), (2, True))
            only = mat.extract(plan, 'a', ['nothing'], ['docs/notes.txt'], root)
            self.assertEqual((only['hits'], only['returned']), (1, 1))

    def test_cli_prints_bounded_content_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            patterns = root / 'patterns.txt'
            patterns.write_text('alpha\n', encoding='utf-8')
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = mat.main(['extract', str(root / 'plan.json'), '--task', 'a', '--patterns-file', str(patterns), '--workspace', str(root)])
            self.assertEqual(code, 0)
            self.assertIn('-- 摘要：命中 3，返回 3', buffer.getvalue())
            patterns.write_text('nothing-matches\n', encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                code = mat.main(['extract', str(root / 'plan.json'), '--task', 'a', '--patterns-file', str(patterns), '--workspace', str(root)])
            self.assertEqual(code, 3)
            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                code = mat.main(['materials', str(root / 'plan.json'), '--task', 'nope', '--workspace', str(root)])
            self.assertEqual(code, 2)
            self.assertIn('unknown task', buffer.getvalue())


if __name__ == '__main__':
    unittest.main()
