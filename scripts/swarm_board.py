#!/usr/bin/env python3
"""Loopback Swarm dashboard: read-only telemetry plus an isolated handoff board."""
import argparse
import importlib.util
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

ASSET = Path(__file__).resolve().parents[1] / 'assets' / 'board.html'
UI_VERSION = re.compile(rb'<meta\s+name="application-version"\s+content="([0-9]+\.[0-9]+\.[0-9]+)"')
COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')
ZCODE_DB = Path.home() / '.zcode' / 'cli' / 'db' / 'db.sqlite'
# `swarm_plan.py brief` puts "任务 <task id>（<role>）：" first, and ZCode titles a subagent by its first input.
TASK_TITLE = re.compile(r'^\s*任务\s+(.+?)\s*[（(]')


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


accounting = sibling('swarm_batch')
Bus = sibling('swarm_bus').Bus


def make_bus(workspace, thread_id):
    return Bus(workspace, thread_id)


def now():
    return datetime.now(timezone.utc).isoformat()


def timestamp(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError):
        return 0


def metadata(path):
    try:
        with path.open(encoding='utf-8') as stream:
            row = json.loads(stream.readline())
        if not isinstance(row, dict) or row.get('type') != 'session_meta':
            return None
        meta = row['payload']
        if not isinstance(meta, dict) or not isinstance(meta.get('id'), str):
            return None
        source = meta.get('source')
        subagent = source.get('subagent') if isinstance(source, dict) else None
        spawn = subagent.get('thread_spawn') if isinstance(subagent, dict) else None
        if subagent is not None and not isinstance(spawn, dict) and not meta.get('parent_thread_id'):
            return None
        spawn = spawn if isinstance(spawn, dict) else {}
        return {'id': meta.get('id'), 'parent': meta.get('parent_thread_id') or spawn.get('parent_thread_id'),
                'path': meta.get('agent_path') or spawn.get('agent_path') or '/root',
                'nickname': meta.get('agent_nickname') or spawn.get('agent_nickname') or '',
                'cwd': meta.get('cwd'), 'at': row.get('timestamp', meta.get('timestamp', '')), 'file': path}
    except (OSError, ValueError, KeyError):
        return None


def visible_text(content):
    """Never inspect reasoning, developer context or encrypted content."""
    if not isinstance(content, list):
        return ''
    return '\n'.join(str(item.get('text', '')) for item in content
                     if isinstance(item, dict) and item.get('type') in ('output_text', 'input_text'))[:5000]


def assign_stages(members, annotations):
    """Use explicit public workflow metadata, never guess stages from task text."""
    raw_stages = annotations.get('stages', [])
    stages, by_id, assignments = [], {}, {}
    if isinstance(raw_stages, list):
        for raw in raw_stages[:200]:
            if not isinstance(raw, dict) or not isinstance(raw.get('id'), str):
                continue
            ident = raw['id'][:100].strip()
            if not ident or ident in by_id:
                continue
            title = raw.get('title') or raw.get('name') or ident
            stage = dict(id=ident, title=str(title)[:80], memberIds=[])
            stages.append(stage)
            by_id[ident] = stage
            if isinstance(raw.get('members'), list):
                for alias in raw['members']:
                    if isinstance(alias, str):
                        assignments.setdefault(alias, ident)
    briefs = annotations.get('members', {})
    if not isinstance(briefs, dict):
        briefs = {}
    for member in members:
        note = briefs.get(member['id'], briefs.get(member['path']))
        brief = note.get('brief') if isinstance(note, dict) else note
        if isinstance(brief, str):
            member['brief'] = brief[:500]
        member['employment'] = 'dismissed' if not member['isRoot'] and isinstance(note, dict) and note.get('employment') == 'dismissed' else 'employed'
        if member['isRoot']:
            continue
        role_label = note.get('roleLabel') if isinstance(note, dict) else None
        role_label = role_label.strip() if isinstance(role_label, str) else ''
        if 1 <= len(role_label) <= 40 and len(role_label.splitlines()) == 1:
            member['roleLabel'] = role_label
        explicit = note.get('stageId') if isinstance(note, dict) else None
        ident = explicit if isinstance(explicit, str) and explicit in by_id else assignments.get(member['id'], assignments.get(member['path']))
        if member['employment'] == 'dismissed':
            member['stageId'] = ident or '__unassigned__'
            member['stageTitle'] = by_id[ident]['title'] if ident in by_id else '待分配环节'
            continue
        if ident is None:
            # A visible holding stage makes missing ownership explicit, without fabricated phases.
            ident = '__unassigned__'
            if ident not in by_id:
                stage = dict(id=ident, title='待分配环节', memberIds=[])
                by_id[ident] = stage
                stages.append(stage)
        member['stageId'] = ident
        member['stageTitle'] = by_id[ident]['title']
        if member['employment'] == 'employed':
            by_id[ident]['memberIds'].append(member['id'])
    return stages


