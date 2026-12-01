import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {'vendor', 'work', 'dist', '.git', '.pytest_cache', 'node_modules', '__pycache__'}
MAX_BYTES = 12 * 1024  # keep every Markdown file small enough to read in one pass


def markdown_files():
    return sorted(p for p in ROOT.rglob('*.md') if not SKIP & set(p.relative_to(ROOT).parts))


def slug(heading):
    text = re.sub(r'[`*_]', '', heading.strip()).lower()
    text = re.sub(r'[^\w\- \u4e00-\u9fff]', '', text)
    return text.replace(' ', '-')


def outside_fences(text):
    fenced = False
    for line in text.split('\n'):
        if line.startswith('```'):
            fenced = not fenced
        elif not fenced:
            yield line


def headings(text):
    out, fenced = set(), False
    for line in text.split('\n'):
        if line.startswith('```'):
            fenced = not fenced
        elif not fenced:
            match = re.match(r'^#{1,6}\s+(.*)$', line)
            if match:
                out.add(slug(match.group(1)))
    return out


class MarkdownTests(unittest.TestCase):
    def test_default_readme_and_language_links(self):
        chinese = (ROOT / 'README.md').read_text(encoding='utf-8')
        english = (ROOT / 'README.en.md').read_text(encoding='utf-8')
        legacy = (ROOT / 'README.zh-CN.md').read_text(encoding='utf-8')
        self.assertIn('## 安装与使用', chinese)
        self.assertIn('[English](README.en.md)', chinese)
        self.assertIn('## Install and use', english)
        self.assertIn('[简体中文](README.md)', english)
        self.assertIn('[前往中文 README](README.md)', legacy)

    def test_files_stay_small(self):
        for path in markdown_files():
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertLessEqual(path.stat().st_size, MAX_BYTES, 'split this file by topic')

    def test_format_and_headings(self):
        for path in markdown_files():
            data = path.read_bytes()
            text = data.decode('utf-8')
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertFalse(b'\r' in data, 'use LF line endings')
                self.assertTrue(text.endswith('\n') and not text.endswith('\n\n'), 'one trailing newline')
                self.assertEqual(text.count('```') % 2, 0, 'unbalanced code fence')
                self.assertEqual(sum(1 for line in outside_fences(text) if line.startswith('# ')), 1, 'exactly one H1')

    def test_relative_links_and_anchors_resolve(self):
        cache = {}
        for path in markdown_files():
            text = path.read_text(encoding='utf-8')
            for match in re.finditer(r'(?<!!)\[[^\]]*\]\(([^)\s]+)\)', text):
                target = match.group(1)
                if target.startswith(('http://', 'https://', 'mailto:')):
                    continue
                name, _, fragment = target.partition('#')
                destination = (path.parent / name).resolve() if name else path
                with self.subTest(path=path.relative_to(ROOT).as_posix(), link=target):
                    self.assertTrue(destination.exists(), 'broken link')
                    if fragment and destination.suffix == '.md':
                        if destination not in cache:
                            cache[destination] = headings(destination.read_text(encoding='utf-8'))
                        self.assertIn(fragment, cache[destination], 'missing anchor')


if __name__ == '__main__':
    unittest.main()
