#!/usr/bin/env python3
"""Validate and register an independent MAPF run against an existing scenario.

No third-party packages. Uses a registered run only as a map/scenario template;
never copies its paths, performance metrics, or solver-specific configuration.
Use --dry-run to validate and preview without changing any files.

Example (replace the input with the new method's actual run file):
  py tools/add_run.py --run my_result.json --based-on Msimp_A3_PSIPP \
      --id MyMethod_Msimp_A3 --dry-run
  py tools/add_run.py --run my_result.json --based-on Msimp_A3_PSIPP \
      --id MyMethod_Msimp_A3
"""

import argparse
import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import validate_run
import regenerate_local_js

ROOT = Path(__file__).resolve().parents[1]
ID_PATTERN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*\Z')


def safe_root_path(root, relative):
    base = root.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'Path outside repository: {relative!r}')
    return target


def encode_newline(s, newline):
    return s.replace('\n', newline).encode('utf-8')


def append_catalog_run(original, new_entry):
    """Insert a new record in runs[] without reformatting the full catalog.

    The JSON decoder locates the array closing bracket, so changes remain
    small and human-reviewable instead of rewriting a megabyte of catalog.
    """
    source = original.decode('utf-8')
    match = re.search(r'"runs"\s*:\s*\[', source)
    if match is None:
        raise ValueError('Cannot find runs array in catalog.json')
    array_start = match.end() - 1
    old_runs, offset = json.JSONDecoder().raw_decode(source[array_start:])
    if not isinstance(old_runs, list):
        raise ValueError('catalog.runs is not an array')
    close = array_start + offset - 1
    if source[close] != ']':
        raise ValueError('Cannot locate closing bracket of runs array')
    newline = '\r\n' if '\r\n' in source else '\n'
    pretty = json.dumps(new_entry, ensure_ascii=False, indent=2)
    pretty = newline.join('    ' + line for line in pretty.splitlines())
    before = source[:close]
    if old_runs:
        before = before.rstrip() + ',' + newline + pretty + newline + '  '
    else:
        before = before.rstrip() + newline + pretty + newline + '  '
    edited = before + source[close:]
    decoded = json.loads(edited)
    if len(decoded['runs']) != len(old_runs) + 1 or decoded['runs'][-1] != new_entry:
        raise ValueError('Catalog insertion verification failed')
    return edited.encode('utf-8')


