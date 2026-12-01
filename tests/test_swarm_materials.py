import contextlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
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
    def test_brief_commands_use_actual_plan_and_index_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan_path = root / 'custom plan.json'
            plan['tasks'][2]['reviews'].append('up')
            plan['tasks'][2]['depends_on'].append('up')
            plan_path.write_text(json.dumps(plan), encoding='utf-8')
            scripts = Path(mat.__file__).resolve().parent
            env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
            brief = subprocess.check_output([sys.executable, str(scripts / 'swarm_plan.py'),
                                             'brief', plan_path.name, '--task', 'a'],
                                            cwd=root, env=env, encoding='utf-8')

            def run_brief_command(prefix):
                line = next(line for line in brief.splitlines() if line.startswith(prefix))
                command = line.split(chr(96))[1]
                args = command if os.name == 'nt' else shlex.split(command)
                receipt = subprocess.check_output(args, cwd=root, env=env, encoding='utf-8')
                return json.loads(receipt)

            (root / '关键词文件.txt').write_text('alpha\n', encoding='utf-8')
            result = run_brief_command('必读：')
            self.assertIn(result['output'], brief)
            self.assertIn('完整读取原件', brief)
            index = json.loads((root / result['output']).read_text(encoding='utf-8'))
            self.assertEqual(Path(index['sources'][0]['path']).read_text(encoding='utf-8'), OUTLINE)
            evidence = run_brief_command('清单外取证：')
            self.assertEqual(evidence['hits'], 3)

    def test_materials_reference_complete_large_sources_and_keep_legacy_hints(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            source = root / 'docs' / 'long.txt'
            content = 'FIRST\n' + 'x' * 125_000 + '\nLAST\n'
            source.write_text(content, encoding='utf-8')
            plan['tasks'][1]['reads'] = ['docs/long.txt#L2', 'docs/long.txt#L3', 'docs/long.txt']
            plan['tasks'][1]['read_budget_chars'] = 1
            result = mat.materials(plan, 'a', root)
            index = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(index, {'task': 'a', 'sources': [
                {'path': source.resolve().as_posix(), 'focus': [[2, 2], [3, 3]]},
            ]})
            self.assertEqual(result['sources'], 1)
            self.assertEqual(Path(index['sources'][0]['path']).read_text(encoding='utf-8'), content)
            self.assertEqual(list(Path(result['output']).parent.iterdir()), [Path(result['output'])])

    def test_missing_upstream_material_is_rejected_until_present(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan['tasks'][1]['reads'] = ['work/swarm/out/missing.md']
            with self.assertRaisesRegex(ValueError, 'upstream products'):
                mat.materials(plan, 'a', root)
            (root / 'work/swarm/out/missing.md').write_text('upstream content', encoding='utf-8')
            self.assertEqual(mat.materials(plan, 'a', root)['sources'], 1)

    def test_reviewer_and_first_pass_search_use_original_file_references(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            source = root / 'docs/outline.md'
            plan['tasks'][2]['reads'] = ['docs/outline.md']
            result = mat.materials(plan, 'r', root)
            index = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(index['sources'], [{'path': source.resolve().as_posix()}])
            plan['tasks'][1]['reads'] = []
            plan['tasks'][1]['keywords'] = ['beta']
            result = mat.materials(plan, 'a', root)
            index = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(index['sources'], [])
            self.assertEqual(result['evidence']['hits'], 2)
            self.assertEqual(index['evidence'], result['evidence']['output'])


class ExtractTests(unittest.TestCase):
    def test_explicit_source_scope_and_legacy_focus_search_complete_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            explicit = mat.extract(plan, 'a', ['alpha'], ['docs/notes.txt'], root)
            self.assertEqual((explicit['scanned'], explicit['hits']), (1, 1))

            del plan['sourceRoots']
            fallback = mat.extract(plan, 'a', ['beta'], None, root)
            self.assertEqual((fallback['scanned'], fallback['hits']), (1, 2))
            index = json.loads(Path(fallback['output']).read_text(encoding='utf-8'))
            self.assertEqual(index['sources'], [
                {'path': (root / 'docs/outline.md').resolve().as_posix(), 'lines': [10, 13]},
            ])

    def test_all_matches_in_large_file_are_indexed_by_each_query(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            large = root / 'docs' / 'large.txt'
            content = ('needle ' + 'x' * 200 + '\n') * 65 + 'x' * 2_050_000 + '\nneedle last\nEND\n'
            large.write_text(content, encoding='utf-8')
            plan['sourceRoots'] = ['docs', str(large)]
            first = mat.extract(plan, 'a', ['needle'], None, root)
            second = mat.extract(plan, 'a', ['needle'], None, root)
            self.assertEqual((first['hits'], first['sources'], first['scanned']), (66, 1, 3))
            self.assertNotEqual(first['output'], second['output'])
            index = json.loads(Path(first['output']).read_text(encoding='utf-8'))
            self.assertEqual(index, json.loads(Path(second['output']).read_text(encoding='utf-8')))
            self.assertEqual(index['sources'], [{'path': large.resolve().as_posix(),
                                                 'lines': list(range(1, 66)) + [67]}])
            self.assertEqual(Path(index['sources'][0]['path']).read_text(encoding='utf-8'), content)
            log_path = root / mat.MATERIALS_DIR / 'a.scope.log'
            self.assertEqual([json.loads(line)['hits'] for line in log_path.read_text().splitlines()], [66, 66])

    def test_concurrent_extracts_publish_separate_full_indexes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            with ThreadPoolExecutor(max_workers=2) as pool:
                calls = [pool.submit(mat.extract, plan, 'a', ['alpha'], None, root) for _ in range(2)]
                results = [call.result() for call in calls]

            self.assertEqual({Path(result['output']).name for result in results},
                             {'a.extract-1.json', 'a.extract-2.json'})
            for result in results:
                self.assertEqual(result['hits'], 3)
                self.assertEqual(len(json.loads(Path(result['output']).read_text())['sources']), 2)

    def test_legacy_artifacts_do_not_hide_previously_omitted_hits(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            out = root / mat.MATERIALS_DIR
            out.mkdir()
            old_output = out / 'a.extract-1.md'
            old_output.write_text('previous partial output\n', encoding='utf-8')
            (out / 'a.extract-state.json').write_text(
                json.dumps({'calls': 1, 'returned': {'docs/notes.txt': [1], 'docs/outline.md': [6, 7]}}),
                encoding='utf-8')

            result = mat.extract(plan, 'a', ['alpha'], None, root)
            self.assertEqual(result['hits'], 3)
            self.assertEqual(Path(result['output']).name, 'a.extract-2.json')
            self.assertEqual(old_output.read_text(encoding='utf-8'), 'previous partial output\n')

    def test_cli_returns_index_and_ignores_legacy_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            patterns = root / 'patterns.txt'
            patterns.write_text('alpha\n', encoding='utf-8')
            args = [str(root / 'plan.json'), '--task', 'a', '--workspace', str(root)]
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = mat.main(['extract', *args, '--patterns-file', str(patterns),
                                 '--max-hits', '1', '--max-chars', '1', '--context', '0'])
            self.assertEqual(code, 0)
            receipt = json.loads(buffer.getvalue())
            self.assertEqual(receipt['hits'], 3)
            self.assertNotIn('alpha one', buffer.getvalue())
            self.assertTrue(Path(receipt['output']).is_file())

            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                code = mat.main(['materials', *args, '--max-chars', '1'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(buffer.getvalue())['sources'], 1)
            patterns.write_text('nothing-matches\n', encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mat.main(['extract', *args, '--patterns-file', str(patterns)]), 3)
            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                self.assertEqual(mat.main(['materials', str(root / 'plan.json'), '--task', 'nope']), 2)
            self.assertIn('unknown task', buffer.getvalue())


if __name__ == '__main__':
    unittest.main()
