"""Release boundaries, version agreement and archive content must remain verifiable."""
import importlib.util
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_release', PROJECT / 'tools/package_release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleasePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'source'
        for name in release.release_file_names(PROJECT):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PROJECT / name, target)

    def test_complete_deterministic_archive_ignores_local_data(self):
        for name in ('work/private.json', 'outputs/private.txt', 'archive/old.md',
                     'dist/old.zip', 'tests/__pycache__/private.pyc', '.local-config.json',
                     '.git/config', '.env', 'token.txt'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('not distributable')
        a = release.build_release(self.root, Path(self.temp.name) / 'first')
        b = release.build_release(self.root, Path(self.temp.name) / 'second')
        self.assertEqual(a['sha256'], b['sha256'])
        self.assertEqual(a['files'], len(release.release_file_names(self.root)))
        manifest = json.loads(Path(a['archive']).with_suffix('.manifest.json').read_text())
        self.assertEqual(set(manifest['files']), set(release.release_file_names(self.root)))
        self.assertEqual(manifest['sha256'], a['sha256'])
        self.assertIn('assets/vendor/three/LICENSE', manifest['files'])
        self.assertIn('README.zh-CN.md', manifest['files'])

    def test_source_handoff_name_and_outer_directory(self):
        result = release.build_release(self.root, Path(self.temp.name) / 'source-export', source=True)
        self.assertTrue(result['archive'].endswith('-github-source.zip'))
        manifest = json.loads(Path(result['archive']).with_suffix('.manifest.json').read_text())
        self.assertEqual(manifest['kind'], 'github-source')
        with zipfile.ZipFile(result['archive']) as archive:
            self.assertTrue(all(name.startswith('swarm-factory-' + result['version'] + '/') for name in archive.namelist()))

    def test_owner_can_replace_license_candidate(self):
        candidate = self.root / 'LICENSE.example'
        if candidate.exists():
            candidate.rename(self.root / 'LICENSE')
        _, _, _, payload = release.release_payload(self.root)
        self.assertIn('LICENSE', payload)
        self.assertNotIn('LICENSE.example', payload)

    def test_missing_required_resource_fails_before_publication(self):
        (self.root / 'README.zh-CN.md').unlink()
        target = Path(self.temp.name) / 'dist'
        with self.assertRaises((OSError, ValueError)):
            release.build_release(self.root, target)
        self.assertFalse(target.exists())

    def test_each_displayed_version_is_checked(self):
        replacements = {'SKILL.md': ('version: "', 'version: "9'),
                        'assets/board.html': ('application-version" content="', 'application-version" content="9'),
                        'CHANGELOG.md': ('## ' + release.validate_release(self.root)[0], '## 9.9.9')}
        for name, (before, after) in replacements.items():
            path = self.root / name
            original = path.read_text()
            with self.subTest(name=name):
                path.write_text(original.replace(before, after, 1))
                with self.assertRaises(ValueError):
                    release.validate_release(self.root)
                path.write_text(original)
        path = self.root / 'assets/board.html'
        path.write_text(path.read_text().replace('共享协作 · v', '共享协作 · v9', 1))
        with self.assertRaises(ValueError):
            release.validate_release(self.root)

    def test_archive_extra_or_modified_files_are_rejected(self):
        payload = {'VERSION': b'1.1.0\n'}
        path = Path(self.temp.name) / 'test.zip'
        for entries in ({'sample/VERSION': b'9.0.0'},
                        {'sample/VERSION': payload['VERSION'], 'sample/work/private': b'private'}):
            with self.subTest(entries=list(entries)):
                with zipfile.ZipFile(path, 'w') as archive:
                    for name, data in entries.items():
                        archive.writestr(name, data)
                with self.assertRaises(ValueError):
                    release.verify_archive(path, 'sample', payload)

    def test_symlinked_release_resource_is_rejected(self):
        path = self.root / 'README.md'
        path.unlink()
        path.symlink_to(PROJECT / 'README.md')
        with self.assertRaises(ValueError):
            release.collect_files(self.root)


if __name__ == '__main__':
    unittest.main()