def atomic_bytes(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp_name = Path(handle.name)
        handle.write(data)
    try:
        os.replace(temp_name, path)
    finally:
        if temp_name.exists():
            temp_name.unlink()


def register(args, root=ROOT):
    catalog_file = root / 'catalog.json'
    original_catalog = catalog_file.read_bytes()
    catalog = json.loads(original_catalog)
    runs = catalog.get('runs')
    if not isinstance(runs, list):
        raise ValueError('Catalog must contain a runs array')
    if not ID_PATTERN.fullmatch(args.id):
        raise ValueError('--id must use only letters, digits, underscore or hyphen')
    if any(entry.get('id') == args.id for entry in runs):
        raise ValueError(f'Run ID {args.id!r} already exists in the catalog')
    matches = [entry for entry in runs if entry.get('id') == args.based_on]
    if len(matches) != 1:
        raise ValueError(f'--based-on must identify one existing run; found {len(matches)}')
    base = matches[0]
    source = args.run.resolve()
    if not source.is_file():
        raise ValueError(f'Input result not found: {source}')
    run = validate_run.load_json(source)
    if not isinstance(run, dict) or not isinstance(run.get('metadata'), dict):
        raise ValueError('Run must contain a metadata object')
    solver = run['metadata'].get('solver')
    if not isinstance(solver, str) or not solver.strip():
        raise ValueError('run.metadata.solver must identify the actual algorithm')
    method = args.method or solver.strip()
    if args.method and args.method.strip().casefold() != solver.strip().casefold():
        raise ValueError(f'--method {args.method!r} disagrees with run.metadata.solver {solver!r}; '
                         'correct the source run metadata rather than relabelling paths')
    output_rel = f'data/runs/{args.id}.json'
    adapter_rel = f'data/local/runs/{args.id}.js'
    destination = safe_root_path(root, output_rel)
    adapter = safe_root_path(root, adapter_rel)
    if destination.exists() and destination != source:
        raise ValueError(f'Destination already exists: {output_rel}')
    if adapter.exists():
        raise ValueError(f'Offline adapter already exists: {adapter_rel}')
    if any(r.get('run') == output_rel or r.get('localRunScript') == adapter_rel for r in runs):
        raise ValueError('A catalog entry already references the target output files')
    scenario = validate_run.load_json(safe_root_path(root, base['scenario']))
    roadmap = validate_run.load_json(safe_root_path(root, base['map']))
    outcome = run['metadata'].get('outcome')
    metrics = {'status': outcome if isinstance(outcome, str) else 'not_reported'}
    makespan = run['metadata'].get('makespan')
    if isinstance(makespan, (int, float)) and not isinstance(makespan, bool) and math.isfinite(makespan):
        metrics['makespan'] = makespan
        if base.get('category') == 'batch':
            metrics['tMKS'] = makespan
    # Only inherit input and display grouping; no solver-derived measurements.
    common = ('scenarioId', 'collection', 'category', 'categoryLabel',
              'scenarioLabel', 'disturbanceLabel', 'map', 'mapId', 'mapLabel',
              'scenario', 'variant')
    entry = {k: base[k] for k in common if k in base}
    entry.update({
        'id': args.id,
        'label': args.label or f'{method} - {base.get("scenarioLabel", base["scenarioId"])}',
        'run': output_rel,
        'algorithm': method,
        'method': method,
        'configuration': args.configuration or 'Imported result (see run metadata)',
        'metrics': metrics,
        'localRunScript': adapter_rel,
    })
    audit = validate_run.Audit()
    validate_run.validate(run, scenario, roadmap, audit, catalog_entry=entry)
    for error in audit.errors:
        print('ERROR:', error, file=sys.stderr)
    for warning in audit.warnings:
        print('WARN:', warning)
    for info in audit.info:
        print('INFO:', info)
    if audit.errors:
        raise ValueError(f'Validation failed: {len(audit.errors)} error(s); nothing written')
    proposed = append_catalog_run(original_catalog, entry)
    if args.dry_run:
        print('PASS: dry run - input valid; catalog and files unchanged')
        print('Proposed entry:', json.dumps(entry, ensure_ascii=False, indent=2))
        return 0
    # Fail before any write if canonical output would collide with a source.
    source_is_dest = source == destination
    original_adapter_catalog = root / 'data/local/catalog.js'
    adapter_catalog_backup = original_adapter_catalog.read_bytes() if original_adapter_catalog.exists() else None
    wrote_run = False
    try:
        if not source_is_dest:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            wrote_run = True
        atomic_bytes(catalog_file, proposed)
        count, changed = regenerate_local_js.generate(root)
    except Exception:
        atomic_bytes(catalog_file, original_catalog)
        if wrote_run:
            destination.unlink(missing_ok=True)
        adapter.unlink(missing_ok=True)
        if adapter_catalog_backup is None:
            original_adapter_catalog.unlink(missing_ok=True)
        else:
            atomic_bytes(original_adapter_catalog, adapter_catalog_backup)
        raise
    print(f'PASS: registered {args.id} ({count} total runs)')
    print(f'Created: {output_rel if wrote_run else "(source run already in data/runs)"}')
    print('Updated: catalog.json')
    print(f'Offline files updated: {len(changed)} (normally the new loader and catalog.js)')
    print('Review the result in local index.html before committing or pushing to GitHub.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run', type=Path, required=True, help='JSON result from your algorithm')
    parser.add_argument('--based-on', required=True, help='Existing catalog ID for SAME map and scenario')
    parser.add_argument('--id', required=True, help='Unique run ID (letters, digits, _ or -)')
    parser.add_argument('--method', help='Display method; must match run.metadata.solver')
    parser.add_argument('--label', help='Human-readable title in catalog')
    parser.add_argument('--configuration', help='Short configuration description')
    parser.add_argument('--dry-run', action='store_true', help='Validate/preview; do not change files')
    args = parser.parse_args(argv)
    try:
        return register(args)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