class Session:
    def __init__(self, meta, since):
        self.meta, self.since, self.offset = meta, since, 0
        role = 'coordinator' if not meta['parent'] else ('verifier' if re.search('verif|review', meta['path']) else 'worker')
        self.member = dict(id=meta['id'], name=meta['path'].split('/')[-1], nickname=meta.get('nickname', ''), role=role,
                           model='', effort='', status='waiting', currentTask='等待运行记录',
                           startedAt=meta['at'], lastActiveAt=meta['at'], inputTokens=0,
                           cachedInputTokens=0, outputTokens=0, turns=0, brief='',
                           isRoot=not bool(meta['parent']), parentId=meta['parent'])
        self.posts, self.pending = [], {}
        self.baseline = dict.fromkeys(COUNTERS, 0)
        self.latest = None
        self.responses = {}
        self.coverage = accounting.UsageCoverage()
        self.has_authority = False
        self.usage_error = False
        self.usage_revision = 0
        self.window_activity = timestamp(meta['at']) >= since

    def post(self, row, kind, text, targets=(), encrypted=False):
        self.posts.append(dict(id=f"{self.meta['id']}:{self.offset}:{len(self.posts)}", at=row.get('timestamp', ''),
                               **{'from': self.meta['id']}, to=list(targets), kind=kind,
                               text=text[:5000], encrypted=encrypted))
        self.posts = self.posts[-500:]

    def read(self):
        try:
            if self.meta['file'].stat().st_size < self.offset:
                self.__init__(self.meta, self.since)
            with self.meta['file'].open('rb') as stream:
                stream.seek(self.offset)
                while True:
                    line = stream.readline()
                    if not line or not line.endswith(b'\n'):
                        break
                    self.offset = stream.tell()
                    try:
                        self.consume(json.loads(line))
                    except (ValueError, TypeError, KeyError):
                        continue
        except OSError:
            pass

    def consume(self, row):
        payload = row.get('payload', {})
        if not isinstance(payload, dict):
            return
        outer, kind = row.get('type'), payload.get('type')
        in_scope = timestamp(row.get('timestamp', '')) >= self.since
        if outer == 'token_usage_record':
            if payload.get('thread_id', self.meta['id']) != self.meta['id']:
                return
            self.has_authority = True
            if not in_scope:
                self.coverage.before = self.coverage.signature(payload.get('usage') or payload.get('last_token_usage'))
            if in_scope:
                self.window_activity = True
                try:
                    if accounting.merge_response(self.responses, *accounting.response_entry(payload)):
                        self.usage_revision += 1
                except ValueError:
                    self.usage_error = True
            return
        if outer == 'event_msg' and kind == 'token_count':
            info = payload.get('info') or {}
            if not isinstance(info, dict):
                return
            self.coverage.snapshot(info, in_scope)
            total = info.get('total_token_usage')
            if not isinstance(total, dict):
                return
            total = {key: int(total.get(key, 0)) for key in COUNTERS}
            if not in_scope:
                self.baseline = total
            elif total != self.latest:
                self.window_activity = True
                self.member['turns'] += 1
                for target, source in [('inputTokens', 'input_tokens'), ('cachedInputTokens', 'cached_input_tokens'), ('outputTokens', 'output_tokens')]:
                    self.member[target] = max(0, total[source] - self.baseline[source])
            self.latest = total
            return
        if outer == 'turn_context':
            self.member['model'] = str(payload.get('model', ''))
            self.member['effort'] = str(payload.get('effort', ''))
            return
        if not in_scope:
            return
        if outer in ('event_msg', 'response_item'):
            self.window_activity = True
        if outer == 'event_msg' and kind in ('task_started', 'task_complete', 'turn_aborted', 'task_aborted', 'error'):
            states = {'task_started': ('working', '正在处理任务'), 'task_complete': ('completed', '当前任务已完成'),
                      'turn_aborted': ('stopped', '执行已中止'), 'task_aborted': ('stopped', '执行已中止'),
                      'error': ('error', '运行记录报告错误')}
            self.member['status'], self.member['currentTask'] = states[kind]
            self.member['lastActiveAt'] = row['timestamp']
            self.post(row, 'status', self.member['currentTask'])
        elif outer == 'response_item' and kind in ('function_call', 'custom_tool_call'):
            name = payload.get('name', 'tool')
            try:
                args = json.loads(payload.get('arguments', '{}'))
            except (ValueError, TypeError):
                args = {}
            if not isinstance(args, dict):
                args = {}
            self.pending[payload.get('call_id')] = name
            labels = {'spawn_agent': '分派并行任务', 'send_message': '发送成员消息', 'followup_task': '交接后续任务',
                      'wait_agent': '等待成员结果', 'list_agents': '核对成员状态', 'exec': '执行检查或更新产物',
                      'exec_command': '执行检查或更新产物'}
            text, targets, encrypted = labels.get(name, '运行工具：' + str(name)), [], False
            if name == 'spawn_agent' and args.get('task_name'):
                targets = [self.meta['path'] + '/' + str(args['task_name'])]
                text += ' · ' + str(args['task_name'])
            elif name in ('send_message', 'followup_task'):
                target = str(args.get('target', ''))
                targets = [target if target.startswith('/') else self.meta['path'] + '/' + target] if target else []
                message = args.get('message', '')
                encrypted = isinstance(message, str) and message.startswith('gAAAAA')
                text = (text + ' · 正文未向本地看板开放') if encrypted else str(message or text)
            self.member['status'] = 'waiting' if name == 'wait_agent' else 'working'
            self.member['currentTask'] = text[:150]
            self.member['lastActiveAt'] = row['timestamp']
            self.post(row, 'assignment' if name == 'spawn_agent' else ('message' if name in ('send_message', 'followup_task') else 'tool'), text, targets, encrypted)
        elif outer == 'response_item' and kind in ('function_call_output', 'custom_tool_call_output'):
            if payload.get('call_id') in self.pending:
                del self.pending[payload['call_id']]
                self.member['status'] = 'working'
        elif outer == 'response_item' and kind == 'message' and payload.get('role') == 'assistant':
            if payload.get('phase') in ('analysis', 'justify'):
                return
            text = visible_text(payload.get('content'))
            if text:
                self.post(row, 'result' if payload.get('phase') == 'final_answer' or payload.get('phase') == 'final' else 'message', text)
                self.member['lastActiveAt'] = row['timestamp']


