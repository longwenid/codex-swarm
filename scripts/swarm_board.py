#!/usr/bin/env python3
"""Loopback Swarm dashboard: read-only telemetry plus an isolated handoff board."""
import argparse
import importlib.util
import hashlib
import json
import re
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ASSET = Path(__file__).resolve().parents[1] / 'assets' / 'board.html'
COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')


def make_bus(workspace, thread_id):
    spec = importlib.util.spec_from_file_location('swarm_shared_board', Path(__file__).with_name('swarm_bus.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Bus(workspace, thread_id)


def now():
    return datetime.now(timezone.utc).isoformat()


def timestamp(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError):
        return 0


def metadata(path):
    try:
        with path.open() as stream:
            row = json.loads(stream.readline())
        if row.get('type') != 'session_meta':
            return None
        meta = row['payload']
        source = meta.get('source', {})
        spawn = source.get('subagent', {}).get('thread_spawn', {}) if isinstance(source, dict) else {}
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
        if outer == 'event_msg' and kind == 'token_count':
            info = payload.get('info') or {}
            total = info.get('total_token_usage')
            if not isinstance(total, dict):
                return
            total = {key: int(total.get(key, 0)) for key in COUNTERS}
            if not in_scope:
                self.baseline = total
            elif total != self.latest:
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


class Board:
    def __init__(self, sessions_dir, thread_id, since=None, workspace=None):
        self.sessions_dir, self.thread_id, self.workspace = Path(sessions_dir), thread_id, workspace
        self.since = timestamp(since) if since else 0
        self.explicit_since = since
        self.known, self.sessions = {}, {}
        self.condition, self.closed = threading.Condition(), threading.Event()
        self.refresh_lock = threading.RLock()
        self.bus = make_bus(workspace, thread_id) if workspace else None
        self.revision, self.digest, self.state = 0, '', {}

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
            with root['file'].open() as stream:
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
            found = {meta['id'] for meta in by_id.values() if meta['parent'] in included and timestamp(meta['at']) >= self.since}
            if found <= included:
                break
            included.update(found)
        for member_id in included:
            if member_id not in self.sessions:
                self.sessions[member_id] = Session(by_id[member_id], self.since)

    def refresh(self):
        with self.refresh_lock:
            self._refresh()

    def _refresh(self):
        self.discover()
        for session in self.sessions.values():
            session.read()
        # Optional coordinator-written, bounded public briefs; never infer encrypted task text.
        annotations = {}
        if self.workspace:
            try:
                loaded = json.loads((Path(self.workspace) / 'work/swarm/dashboard-members.json').read_text())
                if isinstance(loaded, dict) and loaded.get('threadId') == self.thread_id:
                    annotations = loaded
            except (OSError, ValueError, AttributeError):
                pass
        members = []
        for session in self.sessions.values():
            member = dict(session.member)
            member['path'] = session.meta['path']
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
        totals.update(totalTokens=totals['inputTokens'] + totals['outputTokens'],
                      active=sum(member['status'] == 'working' for member in members),
                      waiting=sum(member['status'] == 'waiting' for member in members),
                      completed=sum(member['status'] == 'completed' for member in members), members=len(members))
        totals.update(employed=sum(member['employment'] == 'employed' for member in members),
                      dismissed=sum(member['employment'] == 'dismissed' for member in members))
        bridge = {'status': 'offline', 'mode': 'host-cell', 'message': '唤醒桥离线；提及保存在队列，尚未派发。'}
        if self.bus:
            roster_path = self.bus.root / 'roster.json'
            roster = [{key: member.get(key) for key in ('id', 'name', 'nickname', 'path', 'parentId')} for member in members if member['employment'] == 'employed']
            roster_body = json.dumps(roster, ensure_ascii=False, sort_keys=True)
            if not roster_path.exists() or roster_path.read_text() != roster_body:
                temporary = roster_path.with_suffix('.tmp')
                temporary.write_text(roster_body)
                temporary.replace(roster_path)
            try:
                heartbeat = json.loads((self.bus.root / 'bridge.json').read_text())
                if heartbeat.get('threadId') == self.thread_id and heartbeat.get('status') == 'online' and time.time() - timestamp(heartbeat.get('at', '')) < 15:
                    bridge = {**heartbeat, 'status': 'online', 'message': '会话唤醒桥在线；提及将提交给协调者进行原生派发。'}
            except (OSError, ValueError, AttributeError):
                pass
        state = dict(version=1, title='Swarm', runId=self.thread_id, workspace=Path(self.workspace or '').name or '本地工作区',
                     since=datetime.fromtimestamp(self.since, timezone.utc).isoformat(), source='Codex 本地运行记录', readOnly=not bool(self.bus),
                     members=members, stages=stages, posts=posts[-500:], edges=[dict(source=a, target=b, count=count, kind=kind) for (a, b, kind), count in edges.items()],
                     totals=totals, sharedBoard={'enabled': bool(self.bus), 'bridge': bridge, 'pending': len(self.bus.pending_wakes()) if self.bus else 0,
                                               'root': str(self.bus.root) if self.bus else None},
                     warnings=['原生加密消息仅显示元数据；共享板消息及交接文件对本团队可见。'])
        digest = hashlib.sha256(json.dumps(state, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if digest != self.digest:
            state['updatedAt'] = now()
            with self.condition:
                self.state, self.digest = state, digest
                self.revision += 1
                self.condition.notify_all()

    def watch(self):
        while not self.closed.wait(1.5):
            try:
                self.refresh()
            except (OSError, ValueError):
                # Preserve the last good snapshot during partial writes or filesystem changes.
                pass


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
            with self.server.board.condition:
                body = json.dumps(self.server.board.state, ensure_ascii=False).encode()
            self.send_headers(200, 'application/json; charset=utf-8', len(body))
            self.wfile.write(body)
        elif route.startswith('/api/board/file/'):
            match = re.fullmatch(r'/api/board/file/([a-f0-9-]{36})/(note|\d{1,2})', route)
            if not match or not self.server.board.bus:
                self.send_error(404)
                return
            event = next((item for item in self.server.board.bus.events(limit=2000) if item['id'] == match[1]), None)
            try:
                file = Path(event['submissionPath'] if match[2] == 'note' else event['attachments'][int(match[2])]['path'])
                if not file.resolve().is_relative_to(self.server.board.bus.root / 'artifacts' / match[1]) or file.is_symlink():
                    raise ValueError('invalid handoff file')
                body = file.read_bytes()
            except (TypeError, KeyError, IndexError, OSError, ValueError):
                self.send_error(404)
                return
            self.send_headers(200, 'text/plain; charset=utf-8' if match[2] == 'note' else 'application/octet-stream', len(body))
            self.wfile.write(body)
        elif route == '/api/events':
            self.send_headers(200, 'text/event-stream; charset=utf-8')
            self.close_connection = True
            last = -1
            try:
                while not self.server.board.closed.is_set():
                    with self.server.board.condition:
                        if last == self.server.board.revision:
                            self.server.board.condition.wait(timeout=10)
                        if last != self.server.board.revision:
                            data = json.dumps(self.server.board.state, ensure_ascii=False)
                            last = self.server.board.revision
                        else:
                            data = None
                    self.wfile.write((f'event: state\ndata: {data}\n\n' if data is not None else ': heartbeat\n\n').encode())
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['serve'])
    parser.add_argument('--workspace', default=str(Path.cwd()))
    parser.add_argument('--sessions-dir', default=str(Path.home() / '.codex/sessions'))
    parser.add_argument('--thread-id')
    parser.add_argument('--since', help='ISO timestamp; default: most recent root task start at launch')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--runtime-file', help='Optional path for the URL/PID metadata')
    args = parser.parse_args()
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
        runtime_path.write_text(json.dumps(runtime, ensure_ascii=False, indent=2))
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
