#!/usr/bin/env python3
"""Batch tests for equivalent vertex start and virtual SL post-goal tails."""
import json
import unittest
from pathlib import Path
from validate_run import Audit, validate

ROOT=Path(__file__).resolve().parents[1]
CATALOG=json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))

def registered(name):
    row=next(e for e in CATALOG['runs'] if e['id']==name)
    files=[json.loads((ROOT/row[key]).read_text(encoding='utf-8')) for key in ('run','scenario','map')]
    return row,files

class VirtualSafeLocationTests(unittest.TestCase):
    def test_equivalent_start_node_different_outgoing_edge(self):
        _, (run,scenario,roadmap)=registered('Msimp_A4_PSIPPPlus')
        a=Audit();validate(run,scenario,roadmap,a)
        self.assertEqual(a.errors,[])
        self.assertEqual(a.warnings,[])
        # Agent 3 leaves node 7 using -507 rather than the scenario's 708.
        self.assertNotEqual(run['plans'][2]['startRoad'],scenario['agents'][2]['start']['road'])

    def test_goal_reached_before_virtual_sl_tail(self):
        _,(run,scenario,roadmap)=registered('Mwrh1_SL_A5_PSIPPL')
        a=Audit();validate(run,scenario,roadmap,a)
        self.assertEqual(a.errors,[])
        self.assertEqual(a.warnings,[])
        self.assertNotEqual(run['plans'][0]['timePlan'][-1][2],1)

    def test_wrong_start_rejected_as_warning(self):
        _,(run,scenario,roadmap)=registered('Msimp_A4_PSIPPPlus')
        run['plans'][2]['startRoad']=102
        a=Audit();validate(run,scenario,roadmap,a)
        self.assertTrue(any('start pose differs' in x for x in a.warnings))

    def test_unreached_goal_still_warns(self):
        _,(run,scenario,roadmap)=registered('Mwrh1_SL_A5_PSIPPL')
        scenario['agents'][0]['goalNode']=123456789
        a=Audit();validate(run,scenario,roadmap,a)
        self.assertTrue(any('batch goal node 123456789 not reached' in x for x in a.warnings))

if __name__=='__main__':unittest.main()
