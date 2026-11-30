#!/usr/bin/env python3
"""Regenerate offline JS adapters from canonical JSON (no third-party packages)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))

def read_data(relpath):
    p = (ROOT / relpath).resolve()
    if not p.is_relative_to(ROOT.resolve()) or not p.exists():
        raise ValueError(f'Invalid data reference: {relpath}')
    return json.loads(p.read_text(encoding='utf-8'))

maps = {p: read_data(p) for p in sorted({r['map'] for r in CATALOG['runs']})}
scenarios = {p: read_data(p) for p in sorted({r['scenario'] for r in CATALOG['runs'] if r.get('scenario')})}
entry = {'catalog': CATALOG, 'maps': maps, 'scenarios': scenarios, 'runs': {}}
local = ROOT / 'data/local'
local.mkdir(parents=True, exist_ok=True)
(local / 'catalog.js').write_text('window.MAPF_DATA='+json.dumps(entry, ensure_ascii=False, separators=(',', ':'))+';\n', encoding='utf-8')
for r in CATALOG['runs']:
    dest = ROOT / r['localRunScript']
    if not dest.resolve().is_relative_to((ROOT/'data/local/runs').resolve()):
        raise ValueError('Bad local JavaScript path')
    dest.parent.mkdir(parents=True,exist_ok=True)
    data = read_data(r['run'])
    dest.write_text('window.MAPF_DATA.runs['+json.dumps(r['id'])+']='+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
print(f'Regenerated {len(CATALOG["runs"])} run loaders and the local catalog')
