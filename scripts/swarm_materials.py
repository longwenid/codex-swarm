#!/usr/bin/env python3
"""Materialize declared reading scopes and run bounded searches for /swarm tasks.

Writes only under work/swarm/materials/ inside the workspace. It never starts agents, reads host
databases or touches the board, and stdout stays short so the caller's context stays small.

    python swarm_materials.py map <file> [...]                                   # structure: sizes, headings, section ranges
    python swarm_materials.py materials <plan.json> --task <id> [--max-chars N]   # write the declared reads as slices
    python swarm_materials.py extract <plan.json> --task <id> --patterns-file <f> [--files ...]

`materials` turns each reads entry (path, path#L12 or path#L12-L40) into line-numbered slices under a
budget. `extract` returns bounded keyword hits (± context lines) with cross-call de-duplication and a
scope log, so evidence outside the declared list still has a channel that leaves a trace. Reviewers are
never sliced: they read the real files and only get a structure map.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from swarm_plan import MATERIALS_DIR, load, parse_read  # noqa: E402

SHARD_CHARS = 10_000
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


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


def render_blocks(blocks):
    out = []
    for header, chunk in blocks:
        out.append(header)
        out.extend(f'{n}\t{text}' for n, text in chunk)
        out.append('')
    return '\n'.join(out).rstrip('\n') + '\n'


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
    paths = []
    for entry in chosen:
        parsed = parse_read(entry)
        if parsed is None:
            raise ValueError(f'source must be a path or path#L<start>-L<end>: {entry}')
        target = resolve(parsed[0], workspace)
        if target.is_dir():
            for candidate in sorted(target.rglob('*')):
                if candidate.is_file() and candidate.suffix.lower() in TEXT_SUFFIXES and candidate.stat().st_size <= 2_000_000 \
                        and not SKIP_DIRS & set(candidate.relative_to(target).parts) and MATERIALS_DIR not in candidate.as_posix():
                    paths.append(candidate)
        elif target.is_file():
            paths.append(target)
        else:
            raise ValueError(f'source does not exist: {entry}')
    return paths


def extract(plan, task_id, patterns, files, workspace, context=2, max_hits=40, max_chars=8000):
    """Bounded keyword search: hits ± context, de-duplicated against earlier calls for the same task."""
    task = task_of(plan, task_id)
    out_dir = Path(workspace) / MATERIALS_DIR
    paths = sources_of(plan, task, files, workspace)
    keywords = [p.strip().lower() for p in patterns if p.strip() and not p.strip().startswith('#')]
    if not keywords:
        raise ValueError('patterns file has no keywords (one per line; # starts a comment)')
    state_path = out_dir / f'{task_id}.extract-state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.is_file() else {'calls': 0, 'returned': {}}
    returned = {k: set(v) for k, v in state.get('returned', {}).items()}
    hits, cache = [], {}
    for path in paths:
        rel = relpath(path, workspace)
        cache[rel] = read_lines(path)
        seen = returned.get(rel, set())
        for index, line in enumerate(cache[rel]):
            if (index + 1) not in seen and any(k in line.lower() for k in keywords):
                hits.append((rel, index + 1))
    hits.sort()
    taken, truncated = hits[:max_hits], len(hits) > max_hits
    windows = []
    for rel, lineno in taken:
        if windows and windows[-1][0] == rel and lineno - context <= windows[-1][2]:
            windows[-1][2] = max(windows[-1][2], lineno + context)
        else:
            windows.append([rel, max(1, lineno - context), lineno + context])
    blocks, used = [], 0
    for rel, start, end in windows:
        lines = cache[rel]
        end = min(end, len(lines))
        chunk = [(i + 1, lines[i]) for i in range(start - 1, end)]
        size = sum(len(t) + 9 for _, t in chunk) + len(rel) + 24
        if blocks and used + size > max_chars:
            truncated = True
            break
        blocks.append((f'## {rel} L{start}-L{end}', chunk))
        used += size
    truncated = truncated or used > max_chars
    rendered = [rel for rel, _ in taken]
    for rel in set(rendered):
        returned.setdefault(rel, set()).update(lineno for r, lineno in taken if r == rel)
    calls = state.get('calls', 0) + 1
    out_file = out_dir / f'{task_id}.extract-{calls}.md'
    write_text(out_file, f'# {task_id} 有界检索 {calls}\n\n' + (render_blocks(blocks) if blocks else '（无命中）\n'))
    log_line = '\t'.join([datetime.now().isoformat(timespec='seconds'), str(len(paths)), str(len(keywords)),
                          str(len(hits)), str(used), str(len(taken)), 'truncated' if truncated else 'complete'])
    with open(out_dir / f'{task_id}.scope.log', 'a', encoding='utf-8', newline='\n') as handle:
        handle.write(log_line + '\n')
    write_text(state_path, json.dumps({'calls': calls, 'returned': {k: sorted(v) for k, v in returned.items()}}, ensure_ascii=False))
    return {'task': task_id, 'hits': len(hits), 'returned': len(taken), 'files': len(paths), 'chars': used,
            'truncated': truncated, 'output': out_file.as_posix(), 'content': render_blocks(blocks) if blocks else ''}


def materials(plan, task_id, workspace, max_chars=120_000, allow_large=False, shard_chars=SHARD_CHARS):
    """Write the declared reads of one task as line-numbered slices; reviewers only get a structure map."""
    task = task_of(plan, task_id)
    out_dir = Path(workspace) / MATERIALS_DIR
    reads = [parse_read(str(r)) for r in (task.get('reads') or [])]
    if any(r is None for r in reads):
        raise ValueError('reads entry must be a path or path#L<start>-L<end>')
    role = task.get('role', 'executor')
    if role == 'reviewer' or not reads:
        if not reads:
            return {'task': task_id, 'files': [], 'note': 'no reads declared; nothing to slice'}
        maps = []
        for path, _, _ in reads:
            target = resolve(path, workspace)
            if not target.is_file():
                raise ValueError(f'reads path does not exist: {path}')
            maps.append(file_map(target, workspace))
        out_file = out_dir / f'{task_id}-map.md'
        body = '\n'.join(f"- {m['path']}：{m['lines']} 行，{m['chars']} 字符" + ''.join(
            f"\n  - {s['heading']} L{s['lines'][0]}-L{s['lines'][1]}（{s['chars']} 字符）" for s in m['sections']) for m in maps)
        write_text(out_file, f'# {task_id} 结构图（复核者直接读原文件，不切片）\n\n{body}\n')
        return {'task': task_id, 'files': [out_file.as_posix()], 'maps': maps, 'note': 'reviewers read the real files; this is only a map'}
    blocks, total, line_total = [], 0, 0
    for path, start, end in reads:
        target = resolve(path, workspace)
        if not target.is_file():
            raise ValueError(f'reads path does not exist: {path} (upstream products must exist before slicing)')
        lines = read_lines(target)
        first, last = start or 1, end or len(lines)
        if first > len(lines) or last > len(lines):
            raise ValueError(f'reads range L{first}-L{last} exceeds {path} ({len(lines)} lines)')
        chunk = [(i + 1, lines[i]) for i in range(first - 1, last)]
        rel = relpath(target, workspace)
        blocks.append((rel, chunk))
        total += sum(len(t) + 9 for _, t in chunk) + len(rel) + 24
        line_total += len(chunk)
    budget = int(task.get('read_budget_chars') or max_chars)
    if total > budget and not allow_large:
        raise ValueError(f'slices for {task_id} are about {total} chars, above the budget of {budget}; '
                         'narrow reads to what the task cites, raise read_budget_chars for this task, or pass --allow-large')
    # Shards stay small enough for one host read; a long range continues in the next shard with its own header.
    shards, current, size = [], [], 0
    for rel, chunk in blocks:
        index = 0
        while index < len(chunk):
            taken = []
            while index < len(chunk) and (not taken or size + len(chunk[index][1]) + 9 <= shard_chars):
                taken.append(chunk[index])
                size += len(chunk[index][1]) + 9
                index += 1
            current.append((f'## {rel} L{taken[0][0]}-L{taken[-1][0]}', taken))
            if index < len(chunk):
                shards.append(current)
                current, size = [], 0
    if current:
        shards.append(current)
    written = []
    for index, shard in enumerate(shards, 1):
        out_file = out_dir / (f'{task_id}.md' if len(shards) == 1 else f'{task_id}-{index}.md')
        write_text(out_file, f'# {task_id} 切片 {index}/{len(shards)}\n\n来源：plan.json 的 reads；每行前缀为源文件行号，引用时写「路径 L行号」。\n\n' + render_blocks(shard))
        written.append(out_file.as_posix())
    result = {'task': task_id, 'files': written, 'blocks': len(blocks), 'lines': line_total, 'chars': total, 'budget': budget}
    if task.get('keywords'):
        evidence = extract(plan, task_id, [str(k) for k in task['keywords']], None, workspace)
        result['evidence'] = {k: evidence[k] for k in ('hits', 'returned', 'chars', 'truncated', 'output')}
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
    mat = sub.add_parser('materials', help='write the declared reads of one task as line-numbered slices')
    mat.add_argument('plan')
    mat.add_argument('--task', required=True)
    mat.add_argument('--workspace', default='.')
    mat.add_argument('--max-chars', type=int, default=120_000, help='default budget per task unless read_budget_chars is set')
    mat.add_argument('--allow-large', action='store_true')
    ext = sub.add_parser('extract', help='bounded keyword search with cross-call de-duplication and a scope log')
    ext.add_argument('plan')
    ext.add_argument('--task', required=True)
    ext.add_argument('--patterns-file', required=True, help='one keyword per line; # starts a comment')
    ext.add_argument('--files', nargs='*', help='sources to search; default is the task\'s reads, else plan sourceRoots')
    ext.add_argument('--workspace', default='.')
    ext.add_argument('--context', type=int, default=2)
    ext.add_argument('--max-hits', type=int, default=40)
    ext.add_argument('--max-chars', type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        if args.command == 'map':
            print(json.dumps([file_map(Path(f), args.workspace) for f in args.files], ensure_ascii=False, indent=1))
            return 0
        plan = load(args.plan)
        if args.command == 'materials':
            print(json.dumps(materials(plan, args.task, args.workspace, args.max_chars, args.allow_large), ensure_ascii=False, indent=1))
            return 0
        with open(args.patterns_file, encoding='utf-8') as handle:
            patterns = handle.read().split('\n')
        result = extract(plan, args.task, patterns, args.files, args.workspace, args.context, args.max_hits, args.max_chars)
        if result['content']:
            print(result['content'])
        print(f"-- 摘要：命中 {result['hits']}，返回 {result['returned']}，{result['chars']} 字符，"
              f"{'已截断，请收窄关键词或分文件检索' if result['truncated'] else '完整'}；全文 {result['output']}")
        return 0 if result['returned'] else 3
    except (OSError, ValueError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    sys.exit(main())
