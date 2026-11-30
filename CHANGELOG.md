# Changelog and archived technical notes

This document preserves the original v1.09 README, including the complete release history and technical caveats. The main [README](README.md) is now the shorter introduction for GitHub visitors. See [FORMAT.md](FORMAT.md) for the canonical JSON specification.

**Archive note:** References below to `original_archives/` refer to supplementary ZIP distributions, not to files included in the public GitHub repository.

---

# Archived README for release v1.09

**Quick start:** Extract the ZIP with its folder structure intact, then open `index.html` in a desktop browser. The catalog and simulations work locally without an HTTP server. The viewer loads only the selected run, rather than loading all 866 results at startup.


## v1.09 - Planned package events and virtual safe-location validation

- **Grid4 PSSIPL 11-20 agents:** 190 normal runs now include **7,600 plan-derived**
  pickup and delivery events (20 tasks x two events), so *Package stacks* is
  enabled. The previously misleading `metadata.completedDeliveries: 0` is
  corrected to **20**, matching the successfully reconstructed deliveries.
  The method is calibrated against **7,599 observed events** in 1-10 agent
  source runs at 0.1 s resolution (all matched). The new events are labelled
  `source: "planned-waypoint"`; they are **inferred from time plans**, not
  measurements from the simulator. No paths or original solver makespans were
  changed. Source states (`stateRuns`) remain absent for 11-20 agents.
- `tools/reconstruct_grid4_package_events.py` allows independent verification
  and is safe to rerun. `tools/test_reconstructed_package_events.py` tests the
  full calibration and all 190 reconstructed runs.
- **Validator:** start poses can be represented by different outgoing edges
  from the same graph node. Batch plans may visit their goal **before** a
  trailing movement to a virtual safe location (SL), rather than ending on
  the exact goal node. The validator now accounts for both while continuing
  to warn about genuinely inconsistent starts/goals. All 866 currently
  catalogued runs pass without warnings. `tools/test_validator_sl.py` tests
  both valid and intentionally invalid examples.
- `GITHUB_SETUP.md` describes a staged GitHub + GitHub Pages pilot, including
  the distinction between private repository review and public web hosting.

## v1.08 - Contribution template and validation tool

- `examples/minimal_batch_run.json`: a **small complete, valid** example using the actual
  existing Msimp A3 PSIPP trajectories, with nonessential fields removed. It is a
  **template only**, not a new method or a new benchmark result.
- `examples/catalog_entry_example.json`: a new-method catalog-entry template, intentionally
  not registered in the benchmark; it must be filled with a real algorithm result first.
- `examples/IMPORT_GUIDE.md`: a short workflow for contributors and AI assistants.
- `tools/validate_run.py`: a Python standard-library-only importer check. Validates
  run/scenario/map associations, plan structure, map road IDs and signed travel
  directions, time ordering, task/event references, and complete batch agent coverage.
  Optional `--check-conflicts` samples potential spatial proximity and only emits
  **warnings**, not a proof of collision freedom.
- `tools/test_validate_run.py`: repeatable negative and positive regression tests.

Quick validation commands (run from this folder):

```bash
python tools/validate_run.py --catalog-entry Msimp_A3_PSIPP
python tools/validate_run.py --run examples/minimal_batch_run.json \
  --scenario data/scenarios/Msimp_A3_batch.json --map data/maps/Msimp.json
python tools/test_validate_run.py
```

No original solver results, catalog entries, maps, or animations changed in v1.08.


## v1.07 - Explicit invalidated-plan display in failure recovery

- In recovery runs with recorded state code **90**, the stored old timePlan may
  continue after that state but is **not an executed trajectory**. The viewer
  now freezes the robot at its last pre-90 planned position, dims it, and adds
  a small **?** badge. This position is a visualization convention, **not
  measured physical telemetry**. The original timePlan is preserved unmodified.
- A contextual warning and the agent detail panel distinguish this invalidated
  old plan from executed motion; the task-plan timeline is shaded from state 90.
- For aborted recovery examples (including `S803_fail`) animation stops at the
  recorded simulation duration rather than the end of obsolete plan records.
- The original `S2021_fail` makespan **333.7 s** and **19/20 deliveries** are
  retained as recorded. No data or published results have been rewritten.

## v1.06 - Restored original RHCR task inputs and corrected outcomes

