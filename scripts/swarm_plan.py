#!/usr/bin/env python3
"""Validate a /swarm task-split plan and emit dispatch waves plus dashboard stages.

The plan is the coordinator's pre-dispatch contract. Apart from `init` (plan.json and the
packet template) and `agents` (member profile files), the script is read-only: it never
starts agents, touches the board or rewrites dashboard-members.json by itself.

    python swarm_plan.py init --goal "..."          # write a plan.json skeleton and packet.md template
    python swarm_plan.py check plan.json            # validate, print waves
    python swarm_plan.py members plan.json --thread-id <id>   # validate, print membersFile JSON
    python swarm_plan.py brief plan.json --task <id>          # compact dispatch brief for one task
    python swarm_plan.py verify plan.json --state <board-url|state.json>   # compare plan with real members
    python swarm_plan.py agents [--scope user]      # install the ZCode member profiles (swarm-executor / swarm-reviewer)

Add --solo when the host has no native subagents: independence problems become warnings and a serial `order` is printed.
Reading scopes are sliced and searched by scripts/swarm_materials.py, which writes only under work/swarm/materials/.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

ROLES = ('executor', 'reviewer')
SKILL_DIR = Path(__file__).resolve().parents[1]
MATERIALS_DIR = 'work/swarm/materials'
PROFILE_MARKER = '<!-- managed by swarm-factory: swarm_plan.py agents -->'
PROFILE_NAMES = ('swarm-executor', 'swarm-reviewer')
MEMBER_RULES_HEADING = '成员约定'
READ_SPEC = re.compile(r'^(.+?)(?:#L(\d+)(?:-L?(\d+))?)?$')


def norm(path):
    return PurePosixPath(str(path).replace('\\', '/').strip('/')).as_posix()


def overlap(a, b):
    a, b = norm(a), norm(b)
    return a == b or a.startswith(b + '/') or b.startswith(a + '/')


def covers(scope, path):
    """True when `path` (often absolute) lies inside the write scope `scope` (often workspace-relative)."""
    scope, path = norm(scope), norm(path)
    return path == scope or path.endswith('/' + scope) or ('/' + scope + '/') in path


def parse_read(entry):
    """`path`, `path#L12` or `path#L12-L40` -> (path, start, end); None when malformed."""
    text = str(entry).strip()
    match = READ_SPEC.match(text)
    if not match or not match.group(1).strip() or ('#' in text and not match.group(2)):
        return None
    path = match.group(1).strip()
    start = int(match.group(2)) if match.group(2) else None
    end = int(match.group(3)) if match.group(3) else start
    if start is not None and (start < 1 or (end is not None and end < start)):
        return None
    return path, start, end


def line_count(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        return sum(1 for _ in handle)


def profile_file(name, workspace=None):
    """Where a host looks for a member profile; the first existing one wins."""
    for base in (Path(workspace or Path.cwd()) / '.zcode' / 'agents', Path.home() / '.zcode' / 'agents'):
        candidate = base / f'{name}.md'
        if candidate.is_file():
            return candidate
    return None


def task_profile(plan, task):
    return task.get('profile') or (plan.get('profiles') or {}).get(task.get('role', 'executor'))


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


def validate(plan, solo=False, workspace=None):
    """Return (errors, warnings, waves). With solo=True independence/coverage/parallel-write
    problems are warnings, because one session runs the tasks serially and cannot be independent."""
    errors, warnings = [], []
    soft = []
    if not isinstance(plan, dict):
        return ['plan must be a JSON object'], [], []
    if not str(plan.get('goal', '')).strip():
        errors.append('goal is required')
    profiles = plan.get('profiles') or {}
    if not isinstance(profiles, dict):
        errors.append('profiles must map role names to member profile names')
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
        # Reading scope gate: members never read the skill docs, so the scope has to be data the
        # coordinator declares before dispatch. Reviewers are exempt: they read the whole affected scope.
        if role == 'executor' and task.get('writes'):
            if 'reads' not in task:
                errors.append(f'{label}: executors that write must declare reads (list of paths or path#L<start>-L<end>; use [] when nothing is read)')
            elif not isinstance(task['reads'], list):
                errors.append(f'{label}: reads must be a list')
            elif not task['reads']:
                warnings.append(f'{label}: reads is empty; confirm the task needs no source material')
        profile = task_profile(plan, task) if isinstance(profiles, dict) else None
        if profile and profile_file(profile, workspace) is None:
            errors.append(f'{label}: member profile {profile!r} is not installed (run swarm_plan.py agents, then reopen the session)')
    layers, cyclic = waves(tasks)
    if cyclic:
        errors.append('dependency cycle among: ' + ', '.join(cyclic))
        return errors, warnings, layers
    below = ancestors(tasks)
    # Paths that are not upstream products must exist now and their line ranges must fit;
    # upstream products are checked by swarm_materials.py materials once they exist.
    for tid, task in tasks.items():
        reads = task.get('reads')
        if not isinstance(reads, list):
            continue
        upstream_writes = [w for anc in below.get(tid, ()) if anc in tasks for w in (tasks[anc].get('writes') or [])]
        for entry in reads:
            parsed = parse_read(entry)
            if parsed is None:
                errors.append(f'task {tid}: reads entry must be a path or path#L<start>-L<end>: {entry}')
                continue
            path, start, end = parsed
            if any(covers(w, path) for w in upstream_writes):
                continue
            target = Path(path)
            if not target.exists():
                errors.append(f'task {tid}: reads path does not exist: {path}')
            elif start is not None and target.is_file():
                total = line_count(target)
                if start > total or end > total:
                    errors.append(f'task {tid}: reads range L{start}-L{end} exceeds {path} ({total} lines)')
    # Independence: a reviewer may not own, or sit downstream of, anything it reviews.
    for tid, task in tasks.items():
        if task.get('role') != 'reviewer':
            continue
        scope = set(task.get('reviews', []))
        for other in scope | {a for t in scope if t in tasks for a in below[t]}:
            if other in tasks and tasks[other].get('owner') == task.get('owner') and other != tid:
                soft.append(f'task {tid}: reviewer {task["owner"]} is not independent of {other}')
    # Parallel write safety: tasks with no ordering between them must not overlap.
    ids = sorted(tasks)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if a in below[b] or b in below[a]:
                continue
            for pa in tasks[a].get('writes', []):
                for pb in tasks[b].get('writes', []):
                    if overlap(pa, pb):
                        soft.append(f'tasks {a} and {b} may run in parallel but both write {pa} / {pb}; order them or split the scope')
    # Coverage: every writing executor has an independent reviewer downstream.
    reviewed = {t for task in tasks.values() if task.get('role') == 'reviewer' for t in task.get('reviews', [])}
    for tid, task in tasks.items():
        if task.get('role', 'executor') == 'executor' and task.get('writes') and tid not in reviewed:
            soft.append(f'task {tid}: writes product files but no independent reviewer covers it')
    if solo:
        warnings.extend('[solo: self-check, not independent] ' + item for item in soft)
    else:
        errors.extend(soft)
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


def brief_text(plan, task_id):
    """Compact dispatch brief: shared background and the member rules stay in the packet file,
    referenced by path; executors read slices of their declared scope, reviewers the real files."""
    tasks = {t['id']: t for t in plan['tasks']}
    task = tasks[task_id]
    packet = plan.get('packet', 'work/swarm/packet.md')
    report = task.get('report', f'work/swarm/reports/{task_id}.md')
    role = task.get('role', 'executor')
    lines = [f"任务 {task_id}（{role}）：{task['brief']}",
             f'任务包：{packet}（先读「共同背景」（含成员约定）与「{task_id}」节，不要通读其他节）']
    profile = task_profile(plan, task)
    if profile:
        lines.append(f'档案：subagent_type={profile}')
    reads = [str(r) for r in (task.get('reads') or [])]
    if reads and role == 'reviewer':
        lines.append('必读：' + '；'.join(reads))
    elif reads:
        lines.append(f'必读：{MATERIALS_DIR}/{task_id}-*.md（reads 声明范围的切片，派发前运行 swarm_materials.py materials --task {task_id}）')
    if role != 'reviewer' and task.get('writes'):
        lines.append(f'清单外取证：swarm_materials.py extract --task {task_id} --patterns-file <关键词文件>（有界、留痕），不直接通读源文件')
    if task.get('writes'):
        lines.append('可写：' + '；'.join(task['writes']) + '（其他路径只读）')
    if task.get('reviews'):
        lines.append('复核对象：' + '、'.join(task['reviews']) + '（须独立于它们的实现与整合）')
    if task.get('depends_on'):
        lines.append('前置：' + '、'.join(task['depends_on']) + ' 已完成后才开始')
    lines.append('验收：' + '；'.join(task['acceptance']))
    lines.append(f'回报：完整报告写入 {report}；回信约五行：状态、产物、实测范围、证据、阻断。')
    return '\n'.join(lines)


def scope_summary(plan):
    """Per-task bounded-search counts from the skill's own scope log; never reads host data."""
    out = []
    for task in plan.get('tasks', []):
        log = Path(MATERIALS_DIR) / f"{task.get('id')}.scope.log"
        if log.is_file():
            calls = [line for line in log.read_text(encoding='utf-8').splitlines() if line.strip()]
            chars = sum(int(line.split('\t')[4]) for line in calls if len(line.split('\t')) > 4 and line.split('\t')[4].isdigit())
            out.append(f"task {task.get('id')}: {len(calls)} bounded extract call(s), {chars} chars returned; {log.as_posix()}")
    return out


