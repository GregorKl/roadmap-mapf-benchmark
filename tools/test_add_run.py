#!/usr/bin/env python3
"""Regression tests for the import helper and stable offline regeneration.

Uses a private temporary copy of a real Msimp case; does not modify the
working benchmark, catalog, or existing research results.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_ID = 'Msimp_A3_PSIPP'
NEW_ID = 'IMPORT_TEST_Msimp_A3'


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for source in (
            'tools/add_run.py', 'tools/regenerate_local_js.py', 'tools/validate_run.py',
            'examples/minimal_batch_run.json', 'data/maps/Msimp.json',
            'data/scenarios/Msimp_A3_batch.json', 'data/runs/Msimp_A3_PSIPP.json',
        ):
            dest = self.root / source
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, dest)
        full = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
        entry = next(r for r in full['runs'] if r['id'] == BASE_ID)
        minimal = {'version': full.get('version'), 'default': BASE_ID,
                   'runs': [entry], 'collections': [
                       {'id': 'batch-msimp', 'label': 'Msimp'}]}
        (self.root / 'catalog.json').write_text(
            json.dumps(minimal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.run_cmd('tools/regenerate_local_js.py')

    def run_cmd(self, script, *args, expected=0):
        result = subprocess.run([sys.executable, script, *args],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected,
                         f'{script} {args}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}')
        return result.stdout + result.stderr

    def import_cmd(self, *args, expected=0):
        return self.run_cmd('tools/add_run.py', '--run',
                            'examples/minimal_batch_run.json', '--based-on',
                            BASE_ID, '--id', NEW_ID, *args, expected=expected)

    def test_validate_dry_run_and_import_only_changed_files(self):
        existing_loader = self.root / 'data/local/runs/Msimp_A3_PSIPP.js'
        original_loader = existing_loader.read_bytes()
        original_catalog = (self.root / 'catalog.json').read_bytes()
        original_adapter = (self.root / 'data/local/catalog.js').read_bytes()
        self.assertIn('PASS: dry run', self.import_cmd('--dry-run'))
        self.assertEqual((self.root / 'catalog.json').read_bytes(), original_catalog)
        self.assertEqual((self.root / 'data/local/catalog.js').read_bytes(), original_adapter)
        self.assertFalse((self.root / f'data/runs/{NEW_ID}.json').exists())
        self.assertIn('PASS: registered', self.import_cmd())
        self.assertEqual(existing_loader.read_bytes(), original_loader)
        updated = json.loads((self.root / 'catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(len(updated['runs']), 2)
        self.assertEqual(updated['runs'][-1]['id'], NEW_ID)
        self.assertEqual(updated['runs'][-1]['metrics']['status'], 'completed')
        self.assertNotIn('tSOC', updated['runs'][-1]['metrics'])
        self.assertEqual((self.root / f'data/runs/{NEW_ID}.json').read_bytes(),
                         (self.root / 'examples/minimal_batch_run.json').read_bytes())
        self.assertIn('PASS:', self.run_cmd('tools/validate_run.py',
                        '--catalog-entry', NEW_ID))
        self.assertIn('PASS:', self.run_cmd('tools/regenerate_local_js.py', '--check'))
        self.assertIn('already exists', self.import_cmd(expected=1))

    def test_windows_line_endings_do_not_trigger_writes(self):
        original_loader = self.root / 'data/local/runs/Msimp_A3_PSIPP.js'
        catalog_adapter = self.root / 'data/local/catalog.js'
        for file in (original_loader, catalog_adapter):
            file.write_bytes(file.read_bytes().replace(b'\n', b'\r\n'))
        before = (original_loader.read_bytes(), catalog_adapter.read_bytes())
        self.assertIn('PASS:', self.run_cmd('tools/regenerate_local_js.py', '--check'))
        self.assertIn('updated 0 file(s)', self.run_cmd('tools/regenerate_local_js.py'))
        self.assertEqual(before, (original_loader.read_bytes(), catalog_adapter.read_bytes()))

    def test_outdated_adapter_detected_and_repaired(self):
        loader = self.root / 'data/local/runs/Msimp_A3_PSIPP.js'
        loader.write_bytes(loader.read_bytes() + b'// stale\n')
        self.assertIn('OUTDATED:', self.run_cmd('tools/regenerate_local_js.py', '--check', expected=1))
        self.assertIn('updated 1 file(s)', self.run_cmd('tools/regenerate_local_js.py'))
        self.assertIn('PASS:', self.run_cmd('tools/regenerate_local_js.py', '--check'))

    def test_mismatched_solver_is_rejected_without_writes(self):
        original = (self.root / 'catalog.json').read_bytes()
        message = self.import_cmd('--method', 'NotPSIPP', expected=1)
        self.assertIn('disagrees', message)
        self.assertEqual(original, (self.root / 'catalog.json').read_bytes())
        self.assertFalse((self.root / f'data/runs/{NEW_ID}.json').exists())

    def test_invalid_run_is_rejected(self):
        broken = json.loads((self.root / 'examples/minimal_batch_run.json').read_text(encoding='utf-8'))
        broken['plans'][0]['startRoad'] = 999999
        invalid = self.root / 'invalid.json'
        invalid.write_text(json.dumps(broken), encoding='utf-8')
        response = self.run_cmd('tools/add_run.py', '--run', 'invalid.json',
                                '--based-on', BASE_ID, '--id', NEW_ID,
                                expected=1)
        self.assertIn('Validation failed', response)
        self.assertEqual(len(json.loads((self.root / 'catalog.json').read_text())['runs']), 1)
        self.assertFalse((self.root / f'data/runs/{NEW_ID}.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