- All 380 Grid4 RHCR scenarios now contain exactly 20 tasks from the independent original `grid_map4.rhcr.tasks.txt`, not inferred executed waypoints. The 19 distinct source task files (one per seed; task rows identical for each fleet size) are included under `data/source_tasks/`. The original RHCR grid cell IDs are zero-based; roadmap node IDs equal cell ID + 1. Input task file columns are release step, pickup cell, delivery cell (0.5 seconds per source step); source release steps here are all zero.
- `data/runs/Grid4_RHCR_*.json` retains completed task assignments and observed pickup/delivery times as `taskResults` and `events`. Task IDs are matched back to the original task file using pickup/delivery locations. **Duplicate identical pairs cannot be individually identified** in the logs: those occurrences are associated with source IDs in ascending order of first observed pickup time, and this uncertainty is marked by `taskIdentityAmbiguous` and `legacyReconstructedTaskId`.
- Solver success and complete task delivery are distinct checks. The resulting RHCR set is **255 completed, 4 incomplete, 121 source failures**. Four source-status-`ok` runs reached the 2000-step cap with only 1, 1, 6, and 18 out of 20 deliveries; their previously misleading makespan values have been removed, and the old last-delivery time is retained as `lastRecordedDeliveryTime`. The comparison CSV and chart now exclude these four from successful-run statistics. Source failures remain failures even when an exported trace includes all 20 deliveries.
- In 25 failed runs no path output or initial vehicle positions were exported. The input task list and known number of agents are now provided, but starts and trajectories remain explicitly unavailable. No positions or completed deliveries are fabricated.
- The file `tools/rebuild_rhcr_source_tasks.py` provides a reproducible, idempotent rebuild from the bundled task-input files; after any canonical data edit use `tools/regenerate_local_js.py` to regenerate offline adapters.

## v1.05 — Input/output separation and dependent collection filtering

- The **Collection** dropdown now lists only collections belonging to the selected **Problem category**. Switching categories keeps the chosen collection if still applicable; otherwise it selects **All collections**.
- All task data inferred from a particular method's output (`assignedAgent`, `pickupTime`, `deliveryTime`, zero-based RHCR `pickupCell`/`deliveryCell`, and legacy `pickSeq`/`dropSeq`) have been removed from `data/scenarios/*.json` and preserved in the relevant `data/runs/*.json` as `taskResults`. Run-derived `auxiliaryWaypointAgents` and `incompleteTaskIds` also moved to run JSON. Existing run events, trajectories and metrics are unchanged.
- **Batch** scenarios retain `assignments`, since each agent's assigned start and goal are problem inputs. RHCR release steps are now recovered from the original input task files (see v1.06 above).
- This v1.05 limitation has been resolved for RHCR in v1.06: its original independent task inputs are now bundled. See `FORMAT.md` for the remaining duplicate-task identity and missing-start limitations.

## Data files

- `catalog.json`: complete index of scenarios, methods, available results and paths.
- `data/maps/*.json`: roadmap geometries (three logical environments; Grid4 has two method-specific representations).
- `data/scenarios/*.json`: input-only known initial agent positions, pickup/drop-off tasks (locations and available release constraints), and disturbances; not assignment or completion timestamps. RHCR scenarios with unavailable starts explicitly retain no initial positions.
- `data/source_tasks/*.txt`: 19 verbatim original Grid4 RHCR task-input lists (one per seed), provided for audit and reproducibility.
- `data/runs/*.json`: individual **run results**: recorded/planned paths, task assignments and times (`taskResults`), events, metadata, measurements and any sampled states that were available. Each run is a separate, directly readable JSON file.
- `data/local/catalog.js` and `data/local/runs/*.js`: **generated copies** that allow the same GUI to work from `file://` without needing a local web server. They are not additional independent results.

The GUI offers **View JSON** and **Download JSON** links for each run, plus scenario JSON. If you need a large collection, use the files from `data/runs/` directly. See `FORMAT.md` for the fields and limitations.

### Updating results

Treat the JSON files and `catalog.json` as canonical. After modifying or adding any of them, run:

```bash
python tools/regenerate_local_js.py
```

This regenerates the browser-compatible adapters and keeps the local GUI synchronized with the JSON. Both the HTML pages and the generated adapters can be used without an Internet connection.

### Optional HTTP use

To test the JSON-only loading path, start a server from this folder, e.g. `python -m http.server 8000`, then open `http://localhost:8000`. Under HTTP(S), the viewer loads JSON files on demand using the catalog.

## Collections

- **Lifelong MAPF / Grid4:** 19 distinct task seeds × 20 fleet sizes × two methods (760 runs). Method-specific maps and success criteria are retained.
- **Lifelong MAPF – Robust Recovery / Grid4:** 6 unexpected-failure runs (paired with the existing normal runs).
- **Lifelong MAPF – Robust Recovery / Mwrh1A:** 11 normal/recovery pairs plus one failure-without-replanning demonstration; incomplete runs are retained and labeled.
- **Lifelong MAPF / Mwrh1A 4×4:** one normal-operation demonstration, 100 agents / 200 tasks / seed 222.
- **Batch MAPF / Msimp and Mwrh1:** five fixed start-to-goal scenarios (3, 4, 5, 5, 10 agents) with published per-method comparisons.
- **Lifelong MAPF – Prescribed Delivery Order:** reserved for future additions.

