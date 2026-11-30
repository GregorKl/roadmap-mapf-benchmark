#!/usr/bin/env python3
"""Regenerate offline JS adapters without rewriting unchanged files.

Uses only the Python standard library. Existing adapters are compared with
normalized line endings, so Windows CRLF/LF conversions do not create hundreds
of misleading Git changes. The canonical files remain JSON + catalog.json.

Use --check to report whether the offline adapters are up to date without
changing any files. The process exits with code 1 if they are outdated.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def data_file(root, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError(f'Invalid path: {relative!r}')
    base = root.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'Path outside benchmark directory: {relative!r}')
    return target


def json_data(root, relative):
    with data_file(root, relative).open('r', encoding='utf-8') as stream:
        return json.load(stream)


def normalized_newlines(data):
    return data.replace(b'\r\n', b'\n').replace(b'\r', b'\n')


def update_if_changed(path, content, check=False):
    """Only write if substantive bytes differ (ignoring newline conventions).

    This is especially important on Windows with Git's automatic CRLF setting.
    When a real update is necessary, preserve the existing newline convention.
    """
    new = content.encode('utf-8')
    old = path.read_bytes() if path.exists() else None
    if old is not None and normalized_newlines(old) == normalized_newlines(new):
        return False
    if not check:
        path.parent.mkdir(parents=True, exist_ok=True)
        if old is not None and b'\r\n' in old:
            new = new.replace(b'\n', b'\r\n')
        path.write_bytes(new)
    return True


def generate(root=ROOT, check=False):
    catalog = json_data(root, 'catalog.json')
    runs = catalog.get('runs')
    if not isinstance(runs, list):
        raise ValueError('catalog.json must contain a runs array')
    maps = {p: json_data(root, p) for p in sorted({r['map'] for r in runs})}
    scenarios = {p: json_data(root, p) for p in sorted({r['scenario'] for r in runs if r.get('scenario')})}
    entry = {'catalog': catalog, 'maps': maps, 'scenarios': scenarios, 'runs': {}}
    local = root / 'data/local'
    changed = []
    payload = 'window.MAPF_DATA=' + json.dumps(entry, ensure_ascii=False, separators=(',', ':')) + ';\n'
    if update_if_changed(local / 'catalog.js', payload, check=check):
        changed.append('data/local/catalog.js')
    seen = set()
    for r in runs:
        destination = data_file(root, r['localRunScript'])
        allowed = (root / 'data/local/runs').resolve()
        if not destination.is_relative_to(allowed) or destination.suffix != '.js':
            raise ValueError(f'Invalid localRunScript: {r["localRunScript"]!r}')
        if destination in seen:
            raise ValueError(f'Duplicate localRunScript: {r["localRunScript"]!r}')
        seen.add(destination)
        result = json_data(root, r['run'])
        payload = ('window.MAPF_DATA.runs[' + json.dumps(r['id']) + ']=' +
                   json.dumps(result, ensure_ascii=False, separators=(',', ':')) + ';\n')
        if update_if_changed(destination, payload, check=check):
            changed.append(r['localRunScript'])
    return len(runs), changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='Check if generated JS needs updating; do not write files')
    args = parser.parse_args(argv)
    try:
        total, changed = generate(check=args.check)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.exit(2, f'ERROR: {exc}\n')
    if args.check:
        if changed:
            print(f'OUTDATED: {len(changed)} of {total + 1} offline JS files need regeneration')
            for path in changed[:10]:
                print(f'  {path}')
            if len(changed) > 10:
                print(f'  ... {len(changed) - 10} more')
            return 1
        print(f'PASS: offline JS up to date ({total} run loaders + catalog)')
        return 0
    print(f'Checked {total} run loaders and the local catalog; '
          f'updated {len(changed)} file(s), unchanged {total + 1 - len(changed)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
