#!/usr/bin/env python3
"""Check inferred high-agent events and calibration against observed 1-10 agent states."""
import json
from pathlib import Path
from reconstruct_grid4_package_events import arrival_time, sample_before

ROOT=Path(__file__).resolve().parents[1]
roadmap=json.loads((ROOT/'data/maps/grid_map4_PSSIPL_two_way_top.json').read_text(encoding='utf-8'))
edges={e['id']:e for e in roadmap['worlds'][0]['edges']}
compared=0
by_type={'low':0,'high':0}
for runfile in sorted((ROOT/'data/runs').glob('Grid4_PSSIPL_S*_A*.json')):
    run=json.loads(runfile.read_text(encoding='utf-8'))
    md=run['metadata']
    n=md.get('agents')
    if n is None or md.get('timeOfFailure') is not None or not runfile.stem.endswith('_A'+str(n)):
        continue
    scenario=json.loads((ROOT/'data/scenarios'/f'{md["scenarioId"]}.json').read_text(encoding='utf-8'))
    tasks={t['id']:t for t in scenario['tasks']}
    events={(e['taskId'],e['type']):e['time'] for e in run.get('events',[]) if 'taskId' in e}
    for plan in run['plans']:
        if plan.get('kind')!='task':continue
        task=tasks[plan['taskId']]
        pk=arrival_time(plan,task['pickupNode'],edges,plan['startTime'])
        dr=arrival_time(plan,task['deliveryNode'],edges,pk)
        assert pk is not None and dr is not None
        for label,at in [('pickup',pk),('delivery',dr)]:
            recorded=events.get((task['id'],label))
            if recorded is None:
                # Some old low-agent traces terminate before the last planned delivery.
                continue
            calculated=sample_before(at,float(md.get('sampleTime',0.1)))
            assert abs(recorded-calculated)<1e-6,(runfile.name,task['id'],label,recorded,calculated)
            compared+=1
    by_type['high' if n>10 else 'low']+=1
    if n>10:
        assert md['completedDeliveries']==20
        assert md['eventTimeSource'].startswith('planned-waypoint')
        assert len(run['events'])==40
assert by_type=={'low':190,'high':190},by_type
assert compared==7599+190*40,(compared,by_type)
print('PASS: calibrated 7,599 observed events and 7,600 reconstructed events in 190 high-agent runs')
