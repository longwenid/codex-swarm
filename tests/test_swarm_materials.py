import contextlib
import hashlib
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
    (root / 'docs' / 'outline.md').write_text(OUTLINE, encoding='utf-8', newline='\n')
    (root / 'docs' / 'notes.txt').write_text('alpha note\nnothing here\n', encoding='utf-8', newline='\n')
    (root / 'work' / 'swarm' / 'out').mkdir(parents=True)
    (root / 'work' / 'swarm' / 'out' / 'spec.md').write_text('upstream line\n', encoding='utf-8', newline='\n')
    plan = {
        'goal': 'g', 'packet': 'work/swarm/packet.md', 'stages': [{'id': 's', 'title': 't'}], 'sourceRoots': ['docs'],
        'tasks': [
            {'id': 'up', 'stage': 's', 'owner': 'root', 'role': 'executor', 'writes': ['work/swarm/out'], 'reads': [], 'acceptance': ['x'], 'brief': 'b'},
            {'id': 'a', 'stage': 's', 'owner': 'u', 'role': 'executor', 'writes': ['out'], 'reads': ['docs/outline.md#L5-L7'], 'depends_on': ['up'],
             'acceptance': ['x'], 'brief': 'b'},
            {'id': 'r', 'stage': 's', 'owner': 'v', 'role': 'reviewer', 'reviews': ['a'], 'depends_on': ['a'], 'acceptance': ['x'], 'brief': 'b'},
        ],
    }
    (root / 'plan.json').write_text(json.dumps(plan), encoding='utf-8', newline='\n')
    return root, plan


