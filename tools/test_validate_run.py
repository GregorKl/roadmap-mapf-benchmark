#!/usr/bin/env python3
"""Focused self-tests for importer validation; no external dependencies."""
import copy
import json
import unittest
from pathlib import Path
from validate_run import Audit, validate

ROOT = Path(__file__).resolve().parents[1]


def data(relpath):
    return json.loads((ROOT / relpath).read_text(encoding='utf-8'))


class ImporterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = data('examples/minimal_batch_run.json')
        cls.scenario = data('data/scenarios/Msimp_A3_batch.json')
        cls.roadmap = data('data/maps/Msimp.json')

    def audit(self, mutate=None, geometric=False, clearance=0.05):
        run = copy.deepcopy(self.base)
        if mutate:
            mutate(run)
        result = Audit()
        validate(run, self.scenario, self.roadmap, result, geometric=geometric, clearance=clearance)
        return result

    def test_minimal_valid(self):
        r = self.audit()
        self.assertEqual(r.errors, [])
        self.assertEqual(r.warnings, [])

    def test_scenario_reference(self):
        r = self.audit(lambda d: d['metadata'].update(scenarioId='wrong'))
        self.assertTrue(any('scenarioId' in msg for msg in r.errors))

    def test_unknown_edge(self):
        r = self.audit(lambda d: d['plans'][0]['timePlan'][0].__setitem__(1, 987654321))
        self.assertTrue(any('does not exist' in msg for msg in r.errors))

    def test_reverse_one_way(self):
        m = copy.deepcopy(self.roadmap)
        m['worlds'][0]['edges'][0]['twoway'] = False
        run = copy.deepcopy(self.base)
        run['plans'][0]['startRoad'] = -102
        r = Audit()
        validate(run, self.scenario, m, r)
        self.assertTrue(any('one-way' in msg for msg in r.errors))

    def test_time_order(self):
        r = self.audit(lambda d: d['plans'][0]['timePlan'][1].__setitem__(0, -3.0))
        self.assertTrue(any('invalid time' in msg for msg in r.errors))

    def test_missing_batch_plan(self):
        r = self.audit(lambda d: d['plans'].pop())
        self.assertTrue(any('no plan for agents' in msg for msg in r.errors))

    def test_proximity_sampling(self):
        def colocate(d):
            # Deliberately duplicate the first agent's route onto the second.
            second = copy.deepcopy(d['plans'][0])
            second['agent'] = 2
            d['plans'][1] = second
        r = self.audit(colocate, geometric=True)
        self.assertTrue(any('POSSIBLE proximity' in msg for msg in r.warnings))


if __name__ == '__main__':
    unittest.main()

# Additional tests are dynamically attached before unittest.main() only when
# this module is imported by a test runner; explicit CLI uses the standalone
# regression file test_validator_sl.py.