def make_delta(old, new, base, revision):
    """Differences between two board snapshots; clients apply them on top of revision `base`."""
    bulky = ('members', 'posts', 'edges')
    delta = {'base': base, 'revision': revision,
             'set': {key: value for key, value in new.items() if key not in bulky and old.get(key) != value},
             'unset': [key for key in old if key not in new and key not in bulky]}
    old_members = {member['id']: member for member in old.get('members', [])}
    delta['members'] = {'upsert': [member for member in new.get('members', []) if old_members.get(member['id']) != member],
                        'order': [member['id'] for member in new.get('members', [])]}
    old_posts, new_posts = old.get('posts', []), new.get('posts', [])
    ids = {post['id']: index for index, post in enumerate(old_posts)}
    drop = ids.get(new_posts[0]['id']) if new_posts else None
    if new_posts and drop is not None and new_posts[:len(old_posts) - drop] == old_posts[drop:]:
        delta['posts'] = {'drop': drop, 'add': new_posts[len(old_posts) - drop:]}
    elif not new_posts and not old_posts:
        delta['posts'] = {'drop': 0, 'add': []}
    else:
        delta['posts'] = {'full': new_posts}
    if old.get('edges') != new.get('edges'):
        delta['edges'] = new.get('edges', [])
    return delta


