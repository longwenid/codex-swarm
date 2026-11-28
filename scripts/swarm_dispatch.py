#!/usr/bin/env python3
"""Mechanical queue/heartbeat helper for an explicitly running host-tool bridge."""
import argparse
import json
import time
from pathlib import Path
from swarm_bus import Bus, now

MAX_ATTEMPTS = 3


def read(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def stamp(value):
    from datetime import datetime
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, AttributeError, TypeError, OverflowError):
        return 0


def eligible(notice, tick):
    if notice is None:
        return True
    attempts = notice.get('attempts', 1)
    return (notice.get('status') == 'error' and 0 < attempts < MAX_ATTEMPTS
            and tick >= stamp(notice.get('at')) + 2 ** attempts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--thread-id', required=True)
    parser.add_argument('--owner', required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    wait = commands.add_parser('wait')
    wait.add_argument('--timeout', type=float, default=4)
    for name in ('check', 'reserve'):
        check = commands.add_parser(name, help='Recheck at most eight jobs before root notification')
        check.add_argument('--jobs', required=True, help='JSON list of eventId/targetId pairs from wait')
    retry = commands.add_parser('retry-notice', help='Restore a queued notification after verifying no dispatch is in flight')
    retry.add_argument('--event', required=True)
    retry.add_argument('--target', required=True)
    mark = commands.add_parser('mark')
    mark.add_argument('--event', required=True)
    mark.add_argument('--target', required=True)
    mark.add_argument('--status', choices=['accepted', 'unknown', 'error'], required=True)
    mark.add_argument('--error', default='')
    mark.add_argument('--reserved', action='store_true', help='Finish this owner’s durable send reservation')
    commands.add_parser('stop')
    args = parser.parse_args()
    bus = Bus(args.workspace, args.thread_id)
    bridge_path, notices = bus.root / 'bridge.json', bus.root / 'notifications.json'
    if args.command in ('mark', 'retry-notice'):
        with bus._lock():
            lease = read(bridge_path)
            age = time.time() - stamp(lease.get('at', ''))
            live = lease.get('threadId') == args.thread_id and lease.get('status') == 'online' and 0 <= age < 15
            try:
                event = bus._load(args.event)
            except (OSError, ValueError):
                event = None
            if not event or args.target not in event.get('to', []):
                raise SystemExit('Notification target is not a real recipient')
            state = read(notices)
            key = args.event + ':' + args.target
            previous = state.get(key, {})
            if args.command == 'retry-notice':
                if event['delivery'][args.target]['status'] != 'queued':
                    raise SystemExit('Only queued delivery can be retried')
                if live and previous.get('status') == 'sending' and previous.get('owner') == lease.get('owner'):
                    raise SystemExit('A live bridge still owns this notification')
                state.pop(key, None)
                bus._atomic(notices, state)
                print(json.dumps({'restored': True}))
                return
            if args.reserved:
                # Host calls can outlast the heartbeat. Record only the attempt
                # this owner actually reserved, even if another bridge took over.
                if previous.get('status') != 'sending' or previous.get('owner') != args.owner:
                    raise SystemExit('Send reservation no longer belongs to this owner')
            elif lease.get('owner') != args.owner or not live:
                raise SystemExit('Only the current live bridge owner can record notifications')
            elif previous.get('status') == 'sending' and previous.get('owner') != args.owner:
                raise SystemExit('Another bridge owns the send reservation')
            attempts = previous.get('attempts', int(bool(previous)))
            if previous.get('status') != 'sending':
                attempts += 1  # supports bridges that predate reserve
            state[key] = dict(status=args.status, at=now(), attempts=attempts, error=args.error[:1000])
            bus._atomic(notices, state)
        print(json.dumps({'recorded': True, 'status': args.status}))
        return
    if args.command == 'stop':
        with bus._lock():
            state = read(bridge_path)
            if state.get('owner') == args.owner:
                bus._atomic(bridge_path, dict(status='offline', at=now(), threadId=args.thread_id, owner=args.owner))
        print(json.dumps({'stopped': True}))
        return
    if args.command in ('check', 'reserve'):
        jobs = json.loads(args.jobs)
        if not isinstance(jobs, list) or len(jobs) > 8 or any(
                not isinstance(j, dict) or not isinstance(j.get('eventId'), str) or
                not isinstance(j.get('targetId'), str) for j in jobs):
            raise SystemExit('Expected at most eight real event/target pairs')
        wanted = {(j['eventId'], j['targetId']) for j in jobs}
    else:
        wanted = None
    event_ids = {ident for ident, _ in wanted} if wanted is not None else None
    deadline = time.monotonic() + (min(10, max(0, args.timeout)) if args.command == 'wait' else 0)
    # Explicit native claims are excluded by the real queue read, even across
    # helper restarts. The existing grace remains only for unclaimed legacy posts.
    first_seen = {}
    while True:
        with bus._lock():
            previous = read(bridge_path)
            if previous.get('status') == 'online' and (previous.get('owner') != args.owner or previous.get('threadId') != args.thread_id) and 0 <= time.time() - stamp(previous.get('at', '')) < 12:
                print(json.dumps({'owned': False, 'pending': [], 'reason': 'Another host bridge is active'}))
                return
            bus._atomic(bridge_path, dict(status='online', at=now(), threadId=args.thread_id, owner=args.owner,
                                         mode='host-cell', coalesceSeconds=6, lifecycle='valid only while host cell and tool context remain active'))
            sent = read(notices)
        pending = [item for item in bus.pending_wakes(include_claimed=False, include_text=False, event_ids=event_ids)
                   if eligible(sent.get(item['eventId'] + ':' + item['targetId']), time.time())]
        tick = time.monotonic()
        if wanted is not None:
            pending = [p for p in pending if (p['eventId'], p['targetId']) in wanted]
            if args.command == 'reserve':
                with bus._lock():
                    if read(bridge_path).get('owner') != args.owner:
                        print(json.dumps({'owned': False, 'pending': []}))
                        return
                    sent = read(notices)
                    reserved = []
                    for job in pending:
                        key = job['eventId'] + ':' + job['targetId']
                        old = sent.get(key)
                        row = bus._load(job['eventId'])
                        target = job['targetId']
                        if (eligible(old, time.time()) and row['delivery'][target]['status'] == 'queued'
                                and not bus.native_claim_active(row, target)):
                            sent[key] = dict(status='sending', owner=args.owner, at=now(),
                                             attempts=1 + (old.get('attempts', 1) if old else 0))
                            reserved.append(job)
                    if reserved:
                        bus._atomic(notices, sent)
                    pending = reserved
            print(json.dumps({'owned': True, 'pending': pending[:8]}, ensure_ascii=False, separators=(',', ':')))
            return
        for item in pending:
            first_seen.setdefault((item['eventId'], item['targetId']), tick)
        if pending and first_seen and tick - min(first_seen.values()) >= 6:
            # A second real queue/status read excludes native dispatch/receipt
            # acknowledgements made while the batch was being collected.
            keys = {(p['eventId'], p['targetId']) for p in pending}
            sent = read(notices)
            current = [p for p in bus.pending_wakes(include_claimed=False, include_text=False) if (p['eventId'], p['targetId']) in keys
                       and eligible(sent.get(p['eventId'] + ':' + p['targetId']), time.time())]
            if current:
                print(json.dumps({'owned': True, 'pending': current[:8]}, ensure_ascii=False, separators=(',', ':')))
                return
        # Never extend this invocation beyond the first batch's six-second grace.
        # Include the currently queued batch; continuous new jobs cannot postpone it.
        grace_end = min(first_seen.values()) + 6 if first_seen else deadline
        end = grace_end if first_seen else deadline
        if tick >= end:
            print(json.dumps({'owned': True, 'pending': []}, separators=(',', ':')))
            return
        time.sleep(min(.5, max(0, end - time.monotonic())))


if __name__ == '__main__':
    main()