def verify(plan, state):
    """Compare the plan with real members from /api/state; read-only."""
    members = [m for m in state.get('members', []) if not m.get('isRoot')]

    def find(owner):
        key = owner.rstrip('/').split('/')[-1]
        for m in members:
            names = {str(m.get('name') or ''), str(m.get('nickname') or ''), str(m.get('id') or '')}
            if key in names or str(m.get('path') or '').rstrip('/').endswith('/' + key):
                return m
        return None
    problems, notes, matched = [], [], set()
    for task in plan['tasks']:
        member = find(task['owner'])
        if member is None:
            notes.append(f"task {task['id']}: owner {task['owner']} has no real member yet (not dispatched)")
            continue
        matched.add(member['id'])
        if member.get('employment') == 'dismissed':
            problems.append(f"task {task['id']}: owner {task['owner']} is dismissed")
        if member.get('stageId') != task['stage']:
            problems.append(f"task {task['id']}: member is in stage {member.get('stageId')!r}, plan says {task['stage']!r}")
    for member in members:
        if member['id'] not in matched and member.get('employment') != 'dismissed':
            problems.append(f"member {member.get('name') or member['id']} is not in the plan")
    return problems, notes + scope_summary(plan)


SKELETON_STAGES = [('design', '方案'), ('build', '实现'), ('verify', '独立复核')]


