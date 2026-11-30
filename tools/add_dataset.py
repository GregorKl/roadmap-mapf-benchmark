#!/usr/bin/env python3
"""Import a NEW map, scenario, and one independently supplied solver run.

This complements add_run.py, which adds results to an EXISTING scenario.
The canonical input files stay separate from the run; no source files are
rewritten. Import is transactional with respect to the new files, catalog and
offline catalog/loader. Only stdlib dependencies; test with --dry-run first.

Example:
  py tools/add_dataset.py --map examples/new_dataset/map.json \
      --scenario examples/new_dataset/scenario.json \
      --run examples/new_dataset/run.json --id DemoSquare_StraightPaths \
      --collection demo-square --collection-label "Demo square (synthetic)" \
      --dry-run
"""

import argparse
import json
import math
import re
import shutil
import sys
from pathlib import Path

import add_run
import regenerate_local_js
import validate_run

ROOT = Path(__file__).resolve().parents[1]
VALID_ID = add_run.ID_PATTERN
CATEGORIES = {
    'batch': 'Batch MAPF',
    'lifelong': 'Lifelong MAPF',
    'lifelong-failures': 'Lifelong MAPF - Robust Recovery',
    'lifelong-prescribed': 'Lifelong MAPF - Prescribed Delivery Order',
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def point_on_segment(segment):
    """Return (start, end) for a line or circular arc; reject invalid shapes."""
    require(isinstance(segment, list) and segment, 'Each edge shape segment must be an array')
    if segment[0] == 'L':
        require(len(segment) == 5 and all(numeric(v) for v in segment[1:]),
                'Line segment must be ["L",x0,y0,x1,y1] with finite coordinates')
        a, b = (segment[1], segment[2]), (segment[3], segment[4])
    elif segment[0] == 'A':
        require(len(segment) == 6 and all(numeric(v) for v in segment[1:]),
                'Arc segment must be ["A",cx,cy,r,startDeg,sweepDeg]')
        _, cx, cy, radius, angle, sweep = segment
        require(radius > 0 and abs(sweep) > 1e-10,
                'Arc radius and sweep must be nonzero (positive radius)')
        a = (cx + radius * math.cos(math.radians(angle)),
             cy + radius * math.sin(math.radians(angle)))
        b = (cx + radius * math.cos(math.radians(angle + sweep)),
             cy + radius * math.sin(math.radians(angle + sweep)))
    else:
        raise ValueError(f'Unsupported edge shape type {segment[0]!r}; use L or A')
    require(math.dist(a, b) > 1e-9, 'Zero-length edge segment (or full-circle arc) unsupported')
    return a, b


def inspect_roadmap(roadmap):
    worlds = roadmap.get('worlds') if isinstance(roadmap, dict) else None
    require(isinstance(worlds, list) and worlds and isinstance(worlds[0], dict),
            'map.worlds[0] must be an object')
    edges = worlds[0].get('edges')
    require(isinstance(edges, list) and edges, 'map.worlds[0].edges must be nonempty')
    observed_nodes, edge_ids = {}, set()
    tolerance = 1e-3  # Metres. Detect inconsistent coordinates of common nodes.
    for i, edge in enumerate(edges):
        require(isinstance(edge, dict), f'edges[{i}] must be an object')
        rid, start, end = edge.get('id'), edge.get('from'), edge.get('to')
        require(validate_run.integer(rid) and rid > 0 and rid not in edge_ids,
                f'edges[{i}].id must be a unique positive integer')
        edge_ids.add(rid)
        require(validate_run.integer(start) and start > 0 and validate_run.integer(end) and end > 0
                and start != end, f'edge {rid} needs distinct positive integer from/to nodes')
        require(isinstance(edge.get('twoway', False), bool), f'edge {rid}.twoway must be boolean')
        shapes = edge.get('shape')
        require(isinstance(shapes, list) and shapes, f'edge {rid} needs nonempty shape')
        endpoints = [point_on_segment(seg) for seg in shapes]
        for j in range(len(endpoints)-1):
            require(math.dist(endpoints[j][1], endpoints[j+1][0]) <= tolerance,
                    f'edge {rid}: disconnected shape segments at index {j}')
        for node, xy in ((start, endpoints[0][0]), (end, endpoints[-1][1])):
            if node in observed_nodes:
                require(math.dist(observed_nodes[node], xy) <= tolerance,
                        f'node {node} has conflicting coordinates among edges (edge {rid})')
            else:
                observed_nodes[node] = xy
    return observed_nodes


def inspect_scenario(scenario, node_ids):
    require(isinstance(scenario, dict), 'Scenario JSON must be an object')
    sid, mapid = scenario.get('id'), scenario.get('mapId')
    require(isinstance(sid, str) and VALID_ID.fullmatch(sid),
            'scenario.id must contain only letters/digits/_/-')
    require(isinstance(mapid, str) and VALID_ID.fullmatch(mapid),
            'scenario.mapId must contain only letters/digits/_/-')
    typ = scenario.get('type')
    require(typ in ('batch_mapf','lifelong_pickdrop'),
            'Only batch_mapf and lifelong_pickdrop scenarios are supported')
    agents = scenario.get('agents')
    require(isinstance(agents, list) and agents, 'New scenarios require initial states for all agents')
    ids = set()
    for a in agents:
        require(isinstance(a, dict) and validate_run.integer(a.get('id')) and a['id'] > 0
                and a['id'] not in ids, 'Agent IDs must be unique positive integers')
        ids.add(a['id'])
        if 'startNode' in a:
            require(a['startNode'] in node_ids, f'Unknown agent {a["id"]} startNode')
        if 'goalNode' in a:
            require(a['goalNode'] in node_ids, f'Unknown agent {a["id"]} goalNode')
        start_pose = a.get('start')
        if start_pose is not None:
            require(isinstance(start_pose, dict) and validate_run.integer(start_pose.get('road'))
                    and start_pose['road'] != 0 and numeric(start_pose.get('loc'))
                    and 0 <= start_pose['loc'] <= 1,
                    f'Agent {a["id"]} initial road pose invalid')
    require(scenario.get('agentCount', len(agents)) == len(agents),
            'agentCount must match supplied initial agents')
    tasks = scenario.get('tasks', [])
    require(isinstance(tasks, list), 'scenario.tasks must be an array')
    task_ids = set()
    for t in tasks:
        require(isinstance(t, dict) and validate_run.integer(t.get('id')) and t['id'] not in task_ids,
                'Task IDs must be unique integers')
        task_ids.add(t['id'])
        for loc in ('pickupNode', 'deliveryNode'):
            if loc in t:
                require(t[loc] in node_ids, f'Task {t["id"]} references unknown {loc}')
    if typ == 'lifelong_pickdrop':
        for task in tasks:
            require('pickupNode' in task and 'deliveryNode' in task,
                    f'Lifelong task {task["id"]} needs pickupNode and deliveryNode')
    if typ == 'batch_mapf':
        require(not tasks, 'Batch scenario should not include pickup/delivery tasks')
        assignments = scenario.get('assignments')
        require(isinstance(assignments, list) and len(assignments) == len(ids),
                'Batch scenario requires one assignment per agent')
        seen = set()
        for a in assignments:
            require(isinstance(a, dict) and a.get('agent') in ids and a['agent'] not in seen,
                    'Batch assignment must reference a unique known agent')
            seen.add(a['agent'])
            require(a.get('startNode') in node_ids and a.get('goalNode') in node_ids,
                    'Batch assignment references unknown graph nodes')
            original = next(v for v in agents if v['id'] == a['agent'])
            if 'startNode' in original:
                require(original['startNode'] == a['startNode'], 'Batch assignment start differs from agent start')
            if 'goalNode' in original:
                require(original['goalNode'] == a['goalNode'], 'Batch assignment goal differs from agent goal')
    return typ


def append_array(original, key, value):
    """Append a record to an existing JSON array without rewriting the other entries."""
    source = original.decode('utf-8')
    match = re.search(r'"' + re.escape(key) + r'"\s*:\s*\[', source)
    require(match is not None, f'catalog.json lacks {key} array')
    opening = match.end() - 1
    members, length = json.JSONDecoder().raw_decode(source[opening:])
    require(isinstance(members, list), f'catalog.{key} must be an array')
    closing = opening + length - 1
    require(source[closing] == ']', f'Malformed {key} array closing token')
    newline = '\r\n' if '\r\n' in source else '\n'
    formatted = json.dumps(value, ensure_ascii=False, indent=2)
    formatted = newline.join('    ' + line for line in formatted.splitlines())
    replacement = source[:closing].rstrip() + (',' if members else '') + newline + formatted + newline + '  ' + source[closing:]
    result = json.loads(replacement)
    require(result[key][-1] == value and len(result[key]) == len(members)+1,
            f'Failed to append catalog.{key}')
    return replacement.encode('utf-8')


def register(args, root=ROOT):
    require(VALID_ID.fullmatch(args.id), '--id must use only letters/digits/_/-')
    require(VALID_ID.fullmatch(args.collection), '--collection must use only letters/digits/_/-')
    if args.category not in CATEGORIES:
        raise ValueError('Unknown category')
    mapfile, scenfile, runfile = (Path(p).resolve() for p in (args.roadmap, args.scenario, args.run))
    for path in (mapfile, scenfile, runfile):
        require(path.is_file(), f'Input file does not exist: {path}')
    roadmap = validate_run.load_json(mapfile)
    scenario = validate_run.load_json(scenfile)
    run = validate_run.load_json(runfile)
    node_ids = inspect_roadmap(roadmap)
    stype = inspect_scenario(scenario, node_ids)
    require((stype == 'batch_mapf') == (args.category == 'batch'),
            'Batch scenario must use batch category; lifelong uses a lifelong category')
    md = run.get('metadata') if isinstance(run, dict) else None
    require(isinstance(md, dict), 'run.metadata must be an object')
    require(md.get('scenarioId') == scenario['id'] and md.get('mapId') == scenario['mapId'],
            'run.metadata scenarioId/mapId must match the new scenario')
    require(isinstance(md.get('solver'), str) and md['solver'].strip(),
            'run.metadata.solver must identify the actual solver')
    method = md['solver'].strip()
    root = root.resolve()
    catalog_file = root / 'catalog.json'
    original_catalog = catalog_file.read_bytes()
    catalog = json.loads(original_catalog)
    existing = catalog.get('runs', [])
    require(isinstance(existing, list), 'catalog.runs must be an array')
    require(isinstance(catalog.get('collections'), list), 'catalog.collections must be an array')
    require(not any(x.get('id') == args.id for x in existing), f'Run ID {args.id!r} exists')
    require(not any(x.get('scenarioId') == scenario['id'] for x in existing),
            f'Scenario ID {scenario["id"]!r} already registered; use add_run.py')
    require(not any(x.get('mapId') == scenario['mapId'] for x in existing),
            f'Map ID {scenario["mapId"]!r} already registered; use add_run.py')
    require(not any(x.get('collection') == args.collection for x in existing),
            f'Collection {args.collection!r} already used; choose a fresh collection')
    require(not any(x.get('id') == args.collection for x in catalog['collections']),
            f'Collection {args.collection!r} already exists')
    map_rel = f'data/maps/{scenario["mapId"]}.json'
    scen_rel = f'data/scenarios/{scenario["id"]}.json'
    run_rel = f'data/runs/{args.id}.json'
    adapter_rel = f'data/local/runs/{args.id}.js'
    destinations = [add_run.safe_root_path(root, p) for p in (map_rel, scen_rel, run_rel, adapter_rel)]
    for dest in destinations:
        require(not dest.exists(), f'Destination already exists: {dest.relative_to(root)}')
    outcome, makespan = md.get('outcome'), md.get('makespan')
    metrics = {'status': outcome if isinstance(outcome, str) else 'not_reported'}
    if numeric(makespan):
        metrics['makespan'] = makespan
        if stype == 'batch_mapf':
            metrics['tMKS'] = makespan
    entry = {
        'id': args.id,
        'label': args.label or f'{method} - {scenario["id"]}',
        'scenarioId': scenario['id'],
        'collection': args.collection,
        'category': args.category,
        'categoryLabel': CATEGORIES[args.category],
        'scenarioLabel': args.scenario_label or scenario['id'],
        'map': map_rel,
        'mapId': scenario['mapId'],
        'mapLabel': args.map_label or scenario['mapId'],
        'scenario': scen_rel,
        'run': run_rel,
        'algorithm': method,
        'method': method,
        'configuration': args.configuration or 'Imported result (see metadata)',
        'variant': 'batch' if stype == 'batch_mapf' else 'normal',
        'metrics': metrics,
        'localRunScript': adapter_rel,
    }
    audit = validate_run.Audit()
    validate_run.validate(run, scenario, roadmap, audit, catalog_entry=entry)
    for e in audit.errors:
        print('ERROR:', e, file=sys.stderr)
    for w in audit.warnings:
        print('WARN:', w)
    for info in audit.info:
        print('INFO:', info)
    require(not audit.errors, f'Run validation failed: {len(audit.errors)} error(s); nothing written')
    changed_catalog = append_array(original_catalog, 'runs', entry)
    collection = {'id': args.collection, 'label': args.collection_label or args.collection,
                  'description': 'Imported collection; check method and input assumptions before comparisons'}
    changed_catalog = append_array(changed_catalog, 'collections', collection)
    if args.dry_run:
        print('PASS: dry run - map/scenario/run valid; no files changed')
        print('Proposed entry:', json.dumps(entry, ensure_ascii=False, indent=2))
        return 0
    # Do not silently regenerate stale existing data on an otherwise clean import.
    _, outstanding = regenerate_local_js.generate(root, check=True)
    require(not outstanding, 'Existing offline JS files are outdated; run regenerate_local_js.py first')
    source_paths = (mapfile, scenfile, runfile)
    canonical_paths = destinations[:3]
    catalog_adapter = root / 'data/local/catalog.js'
    catalog_adapter_backup = catalog_adapter.read_bytes() if catalog_adapter.exists() else None
    created = []
    try:
        for src, dst in zip(source_paths, canonical_paths):
            dst.parent.mkdir(parents=True, exist_ok=True)
            created.append(dst)  # Clean up a partially copied file on error, too.
            shutil.copyfile(src, dst)
        add_run.atomic_bytes(catalog_file, changed_catalog)
        total, changed = regenerate_local_js.generate(root)
        require(set(changed) <= {'data/local/catalog.js',adapter_rel},
                'Unexpected offline JS changes during import')
    except Exception:
        add_run.atomic_bytes(catalog_file, original_catalog)
        if catalog_adapter_backup is None:
            catalog_adapter.unlink(missing_ok=True)
        else:
            add_run.atomic_bytes(catalog_adapter, catalog_adapter_backup)
        destinations[3].unlink(missing_ok=True)
        for path in created:
            path.unlink(missing_ok=True)
        raise
    print(f'PASS: registered new scenario {scenario["id"]} and {args.id} ({total} runs)')
    print(f'Created: {map_rel}, {scen_rel}, {run_rel}')
    print(f'Updated: catalog.json; generated {len(changed)} offline JS file(s)')
    print('Inspect the new scenario in local index.html before committing or publishing.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--map', dest='roadmap', type=Path, required=True, help='New roadmap JSON')
    parser.add_argument('--scenario', type=Path, required=True, help='New input scenario JSON')
    parser.add_argument('--run', type=Path, required=True, help='Real solver run JSON for this scenario')
    parser.add_argument('--id', required=True, help='Unique run ID')
    parser.add_argument('--collection', required=True, help='New collection ID')
    parser.add_argument('--collection-label', help='Human-readable collection label')
    parser.add_argument('--category', choices=list(CATEGORIES), default='batch')
    parser.add_argument('--label', help='Human-readable result label')
    parser.add_argument('--map-label', help='Human-readable map label')
    parser.add_argument('--scenario-label', help='Human-readable scenario label')
    parser.add_argument('--configuration', help='Method configuration description')
    parser.add_argument('--dry-run', action='store_true', help='Validate/preview without writing any files')
    args = parser.parse_args(argv)
    try:
        return register(args)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
