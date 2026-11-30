#!/usr/bin/env python3
"""Regression tests for new map/scenario/result import (temporary files only)."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = "examples/new_dataset"


class DatasetImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        sources = (
            "tools/add_dataset.py", "tools/add_run.py",
            "tools/validate_run.py", "tools/regenerate_local_js.py",
            "data/maps/Msimp.json", "data/scenarios/Msimp_A3_batch.json",
            "data/runs/Msimp_A3_PSIPP.json",
            f"{DEMO}/map.json", f"{DEMO}/scenario.json", f"{DEMO}/run.json",
        )
        for rel in sources:
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dest)
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        sample = next(x for x in catalog["runs"] if x["id"] == "Msimp_A3_PSIPP")
        mini = {"version": catalog.get("version"), "default": sample["id"],
                "runs": [sample], "collections": [{"id": "batch-msimp", "label": "Msimp"}]}
        (self.root / "catalog.json").write_text(
            json.dumps(mini, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.exec_script("tools/regenerate_local_js.py")

    def exec_script(self, script, *args, expected=0):
        proc = subprocess.run([sys.executable, script, *args], cwd=self.root,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, expected,
                         f"{script} {args}\n{proc.stdout}\n{proc.stderr}")
        return proc.stdout + proc.stderr

    def import_run(self, *flags, expected=0):
        return self.exec_script(
            "tools/add_dataset.py",
            "--map", f"{DEMO}/map.json",
            "--scenario", f"{DEMO}/scenario.json",
            "--run", f"{DEMO}/run.json",
            "--id", "DemoSquare_DemoStraightPaths",
            "--collection", "demo-square",
            "--collection-label", "Synthetic square demo",
            *flags, expected=expected)

    def test_dry_run_changes_nothing(self):
        paths = [self.root / "catalog.json", self.root / "data/local/catalog.js"]
        before = [p.read_bytes() for p in paths]
        self.assertIn("PASS: dry run", self.import_run("--dry-run"))
        self.assertEqual(before, [p.read_bytes() for p in paths])
        self.assertFalse((self.root / "data/maps/DemoSquare.json").exists())

    def test_full_import_and_regeneration(self):
        old_loader = self.root / "data/local/runs/Msimp_A3_PSIPP.js"
        before = old_loader.read_bytes()
        self.assertIn("PASS: registered", self.import_run())
        self.assertEqual(before, old_loader.read_bytes())
        cat = json.loads((self.root / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cat["runs"]), 2)
        self.assertEqual(len(cat["collections"]), 2)
        entry = cat["runs"][-1]
        self.assertEqual(entry["scenarioId"], "DemoSquare_A2_batch")
        self.assertEqual(entry["mapId"], "DemoSquare")
        self.assertEqual(entry["method"], "DemoStraightPaths")
        self.assertEqual(entry["metrics"]["makespan"], 2)
        self.assertNotIn("tSOC", entry["metrics"])
        for path in ("data/maps/DemoSquare.json", "data/scenarios/DemoSquare_A2_batch.json",
                     "data/runs/DemoSquare_DemoStraightPaths.json",
                     "data/local/runs/DemoSquare_DemoStraightPaths.js"):
            self.assertTrue((self.root / path).exists(), path)
        self.assertIn("PASS:", self.exec_script(
            "tools/validate_run.py", "--catalog-entry", entry["id"]))
        self.assertIn("PASS:", self.exec_script("tools/regenerate_local_js.py", "--check"))
        self.assertIn("exists", self.import_run(expected=1))

    def test_bad_geometry_rejected(self):
        path = self.root / DEMO / "map.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["worlds"][0]["edges"][1]["shape"][0][2] = 50
        path.write_text(json.dumps(value), encoding="utf-8")
        self.assertIn("conflicting coordinates", self.import_run(expected=1))
        self.assertFalse((self.root / "data/maps/DemoSquare.json").exists())

    def test_unknown_goal_rejected(self):
        path = self.root / DEMO / "scenario.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["assignments"][1]["goalNode"] = 9999
        path.write_text(json.dumps(value), encoding="utf-8")
        self.assertIn("unknown graph nodes", self.import_run(expected=1))

    def test_invalid_run_rejected(self):
        path = self.root / DEMO / "run.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["plans"][1]["timePlan"][0][1] = -99999
        path.write_text(json.dumps(value), encoding="utf-8")
        self.assertIn("Run validation failed", self.import_run(expected=1))

    def test_stale_adapters_rejected(self):
        (self.root / "data/local/catalog.js").write_bytes(b"stale")
        self.assertIn("outdated", self.import_run(expected=1).lower())
        self.assertFalse((self.root / "data/maps/DemoSquare.json").exists())

    def test_category_mismatch_rejected(self):
        self.assertIn("Batch scenario must use batch category",
                      self.import_run("--category", "lifelong", expected=1))

    def test_original_inputs_unchanged(self):
        paths = [self.root / DEMO / name for name in ("map.json", "scenario.json", "run.json")]
        before = [p.read_bytes() for p in paths]
        self.import_run()
        self.assertEqual(before, [p.read_bytes() for p in paths])


if __name__ == "__main__":
    unittest.main()