**Interpretation:** Makespan is the elapsed time until the last successful delivery in a complete, successful run. RHCR failed/incomplete runs have no full-problem makespan (`null`); recovery failures from other sources may use the string `"Infinity"`. For failure without replanning, the trajectories shown after failure are *original planned trajectories*, not physically executable motion through a stopped vehicle. In the 100-agent demonstration, pickup and delivery events were reconstructed from plan stops; they are **not** sampled execution logs.

**Original MATLAB files:** optional archives are in `original_archives/`, where available. The large complete original Grid4 archives were distributed separately and are not required by the GUI.

## Batch MAPF — Msimp (new in v1.00)

The simple `Msimp` map includes three fixed start-to-goal scenarios (3, 4, 5 agents), with PSIPP, PSIPP+, PSIPP/CTC, and CCBS as four method rows per scenario. Each scenario is shared by all methods: it contains `agents[].startNode`, `agents[].goalNode`, and `assignments`; no pickup-delivery tasks exist.

**Published comparison:** the overview reports t_SOC (sum of costs), t_MKS (makespan), N_it (algorithm-specific iteration counts) and t_calc (ms) from the supplied RAS article table. The optimized C++ computation times are not inferred from MATLAB. The individual `run.json` retains the precise source MAT trajectories and, where possible, their source MAT objective values. Some PSIPP+ source values differ slightly from the publication, and both sets are retained explicitly (`metadata.publishedResults`).

For four and five agents, basic PSIPP and PSIPP/CTC have no full solution in the source table. The viewer shows partial route prefixes only, with a conspicuous warning. PSIPP/CTC is represented by copied PSIPP paths; separate CTC plans were not provided. Source MAT and map files are in `original_archives/batch_Msimp_original_files.zip`.

## Batch MAPF — Mwrh1 (added in v1.01)

The additional **Mwrh1_SL** roadmap has two fixed start-to-goal scenarios (5 and 10 agents). Each scenario includes five methods: PSIPP, PSIPP/CTC, PSIPP+, PSIPPL and CCBS. Their comparison values are transcribed from the accompanying RAS paper table into `batch_Mwrh1_RAS_table.csv`. Computation time is reported in **milliseconds** (including 670000 and 271000 ms for two of the 10-agent runs).

**Data availability:** PSIPP/CTC displays **copied PSIPP trajectories**, not the unavailable independent CTC trajectories. For the 10-agent scenario, PSIPP and PSIPP/CTC did not obtain complete plans; their saved partial paths can be toggled on for inspection, but are hidden by default.

**Road ID normalization:** The original map uses road ID `0`, whose reverse direction is encoded as the special signed ID `-1000000` in the MATLAB plan arrays. The viewer's normalized map changes that sole edge ID to `1000000` (both directions are then represented by `+1000000` and `-1000000`). The original unmodified map and MAT data are available in `original_archives/batch_Mwrh1_original_files.zip`.

For PSIPPL, saved trajectories can extend beyond the reported batch makespan, including safe-location travel. Source MAT values and RAS-table values are retained separately in run metadata where they differ.

## Batch robot footprints (v1.02)

The supplied `L` and `W` are **half-dimensions**, not full sizes. On **Msimp**, `L=0.35 m`, `W=0.35 m`, yielding a **0.70 × 0.70 m** footprint. On **Mwrh1_SL**, `L=0.24 m`, `W=0.12 m`, yielding **0.48 × 0.24 m**. These exact dimensions are stored in each batch run as `vehicle.halfLength`, `vehicle.halfWidth`, and full-size `vehicle.length`, `vehicle.width`; the viewer renders full-size rectangles. No extra safety margin is assumed for batch robots.

## Selected batch expansion (v1.04)

18 selected scenarios, 6 each from Mwrh1, Mwrh2 and Mgame, with PSIPP / PSIPPL / CCBS. Results include original MATLAB SOC, makespan, iteration counts and per-agent plans. MATLAB computation times excluded. The original time plans of PSIPPL may extend beyond first goal arrival; the viewer trajectory stops at the first goal, while the post-goal rows are retained as `fullSourceTimePlan` in JSON. For comparison all methods are visualized on one shared JSON roadmap per map family. CCBS originally used a GraphML graph, which may differ in several SL-related directions; the original computational graph is not falsely represented as identical. Failed solvers are marked `no_solution`.