class Board:
    source_label = 'Codex 本地运行记录'

    def __init__(self, sessions_dir, thread_id, since=None, workspace=None):
        self.sessions_dir, self.thread_id, self.workspace = Path(sessions_dir), thread_id, workspace
        self.since = timestamp(since) if since else 0
        self.explicit_since = since
        self.known, self.sessions = {}, {}
        self.condition, self.closed = threading.Condition(), threading.Event()
        self.refresh_lock = threading.RLock()
        self.bus = make_bus(workspace, thread_id) if workspace else None
        self.usage_key = None
        self.usage_counts = {}
        self.revision, self.digest, self.state = 0, '', {}
        self.state_json = '{}'
        self.delta_json = None

    def brief_state(self):
        """Compact snapshot for coordinators: no posts, edges or per-member usage detail."""
        with self.condition:
            state = self.state
        keys = ('id', 'name', 'nickname', 'roleLabel', 'path', 'status', 'employment', 'stageId', 'stageTitle', 'isRoot', 'parentId')
        shared = state.get('sharedBoard') or {}
        return {'version': state.get('version'), 'runId': state.get('runId'), 'since': state.get('since'), 'updatedAt': state.get('updatedAt'),
                'members': [{key: member.get(key) for key in keys} for member in state.get('members', [])],
                'stages': state.get('stages', []), 'totals': state.get('totals', {}),
                'sharedBoard': {'enabled': shared.get('enabled'), 'pending': shared.get('pending'), 'membersFile': shared.get('membersFile'),
                                'bridge': (shared.get('bridge') or {}).get('status')},
                'warnings': state.get('warnings', [])}

    def discover(self):
        for path in self.sessions_dir.glob('*/*/*/*.jsonl'):
            if path not in self.known:
                meta = metadata(path)
                if meta:
                    self.known[path] = meta
        by_id = {meta['id']: meta for meta in self.known.values()}
        root = by_id.get(self.thread_id)
        if not root:
            raise ValueError('找不到指定 Codex chat 的本地运行记录')
        if not self.explicit_since and not self.sessions:
            latest = root['at']
            with root['file'].open(encoding='utf-8') as stream:
                for line in stream:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get('type') == 'event_msg' and event.get('payload', {}).get('type') == 'task_started':
                        latest = event['timestamp']
            self.since = timestamp(latest)
        included = {self.thread_id}
        while True:
            found = {meta['id'] for meta in by_id.values() if meta['parent'] in included}
            if found <= included:
                break
            included.update(found)
        for member_id in included:
            if member_id not in self.sessions:
                self.sessions[member_id] = Session(by_id[member_id], self.since)

    def refresh(self):
        with self.refresh_lock:
            self._refresh()

    def authoritative_counts(self):
        # Log truncation replaces the response dictionary even when its length is unchanged.
        key = tuple((ident, id(s.responses), s.usage_revision, s.member['turns'], s.usage_error)
                    for ident, s in self.sessions.items())
        if key == self.usage_key:
            return self.usage_counts
        responses, owners, counts = {}, {}, {}
        self.incomplete_members = set()
        for ident, session in sorted(self.sessions.items()):
            coverage = session.coverage.status(session.responses)
            if session.usage_error or (session.has_authority and coverage in ('partial', 'snapshot_only')):
                self.incomplete_members.add(ident)
            for rid, entry in session.responses.items():
                try:
                    if accounting.merge_response(responses, rid, entry):
                        owners[rid] = ident
                except ValueError:
                    self.incomplete_members.update((ident, owners[rid]))
        for rid, (values, _) in responses.items():
            member = counts.setdefault(owners[rid], dict(inputTokens=0, cachedInputTokens=0, outputTokens=0, turns=0))
            member['inputTokens'] += values['input']
            member['cachedInputTokens'] += values['cache']
            member['outputTokens'] += values['output']
            member['turns'] += 1
        self.usage_key, self.usage_counts = key, counts
        return counts

    def annotations(self):
        return self.bus.read_dashboard_members() if self.bus else {}

    def host_usage(self):
        """Counters the host recorded itself, keyed by member id; None when the source has none."""
        return None

    def _refresh(self):
        self.discover()
        for session in self.sessions.values():
            session.read()
        # Optional coordinator-written, bounded public briefs; never infer encrypted task text.
        annotations = self.annotations()
        members = []
        active = {self.thread_id}
        for ident, session in self.sessions.items():
            if session.window_activity:
                while ident in self.sessions and ident not in active:
                    active.add(ident)
                    ident = self.sessions[ident].meta['parent']
        counts = self.authoritative_counts()
        host = self.host_usage()
        for ident in active:
            session = self.sessions[ident]
            member = dict(session.member)
            if session.has_authority:
                member.update(counts.get(ident, dict(inputTokens=0, cachedInputTokens=0, outputTokens=0, turns=0)))
            member['usageSource'] = ('incomplete' if ident in self.incomplete_members else 'responses' if session.has_authority
                                     else 'estimate' if member['turns'] else 'no_activity')
            member['path'] = session.meta['path']
            if getattr(session, 'usage_source', None):
                member['usageSource'] = session.usage_source
            if host and ident in host['counts']:
                # What the host recorded is authoritative and replaces any estimate from usage events.
                member.update(host['counts'][ident])
                member['usageSource'] = 'responses'
            members.append(member)
        members.sort(key=lambda member: (not member['isRoot'], member['startedAt'], member['name']))
        stages = assign_stages(members, annotations)
        aliases = {session.meta['path']: session.meta['id'] for session in self.sessions.values()}
        aliases.update({member['id']: member['id'] for member in members})
        posts = []
        for session in self.sessions.values():
            for item in session.posts:
                post = dict(item)
                post['to'] = [aliases.get(target, target) for target in post['to']]
                posts.append(post)
        shared_events = self.bus.events(limit=200) if self.bus else []
        posts.extend(shared_events)
        posts.sort(key=lambda post: (timestamp(post['at']), post['id']))
        edges = {}
        for post in posts:
            for target in post['to']:
                if target not in self.sessions or target == post['from']:
                    continue
                key = (post['from'], target, post['kind'])
                edges[key] = edges.get(key, 0) + 1
        # Session ancestry is authoritative even when the spawn message is encrypted/unavailable.
        for member in members:
            if member['parentId'] in self.sessions and not any(a == member['parentId'] and b == member['id'] for a, b, _ in edges):
                edges[(member['parentId'], member['id'], 'assignment')] = 1
        totals = {key: sum(member[key] for member in members) for key in ('inputTokens', 'cachedInputTokens', 'outputTokens', 'turns')}
        totals['usageEstimated'] = any(m['usageSource'] in ('estimate', 'incomplete') for m in members)
        totals.update(totalTokens=totals['inputTokens'] + totals['outputTokens'],
                      active=sum(member['status'] == 'working' for member in members),
                      waiting=sum(member['status'] == 'waiting' for member in members),
                      completed=sum(member['status'] == 'completed' for member in members), members=len(members))
        totals.update(employed=sum(member['employment'] == 'employed' for member in members),
                      dismissed=sum(member['employment'] == 'dismissed' for member in members))
        bridge = {'status': 'offline', 'mode': 'host-cell', 'message': '唤醒桥离线；提及保存在队列，尚未派发。'}
        if self.bus:
            roster = [{key: member.get(key) for key in ('id', 'name', 'nickname', 'path', 'parentId')} for member in members if member['employment'] == 'employed']
            self.bus.update_roster(roster)
            heartbeat = self.bus.bridge_heartbeat()
            if heartbeat:
                bridge = {**heartbeat, 'message': '会话唤醒桥在线；提及将提交给协调者进行原生派发。'}
        state = dict(version=1, title='Swarm', runId=self.thread_id, workspace=Path(self.workspace or '').name or '本地工作区',
                     since=datetime.fromtimestamp(self.since, timezone.utc).isoformat(), source=self.source_label, readOnly=not bool(self.bus),
                     members=members, stages=stages, posts=posts[-500:], edges=[dict(source=a, target=b, count=count, kind=kind) for (a, b, kind), count in edges.items()],
                     totals=totals, sharedBoard={'enabled': bool(self.bus), 'bridge': bridge, 'pending': len(self.bus.pending_wakes(include_text=False)) if self.bus else 0,
                                               'root': str(self.bus.root) if self.bus else None,
                                               'membersFile': str(self.bus.dashboard_members_file) if self.bus else None},
                     warnings=['原生加密消息仅显示元数据；共享板消息及交接文件对本团队可见。'])
        if host:
            state['usageSource'], state['warnings'] = host['source'], state['warnings'] + host['notes']
        if totals['usageEstimated']:
            state['warnings'].append('部分成员只有快照或响应记录不完整，所示用量含估算或缺项。')
        digest = hashlib.sha256(json.dumps(state, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if digest != self.digest:
            state['updatedAt'] = now()
            with self.condition:
                previous = self.state
                self.revision += 1
                self.state, self.digest = state, digest
                self.state_json = json.dumps({**state, 'revision': self.revision}, ensure_ascii=False)
                # A delta is only worth sending when it is clearly smaller than the full snapshot.
                self.delta_json = None
                if previous and self.revision > 1:
                    candidate = json.dumps(make_delta(previous, state, self.revision - 1, self.revision), ensure_ascii=False)
                    if len(candidate) < 0.8 * len(self.state_json):
                        self.delta_json = candidate
                self.condition.notify_all()

    def watch(self):
        while not self.closed.wait(1.5):
            try:
                self.refresh()
            except (OSError, ValueError):
                # Preserve the last good snapshot during partial writes or filesystem changes.
                pass


STATUS_TEXT = {'working': '正在处理任务', 'waiting': '等待中', 'completed': '当前任务已完成',
               'stopped': '执行已中止', 'error': '运行记录报告错误'}
POST_KINDS = {'message', 'assignment', 'result', 'tool', 'status'}


def same_directory(path):
    return os.path.normcase(os.path.abspath(str(path)))


def plan_owners(workspace):
    """task id -> owner from the coordinator's plan, so a member with several tasks gets all of their usage."""
    try:
        plan = json.loads((Path(workspace) / 'work' / 'swarm' / 'plan.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return {}
    tasks = plan.get('tasks') if isinstance(plan, dict) else None
    if not isinstance(tasks, list):
        return {}
    return {str(task['id']).lower(): str(task['owner']) for task in tasks
            if isinstance(task, dict) and isinstance(task.get('id'), str) and isinstance(task.get('owner'), str)}


class ZCodeUsage:
    """Model-API token counters of one ZCode session tree, read from ZCode's local usage tables.

    The event feed stays authoritative for members; this only attaches their usage, read-only.
    Nothing is read beyond session ancestry, titles and per-request counters: never messages,
    prompts or request bodies. The root of the query carries the workspace test, so no read can
    ever attribute another workspace's session.
    """

    SESSION_USAGE = '''
        WITH RECURSIVE tree(id, parent, title, depth) AS (
            SELECT id, parent_id, title, 0 FROM session
            WHERE id = ? AND (directory = ? COLLATE NOCASE OR path = ? COLLATE NOCASE)
            UNION ALL
            SELECT s.id, s.parent_id, s.title, t.depth + 1 FROM session s JOIN tree t ON s.parent_id = t.id
            WHERE t.depth < 16
        )
        SELECT t.id, t.parent, t.title, COUNT(m.id),
               COALESCE(SUM(m.input_tokens), 0), COALESCE(SUM(m.cache_read_input_tokens), 0),
               COALESCE(SUM(m.output_tokens), 0)
        FROM tree t LEFT JOIN model_usage m
             ON m.session_id = t.id AND m.status = 'completed' AND (m.started_at IS NULL OR m.started_at >= ?)
        GROUP BY t.id'''

    def __init__(self, session_id, workspace, db=None):
        self.session_id, self.workspace, self.db = session_id, workspace, Path(db or ZCODE_DB)
        self.folder = os.path.abspath(str(workspace or ''))
        self.problem = None

    def query(self, sql, params):
        # mode=ro never creates or changes the database ZCode is still writing to.
        connection = sqlite3.connect('file:' + quote(self.db.as_posix(), safe=':/') + '?mode=ro', uri=True, timeout=2)
        try:
            return connection.execute(sql, params).fetchall()
        finally:
            connection.close()

    def check(self):
        """'ok', 'mismatch' (not a session of this workspace) or 'unavailable'; `problem` explains the latter two."""
        try:
            row = self.query('SELECT directory, path FROM session WHERE id = ?', (self.session_id,))[0]
        except IndexError:
            self.problem = 'ZCode 本地记录中没有这个会话'
            return 'mismatch'
        except sqlite3.Error as exc:
            self.problem = f'ZCode 用量库不可用（{type(exc).__name__}）'
            return 'unavailable'
        if not any(same_directory(path) == same_directory(self.workspace) for path in row if path):
            self.problem = '该 ZCode 会话不属于本工作区'
            return 'mismatch'
        return 'ok'

    def read(self, since_ms):
        """(session, parent, title, calls, input, cached, output) for the session and every descendant; empty unless it is one of this workspace."""
        return [(row[0], row[1], row[2], *(int(value) for value in row[3:]))
                for row in self.query(self.SESSION_USAGE, (self.session_id, self.folder, self.folder, since_ms))]


class EventSession(Session):
    """A member fed by the host-neutral event feed instead of a Codex session log."""

    def read(self):
        pass


class EventBoard(Board):
    """Board whose members come from an append-only events.jsonl (references/event-protocol.md).

    Any model or agent host can feed it with scripts/swarm_events.py; no Codex logs are needed.
    """
    source_label = '宿主事件流'

    def __init__(self, events_file, thread_id, since=None, workspace=None, zcode_usage=None, notes=()):
        super().__init__(Path(events_file).parent, thread_id, since, workspace)
        self.events_file = Path(events_file)
        self.event_offset = 0
        self.since = timestamp(since) if since else 0
        self.zcode_usage, self.host_state, self.notes = zcode_usage, None, list(notes)

    def _ensure(self, ident, parent, row, at):
        session = self.sessions.get(ident)
        if session:
            return session
        parent_session = self.sessions.get(parent) if parent else None
        name = str(row.get('name') or ident)[:60]
        if not parent:
            path = '/root'
        else:
            path = str(row.get('path') or ((parent_session.meta['path'] if parent_session else '/root') + '/' + name))[:200]
        meta = {'id': ident, 'parent': parent or None, 'path': path, 'nickname': str(row.get('nickname') or '')[:40],
                'cwd': str(self.workspace or ''), 'at': at, 'file': self.events_file}
        session = EventSession(meta, self.since)
        session.member['name'] = name if parent else 'root'
        self.sessions[ident] = session
        return session

    def discover(self):
        try:
            size = self.events_file.stat().st_size
        except OSError:
            size = 0
        if size < self.event_offset:
            self.sessions.clear()
            self.event_offset = 0
        if self.thread_id not in self.sessions:
            self._ensure(self.thread_id, None, {'name': 'root'}, now())
        try:
            with self.events_file.open('rb') as stream:
                stream.seek(self.event_offset)
                while True:
                    line = stream.readline()
                    if not line or not line.endswith(b'\n'):
                        break
                    self.event_offset = stream.tell()
                    try:
                        self.apply_event(json.loads(line))
                    except (ValueError, TypeError, KeyError, AttributeError):
                        continue
        except OSError:
            pass

    def apply_event(self, row):
        kind, ident = row.get('type'), str(row.get('id') or '')
        if not ident or not isinstance(kind, str):
            return
        at = row.get('ts') if isinstance(row.get('ts'), str) else now()
        if kind == 'member':
            parent = None if ident == self.thread_id else str(row.get('parent') or self.thread_id)
            session = self._ensure(ident, parent, row, at)
            member = session.member
            for key, limit in (('name', 60), ('nickname', 40), ('role', 20), ('model', 80), ('effort', 20)):
                if isinstance(row.get(key), str) and row[key]:
                    member[key] = row[key][:limit]
            if isinstance(row.get('brief'), str):
                member['brief'] = row['brief'][:500]
            session.window_activity = True
            return
        session = self.sessions.get(ident) or self._ensure(ident, None if ident == self.thread_id else self.thread_id, {'name': ident}, at)
        session.window_activity, session.offset = True, self.event_offset
        member, stamp = session.member, {'timestamp': at}
        if kind == 'status' and row.get('status') in STATUS_TEXT:
            member['status'] = row['status']
            member['currentTask'] = str(row.get('task') or STATUS_TEXT[row['status']])[:150]
            member['lastActiveAt'] = at
            session.post(stamp, 'status', member['currentTask'])
        elif kind == 'message':
            targets = [str(item) for item in row['to']] if isinstance(row.get('to'), list) else []
            post_kind = row.get('kind') if row.get('kind') in POST_KINDS else 'message'
            session.post(stamp, post_kind, str(row.get('text') or '')[:5000], targets)
            member['lastActiveAt'] = at
        elif kind == 'usage':
            changed = False
            for key, source in (('inputTokens', 'input'), ('cachedInputTokens', 'cached'), ('outputTokens', 'output'), ('turns', 'turns')):
                if isinstance(row.get(source), int) and row[source] >= 0:
                    member[key] = row[source]
                    changed = True
            if changed:
                # provider = reported by the model API; anything else is an estimate and is flagged on the board
                session.usage_source = 'responses' if row.get('source') == 'provider' else 'estimate'

    def host_usage(self):
        usage = self.zcode_usage
        if usage is None:
            return None
        try:
            rows = usage.read(int(self.since * 1000))
        except sqlite3.Error:
            # Keep the last good counters and say so; the next refresh reads again.
            lagged = 'ZCode 用量记录暂时读不到，所示用量可能滞后。'
            return {**(self.host_state or {'source': 'zcode', 'counts': {}}), 'notes': self.notes + [lagged]}
        aliases = {}
        for ident, session in self.sessions.items():
            for alias in (ident, session.member['name'], session.member['nickname'], session.meta['path'].rsplit('/', 1)[-1]):
                if alias:
                    aliases.setdefault(str(alias).lower(), ident)
        owners = plan_owners(self.workspace)
        parent_of = {row[0]: row[1] for row in rows}
        owner_of = {usage.session_id: self.thread_id}
        for session_id, parent, title, *_ in rows:
            name = TASK_TITLE.match(str(title or ''))
            key = name[1].lower() if name else ''
            member = aliases.get(key) or aliases.get(owners.get(key, '').lower())
            if member:
                owner_of[session_id] = member
        declared = set(owner_of)
        for _ in range(17):
            # A nested subagent belongs to the nearest ancestor that is a member ...
            for session_id, parent in parent_of.items():
                if session_id not in owner_of and parent in owner_of:
                    owner_of[session_id] = owner_of[parent]
        # ... and whatever the coordinator spawned outside the plan is the coordinator's own cost.
        owner_of.update((session_id, self.thread_id) for session_id in parent_of if session_id not in owner_of)
        counts, helpers = {}, [0, 0, 0]
        for session_id, parent, title, calls, input_tokens, cached, output in rows:
            entry = counts.setdefault(owner_of[session_id], dict(inputTokens=0, cachedInputTokens=0, outputTokens=0, turns=0))
            entry['inputTokens'], entry['cachedInputTokens'], entry['outputTokens'], entry['turns'] = (
                entry['inputTokens'] + input_tokens, entry['cachedInputTokens'] + cached,
                entry['outputTokens'] + output, entry['turns'] + calls)
            if calls and session_id not in declared and owner_of[session_id] == self.thread_id:
                helpers[0], helpers[1], helpers[2] = helpers[0] + 1, helpers[1] + calls, helpers[2] + input_tokens + output
        notes = list(self.notes)
        if not rows:
            notes.append('未读取 ZCode 用量：该 ZCode 会话不属于本工作区或没有记录；需要时用 --zcode-session 指定会话。')
        if helpers[0]:
            notes.append(f"协调者派生的 {helpers[0]} 个子会话未对应到成员（{helpers[1]} 次请求，{helpers[2]} token），用量已计入主控。")
        self.host_state = {'source': 'zcode', 'notes': notes,
                           'counts': {ident: value for ident, value in counts.items() if ident in self.sessions}}
        return self.host_state


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, board, asset=ASSET):
        self.board, self.asset = board, Path(asset)
        super().__init__(address, DashboardHandler)


class DashboardHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def trusted(self):
        port = self.server.server_address[1]
        hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        if host not in hosts or (origin and origin != f'http://{host}'):
            self.send_error(403, 'Local same-origin access only')
            return False
        return True

    def send_headers(self, status, kind, size=None):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'self'; object-src 'none'")
        if size is not None:
            self.send_header('Content-Length', str(size))
        self.end_headers()

    def do_GET(self):
        if not self.trusted():
            return
        route = urlsplit(self.path).path
        static_files = {
            '/assets/company.js': ('company.js', 'text/javascript; charset=utf-8'),
            '/assets/office-layout.js': ('office-layout.js', 'text/javascript; charset=utf-8'),
            '/assets/office-styles.js': ('office-styles.js', 'text/javascript; charset=utf-8'),
            '/assets/office-props.js': ('office-props.js', 'text/javascript; charset=utf-8'),
            '/assets/office-actor.js': ('office-actor.js', 'text/javascript; charset=utf-8'),
            '/assets/vendor/three/three.module.js': ('vendor/three/three.module.js', 'text/javascript; charset=utf-8'),
            '/assets/vendor/three/three.core.js': ('vendor/three/three.core.js', 'text/javascript; charset=utf-8'),
            '/assets/vendor/three/addons/controls/OrbitControls.js': ('vendor/three/addons/controls/OrbitControls.js', 'text/javascript; charset=utf-8'),
        }
        if route in static_files:
            name, mime = static_files[route]
            try:
                body = (self.server.asset.parent / name).read_bytes()
            except OSError:
                self.send_error(404, 'Asset is not ready')
                return
            self.send_headers(200, mime, len(body))
            self.wfile.write(body)
        elif route == '/':
            try:
                body = self.server.asset.read_bytes()
            except OSError:
                self.send_error(503, 'Dashboard asset is not ready')
                return
            self.send_headers(200, 'text/html; charset=utf-8', len(body))
            self.wfile.write(body)
        elif route == '/api/state':
            if parse_qs(urlsplit(self.path).query).get('brief') == ['1']:
                body = json.dumps(self.server.board.brief_state(), ensure_ascii=False).encode()
            else:
                with self.server.board.condition:
                    body = self.server.board.state_json.encode()
            self.send_headers(200, 'application/json; charset=utf-8', len(body))
            self.wfile.write(body)
        elif route.startswith('/api/board/file/'):
            match = re.fullmatch(r'/api/board/file/([a-f0-9-]{36})/(note|\d{1,2})', route)
            if not match or not self.server.board.bus:
                self.send_error(404)
                return
            ident, part = match.groups()
            try:
                body = self.server.board.bus.read_handoff_file(ident, None if part == 'note' else int(part))
            except (TypeError, KeyError, IndexError, OSError, ValueError):
                self.send_error(404)
                return
            self.send_headers(200, 'text/plain; charset=utf-8' if part == 'note' else 'application/octet-stream', len(body))
            self.wfile.write(body)
        elif route == '/api/events':
            self.send_headers(200, 'text/event-stream; charset=utf-8')
            self.close_connection = True
            last = -1
            try:
                while not self.server.board.closed.is_set():
                    event = 'state'
                    with self.server.board.condition:
                        board = self.server.board
                        if last == board.revision:
                            board.condition.wait(timeout=10)
                        if last != board.revision:
                            # Only the immediately following revision can use the delta; anyone behind gets the full state.
                            if last == board.revision - 1 and board.delta_json:
                                event, data = 'delta', board.delta_json
                            else:
                                data = board.state_json
                            last = board.revision
                        else:
                            data = None
                    self.wfile.write((f'event: {event}\ndata: {data}\n\n' if data is not None else ': heartbeat\n\n').encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        elif route == '/favicon.ico':
            self.send_headers(204, 'image/x-icon', 0)
        else:
            self.send_error(404)

    def do_POST(self):
        if urlsplit(self.path).path != '/api/board/messages':
            self.send_error(405, 'Only shared-board messages can be submitted')
            return
        if not self.trusted():
            return
        if self.headers.get('Origin') != 'http://' + self.headers.get('Host', '') or self.headers.get('Content-Type', '').split(';')[0] != 'application/json' or self.headers.get('X-Swarm-Request') != '1':
            self.send_error(403, 'Same-origin JSON submission required')
            return
        if not self.server.board.bus:
            self.send_error(503, 'Shared board is not enabled')
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 40000:
                raise ValueError('message body is too large or empty')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or set(data) - {'text', 'mentions', 'attachments', 'clientId'}:
                raise ValueError('invalid message fields')
            with self.server.board.condition:
                roster = [member for member in self.server.board.state['members'] if member.get('employment') != 'dismissed']
            event = self.server.board.bus.publish('human', data.get('text', ''), data.get('mentions', []), data.get('attachments', []), roster, data.get('clientId'))
            self.server.board.refresh()
            body = json.dumps({'event': event, 'wake': 'queued' if event['to'] else 'not-requested'}, ensure_ascii=False).encode()
            self.send_headers(201, 'application/json; charset=utf-8', len(body))
            self.wfile.write(body)
        except (ValueError, TypeError, OSError) as exc:
            body = json.dumps({'error': str(exc)}, ensure_ascii=False).encode()
            self.send_headers(400, 'application/json; charset=utf-8', len(body))
            self.wfile.write(body)

    def do_PUT(self):
        self.send_error(405, 'Unsupported operation')

    do_DELETE = do_PATCH = do_PUT


def dashboard_receipt(runtime_file, thread_id, since=None, ui_version=None):
    """Check the recorded service and return a link without exposing board contents."""
    runtime = json.loads(Path(runtime_file).read_text(encoding='utf-8'))
    if not isinstance(runtime, dict) or runtime.get('threadId') != thread_id:
        raise ValueError('看板运行记录与目标会话不匹配')
    address = runtime.get('url')
    url = urlsplit(address if isinstance(address, str) else '')
    port = url.port
    if (url.scheme != 'http' or not port or url.netloc != f'127.0.0.1:{port}'
            or url.path not in ('', '/') or url.query or url.fragment):
        raise ValueError('看板地址必须是本机 HTTP 根地址')
    window = runtime.get('since')
    if not isinstance(window, str):
        raise ValueError('看板运行记录缺少时间范围')
    if since is not None:
        expected = datetime.fromisoformat(since.replace('Z', '+00:00')).timestamp()
        if datetime.fromisoformat(window).timestamp() != expected:
            raise ValueError('看板运行记录与目标时间范围不匹配')

    connection = HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        connection.request('GET', '/api/state?brief=1')
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f'看板状态接口返回 HTTP {response.status}')
        state = json.load(response)
        if not isinstance(state, dict) or state.get('runId') != thread_id or state.get('since') != window:
            raise ValueError('运行中的看板与记录的会话或时间范围不匹配')
        members, stages = state.get('members'), state.get('stages')
        if (not isinstance(members, list) or not isinstance(stages, list)
                or not any(isinstance(member, dict) and member.get('isRoot') and member.get('id') == thread_id
                           for member in members)):
            raise ValueError('看板主会话状态尚未就绪')
        connection.request('GET', '/')
        response = connection.getresponse()
        if response.status != 200 or response.getheader('Content-Type', '').split(';')[0] != 'text/html':
            raise ValueError(f'看板页面不可用（HTTP {response.status}）')
        version = UI_VERSION.search(response.read())
        served_version = version[1].decode('ascii') if version else None
        if ui_version is not None and served_version != ui_version:
            raise ValueError(f'看板界面版本为 {served_version or "未知"}，目标版本为 {ui_version}')
    finally:
        connection.close()
    address = f'http://127.0.0.1:{port}/'
    return {'url': address, 'threadId': thread_id, 'since': window,
            'members': len(members), 'stages': len(stages), 'uiVersion': served_version,
            'link': f'[查看 Swarm 工作流看板]({address})'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['serve', 'ready'])
    parser.add_argument('--workspace', default=str(Path.cwd()))
    parser.add_argument('--source', choices=['codex', 'events'], default='codex',
                        help='codex: read Codex session logs; events: read the host-neutral events.jsonl')
    parser.add_argument('--events-file', help='events source: path of events.jsonl (default <workspace>/work/swarm/events.jsonl)')
    parser.add_argument('--zcode-session', help='events source: ZCode session whose recorded usage fills the token counters '
                        '(default: $ZCODE_SESSION_ID when it was opened in this workspace)')
    parser.add_argument('--usage', choices=['zcode', 'events'], default='zcode',
                        help='events source: zcode reads token counters from that ZCode session and trusts usage events '
                             'only for members it does not cover; events trusts usage events alone')
    parser.add_argument('--sessions-dir', default=str(Path.home() / '.codex/sessions'))
    parser.add_argument('--thread-id')
    parser.add_argument('--since', help='ISO timestamp; default: most recent root task start at launch')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--runtime-file', help='Runtime receipt path written by serve and read by ready')
    parser.add_argument('--ui-version', help='Expected page version when checking ready')
    args = parser.parse_args()
    if args.command == 'ready':
        if not args.runtime_file or not args.thread_id:
            parser.error('ready 需要 --runtime-file 和 --thread-id')
        try:
            receipt = dashboard_receipt(args.runtime_file, args.thread_id, args.since, args.ui_version)
        except (OSError, ValueError, HTTPException) as error:
            parser.error(str(error))
        print(json.dumps(receipt, ensure_ascii=False))
        return
    if args.source == 'events':
        args.thread_id = args.thread_id or 'root'
        events_file = Path(args.events_file) if args.events_file else Path(args.workspace) / 'work/swarm/events.jsonl'
        usage, notes = None, []
        if args.usage == 'zcode':
            session_id = args.zcode_session or os.environ.get('ZCODE_SESSION_ID')
            if session_id:
                usage = ZCodeUsage(session_id, args.workspace)
                verdict = usage.check()
                if args.zcode_session and verdict != 'ok':
                    parser.error(usage.problem + '；请核对 --zcode-session')
                if verdict == 'mismatch':
                    # Not this workspace's session: usage events stay the only source, and the board says why.
                    notes, usage = ['未读取 ZCode 用量：' + usage.problem + '；需要时用 --zcode-session 指定会话。'], None
                # 'unavailable' keeps the binding and reads again on every refresh until the records open.
        board = EventBoard(events_file, args.thread_id, args.since, args.workspace, usage, notes)
    else:
        if not args.thread_id:
            candidates = [metadata(path) for path in Path(args.sessions_dir).glob('*/*/*/*.jsonl')]
            candidates = [meta for meta in candidates if meta and not meta['parent'] and meta['cwd'] and Path(meta['cwd']).resolve() == Path(args.workspace).resolve()]
            if not candidates:
                parser.error('本工作区未找到主 chat；请明确提供 --thread-id')
            args.thread_id = max(candidates, key=lambda meta: meta['file'].stat().st_mtime)['id']
        board = Board(args.sessions_dir, args.thread_id, args.since, args.workspace)
    board.refresh()
    server = DashboardServer(('127.0.0.1', args.port), board)
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    runtime = dict(url=url, threadId=args.thread_id, since=board.state['since'], readOnly=board.state['readOnly'])
    if args.runtime_file:
        runtime_path = Path(args.runtime_file)
        runtime_path.parent.mkdir(parents=True, exist_ok=True)
        runtime_path.write_text(json.dumps(runtime, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(runtime, ensure_ascii=False), flush=True)
    threading.Thread(target=board.watch, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        board.closed.set()
        with board.condition:
            board.condition.notify_all()
        server.server_close()


if __name__ == '__main__':
    main()
