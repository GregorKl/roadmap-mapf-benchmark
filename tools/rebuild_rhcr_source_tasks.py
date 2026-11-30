#!/usr/bin/env python3
"""Repair imported Grid4 RHCR data from bundled, original task input files.

The source task files were copied verbatim from the user's grid4.zip:
  grid4/tasks_<sourceTaskIndex>/agents_1/grid_map4.rhcr.tasks.txt
Files for agents_1 through agents_20 have identical task lines for each seed.
All other runs, trajectory plans and numerical source traces remain unchanged.
The transformation is idempotent: existing remapped IDs are not re-remapped.
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VER = 'rhcr-source-task-order-v1'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


csv_path = ROOT / 'grid4_summary.csv'
with csv_path.open(encoding='utf-8', newline='') as f:
    study = list(csv.DictReader(f))
    columns = list(study[0])
seed_index = {int(row['seed']): int(row['sourceTaskIndex']) for row in study}
source_tasks = {}
for seed, index in seed_index.items():
    p = ROOT / 'data/source_tasks' / f'Grid4_RHCR_S{seed}.txt'
    assert p.exists(), str(p)
    tuples = [tuple(map(int, line.split())) for line in p.read_text().splitlines() if line.strip()]
    assert len(tuples) == 20 and all(len(t) == 3 for t in tuples), (seed, tuples)
    source_tasks[seed] = tuples

cat_path = ROOT / 'catalog.json'
cat = load(cat_path)
seen = set()
summary = Counter()
changes = []
for entry in cat['runs']:
    if not entry['id'].startswith('Grid4_RHCR_S'):
        continue
    seed = int(entry['seed'])
    source_index = seed_index[seed]
    nagents = int(entry['id'].rsplit('_A', 1)[-1])
    assert (seed, nagents) not in seen
    seen.add((seed, nagents))
    tuples = source_tasks[seed]
    task_path = ROOT / entry['scenario']
    run_path = ROOT / entry['run']
    sc = load(task_path)
    run = load(run_path)
    meta = run['metadata']
    old_status = str(entry['metrics'].get('status'))
    source_status = meta.get('sourceStatus', old_status)
    assert source_status in ('ok', 'failed'), (entry['id'], source_status)

    old_count = len(sc.get('tasks', []))
    sc['tasks'] = [
        {'id': i, 'pickupNode': pickup + 1, 'deliveryNode': delivery + 1,
         'releaseTime': release * 0.5}
        for i, (release, pickup, delivery) in enumerate(tuples, 1)
    ]
    sc['tasksStatus'] = 'from_original_task_file'
    sc['agentCount'] = nagents
    sc['tasksSource'] = {
        'file': f'data/source_tasks/Grid4_RHCR_S{seed}.txt',
        'archiveEntry': f'grid4/tasks_{source_index}/agents_{nagents}/grid_map4.rhcr.tasks.txt',
        'format': 'releaseStep pickupCell deliveryCell',
        'cellToNode': 'node = cell + 1',
        'stepSeconds': 0.5,
    }
    if not sc.get('agents'):
        sc['initialPositionsStatus'] = 'unavailable_in_source_export'
        summary['unavailable_starts'] += 1
    else:
        sc.pop('initialPositionsStatus', None)
        assert len(sc['agents']) == nagents, (entry['id'],len(sc['agents']))
    save(task_path, sc)
    summary['scenarios'] += 1
    if old_count != 20:
        summary['fixed_incomplete_task_lists'] += 1

    # The old result task IDs were assigned by reconstructing executed tasks
    # agent by agent. Match them to the input tasks by pickup/delivery pair.
    # Duplicate identical pairs have indistinguishable source identities.
    results = run.get('taskResults', [])
    original_counts = Counter((a, b) for _, a, b in tuples)
    result_counts = Counter(
        (int(t['sourceGridCells']['pickup']), int(t['sourceGridCells']['delivery']))
        for t in results
    )
    assert not (result_counts - original_counts), (entry['id'], result_counts - original_counts)
    assert len(results) <= 20
    if meta.get('taskIdMappingVersion') != VER:
        available = defaultdict(list)
        for i, (_, pickup, delivery) in enumerate(tuples, 1):
            available[(pickup, delivery)].append(i)
        old_new = {}
        for t in sorted(results, key=lambda t: (float(t.get('pickupTime', 1e15)),
                                                float(t.get('deliveryTime', 1e15)), int(t['taskId']))):
            old_id = int(t['taskId'])
            pair = (int(t['sourceGridCells']['pickup']), int(t['sourceGridCells']['delivery']))
            new_id = available[pair].pop(0)
            old_new[old_id] = new_id
            t['legacyReconstructedTaskId'] = old_id
            t['taskId'] = new_id
            if original_counts[pair] > 1:
                t['taskIdentityAmbiguous'] = True
                summary['ambiguous_executed_tasks'] += 1
        assert len(old_new) == len(results), entry['id']
        for ev in run.get('events', []):
            if ev.get('taskId') is not None:
                old_id = int(ev['taskId'])
                assert old_id in old_new, (entry['id'], old_id)
                ev['taskId'] = old_new[old_id]
        meta['taskIdMappingVersion'] = VER
    summary['mapped_executed_tasks'] += len(results)

    # In source CSV, 'ok' means the solver did not signal an error. The source
    # simulator might still hit the 2000-step cap with undelivered tasks.
    completed = len(results)
    if source_status == 'ok' and completed == 20:
        meta['outcome'] = 'completed'
        entry['metrics']['status'] = 'ok'
        summary['completed'] += 1
    elif source_status == 'ok' and completed < 20:
        meta['outcome'] = 'incomplete'
        meta['incompleteReason'] = '2000_step_limit'
        if meta.get('makespan') is not None:
            meta['lastRecordedDeliveryTime'] = meta['makespan']
        meta['makespan'] = None
        entry['makespan'] = None
        entry['metrics']['makespan'] = None
        entry['metrics']['status'] = 'incomplete'
        entry['metrics']['lastRecordedDeliveryTime'] = meta.get('lastRecordedDeliveryTime')
        meta['dataLimitations'] = (
            f'Only {completed}/20 input deliveries were completed before the 2000-step '
            'simulation cap. Source status is ok, but the lifelong task set was unfinished.'
        )
        summary['incomplete'] += 1
    else:
        # A source failure is still a failure, even if all 20 deliveries were
        # logged before a later solver/return-to-home error.
        meta['outcome'] = 'failed'
        meta['makespan'] = None
        entry['makespan'] = None
        entry['metrics']['makespan'] = None
        entry['metrics']['status'] = 'failed'
        if completed:
            meta['dataLimitations'] = (
                'Source RHCR solver reported failure. Saved trajectories show '
                f'{completed}/20 delivery records; this is not a successful solver run.'
            )
        else:
            meta['dataLimitations'] = (
                'Source RHCR solver reported failure. Original tasks are available, '
                'but no agent paths or initial positions were exported.'
            )
        summary['failed'] += 1
    meta['completedDeliveries'] = completed if results else None
    entry['metrics']['completedDeliveries'] = completed if results else None
    meta['inputTasksSource'] = f'data/source_tasks/Grid4_RHCR_S{seed}.txt'
    meta['taskIdentityNote'] = (
        'Task IDs are matched to the original task file by pickup/delivery '
        'locations. Identical repeated pairs are matched in recorded pickup order '
        'and cannot be distinguished from source data alone.'
    )
    save(run_path, run)
    changes.append((seed, nagents, entry['metrics']['status'],
                    entry['metrics']['makespan'], completed))

assert len(seen) == 380, len(seen)
save(cat_path, cat)
by_pair = {(s, n): (st, ms, completed) for s, n, st, ms, completed in changes}
for row in study:
    seed, agents = int(row['seed']), int(row['agents'])
    state, makespan, _ = by_pair[(seed, agents)]
    row['rhcrStatus'] = state
    row['rhcrMakespan'] = '' if makespan is None else str(makespan)
with csv_path.open('w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(study)

# The homepage study charts carry an offline copy of grid4_summary.csv.
index_path = ROOT / 'index.html'
html = index_path.read_text(encoding='utf-8')
import re
pattern = r'(<script id="grid4Data" type="application/json">)(.*?)(</script>)'
match = re.search(pattern, html, re.S)
assert match
info = json.loads(match.group(2))
for item in info['runs']:
    state, makespan, _ = by_pair[(int(item['seed']), int(item['agents']))]
    item['rhcrStatus'] = state
    item['rhcrMakespan'] = makespan
info['rhcrSuccessCriterion'] = 'Source RHCR solver status ok AND all 20 deliveries completed'
updated = json.dumps(info, ensure_ascii=False, separators=(',', ':'))
html = html[:match.start(2)] + updated + html[match.end(2):]
html = html.replace(
    'RHCR solver failures are excluded from makespan means even when a partial trace or a numeric value is recorded.',
    'RHCR failures and unfinished runs are excluded from successful-run makespan means. A run counts as successful only when source solver status is ok and all 20 deliveries are completed.'
)
html = html.replace(
    "['Agents',sc?.agents?.length??scenario.runs[0]?.metrics?.agents??'—']",
    "['Agents',sc?.agents?.length||sc?.agentCount||scenario.runs[0]?.metrics?.agents||'—']"
)
assert "['Agents',sc?.agents?.length||sc?.agentCount||" in html
html = html.replace(
    "if(!isBatch)host.append(node('p','note','* Logged calls",
    "if(scenario.collection==='grid4-study' && scenario.runs.some(r=>r.method==='RHCR–ECBS'))host.append(node('p','note','RHCR tasks come from the original 20-line task input file (not from observed waypoints). On runs without exported paths the initial agent locations are unavailable. Repeated identical pickup/delivery pairs cannot always be associated with unique original task IDs. RHCR runs reaching 2000 steps without completing all tasks are marked incomplete.'));\nif(!isBatch)host.append(node('p','note','* Logged calls"
)
index_path.write_text(html, encoding='utf-8')

# Make the viewer distinguish incomplete RHCR task sets from recovery failure.
viewer_path = ROOT / 'viewer.html'
viewer = viewer_path.read_text(encoding='utf-8')
old = "const notice=el('runWarning');notice.hidden=!incomplete&&!M.dataLimitations&&M.outcome!=='no_solution';"
new = "const notice=el('runWarning');notice.hidden=!incomplete&&!M.dataLimitations&&M.outcome!=='no_solution'&&!(M.algorithm==='RHCR-ECBS'&&M.outcome==='failed');"
assert old in viewer or new in viewer
viewer = viewer.replace(old, new)
old = "if(!incomplete && M.dataLimitations)notice.textContent='ℹ '+M.dataLimitations;"
new = ("if(!incomplete && M.dataLimitations)notice.textContent='ℹ '+M.dataLimitations;\n"
       "  if(M.algorithm==='RHCR-ECBS' && M.outcome==='incomplete')notice.textContent=`⚠ RHCR incomplete: ${M.completedDeliveries??'?'} of ${M.tasks??'?'} deliveries recorded; simulation reached its 2000-step cap. Makespan for the full task set is not available.`;\n"
       "  if(M.algorithm==='RHCR-ECBS' && M.outcome==='failed')notice.textContent=`⚠ RHCR solver failed according to the source data. ${M.completedDeliveries==null?'No exported delivery trace.':M.completedDeliveries+' of '+M.tasks+' deliveries appear in the saved trace.'} This is not a successful complete planning run.`;")
assert old in viewer or "RHCR incomplete:" in viewer
viewer = viewer.replace(old, new)
old = "`${SCENARIO.id} · ${(SCENARIO.tasksStatus==='not_in_log'?'tasks unknown':SCENARIO.tasks.length+' tasks')} · ${SCENARIO.disturbances?.length||0} disturbances`"
new = "`${SCENARIO.id} · ${SCENARIO.tasks.length} tasks · ${SCENARIO.disturbances?.length||0} disturbances${SCENARIO.initialPositionsStatus?' · initial agent positions unavailable':''}`"
assert old in viewer or new in viewer
viewer = viewer.replace(old,new)
viewer_path.write_text(viewer, encoding='utf-8')

print('RHCR repair summary:', dict(summary))
print('Updated 380 RHCR scenarios and runs; comparison CSV and homepage data.')
