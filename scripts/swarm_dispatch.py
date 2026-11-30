#!/usr/bin/env python3
"""Mechanical queue/heartbeat helper for an explicitly running host-tool bridge."""
import argparse
import json
import time
from swarm_bus import BRIDGE_COALESCE_SECONDS, BRIDGE_NOTICE_RESULTS, Bus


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
    mark.add_argument('--status', choices=BRIDGE_NOTICE_RESULTS, required=True)
    mark.add_argument('--error', default='')
    mark.add_argument('--reserved', action='store_true', help='Finish this owner’s durable send reservation')
    commands.add_parser('stop')
    args = parser.parse_args()
    bus = Bus(args.workspace, args.thread_id)
    if args.command in ('mark', 'retry-notice'):
        try:
            if args.command == 'retry-notice':
                bus.retry_notice(args.event, args.target)
                print(json.dumps({'restored': True}))
            else:
                bus.record_notice(args.owner, args.event, args.target, args.status, args.error,
                                  reserved=args.reserved)
                print(json.dumps({'recorded': True, 'status': args.status}))
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        return
    if args.command == 'stop':
        bus.stop_bridge(args.owner)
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
    deadline = time.monotonic() + (min(10, max(0, args.timeout)) if args.command == 'wait' else 0)
    # Explicit native claims are excluded by the real queue read, even across
    # helper restarts. The existing grace remains only for unclaimed legacy posts.
    first_seen = {}
    while True:
        pending = bus.poll_bridge_wakes(args.owner, wanted)
        if pending is None:
            print(json.dumps({'owned': False, 'pending': [], 'reason': 'Another host bridge is active'}))
            return
        tick = time.monotonic()
        if wanted is not None:
            if args.command == 'reserve':
                pending = bus.reserve_bridge_wakes(args.owner, pending)
                if pending is None:
                    print(json.dumps({'owned': False, 'pending': []}))
                    return
            print(json.dumps({'owned': True, 'pending': pending[:8]}, ensure_ascii=False, separators=(',', ':')))
            return
        for item in pending:
            first_seen.setdefault((item['eventId'], item['targetId']), tick)
        if pending and first_seen and tick - min(first_seen.values()) >= BRIDGE_COALESCE_SECONDS:
            # A second real queue/status read excludes native dispatch/receipt
            # acknowledgements made while the batch was being collected.
            keys = {(p['eventId'], p['targetId']) for p in pending}
            current = bus.recheck_bridge_wakes(keys)
            if current:
                print(json.dumps({'owned': True, 'pending': current[:8]}, ensure_ascii=False, separators=(',', ':')))
                return
        # Never extend this invocation beyond the first batch's six-second grace.
        # Include the currently queued batch; continuous new jobs cannot postpone it.
        end = min(first_seen.values()) + BRIDGE_COALESCE_SECONDS if first_seen else deadline
        if tick >= end:
            print(json.dumps({'owned': True, 'pending': []}, separators=(',', ':')))
            return
        time.sleep(min(.5, max(0, end - time.monotonic())))


if __name__ == '__main__':
    main()