def skeleton(goal, stages):
    """A plan that already passes `check`; edit owners, writes and acceptance for the real task."""
    ids = [s['id'] for s in stages]
    design, build, verify = (ids + ids[-1:] * 3)[:3] if len(ids) < 3 else (ids[0], ids[1], ids[-1])
    return {
        'goal': goal,
        'packet': 'work/swarm/packet.md',
        'stages': stages,
        'tasks': [
            {'id': 'spec', 'stage': design, 'owner': 'architect', 'role': 'executor', 'read_only': True, 'reads': [],
             'brief': '输出接口、边界与风险的约定', 'acceptance': ['约定文件覆盖全部接口与边界']},
            {'id': 'build', 'stage': build, 'owner': 'builder', 'role': 'executor', 'writes': ['src'], 'reads': [], 'depends_on': ['spec'],
             'brief': '在可写范围内实现并自测', 'acceptance': ['自测通过', '不修改可写范围之外的文件']},
            {'id': 'review', 'stage': verify, 'owner': 'reviewer', 'role': 'reviewer', 'reviews': ['build'], 'depends_on': ['build'],
             'brief': '独立审查实现与回归范围', 'acceptance': ['逐项给出通过或缺陷结论']},
        ],
    }


# Members never open SKILL.md or references/: they read the brief and this packet. So the rules
# that bind members live here, written once in the shared background, and the brief points at it.
MEMBER_RULES = [
    '- 成员约定：（swarm 预填；成员只读得到简报与任务包，改写时保留）',
    '  - 轮次：相互独立的读取与检索在同一次请求里取齐，或写成脚本一次取回；宿主的进度工具若要用，与其他工具调用同批发，收到清单提醒时随下一次工具调用一并更新，不单独占一轮；报告落盘后必须回信正文，不得只落盘不回信。',
    '  - 读取与写入：完整结果落盘，回显只给行号、条数与每条开头，引用前回读命中全文；长报告分节写入、定点修改，不整份重写；不回读自己刚写的产物自检，用脚本核对。',
]


