#!/usr/bin/env python3
"""Prepare source references and complete keyword indexes for /swarm tasks.

Writes only under work/swarm/materials/ inside the workspace. It never starts agents, reads host
databases or touches the board, and stdout stays short so the caller's context stays small.

    python swarm_materials.py map <file> [...]                                   # structure: sizes, headings, section ranges
    python swarm_materials.py materials <plan.json> --task <id>                  # write references to the original files
    python swarm_materials.py extract <plan.json> --task <id> --patterns-file <f> [--files ...]

`materials` writes source paths and any navigation hints. `extract` indexes every matching line
in the selected files and records the lookup in the scope log. Members read the original files.
"""
import argparse
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from swarm_batch import exclusive_file_lock  # noqa: E402
from swarm_plan import MATERIALS_DIR, line_count, load, material_index_name, parse_read  # noqa: E402

HEADING = re.compile(r'^(#{1,6})\s+(.*)$')
TEXT_SUFFIXES = {'.md', '.txt', '.json', '.py', '.js', '.ts', '.mjs', '.cjs', '.html', '.css', '.yaml', '.yml',
                 '.csv', '.toml', '.ini', '.cfg', '.xml', '.sql', '.sh'}
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.zcode'}


def resolve(path, workspace):
    target = Path(path)
    return target if target.is_absolute() else Path(workspace) / target