class MapTests(unittest.TestCase):
    def test_map_reports_sizes_and_sections_without_the_body(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _ = workspace(folder)
            structure = mat.file_map(root / 'docs' / 'outline.md', root)
            self.assertEqual(structure['path'], 'docs/outline.md')
            self.assertEqual([s['heading'] for s in structure['sections']], ['L1 总纲', 'L5 第一节', 'L9 第二节', 'L12 细目'])
            self.assertEqual([s['lines'] for s in structure['sections']], [[1, 13], [5, 8], [9, 13], [12, 13]])
            self.assertEqual(structure['sections'][1]['chars'], len('## 第一节') + len('alpha one') + len('alpha two'))
            self.assertNotIn('alpha one', json.dumps(structure))


class MaterialsTests(unittest.TestCase):
    def test_brief_commands_use_actual_plan_and_index_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan_path = root / 'custom plan.json'
            plan['tasks'][2]['reviews'].append('up')
            plan['tasks'][2]['depends_on'].append('up')
            plan_path.write_text(json.dumps(plan), encoding='utf-8', newline='\n')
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

            (root / '关键词文件.txt').write_text('alpha\n', encoding='utf-8', newline='\n')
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
            source.write_text(content, encoding='utf-8', newline='\n')
            plan['tasks'][1]['reads'] = ['docs/long.txt#L2', 'docs/long.txt#L3', 'docs/long.txt']
            plan['tasks'][1]['read_budget_chars'] = 1
            result = mat.materials(plan, 'a', root)
            index = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(index['sources'], [{'path': source.resolve().as_posix(), 'focus': [[2, 2], [3, 3]],
                                                'sha256': hashlib.sha256(content.encode()).hexdigest()}])
            self.assertEqual(index['sourceVersion'], result['sourceVersion'])
            self.assertEqual(result['sources'], 1)
            self.assertEqual(Path(index['sources'][0]['path']).read_text(encoding='utf-8'), content)
            self.assertEqual(list(Path(result['output']).parent.iterdir()), [Path(result['output'])])

    def test_missing_upstream_material_is_rejected_until_present(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan['tasks'][1]['reads'] = ['work/swarm/out/missing.md']
            with self.assertRaisesRegex(ValueError, 'upstream products'):
                mat.materials(plan, 'a', root)
            (root / 'work/swarm/out/missing.md').write_text('upstream content', encoding='utf-8', newline='\n')
            self.assertEqual(mat.materials(plan, 'a', root)['sources'], 1)

    def test_reviewer_and_first_pass_search_use_original_file_references(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            source = root / 'docs/outline.md'
            plan['tasks'][2]['reads'] = ['docs/outline.md']
            result = mat.materials(plan, 'r', root)
            index = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(index['sources'], [{'path': source.resolve().as_posix(),
                                                'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}])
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
                {'path': (root / 'docs/outline.md').resolve().as_posix(), 'lines': [10, 13],
                 'sha256': hashlib.sha256(OUTLINE.encode()).hexdigest()},
            ])

    def test_all_matches_in_large_file_are_indexed_by_each_query(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            large = root / 'docs' / 'large.txt'
            content = ('needle ' + 'x' * 200 + '\n') * 65 + 'x' * 2_050_000 + '\nneedle last\nEND\n'
            large.write_text(content, encoding='utf-8', newline='\n')
            plan['sourceRoots'] = ['docs', str(large)]
            first = mat.extract(plan, 'a', ['needle'], None, root)
            second = mat.extract(plan, 'a', ['needle'], None, root)
            self.assertEqual((first['hits'], first['sources'], first['scanned']), (66, 1, 3))
            self.assertNotEqual(first['output'], second['output'])
            index = json.loads(Path(first['output']).read_text(encoding='utf-8'))
            self.assertEqual(index, json.loads(Path(second['output']).read_text(encoding='utf-8')))
            self.assertEqual(index['sources'], [{'path': large.resolve().as_posix(), 'sha256': hashlib.sha256(content.encode()).hexdigest(),
                                                 'lines': list(range(1, 66)) + [67]}])
            self.assertEqual(Path(index['sources'][0]['path']).read_text(encoding='utf-8'), content)
            log_path = Path(first['output']).with_name('a.scope.log')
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
            old_output.write_text('previous partial output\n', encoding='utf-8', newline='\n')
            (out / 'a.extract-state.json').write_text(
                json.dumps({'calls': 1, 'returned': {'docs/notes.txt': [1], 'docs/outline.md': [6, 7]}}),
                encoding='utf-8', newline='\n')

            result = mat.extract(plan, 'a', ['alpha'], None, root)
            self.assertEqual(result['hits'], 3)
            self.assertEqual(Path(result['output']).name, 'a.extract-1.json')
            self.assertNotEqual(Path(result['output']).parent, old_output.parent)
            self.assertEqual(old_output.read_text(encoding='utf-8'), 'previous partial output\n')

    def test_cli_returns_index_and_ignores_legacy_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            patterns = root / 'patterns.txt'
            patterns.write_text('alpha\n', encoding='utf-8', newline='\n')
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
            patterns.write_text('nothing-matches\n', encoding='utf-8', newline='\n')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mat.main(['extract', *args, '--patterns-file', str(patterns)]), 3)
            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                self.assertEqual(mat.main(['materials', str(root / 'plan.json'), '--task', 'nope']), 2)
            self.assertIn('unknown task', buffer.getvalue())


class ReadingCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.plan = workspace(temp.name)
        self.task = self.plan['tasks'][1]
        self.scripts = Path(mat.__file__).parent

    def cli(self, *args, code=0, script='swarm_materials.py'):
        (self.root / 'plan.json').write_text(json.dumps(self.plan), encoding='utf-8', newline='\n')
        result = subprocess.run([sys.executable, str(self.scripts / script), *args], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        return result.stdout

    def read(self, *args, code=0):
        return self.cli('read', 'plan.json', '--task', 'a', *args, code=code)

    def test_focused_reads_union_related_full_source_and_full_override(self):
        lines = [f'unit {n}\n' for n in range(1, 11)]
        (self.root / 'units.txt').write_text(''.join(lines), encoding='utf-8', newline='\n')
        self.task.update(readMode='focused', reads=['units.txt#L7-L8', 'units.txt#L2-L4', 'units.txt#L4-L5',
                                                   'docs/notes.txt'])
        text = self.read().decode('utf-8')
        self.assertIn('#L2-L5\n' + ''.join(lines[1:5]), text)
        self.assertIn('#L7-L8\n' + ''.join(lines[6:8]), text)
        self.assertEqual(text.count('unit 4\n'), 1)
        self.assertNotIn('unit 6\n', text)
        self.assertIn('alpha note\nnothing here\n', text)
        self.assertIn(''.join(lines), self.read('--full').decode('utf-8'))
        self.task['reads'].append('units.txt')
        self.assertIn(''.join(lines), self.read().decode('utf-8'))
        self.task['reads'].pop()
        del self.task['readMode']
        self.assertIn(''.join(lines), self.read().decode('utf-8'))

    def test_current_bounds_and_binary_sources_do_not_return_partial_text(self):
        self.task.update(readMode='focused', reads=['docs/notes.txt', 'docs/outline.md#L100'])
        self.assertIn('exceeds', json.loads(self.read(code=2))['error'])
        (self.root / 'binary.bin').write_bytes(b'\x00\xff')
        self.task['reads'] = ['docs/notes.txt', 'binary.bin#L1']
        self.assertIn('UTF-8', json.loads(self.read(code=2))['error'])
        self.task['reads'][-1] = 'binary.bin'
        text = self.read().decode('utf-8')
        self.assertIn('须用相应阅读器完整打开原件', text)
        self.assertIn('alpha note', text)

    def test_selected_source_lines_preserve_line_endings_and_final_line(self):
        original = b'outside\r\nselected\r\nwith-cr\rlast-without-newline'
        (self.root / 'endings.txt').write_bytes(original)
        self.task.update(readMode='focused', reads=['endings.txt#L2-L4'])
        self.assertTrue(self.read().endswith(b'#L2-L4\nselected\r\nwith-cr\rlast-without-newline'))
        self.assertTrue(self.read('--full').endswith(original))

    def test_reviewer_keeps_full_scope_and_dispatch_runs_actual_reader(self):
        reviewer = self.plan['tasks'][2]
        reviewer.update(reviews=['up', 'a'], depends_on=['up', 'a'], readMode='focused')
        self.assertIn('focused for an executor', ' '.join(json.loads(
            self.cli('check', 'plan.json', code=1, script='swarm_plan.py'))['errors']))
        del reviewer['readMode']
        self.task['readMode'] = 'focused'
        self.cli('materials', 'plan.json', '--task', 'a')
        brief = self.cli('brief', 'plan.json', '--task', 'a', script='swarm_plan.py').decode('utf-8')
        line = next(line for line in brief.splitlines() if line.startswith('必读：'))
        command = line.split(chr(96))[1]
        args = command if os.name == 'nt' else shlex.split(command)
        output = subprocess.check_output(args, cwd=self.root)
        self.assertIn('alpha two', output.decode('utf-8'))
        self.assertNotIn('beta two', output.decode('utf-8'))

    def test_changed_sources_and_reprepared_index_require_reviewing_the_ranges(self):
        self.plan['tasks'][2].update(reviews=['up', 'a'], depends_on=['up', 'a'])
        self.task.update(readMode='focused', reads=['docs/outline.md#L5-L7', 'docs/notes.txt'])
        before = self.cli('brief', 'plan.json', '--task', 'a', code=1, script='swarm_plan.py')
        self.assertIn('prepare focused materials', json.loads(before)['errors'][0])
        receipt = json.loads(self.cli('materials', 'plan.json', '--task', 'a'))
        index = json.loads((self.root / receipt['output']).read_bytes())
        self.assertTrue(all('sha256' in s for s in index['sources']))
        args = ['--expect-sources', index['sourceVersion']]
        self.assertIn(b'alpha two', self.read(*args))
        target = self.root / 'docs/outline.md'
        target.write_text('inserted line\n' + OUTLINE, encoding='utf-8', newline='\n')
        self.assertIn('focused source changed', json.loads(self.read(*args, code=2))['error'])
        self.assertIn(b'inserted line', self.read(*args, '--full'))
        self.cli('materials', 'plan.json', '--task', 'a')
        self.assertIn('changed since dispatch', json.loads(self.read(*args, code=2))['error'])
        target.write_text('short', encoding='utf-8', newline='\n')
        self.assertIn(b'short', self.read(*args, '--full'))

    def test_map_has_bounded_receipt_complete_persistent_index_and_paging(self):
        routes = self.root / 'routes.md'
        routes.write_text(''.join(f'## Route {n:04d}\n' for n in range(1, 2001)), encoding='utf-8', newline='\n')
        raw = self.cli('map', 'routes.md')
        short = json.loads(raw)
        self.assertEqual((short['files'], short['sections']), (1, 2000))
        self.assertLess(len(raw), 500)
        index = json.loads((self.root / short['output']).read_bytes())
        legacy = json.loads(self.cli('map', 'routes.md', '--full'))
        self.assertEqual((short['lines'], index[0]['sections'][-1]['lines']), (2000, [2000, 2000]))
        self.assertEqual((legacy[0]['lines'], legacy[0]['sections'][-1]['lines']), (2001, [2000, 2001]))
        legacy[0]['lines'] -= 1
        legacy[0]['sections'][-1]['lines'][1] -= 1
        self.assertEqual(legacy, index)
        page = json.loads(self.cli('map', 'routes.md', '--offset', '1998', '--limit', '5'))
        self.assertEqual([s['heading'] for s in page['preview']], ['L1999 Route 1999', 'L2000 Route 2000'])
        self.assertEqual(index[0]['sections'][-1]['heading'], 'L2000 Route 2000')
        self.assertIn('0–50', json.loads(self.cli('map', 'routes.md', '--limit', '51', code=2))['error'])

    def test_full_and_focused_bind_search_and_sources_after_same_length_changes(self):
        named = self.root / 'external.schema'
        named.write_bytes(b'needle A\r\n')
        self.task.update(reads=['external.schema#L1'], keywords=['needle'])
        extensions = ['java', 'kt', 'swift', 'go', 'rs', 'c', 'cpp', 'h']
        for suffix in extensions:
            (self.root / f'docs/object.{suffix}').write_text('needle\n', encoding='utf-8', newline='\n')
        build = self.root / 'docs/build'
        build.mkdir()
        (build / 'ignored.kt').write_text('needle', encoding='utf-8', newline='\n')
        (self.root / 'docs/noexec.py').write_bytes(b'needle\n\x00binary')
        (self.root / 'docs/unknown.xyz').write_bytes(b'needle')
        nohit = self.root / 'docs/nohit.go'
        nohit.write_text('other A', encoding='utf-8', newline='\n')
        for mode in ('full', 'focused'):
            with self.subTest(mode=mode):
                self.task['readMode'] = mode
                receipt = json.loads(self.cli('materials', 'plan.json', '--task', 'a'))
                first = receipt['evidence']
                data = json.loads((self.root / first['output']).read_bytes())
                expect_names = {'external.schema'} | {f'object.{suffix}' for suffix in extensions}
                self.assertEqual({Path(s['path']).name for s in data['sources']}, expect_names)
                self.assertTrue(all(s['sha256'] == hashlib.sha256(Path(s['path']).read_bytes()).hexdigest()
                                    for s in data['scannedFiles']))
                self.assertEqual(data['skipped']['types'], {'.xyz': 1})
                self.assertEqual(first['skipped'], {'directories': 1, 'binary': 1, 'types': 1})
                v = named.read_bytes()
                named.write_bytes(v.replace(b'A', b'B') if b'A' in v else v.replace(b'B', b'A'))
                self.assertIn('source changed', json.loads(self.read(code=2))['error'])
                second = json.loads(self.cli('materials', 'plan.json', '--task', 'a'))
                self.assertNotEqual(receipt['sourceVersion'], second['sourceVersion'])
                self.assertNotEqual(first['sourceVersion'], second['evidence']['sourceVersion'])
                nohit.write_bytes(nohit.read_bytes()[::-1])
                third = json.loads(self.cli('materials', 'plan.json', '--task', 'a'))
                self.assertEqual(second['sourceVersion'], third['sourceVersion'])
                self.assertNotEqual(second['evidence']['sourceVersion'], third['evidence']['sourceVersion'])

    def test_map_last_section_can_be_dispatched_and_read(self):
        self.plan['tasks'][2].update(reviews=['up', 'a'], depends_on=['up', 'a'])
        target = self.root / 'manual.md'
        for separator, ending in ((b'\n', b''), (b'\n', b'\n'), (b'\r\n', b'\r\n'), (b'\r', b'\r')):
            with self.subTest(separator=separator, ending=ending):
                final = b'## End' + separator + b'last line' + ending
                target.write_bytes(b'## Start' + separator + final)
                receipt = json.loads(self.cli('map', 'manual.md', '--offset', '1', '--limit', '1'))
                section = receipt['preview'][0]
                stored = json.loads((self.root / receipt['output']).read_bytes())[0]
                self.assertEqual((receipt['lines'], stored['lines'], section['lines']), (3, 3, [2, 3]))
                self.assertEqual(section['lines'], stored['sections'][-1]['lines'])
                first, last = section['lines']
                self.task.update(readMode='focused', reads=[f'{section["path"]}#L{first}-L{last}'])
                self.cli('materials', 'plan.json', '--task', 'a')
                brief = self.cli('brief', 'plan.json', '--task', 'a', script='swarm_plan.py').decode('utf-8')
                line = next(line for line in brief.splitlines() if line.startswith('必读：'))
                command = line.split(chr(96))[1]
                result = subprocess.check_output(command if os.name == 'nt' else shlex.split(command), cwd=self.root)
                self.assertTrue(result.endswith(final))
        target.write_bytes(b'')
        empty = json.loads(self.cli('map', 'manual.md', '--limit', '1'))
        self.assertEqual((empty['lines'], empty['sections'], empty['preview']), (0, 0, []))
        self.assertEqual(json.loads(self.cli('map', 'manual.md', '--full'))[0]['lines'], 1)


class RunIsolationCliTests(unittest.TestCase):
    def test_plan_path_revision_and_run_id_isolate_dispatch_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            root, plan = workspace(folder)
            plan['tasks'][2]['reviews'].append('up')
            plan['tasks'][2]['depends_on'].append('up')
            plan['tasks'][1]['keywords'] = ['alpha']
            scripts = Path(mat.__file__).parent

            def cli(script, *args, code=0):
                result = subprocess.run([sys.executable, str(scripts / script), *args], cwd=root,
                                        capture_output=True, encoding='utf-8')
                self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
                return result.stdout

            def prepare(path):
                (root / path).write_text(json.dumps(plan), encoding='utf-8', newline='\n')
                brief = cli('swarm_plan.py', 'brief', path, '--task', 'a')
                receipt = json.loads(cli('swarm_materials.py', 'materials', path, '--task', 'a'))
                self.assertIn(receipt['output'], brief)
                report = brief.split('完整报告写入 ')[-1].split('；')[0]
                return receipt, report

            first, first_report = prepare('a.json')
            first_path = root / first['output']
            original = first_path.read_bytes()
            second, second_report = prepare('b.json')
            self.assertNotEqual(first_path, root / second['output'])
            self.assertNotEqual(first_report, second_report)
            self.assertNotEqual(first['evidence']['output'], second['evidence']['output'])
            (root / 'state.json').write_text('{"members":[]}', encoding='utf-8', newline='\n')
            summary = json.loads(cli('swarm_plan.py', 'verify', 'a.json', '--state', 'state.json'))['notes']
            self.assertTrue(any('1 search call(s)' in note for note in summary))
            old_key = first_path.parent.name
            plan['tasks'][1]['reads'] = ['docs/notes.txt']
            changed, changed_report = prepare('a.json')
            self.assertNotEqual(first['output'], changed['output'])
            self.assertNotEqual(first_report, changed_report)
            self.assertEqual(first_path.read_bytes(), original)
            errors = cli('swarm_materials.py', 'materials', 'a.json', '--task', 'a', '--expect-run', old_key, code=2)
            self.assertIn('changed since dispatch', errors)
            plan['runId'] = 'second-dispatch'
            rerun, _ = prepare('a.json')
            self.assertNotEqual(rerun['output'], changed['output'])
            same, _ = prepare('a.json')
            self.assertEqual(same['output'], rerun['output'])


if __name__ == '__main__':
    unittest.main()