def packet_template(plan):
    lines = ['# 任务包', '', '## 共同背景', '', f"目标：{plan['goal']}", '', '- 约束：（在这里写共同适用的约束、术语和已定约定）']
    lines += MEMBER_RULES + ['']
    for task in plan['tasks']:
        lines += [f"## {task['id']}", '', task['brief'], '', '- 详细要求：（补充）', '- 材料指针：（绝对路径）', '']
    return '\n'.join(lines).rstrip('\n') + '\n'


def install_profiles(workspace, scope='workspace', no_agents_md=False, force=False):
    """Copy the ZCode member profiles into the folder the host scans; only this skill's own files are replaced."""
    base = (Path(workspace or Path.cwd()) / '.zcode' / 'agents') if scope == 'workspace' else (Path.home() / '.zcode' / 'agents')
    source = SKILL_DIR / 'agents' / 'zcode'
    base.mkdir(parents=True, exist_ok=True)
    written, skipped = [], []
    for name in PROFILE_NAMES:
        text = (source / f'{name}.md').read_text(encoding='utf-8')
        if no_agents_md:
            text = text.replace('tools: [', 'injectAgentsMd: false\ntools: [', 1)
        target = base / f'{name}.md'
        if target.exists() and PROFILE_MARKER not in target.read_text(encoding='utf-8') and not force:
            skipped.append(target.as_posix())
            continue
        target.write_text(text, encoding='utf-8', newline='\n')
        written.append(target.as_posix())
    return {'ok': True, 'installed': written, 'skipped': skipped,
            'profilesField': {'executor': PROFILE_NAMES[0], 'reviewer': PROFILE_NAMES[1]},
            'next': 'add profiles (or a per-task profile) to plan.json; profiles load when a session starts, so reopen the session before dispatching'}


def init_files(goal, stage_specs, out, packet_out, force=False):
    stages = []
    for spec in stage_specs or []:
        sid, _, title = spec.partition(':')
        sid = sid.strip()
        if not sid:
            raise ValueError('stage needs an id, use id:title')
        stages.append({'id': sid, 'title': (title or sid).strip()})
    stages = stages or [{'id': i, 'title': t} for i, t in SKELETON_STAGES]
    plan = skeleton(goal, stages)
    out, packet_out = Path(out), Path(packet_out)
    for path in (out, packet_out):
        if path.exists() and not force:
            raise ValueError(f'{path} already exists; use --force to overwrite')
    out.parent.mkdir(parents=True, exist_ok=True)
    packet_out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    packet_out.write_text(packet_template(plan), encoding='utf-8', newline='\n')
    return plan


