# Importing a new roadmap and scenario (v1.11)

Use `tools/add_dataset.py` when **both the map and its scenario are new**. To add results on an existing input, use [add_run.py](../tools/add_run.py) instead.

The tool does **not** solve MAPF, verify collision freedom or invent computation metrics. A new map and scenario must come with at least one independently supplied `run.json`.

## Quick test — synthetic unregistered example

Run from the repository root on Windows:

```cmd
py tools\add_dataset.py --map examples\new_dataset\map.json --scenario examples\new_dataset\scenario.json --run examples\new_dataset\run.json --id DemoSquare_DemoStraightPaths --collection demo-square --collection-label "Synthetic square demo" --dry-run
```

This validates without writing anything. The example uses a square with two agents travelling along parallel edges. Its paths are hand-defined and **not an independent research result**. It is not registered in the production catalog.

To test a complete import, repeat without `--dry-run` in a disposable clone or separate local branch; inspect the new Batch MAPF collection in `index.html`. Do **not** commit synthetic results to the public benchmark. After testing, discard changes to the catalog, generated adapters and new canonical files.

## Files from a contributing method

1. `map.json`: `worlds[0].edges` with unique positive edge IDs, integer from/to nodes and line `['L',x0,y0,x1,y1]` or arc `['A',cx,cy,r,startDeg,sweepDeg]` shapes. Units are metres, and shared node endpoints must agree within 1 mm. Travel direction uses the edge's `twoway` flag.
2. `scenario.json`: input-only scenario with unique `id` and `mapId`, type `batch_mapf` or `lifelong_pickdrop`, agents with known starting poses, tasks and/or fixed start-goal assignments. Do not copy solver-specific completion times or assignments into problem inputs.
3. `run.json`: actual output, with matching `metadata.scenarioId` and `metadata.mapId`, a truthful solver name, time-stamped plans and available outcome/metrics. Times are absolute seconds; omit unsupported metrics.

See [FORMAT.md](../FORMAT.md) for precise data conventions. Safe locations, vehicle footprints and method-specific traffic assumptions must be documented and checked separately.

## Register an original result

First preview:

```cmd
py tools\add_dataset.py --map C:\work\map.json --scenario C:\work\scenario.json --run C:\work\run.json --id MyMethod_MyMap_A4 --collection my-map-study --collection-label "My map study" --category batch --dry-run
```

Inspect its proposed entry, then repeat the command without `--dry-run`. The importer checks map geometry, referenced nodes, input consistency, plan structure, uniqueness and file conflicts; it appends exactly one run and one collection to `catalog.json` and creates the canonical JSON and generated offline JS files.

Additional methods on the *same* map/scenario should be added with `add_run.py --based-on MyMethod_MyMap_A4` so they reuse the same inputs.

## Verify before publication

```cmd
py tools\validate_run.py --catalog-entry MyMethod_MyMap_A4
py tools\regenerate_local_js.py --check
py tools\test_add_dataset.py
```

Inspect the animation and source metadata manually. Structural validation and approximate proximity warnings are **not a proof of collision freedom** or scientific comparability. Do not publish third-party inputs without the appropriate permissions.
