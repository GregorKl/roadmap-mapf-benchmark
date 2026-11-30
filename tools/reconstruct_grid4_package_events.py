#!/usr/bin/env python3
"""Reconstruct Grid4 PSSIPL pickup/delivery events from source waypoint plans.

For pre-existing normal runs with 11-20 agents, the original Matlab trace has
no sampled load-state data. Plan-derived events enable package animation.
The algorithm was calibrated against every observed event in the 1-10 agent
Grid4 runs (7,599 exact matches at 0.1 s resolution). No agent trajectory,
solver timing, or reported makespan is changed.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / 'data/maps/grid_map4_PSSIPL_two_way_top.json'
EPS = 1e-7


def arrival_time(plan, target_node, edges, after):
    """First waypoint that arrives at node, not an earlier unrelated passage."""
    for t, signed_edge, fraction in plan.get('timePlan', []):
        if t < after - EPS or abs(fraction - 1) > 1e-6:
            continue
        edge = edges[abs(signed_edge)]
        arrived = edge['to'] if signed_edge > 0 else edge['from']
        if arrived == target_node:
            return t
    return None


def sample_before(arrival, dt):
    """Corresponding 0.1s sample preceding arrival (as in stored load states)."""
    return round(max(0, (math.ceil((arrival - EPS) / dt) - 1) * dt), 9)


def reconstruct(run, scenario, edges):
    tasks = {t['id']: t for t in scenario.get('tasks', [])}
    dt = float(run['metadata'].get('sampleTime', 0.1))
    makespan = run['metadata'].get('makespan')
    events = []
    task_results = {tr['taskId']:tr for tr in run.get('taskResults', [])}
    for p in sorted(run['plans'], key=lambda p:p.get('taskId',0)):
        if p.get('kind') != 'task' or p.get('taskId') not in tasks:
            continue
        task = tasks[p['taskId']]
        pickup = arrival_time(p, task['pickupNode'], edges, p['startTime'])
        delivery = arrival_time(p, task['deliveryNode'], edges, pickup if pickup is not None else float('inf'))
        if pickup is None or delivery is None:
            raise ValueError(f'{run["metadata"]["runId"]}: no valid pickup-delivery waypoint for task {task["id"]}')
        pickup_sample, delivery_sample = sample_before(pickup, dt), sample_before(delivery, dt)
        if pickup_sample > delivery_sample or not isinstance(makespan,(int,float)):
            raise ValueError(f'{run["metadata"]["runId"]}: invalid event time for task {task["id"]}')
        # Do not treat unexecuted suffixes after the observation horizon as deliveries.
        tr = task_results.setdefault(task['id'], {'taskId':task['id']})
        tr['assignedAgent'] = p['agent']
        tr['pickupTime'] = pickup_sample
        if pickup_sample <= makespan + dt:
            events.append({'time':pickup_sample,'agent':p['agent'],'type':'pickup',
                           'taskId':task['id'],'source':'planned-waypoint'})
        if delivery_sample <= makespan + dt:
            tr['deliveryTime'] = delivery_sample
            events.append({'time':delivery_sample,'agent':p['agent'],'type':'delivery',
                           'taskId':task['id'],'source':'planned-waypoint'})
    events.sort(key=lambda e: (e['time'],0 if e['type']=='pickup' else 1,e['taskId']))
    return events, list(sorted(task_results.values(),key=lambda x:x['taskId']))


def main():
    roadmap=json.loads(MAP.read_text(encoding='utf-8'))
    edges={e['id']:e for e in roadmap['worlds'][0]['edges']}
    updated=0
    eligible=0
    details=[]
    for path in sorted((ROOT/'data/runs').glob('Grid4_PSSIPL_S*_A*.json')):
        run=json.loads(path.read_text(encoding='utf-8'))
        md=run['metadata']
        n=md.get('agents')
        if not (isinstance(n,int) and 11 <= n <= 20 and md.get('timeOfFailure') is None
                and path.stem.rsplit('_', 1)[-1]==f'A{n}'):
            continue
        scenario=json.loads((ROOT/'data/scenarios'/f'{md["scenarioId"]}.json').read_text(encoding='utf-8'))
        evs,trs=reconstruct(run,scenario,edges)
        eligible += 1
        if len(evs)!=40 or sum(ev['type']=='delivery' for ev in evs)!=20:
            raise ValueError(f'{path.name}: expected 40 events/20 deliveries; found {len(evs)}')
        if run.get('events'):
            if run['events'] != evs or md.get('eventTimeSource') != 'planned-waypoint (0.1s resolution; not measured execution)' or md.get('completedDeliveries') != 20:
                raise ValueError(f'{path.name}: existing event data differs from deterministic reconstruction')
            continue
        md['completedDeliveries']=20
        md['eventTimeSource']='planned-waypoint (0.1s resolution; not measured execution)'
        run['events']=evs
        run['taskResults']=trs
        path.write_text(json.dumps(run,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        updated+=1
        details.append((md['runId'],evs[-1]['time'],md['makespan']))
    if eligible != 190:
        raise ValueError(f'Expected exactly 190 normal high-agent Grid4 PSSIPL runs, found {eligible}')
    print('Verified',eligible,'high-agent Grid4 PSSIPL runs; newly reconstructed',updated)
    print('Examples',details[:3],details[-3:])

if __name__=='__main__':
    main()