def load_state(source):
    if source.startswith(('http://', 'https://')):
        from urllib.request import urlopen
        with urlopen(source.rstrip('/') + '/api/state?brief=1', timeout=5) as handle:  # nosec - local board only
            return json.load(handle)
    return load(source)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--solo', action='store_true', help='single-session mode: independence problems become warnings')
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='write a plan.json skeleton and a task packet template')
    init.add_argument('--goal', required=True)
    init.add_argument('--stages', nargs='*', help='stage specs as id:title (default design/build/verify)')
    init.add_argument('--out', default='work/swarm/plan.json')
    init.add_argument('--packet-out', default='work/swarm/packet.md')
    init.add_argument('--force', action='store_true')
    check = sub.add_parser('check', parents=[common])
    check.add_argument('plan')
    out = sub.add_parser('members', parents=[common])
    out.add_argument('plan')
    out.add_argument('--thread-id', required=True)
    brief = sub.add_parser('brief', parents=[common])
    brief.add_argument('plan')
    brief.add_argument('--task', required=True)
    ver = sub.add_parser('verify', parents=[common])
    ver.add_argument('plan')
    ver.add_argument('--state', required=True, help='board URL (uses /api/state?brief=1) or a saved state JSON file')
    agents = sub.add_parser('agents', help='install the ZCode member profiles (swarm-executor, swarm-reviewer); reopen the session afterwards')
    agents.add_argument('--workspace', default='.', help='project folder; profiles go to <workspace>/.zcode/agents unless --scope user')
    agents.add_argument('--scope', choices=('workspace', 'user'), default='workspace')
    agents.add_argument('--no-agents-md', action='store_true', help='also stop injecting the project AGENTS.md into members')
    agents.add_argument('--force', action='store_true', help='replace profile files this skill did not write')
    args = parser.parse_args(argv)
    if args.command == 'agents':
        print(json.dumps(install_profiles(args.workspace, args.scope, args.no_agents_md, args.force), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'init':
        try:
            plan = init_files(args.goal, args.stages, args.out, args.packet_out, args.force)
        except (OSError, ValueError) as error:
            print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
            return 2
        print(json.dumps({'ok': True, 'plan': args.out, 'packet': args.packet_out, 'tasks': [t['id'] for t in plan['tasks']],
                          'next': 'edit owners/writes/reads/acceptance, then run: swarm_plan.py check ' + args.out}, ensure_ascii=False, indent=2))
        return 0
    plan = load(args.plan)
    errors, warnings, layers = validate(plan, solo=args.solo)
    if errors:
        print(json.dumps({'ok': False, 'errors': errors, 'warnings': warnings}, ensure_ascii=False, indent=2))
        return 1
    if args.command != 'brief':
        packet = Path(plan.get('packet', 'work/swarm/packet.md'))
        if packet.is_file() and MEMBER_RULES_HEADING not in packet.read_text(encoding='utf-8'):
            warnings.append(f'packet {packet.as_posix()} has no "{MEMBER_RULES_HEADING}" in its shared background; '
                            'members only read the brief and the packet, so the round and write rules never reach them')
    result = {'ok': True, 'warnings': warnings, 'waves': layers}
    if args.solo:
        result['order'] = [tid for layer in layers for tid in layer]
    if args.command == 'brief':
        ids = {t['id'] for t in plan['tasks']}
        if args.task not in ids:
            print(json.dumps({'ok': False, 'errors': [f'unknown task {args.task}']}, ensure_ascii=False))
            return 1
        print(brief_text(plan, args.task))
        return 0
    if args.command == 'verify':
        problems, notes = verify(plan, load_state(args.state))
        print(json.dumps({'ok': not problems, 'problems': problems, 'notes': notes}, ensure_ascii=False, indent=2))
        return 0 if not problems else 1
    if args.command == 'members':
        result['membersFile'] = members_file(plan, args.thread_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
