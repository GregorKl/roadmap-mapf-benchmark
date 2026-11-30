#!/usr/bin/env python3
"""Check a contributed MAPF run against its scenario and roadmap.

Only stdlib dependencies. Structural errors affect the exit status. Optional
geometric proximity sampling produces non-blocking warnings, never a formal
collision-freedom certificate.
"""
import argparse
import bisect
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EPS = 1e-8


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def nonneg(x):
    return number(x) and x >= 0


def integer(x):
    return isinstance(x, int) and not isinstance(x, bool)


def load_json(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


class Audit:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def edge_endpoint(edge, sign, end):
    """Endpoint node of a signed road at loc=0 or loc=1."""
    if sign > 0:
        return edge['to'] if end else edge['from']
    return edge['from'] if end else edge['to']


def same_road_pose(a_road, a_loc, b_road, b_loc, edges):
    """Equivalent initial positions may select different outgoing road IDs.

    Vertex starts (including virtual/SL connections) are identified by their
    node rather than by the particular outgoing road chosen by a solver.
    Interior positions must still match the same physical road and fraction.
    """
    if a_road == b_road and abs(a_loc - b_loc) <= 1e-5:
        return True
    if abs(a_road) not in edges or abs(b_road) not in edges:
        return False
    if min(abs(a_loc), abs(a_loc - 1)) > 1e-5:
        return False
    if min(abs(b_loc), abs(b_loc - 1)) > 1e-5:
        return False
    anode = edge_endpoint(edges[abs(a_road)], a_road, int(a_loc >= 0.5))
    bnode = edge_endpoint(edges[abs(b_road)], b_road, int(b_loc >= 0.5))
    return anode == bnode


def plan_visits_node(plan, node, edges):
    """Batch goals may be reached before a final virtual safe-location tail."""
    sr, sl = plan.get('startRoad'), plan.get('startLoc')
    if isinstance(sr, int) and sr and abs(sr) in edges and number(sl):
        if abs(sl) <= 1e-5 and edge_endpoint(edges[abs(sr)], sr, 0) == node:
            return True
        if abs(sl - 1) <= 1e-5 and edge_endpoint(edges[abs(sr)], sr, 1) == node:
            return True
    for row in plan.get('timePlan', []):
        if not isinstance(row,list) or len(row) != 3:
            continue
        _, rid, loc = row
        if isinstance(rid,int) and rid and abs(rid) in edges and number(loc):
            if abs(loc-1) <= 1e-5 and edge_endpoint(edges[abs(rid)], rid, 1) == node:
                return True
            if abs(loc) <= 1e-5 and edge_endpoint(edges[abs(rid)], rid, 0) == node:
                return True
    return False


def geo_position(edge, signed_road, fraction):
    """Position on piecewise straight/arc map shapes, in metres."""
    fraction = fraction if signed_road > 0 else 1 - fraction
    parts = []
    for s in edge.get('shape', []):
        if not isinstance(s, list) or not s:
            return None
        if s[0] == 'L' and len(s) >= 5 and all(number(a) for a in s[1:5]):
            length = math.hypot(s[3] - s[1], s[4] - s[2])
        elif s[0] == 'A' and len(s) >= 6 and all(number(a) for a in s[1:6]):
            length = abs(s[3] * math.radians(s[5]))
        else:
            return None
        if length > EPS:
            parts.append((length, s))
    total = sum(a for a, _ in parts)
    if not total:
        return None
    distance = max(0, min(1, fraction)) * total
    traveled = 0
    for i, (length, s) in enumerate(parts):
        if distance <= traveled + length + EPS or i == len(parts) - 1:
            ratio = max(0, min(1, (distance - traveled) / length))
            if s[0] == 'L':
                return (s[1] + (s[3] - s[1]) * ratio,
                        s[2] + (s[4] - s[2]) * ratio)
            angle = math.radians(s[4] + s[5] * ratio)
            return (s[1] + s[3] * math.cos(angle),
                    s[2] + s[3] * math.sin(angle))
        traveled += length
    return None


def pose_at(plan, t, edges):
    """Sample one uninterrupted plan; roads change at row boundaries."""
    rows = plan['timePlan']
    if t <= plan['startTime'] or not rows:
        road, loc = plan['startRoad'], plan['startLoc']
    else:
        times = [row[0] for row in rows]
        idx = bisect.bisect_left(times, t)
        if idx >= len(rows):
            road, loc = rows[-1][1], rows[-1][2]
        else:
            target = rows[idx]
            if idx == 0:
                prev_t = plan['startTime']
                prev_road = plan['startRoad']
                prev_loc = plan['startLoc']
            else:
                prev_t, prev_road, prev_loc = rows[idx - 1]
            f = 1 if target[0] - prev_t < EPS else max(0, min(1, (t - prev_t) / (target[0] - prev_t)))
            road = target[1]
            startloc = prev_loc if target[1] == prev_road else 0.0
            loc = startloc + (target[2] - startloc) * f
    edge = edges.get(abs(road))
    return geo_position(edge, road, loc) if edge else None


def check_close_approaches(audit, plans, edges, duration, step, clearance):
    by_agent = defaultdict(list)
    for p in plans:
        by_agent[p['agent']].append(p)
    multiple = [a for a, pl in by_agent.items() if len(pl) != 1]
    if multiple:
        audit.warn('Proximity sampling skipped: multiple plans per agent (e.g. task/recovery history); '
                   'the checker does not infer execution precedence')
        return
    if not duration or duration <= 0:
        audit.warn('Proximity sampling skipped: no positive observation horizon')
        return
    if duration / step > 50000:
        audit.warn('Proximity sampling skipped: more than 50,000 time steps; increase --step')
        return
    conflicts = {}
    n = int(math.ceil(duration / step))
    for k in range(n + 1):
        t = min(duration, k * step)
        poses = [(a, pose_at(p[0], t, edges)) for a, p in by_agent.items()]
        for i, (a, pa) in enumerate(poses):
            if pa is None:
                continue
            for b, pb in poses[i + 1:]:
                if pb is None:
                    continue
                d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                if d < clearance:
                    pair = (min(a, b), max(a, b))
                    if pair not in conflicts or d < conflicts[pair][1]:
                        conflicts[pair] = (t, d)
    if conflicts:
        for (a, b), (t, d) in sorted(conflicts.items())[:20]:
            audit.warn(f'POSSIBLE proximity: agents {a}/{b}, t={t:.2f}s, distance={d:.3f}m '
                       f'(< {clearance:g}m). Inspect with method-specific collision rules')
        if len(conflicts) > 20:
            audit.warn(f'... and {len(conflicts) - 20} further agent pairs')
    else:
        audit.info.append(f'No sampled centre-to-centre approaches below {clearance:g}m '
                          f'({n+1} samples, step <= {step:g}s). This is NOT a collision-free proof')


def validate(run, scenario, roadmap, audit, catalog_entry=None, geometric=False,
             step=0.1, clearance=0.05):
    if not isinstance(run, dict) or not isinstance(scenario, dict) or not isinstance(roadmap, dict):
        audit.error('Run, scenario and roadmap must be JSON objects')
        return
    md = run.get('metadata')
    if not isinstance(md, dict):
        audit.error('run.metadata must be an object')
        md = {}
    if not isinstance(run.get('formatVersion'), str):
        audit.error('run.formatVersion must be a string')
    plans = run.get('plans')
    if not isinstance(plans, list):
        audit.error('run.plans must be a list')
        plans = []
    sid = scenario.get('id')
    if not sid or not isinstance(sid, str):
        audit.error('scenario.id must be a nonempty string')
    if sid and md.get('scenarioId') != sid:
        audit.error(f'run.metadata.scenarioId={md.get("scenarioId")!r} differs from scenario.id={sid!r}')
    if catalog_entry:
        if catalog_entry.get('scenarioId') != sid:
            audit.error('catalog entry scenarioId differs from scenario.id')
        if catalog_entry.get('id') is None:
            audit.error('catalog entry id missing')
        if scenario.get('mapId') and catalog_entry.get('mapId') != scenario['mapId']:
            audit.warn('catalog mapId differs from scenario mapId; confirm a deliberate map conversion')
    if scenario.get('mapId') and md.get('mapId') and md['mapId'] != scenario['mapId']:
        audit.warn('run.metadata.mapId differs from scenario.mapId; confirm intentional geometry conversion')
    if md.get('timeUnit') not in (None, 's'):
        audit.error('run.metadata.timeUnit must be "s" (times are in seconds)')
    agents = scenario.get('agents', [])
    if not isinstance(agents, list):
        audit.error('scenario.agents must be a list')
        agents = []
    known_agents = {}
    for i, a in enumerate(agents):
        if not isinstance(a, dict) or not integer(a.get('id')) or a['id'] <= 0:
            audit.error(f'scenario.agents[{i}].id must be a positive integer')
            continue
        if a['id'] in known_agents:
            audit.error(f'Duplicate scenario agent id {a["id"]}')
        known_agents[a['id']] = a
    expected_agents = scenario.get('agentCount', len(agents))
    if not integer(expected_agents) or expected_agents < len(known_agents):
        audit.error('scenario.agentCount must be a valid integer >= number of listed agents')
        expected_agents = len(known_agents)
    agent_ids = set(known_agents) if known_agents else set(range(1, expected_agents + 1))
    if md.get('agents') is not None and (not integer(md['agents']) or md['agents'] != expected_agents):
        audit.error('run.metadata.agents must equal scenario agent count')
    worlds = roadmap.get('worlds', [])
    if not isinstance(worlds, list) or not worlds or not isinstance(worlds[0], dict):
        audit.error('roadmap.worlds[0] missing')
        return
    mapedges = worlds[0].get('edges', [])
    if not isinstance(mapedges, list):
        audit.error('roadmap.worlds[0].edges must be an array')
        return
    edges = {}
    for i, e in enumerate(mapedges):
        if not isinstance(e, dict) or not integer(e.get('id')) or e['id'] <= 0:
            audit.error(f'map edge #{i} must have a positive integer id')
            continue
        if e['id'] in edges:
            audit.error(f'duplicate map edge ID {e["id"]}')
        if not integer(e.get('from')) or not integer(e.get('to')):
            audit.error(f'map edge {e["id"]} missing integer from/to nodes')
            continue
        edges[e['id']] = e
    task_ids = set()
    tasks = scenario.get('tasks', [])
    if not isinstance(tasks, list):
        audit.error('scenario.tasks must be an array')
        tasks = []
    for i, task in enumerate(tasks):
        if not isinstance(task, dict) or not integer(task.get('id')):
            audit.error(f'scenario.tasks[{i}].id missing/integer required')
            continue
        if task['id'] in task_ids:
            audit.error(f'duplicate scenario task ID {task["id"]}')
        task_ids.add(task['id'])
    outcome = md.get('outcome')
    makespan = md.get('makespan')
    if makespan is not None and makespan != 'Infinity' and not nonneg(makespan):
        audit.error('metadata.makespan must be nonnegative finite number, "Infinity", or null')
    if outcome == 'completed' and (makespan is None or makespan == 'Infinity'):
        audit.warn('metadata.outcome=completed but makespan is missing or infinity')
    if md.get('duration') is not None and not nonneg(md['duration']):
        audit.error('metadata.duration must be finite nonnegative seconds')
    seen = Counter()
    clean_plans = []
    for i, p in enumerate(plans):
        key = f'plans[{i}]'
        if not isinstance(p, dict):
            audit.error(f'{key} must be an object')
            continue
        agent = p.get('agent')
        if not integer(agent) or agent <= 0 or agent not in agent_ids:
            audit.error(f'{key}.agent {agent!r} not found in scenario')
            continue
        seen[agent] += 1
        if p.get('kind') not in ('batch', 'task', 'recovery', 'idle', 'parking', 'path'):
            audit.warn(f'{key}.kind={p.get("kind")!r}: unrecognized plan kind; viewer may not interpret it')
        t0 = p.get('startTime')
        startroad = p.get('startRoad')
        startloc = p.get('startLoc')
        if not nonneg(t0):
            audit.error(f'{key}.startTime must be finite and >= 0')
        if not integer(startroad) or not startroad:
            audit.error(f'{key}.startRoad must be a nonzero signed edge ID')
        if not number(startloc) or not -EPS <= startloc <= 1 + EPS:
            audit.error(f'{key}.startLoc must be in [0,1]')
        rows = p.get('timePlan')
        if not isinstance(rows, list):
            audit.error(f'{key}.timePlan must be an array')
            continue
        if not rows:
            audit.warn(f'{key}.timePlan is empty')
        if integer(startroad) and startroad:
            check_edge(audit, key+'.startRoad', startroad, edges)
        original_start = known_agents.get(agent, {}).get('start')
        if isinstance(original_start, dict) and number(t0) and t0 < EPS and \
                integer(startroad) and number(startloc):
            sroad, sloc = original_start.get('road'), original_start.get('loc')
            if integer(sroad) and number(sloc) and not same_road_pose(sroad, sloc, startroad, startloc, edges):
                audit.warn(f'{key}: start pose differs from scenario initial position (not just an alternate outgoing road)')
        prev_t = t0 if number(t0) else None
        prev_r = startroad if integer(startroad) and startroad else None
        prev_loc = startloc if number(startloc) else None
        valid = nonneg(t0) and integer(startroad) and startroad != 0 and number(startloc) and 0 <= startloc <= 1
        for j, row in enumerate(rows):
            where = f'{key}.timePlan[{j}]'
            if not isinstance(row, list) or len(row) != 3:
                audit.error(f'{where} must be [absolute_seconds, signed_road, loc]')
                valid = False
                continue
            t, road, loc = row
            if not nonneg(t) or not integer(road) or road == 0 or not number(loc) or not -EPS <= loc <= 1 + EPS:
                audit.error(f'{where}: invalid time, signed road ID or location fraction')
                valid = False
                continue
            check_edge(audit, where, road, edges)
            if prev_t is not None and t < prev_t - EPS:
                audit.error(f'{where}: time {t:g} decreases from {prev_t:g}')
                valid = False
            elif prev_t is not None and t <= prev_t + EPS and (road != prev_r or abs(loc - prev_loc) > EPS):
                audit.warn(f'{where}: instant pose change at same time; check route continuity')
            if prev_r is not None and road != prev_r and abs(prev_loc-1) <= 1e-5 and abs(road) in edges and abs(prev_r) in edges:
                if edge_endpoint(edges[abs(prev_r)], prev_r, 1) != edge_endpoint(edges[abs(road)], road, 0):
                    audit.warn(f'{where}: possible disconnected edge transition from {prev_r} to {road}')
            prev_t, prev_r, prev_loc = t, road, loc
        if valid and all(isinstance(row, list) and len(row)==3 and nonneg(row[0]) and integer(row[1]) and row[1] != 0 and number(row[2]) and 0 <= row[2] <= 1 and abs(row[1]) in edges for row in rows):
            clean_plans.append(p)
        if scenario.get('type') == 'batch_mapf' and p.get('kind') == 'batch':
            goal = known_agents.get(agent, {}).get('goalNode')
            if integer(goal) and not plan_visits_node(p, goal, edges):
                audit.warn(f'{key}: batch goal node {goal} not reached in recorded waypoints; '
                           'check goal arrival (virtual SL tails are allowed after arrival)')
    if scenario.get('type') == 'batch_mapf' and outcome == 'completed':
        missing = sorted(agent_ids - set(seen))
        if missing:
            audit.error(f'Completed batch run has no plan for agents {missing}')
        if any(n > 1 for n in seen.values()):
            audit.warn('Completed batch run has multiple plans per agent; verify which plan executes')
    if isinstance(run.get('events', []), list):
        for i, event in enumerate(run.get('events', [])):
            if not isinstance(event, dict):
                audit.error(f'events[{i}] must be an object')
                continue
            if 'time' in event and not nonneg(event['time']):
                audit.error(f'events[{i}].time must be finite >= 0')
            if 'agent' in event and event['agent'] not in agent_ids:
                audit.error(f'events[{i}].agent not in scenario')
            if 'taskId' in event and event['taskId'] is not None and event['taskId'] not in task_ids:
                audit.error(f'events[{i}].taskId not in scenario tasks')
    else:
        audit.error('events must be an array if provided')
    if isinstance(run.get('taskResults', []), list):
        for i, task in enumerate(run.get('taskResults', [])):
            if not isinstance(task, dict):
                audit.error(f'taskResults[{i}] must be an object')
                continue
            if 'taskId' in task and task['taskId'] not in task_ids:
                audit.error(f'taskResults[{i}].taskId not in scenario tasks')
            if 'assignedAgent' in task and task['assignedAgent'] is not None and task['assignedAgent'] not in agent_ids:
                audit.error(f'taskResults[{i}].assignedAgent not in scenario')
            if 'pickupTime' in task and task['pickupTime'] is not None and not nonneg(task['pickupTime']):
                audit.error(f'taskResults[{i}].pickupTime invalid')
            if 'deliveryTime' in task and task['deliveryTime'] is not None and not nonneg(task['deliveryTime']):
                audit.error(f'taskResults[{i}].deliveryTime invalid')
            if number(task.get('pickupTime')) and number(task.get('deliveryTime')) and task['deliveryTime'] < task['pickupTime']-EPS:
                audit.error(f'taskResults[{i}]: delivery before pickup')
    else:
        audit.error('taskResults must be an array if provided')
    for item in run.get('stateRuns', []):
        if not isinstance(item, dict):
            audit.error('stateRuns entries must be objects')
    if geometric and not audit.errors:
        if len(clean_plans) != len(plans):
            audit.warn('Proximity sampling skipped due to invalid/unrecognized plans')
        else:
            duration = md.get('duration') if nonneg(md.get('duration')) else None
            if duration is None:
                duration = max((p['timePlan'][-1][0] if p['timePlan'] else p['startTime']) for p in clean_plans) if clean_plans else 0
            if isinstance(makespan, (int, float)) and number(makespan):
                duration = min(duration, makespan) if duration else makespan
            check_close_approaches(audit, clean_plans, edges, duration, step, clearance)
    audit.info.append(f'Checked {len(plans)} plans, {len(known_agents) or expected_agents} agents, '
                      f'{len(tasks)} tasks, {len(edges)} roadmap edges')


def check_edge(audit, where, road, edges):
    edge = edges.get(abs(road))
    if edge is None:
        audit.error(f'{where}: signed road {road} does not exist in roadmap')
    elif road < 0 and not edge.get('twoway', False):
        audit.error(f'{where}: reverse use of one-way road {road}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', type=Path, help='Path to contributed run JSON')
    ap.add_argument('--scenario', type=Path, help='Path to scenario JSON')
    ap.add_argument('--map', dest='roadmap', type=Path, help='Path to roadmap JSON')
    ap.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json', help='Catalog path (default: project catalog)')
    ap.add_argument('--catalog-entry', help='Validate a registered result by catalog run ID')
    ap.add_argument('--check-conflicts', action='store_true', help='Sample potential spatial proximity (non-binding warnings)')
    ap.add_argument('--clearance', type=float, default=0.05, help='Minimum centre distance for proximity warning (m; default 0.05)')
    ap.add_argument('--step', type=float, default=0.1, help='Time sampling period (s; default 0.1)')
    ap.add_argument('--json-report', action='store_true', help='Print machine-readable JSON report for AI workflows')
    args = ap.parse_args(argv)
    if not number(args.clearance) or args.clearance <= 0 or not number(args.step) or args.step <= 0:
        ap.error('--clearance and --step must be positive, finite numbers')
    if bool(args.catalog_entry) == bool(args.run):
        ap.error('Specify exactly one of --catalog-entry or --run')
    entry = None
    if args.catalog_entry:
        try:
            catalog = load_json(args.catalog)
            matching = [r for r in catalog['runs'] if r.get('id') == args.catalog_entry]
            if len(matching) != 1:
                raise ValueError(f'Expected exactly one catalog result with ID {args.catalog_entry!r}; got {len(matching)}')
            entry = matching[0]
            base = args.catalog.resolve().parent
            runfile, scenfile, mapfile = [base / entry[k] for k in ('run', 'scenario', 'map')]
        except (OSError, KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            print(f'ERROR: catalog lookup failed: {exc}', file=sys.stderr)
            return 2
    else:
        if not args.scenario or not args.roadmap:
            ap.error('For --run, also specify --scenario and --map')
        runfile, scenfile, mapfile = args.run, args.scenario, args.roadmap
    try:
        run, scenario, roadmap = (load_json(p) for p in (runfile, scenfile, mapfile))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'ERROR: failed to load input JSON: {exc}', file=sys.stderr)
        return 2
    audit = Audit()
    validate(run, scenario, roadmap, audit, entry, args.check_conflicts, args.step, args.clearance)
    report = {'status': 'FAIL' if audit.errors else 'PASS', 'run': str(runfile),
              'errors': audit.errors, 'warnings': audit.warnings, 'info': audit.info,
              'conflictsAreApproximate': args.check_conflicts}
    if args.json_report:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f'{report["status"]}: {runfile.name} ({len(audit.errors)} errors, {len(audit.warnings)} warnings)')
        for prefix, messages in [('ERROR', audit.errors), ('WARN', audit.warnings), ('INFO', audit.info)]:
            for message in messages:
                print(f'  {prefix}: {message}')
    return 1 if audit.errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