def relpath(path, workspace):
    try:
        return Path(path).resolve().relative_to(Path(workspace).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def read_lines(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read().replace('\r\n', '\n').split('\n')


def file_map(path, workspace):
    """Sizes and headings only: enough to plan line ranges without reading the body."""
    lines = read_lines(path)
    marks = [(i + 1, len(m.group(1)), m.group(2).strip()) for i, line in enumerate(lines) for m in [HEADING.match(line)] if m]
    sections = []
    for idx, (lineno, level, title) in enumerate(marks):
        end = len(lines)
        for nxt_lineno, nxt_level, _ in marks[idx + 1:]:
            if nxt_level <= level:
                end = nxt_lineno - 1
                break
        sections.append({'heading': f'L{lineno} {title}', 'lines': [lineno, end], 'chars': sum(len(l) for l in lines[lineno - 1:end])})
    return {'path': relpath(path, workspace), 'lines': len(lines), 'chars': sum(len(l) for l in lines), 'sections': sections}


def write_index(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        with temporary.open('w', encoding='utf-8', newline='\n') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        temporary.replace(path)


def task_of(plan, task_id):
    tasks = {t['id']: t for t in plan.get('tasks', [])}
    if task_id not in tasks:
        raise ValueError(f'unknown task {task_id}')
    return tasks[task_id]


def sources_of(plan, task, given, workspace):
    """Files to search: --files, else the plan's sourceRoots (the declared source area, listed or not), else the task's reads."""
    chosen = given or [str(r) for r in (plan.get('sourceRoots') or [])] or [str(r) for r in (task.get('reads') or [])]
    if not chosen:
        raise ValueError('no sources: pass --files, or declare reads / sourceRoots in plan.json')
    paths = set()
    generated = (Path(workspace) / MATERIALS_DIR).resolve()
    for entry in chosen:
        parsed = parse_read(entry)
        if parsed is None:
            raise ValueError(f'source must be a path or path#L<start>-L<end>: {entry}')
        target = resolve(parsed[0], workspace).resolve()
        if target.is_dir():
            for candidate in sorted(target.rglob('*')):
                if (candidate.suffix.lower() in TEXT_SUFFIXES
                        and not SKIP_DIRS & set(candidate.relative_to(target).parts)
                        and not candidate.is_relative_to(generated) and candidate.is_file()):
                    paths.add(candidate.resolve())
        elif target.is_file():
            paths.add(target)
        else:
            raise ValueError(f'source does not exist: {entry}')
    return sorted(paths)


def extract(plan, task_id, patterns, files, workspace):
    """Index all matching line locations in the selected source files."""
    task = task_of(plan, task_id)
    out_dir = Path(workspace) / MATERIALS_DIR
    paths = sources_of(plan, task, files, workspace)
    keywords = {p.strip().lower() for p in patterns if p.strip() and not p.strip().startswith('#')}
    if not keywords:
        raise ValueError('patterns file has no keywords (one per line; # starts a comment)')

    sources = []
    for path in paths:
        lines = []
        with path.open(encoding='utf-8', errors='replace') as handle:
            for lineno, line in enumerate(handle, 1):
                lowered = line.lower()
                if any(keyword in lowered for keyword in keywords):
                    lines.append(lineno)
        if lines:
            sources.append({'path': path.as_posix(), 'lines': lines})

    out_dir.mkdir(parents=True, exist_ok=True)
    with exclusive_file_lock(out_dir / f'{task_id}.extract.lock'):
        pattern = re.compile(rf'{re.escape(task_id)}\.extract-(\d+)\.(?:json|md)')
        previous = (int(match[1]) for item in out_dir.iterdir() if (match := pattern.fullmatch(item.name)))
        output = out_dir / f'{task_id}.extract-{max(previous, default=0) + 1}.json'
        write_index(output, {'task': task_id, 'sources': sources})
        summary = {'task': task_id, 'hits': sum(len(source['lines']) for source in sources),
                   'scanned': len(paths), 'sources': len(sources), 'output': output.as_posix()}
        with (out_dir / f'{task_id}.scope.log').open('a', encoding='utf-8', newline='\n') as handle:
            handle.write(json.dumps({'at': datetime.now().isoformat(timespec='seconds'), **summary},
                                    ensure_ascii=False) + '\n')
    return summary


def materials(plan, task_id, workspace):
    """Prepare references to complete files for the member who needs to read them."""
    task = task_of(plan, task_id)
    sources = {}
    for entry in task.get('reads') or []:
        parsed = parse_read(entry)
        if parsed is None:
            raise ValueError(f'invalid source path or line hint: {entry}')
        path, first, last = parsed
        target = resolve(path, workspace).resolve()
        if not target.is_file():
            raise ValueError(f'reads path is not a file: {path} (upstream products must exist before dispatch)')
        source = sources.setdefault(target, {'path': target.as_posix()})
        if first is not None:
            total = line_count(target)
            if last > total:
                raise ValueError(f'reads range L{first}-L{last} exceeds {path} ({total} lines)')
            hints = source.setdefault('focus', [])
            if [first, last] not in hints:
                hints.append([first, last])

    index = {'task': task_id, 'sources': list(sources.values())}
    result = {'task': task_id, 'sources': len(sources)}
    output = Path(workspace) / material_index_name(task_id)
    if task.get('role', 'executor') != 'reviewer' and task.get('keywords'):
        result['evidence'] = extract(plan, task_id, task['keywords'], None, workspace)
        index['evidence'] = result['evidence']['output']
    write_index(output, index)
    result['output'] = output.as_posix()
    return result


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    mapping = sub.add_parser('map', help='print sizes, headings and section ranges without the body')
    mapping.add_argument('files', nargs='+')
    mapping.add_argument('--workspace', default='.')
    mat = sub.add_parser('materials', help='write a list of original source files for one task')
    mat.add_argument('plan')
    mat.add_argument('--task', required=True)
    mat.add_argument('--workspace', default='.')
    # Existing launchers may still send these options. Indexes are always complete.
    mat.add_argument('--max-chars', type=int, help=argparse.SUPPRESS)
    mat.add_argument('--allow-large', action='store_true', help=argparse.SUPPRESS)
    ext = sub.add_parser('extract', help='index every matching line in the selected sources')
    ext.add_argument('plan')
    ext.add_argument('--task', required=True)
    ext.add_argument('--patterns-file', required=True, help='one keyword per line; # starts a comment')
    ext.add_argument('--files', nargs='*', help="sources to search; default is plan sourceRoots, then the task's reads")
    ext.add_argument('--workspace', default='.')
    ext.add_argument('--context', type=int, help=argparse.SUPPRESS)
    ext.add_argument('--max-hits', type=int, help=argparse.SUPPRESS)
    ext.add_argument('--max-chars', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.command == 'map':
            print(json.dumps([file_map(Path(f), args.workspace) for f in args.files], ensure_ascii=False, indent=1))
            return 0
        plan = load(args.plan)
        if args.command == 'materials':
            print(json.dumps(materials(plan, args.task, args.workspace), ensure_ascii=False, indent=1))
            return 0
        with open(args.patterns_file, encoding='utf-8') as handle:
            patterns = handle.read().splitlines()
        result = extract(plan, args.task, patterns, args.files, args.workspace)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result['hits'] else 3
    except (OSError, ValueError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    sys.exit(main())
