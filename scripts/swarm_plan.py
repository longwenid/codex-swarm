#!/usr/bin/env python3
"""Validate a /swarm task-split plan and emit dispatch waves plus dashboard stages.

The plan is the coordinator's pre-dispatch contract. The script is read-only: it never
starts agents, touches the board or rewrites dashboard-members.json by itself.

    python swarm_plan.py check plan.json            # validate, print waves
    python swarm_plan.py members plan.json --thread-id <id>   # validate, print membersFile JSON
"""
import argparse
import json
import sys
from pathlib import PurePosixPath

ROLES = ('executor', 'reviewer')


def norm(path):
    return PurePosixPath(str(path).replace('\\', '/').strip('/')).as_posix()


def overlap(a, b):
    a, b = norm(a), norm(b)
    return a == b or a.startswith(b + '/') or b.startswith(a + '/')


def load(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def ancestors(tasks):
    """Transitive depends_on closure per task id (assumes ids valid; cycles checked apart)."""
    cache = {}

    def walk(tid, seen=()):
        if tid in cache:
            return cache[tid]
        out = set()
        for dep in tasks[tid].get('depends_on', []):
            if dep in tasks and dep not in seen and dep != tid:
                out |= {dep} | walk(dep, seen + (tid,))
        cache[tid] = out
        return out
    return {tid: walk(tid) for tid in tasks}


def waves(tasks):
    pending = {tid: set(t.get('depends_on', [])) & set(tasks) for tid, t in tasks.items()}
    done, layers = set(), []
    while pending:
        ready = sorted(tid for tid, deps in pending.items() if deps <= done)
        if not ready:
            return layers, sorted(pending)
        layers.append(ready)
        done |= set(ready)
        for tid in ready:
            del pending[tid]
    return layers, []


def validate(plan):
    errors, warnings = [], []
    if not isinstance(plan, dict):
        return ['plan must be a JSON object'], [], []
    if not str(plan.get('goal', '')).strip():
        errors.append('goal is required')
    stages = plan.get('stages') or []
    stage_ids = []
    for stage in stages:
        sid = str(stage.get('id', '')).strip() if isinstance(stage, dict) else ''
        if not sid or not str(stage.get('title', '')).strip():
            errors.append('every stage needs id and title')
        elif sid in stage_ids:
            errors.append(f'duplicate stage id: {sid}')
        else:
            stage_ids.append(sid)
    if not stage_ids:
        errors.append('declare at least one stage')
    raw = plan.get('tasks') or []
    tasks = {}
    for task in raw:
        tid = str(task.get('id', '')).strip() if isinstance(task, dict) else ''
        if not tid:
            errors.append('every task needs an id')
        elif tid in tasks:
            errors.append(f'duplicate task id: {tid}')
        else:
            tasks[tid] = task
    if not tasks:
        errors.append('declare at least one task')
        return errors, warnings, []
    for tid, task in tasks.items():
        label = f'task {tid}'
        role = task.get('role', 'executor')
        if role not in ROLES:
            errors.append(f'{label}: role must be one of {ROLES}')
        if not str(task.get('owner', '')).strip():
            errors.append(f'{label}: owner is required')
        if task.get('stage') not in stage_ids:
            errors.append(f'{label}: stage {task.get("stage")!r} is not declared')
        if not task.get('acceptance'):
            errors.append(f'{label}: acceptance criteria are required')
        if not str(task.get('brief', '')).strip():
            errors.append(f'{label}: brief is required (<=500 chars shown on the board)')
        elif len(str(task['brief'])) > 500:
            warnings.append(f'{label}: brief exceeds 500 chars and will be truncated on the board')
        for dep in task.get('depends_on', []):
            if dep not in tasks:
                errors.append(f'{label}: unknown dependency {dep}')
        if role == 'executor' and not task.get('writes') and not task.get('read_only'):
            errors.append(f'{label}: executor must declare writes, or set read_only: true')
        if role == 'reviewer':
            if task.get('writes'):
                errors.append(f'{label}: reviewers do not write product files')
            if not task.get('reviews'):
                errors.append(f'{label}: reviewer must list reviews: [task ids]')
            for target in task.get('reviews', []):
                if target not in tasks:
                    errors.append(f'{label}: reviews unknown task {target}')
                elif target not in task.get('depends_on', []):
                    errors.append(f'{label}: must depend_on reviewed task {target}')
    layers, cyclic = waves(tasks)
    if cyclic:
        errors.append('dependency cycle among: ' + ', '.join(cyclic))
        return errors, warnings, layers
    below = ancestors(tasks)
    # Independence: a reviewer may not own, or sit downstream of, anything it reviews.
    for tid, task in tasks.items():
        if task.get('role') != 'reviewer':
            continue
        scope = set(task.get('reviews', []))
        for other in scope | {a for t in scope if t in tasks for a in below[t]}:
            if other in tasks and tasks[other].get('owner') == task.get('owner') and other != tid:
                errors.append(f'task {tid}: reviewer {task["owner"]} is not independent of {other}')
    # Parallel write safety: tasks with no ordering between them must not overlap.
    ids = sorted(tasks)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if a in below[b] or b in below[a]:
                continue
            for pa in tasks[a].get('writes', []):
                for pb in tasks[b].get('writes', []):
                    if overlap(pa, pb):
                        errors.append(f'tasks {a} and {b} may run in parallel but both write {pa} / {pb}; order them or split the scope')
    # Coverage: every writing executor has an independent reviewer downstream.
    reviewed = {t for task in tasks.values() if task.get('role') == 'reviewer' for t in task.get('reviews', [])}
    for tid, task in tasks.items():
        if task.get('role', 'executor') == 'executor' and task.get('writes') and tid not in reviewed:
            errors.append(f'task {tid}: writes product files but no independent reviewer covers it')
    # Soft guidance
    for sid in stage_ids:
        if not any(t.get('stage') == sid for t in tasks.values()):
            warnings.append(f'stage {sid} has no tasks yet (kept as an empty room on the board)')
    if len(layers) == 1 and len(tasks) > 1:
        warnings.append('all tasks are in one wave; check that real dependencies were not dropped')
    owners = {t.get('owner') for t in tasks.values()}
    if len(owners) > 8:
        warnings.append(f'{len(owners)} distinct owners; confirm the host concurrency limit and batch the waves')
    return errors, warnings, layers


def members_file(plan, thread_id):
    tasks = plan['tasks']
    stages = [{'id': s['id'], 'title': s['title'], 'members': []} for s in plan['stages']]
    by_id = {s['id']: s for s in stages}
    members = {}
    for task in tasks:
        owner = task['owner']
        path = owner if owner.startswith('/') else '/root/' + owner
        entry = members.setdefault(path, {'brief': task['brief'][:500], 'stageId': task['stage']})
        if path not in by_id[entry['stageId']]['members']:
            by_id[entry['stageId']]['members'].append(path)
    return {'threadId': thread_id, 'stages': stages, 'members': members}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check')
    check.add_argument('plan')
    out = sub.add_parser('members')
    out.add_argument('plan')
    out.add_argument('--thread-id', required=True)
    args = parser.parse_args(argv)
    plan = load(args.plan)
    errors, warnings, layers = validate(plan)
    if errors:
        print(json.dumps({'ok': False, 'errors': errors, 'warnings': warnings}, ensure_ascii=False, indent=2))
        return 1
    result = {'ok': True, 'warnings': warnings, 'waves': layers}
    if args.command == 'members':
        result['membersFile'] = members_file(plan, args.thread_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
