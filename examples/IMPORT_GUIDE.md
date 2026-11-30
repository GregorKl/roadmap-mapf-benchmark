# Contributing another algorithm's result

The canonical benchmark is **map + input scenario + method-specific run**.
The included minimal example uses **the actual PSIPP plans** from the existing
`Msimp_A3_PSIPP` benchmark entry, with nonessential metadata removed. It is a
**format example, not a new algorithm or a new measured result**. The example
is **not registered** in the catalog.

For an entirely **new roadmap and scenario**, start with [NEW_DATASET_GUIDE.md](NEW_DATASET_GUIDE.md) and `tools/add_dataset.py` instead.

## Quick import (recommended)

Use the **standard-library-only** helper from the repository root. Start with
an **independent run JSON produced by your algorithm**. The baseline ID tells
the helper **which existing map and scenario to reuse**; it does *not* copy
another solver's results, plans, or metrics.

On Windows (where the Python launcher is `py`):

```cmd
py tools\add_run.py --run my_method_result.json --based-on Msimp_A3_PSIPP --id MyMethod_Msimp_A3 --dry-run
```

When validation passes and the preview is correct, omit `--dry-run`:

```cmd
py tools\add_run.py --run my_method_result.json --based-on Msimp_A3_PSIPP --id MyMethod_Msimp_A3
```

On other systems, replace `py` with `python` and use `/` in paths.
The script checks the new result against the existing scenario and map,
rejects duplicate IDs, copies the run to `data/runs/`, adds one new catalog
record, and regenerates the **changed** offline JavaScript adapters. It does
not change existing solver results. `run.metadata.solver` must name the actual
method. Optionally add `--label "Readable name"` or `--configuration "..."`.

Review your result in the local `index.html` first. Use the existing scenario
row to compare the new method with earlier results. **Do not commit a test
copy** of an existing solver as a new independent result. Scientific validity
(e.g. collision freedom and compatible solver assumptions) requires separate
verification; structural validation does not establish it.

A quick consistency check after importing is:

```cmd
py tools\regenerate_local_js.py --check
py tools\validate_run.py --catalog-entry MyMethod_Msimp_A3
```

The manual steps below remain as a more detailed explanation of the format.
They can also be used for workflows needing custom handling.

## 1. Choose an existing input

For a small, reproducible batch example:

- Map: `data/maps/Msimp.json`
- Scenario: `data/scenarios/Msimp_A3_batch.json`
- Existing method: `data/runs/Msimp_A3_PSIPP.json`
- Minimal sample: `examples/minimal_batch_run.json`

Reuse both the map and the scenario unchanged for a method-to-method comparison.
Keep the scenario's original **agent IDs, start/goal locations, tasks, and
constraints**. Do not write output-dependent assignments/timestamps into the
scenario. Do not silently substitute another method's roadmap if traffic
rules, node IDs, or edge geometry differ.

For other scenarios (e.g. lifelong pickup/delivery), use the same run schema
and optionally include `events` and `taskResults`, referencing task IDs from
the input. See `FORMAT.md` for the time, direction, and lifecycle conventions.

## 2. Convert the result

Copy the minimal run to, for example, `data/runs/MyMethod_Msimp_A3.json`.
**Replace the sample paths, solver name, makespan, and outcome** with values
from your own method. Never relabel the copied PSIPP paths as an independent
result. Times are absolute seconds; a signed roadmap edge ID gives travel
direction; `loc` is a fraction in [0, 1] in that direction. In batch mode,
end each agent's executed path at its assigned destination. Unsupported
metrics should be **omitted or null**, not invented.

Minimum run fields:

```json
{
  "formatVersion": "mapf-viewer-0.6",
  "metadata": {
    "scenarioId": "Msimp_A3_batch",
    "mapId": "Msimp",
    "agents": 3,
    "solver": "MyMethod",
    "outcome": "completed",
    "makespan": 11.3,
    "timeUnit": "s"
  },
  "plans": [
    {"kind":"batch", "agent":1, "startTime":0,
     "startRoad":102, "startLoc":0,
     "timePlan":[[2,102,1],[4,206,1]]}
  ]
}
```

**The snippet is structural only:** `11.3` and the short path are illustrative,
not a new verified result, and it is **not a completed 3-agent run**.
Use the fully populated `minimal_batch_run.json` for a complete, valid example.

## 3. Validate before registering

Run from the benchmark's root directory (Python >= 3.9, no pip packages):

```bash
python tools/validate_run.py \
  --run examples/minimal_batch_run.json \
  --scenario data/scenarios/Msimp_A3_batch.json \
  --map data/maps/Msimp.json
```

For your own imported run, substitute its filename after `--run`.
The command exits with code **0** for structural PASS, **1** when validation
finds errors, and **2** for incorrect commands/unreadable files. Warnings do
not fail validation. For an AI-readable report append `--json-report`.

Optional, approximate *centre-distance proximity* scan:

```bash
python tools/validate_run.py \
  --run examples/minimal_batch_run.json \
  --scenario data/scenarios/Msimp_A3_batch.json \
  --map data/maps/Msimp.json \
  --check-conflicts --step 0.1 --clearance 0.3
```

This detects some possible collisions and warns about close approaches. It
**does not certify collision freedom**: it samples positions in time, assumes
piecewise edge motion, uses centre distance rather than exact oriented robot
footprints, and ignores unsampled interactions and method-specific safety
rules. For runs containing multiple plans per agent (e.g. historical plans,
replanning, or recovery), it deliberately skips geometric sampling because
execution precedence may not be recoverable. Method-specific collision tests
are still necessary for scientific claims. Keep the supplied roadmap as the
**visualization map**; it need not reproduce every solver's full assumptions.

## 4. Register for the offline viewer

Use `examples/catalog_entry_example.json` as a template for **one new entry**
in the `runs` array of `catalog.json`. Set a unique ID and correct references,
including `localRunScript`. Do not create an additional scenario file when the
input problem is already present. Set numeric metrics only when verified.
Then run:

```bash
python tools/regenerate_local_js.py
python tools/validate_run.py --catalog-entry MyMethod_Msimp_A3
```

This regenerates the offline `data/local` adapters. Open `index.html` in the
browser and locate the new method under the same scenario as the originals.
The validator checks input references, agent IDs, road IDs/directions, time
ordering, optional event task IDs, and batch completeness. Check the animated
result manually as an additional visual QA step.

**Important:** The example catalog entry is not inserted into `catalog.json`.
Do that only after adding a genuinely new method's output.

**Special graph endpoints:** Batch plans may begin at the same vertex with a
new outgoing edge, and PSIPPL paths may continue beyond the goal toward a
virtual safe location. The validator accepts those representations while
checking that the input start is respected and the assigned goal is visited.
It does not assume that every extra post-goal waypoint is executed.
