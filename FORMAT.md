# Roadmap MAPF viewer — data format (v0.6)

This is a **small initial exchange format**, not a universal MAPF specification.
The baseline viewer reads three separate JSON documents plus a catalog:

- `map.json` — roadmap geometry and optional safe locations.
- `scenario.json` — **inputs**: initial agent positions, task set and disturbances.
- `run.json` — **output**: plans, sampled states, events and metrics.
- `catalog.json` — indexes runs and points to the corresponding files.

A scenario may be reused by several runs from different algorithms. In this example,
`S123_failNoReplan` and `S123_fail` point to **the same** `S123_fail.json` scenario.
`S123_normal` and `S123_fail` share the same starts and task set but have different
disturbance lists, so they are separate scenario files.


## v1.08 - Validating independently contributed runs

Start with `examples/minimal_batch_run.json`, a validated compact copy of the
existing Msimp A3 PSIPP plans (not new research data). Instructions and an
example catalog record are in `examples/IMPORT_GUIDE.md`. Validate the
standalone result before adding it to `catalog.json`:

```bash
python tools/validate_run.py --run examples/minimal_batch_run.json \
  --scenario data/scenarios/Msimp_A3_batch.json --map data/maps/Msimp.json
```

Run `python tools/validate_run.py --catalog-entry Msimp_A3_PSIPP` to validate
an existing catalog entry and its input files. Exit codes are 0 for structural
PASS, 1 for found errors, and 2 for invalid command or unreadable inputs.
`--json-report` is useful to external AI import agents. Optional
`--check-conflicts --step 0.1 --clearance 0.3` samples possible centre-distance
proximities **only as warnings**; this does not implement a complete MAPF
collision checker or replace verification under the submitting algorithm's
physical footprint, timing, and roadmap assumptions. For multiple planned
alternatives per robot, proximity sampling is skipped rather than assuming
which history was executed.


## v1.07 - State 90 and execution-aware playback

Some historical failure-recovery exports include state code 90, denoting an
invalid/unspecified continuation with no independently valid trajectory after
that time. The old saved `timePlan` must be preserved for provenance but must
not be animated as executed motion. The viewer holds the last pre-90 **planned**
pose and annotates it with `?`; this is **not a measured stop position**. For
truncated failure runs, `metadata.duration` caps the playback horizon.

## v1.06 - Source-derived RHCR inputs, output association, and completion

For the **Grid4 RHCR** collection, the 380 scenario JSONs were rebuilt from the original input files `grid4/tasks_<index>/agents_<count>/grid_map4.rhcr.tasks.txt` in the supplied `grid4.zip`. One verbatim input task list per seed (19 seeds) is now bundled in `data/source_tasks/Grid4_RHCR_S<seed>.txt`. The task inputs were identical across fleet sizes for each seed. Each list has 20 lines in source order:

```text
releaseStep pickupCell deliveryCell
0 564 584
```

The first column is the source task release step, using 0.5 seconds per step. The zero-based RHCR cell IDs are mapped to roadmap nodes by `node = cell + 1`. Therefore that sample line becomes:

```json
{"id": 1, "pickupNode": 565, "deliveryNode": 585, "releaseTime": 0.0}
```

The independent source task list is now the canonical task *input*, even when a solver failed before exporting trajectories. `scenario.tasksStatus` is `from_original_task_file`. Each scenario also has `agentCount`; if initial locations were not exported (25 failed RHCR runs), `agents` remains empty and `initialPositionsStatus` reports that limitation. No initial locations are synthesized.

`run.taskResults` and `run.events` remain method outputs. Their `taskId` references the original scenario list. Task IDs were associated by matching pickup/delivery location pairs to the original input list. When a pair occurs more than once, the individual source instance is indistinguishable: executed occurrences are matched to the lowest available source ID in pickup-time order. Such `taskResults` contain `taskIdentityAmbiguous: true` and a `legacyReconstructedTaskId` to retain the prior output-specific numbering. This is a traceability convention, **not proof of unique identity or original assignment order**.

A complete successful RHCR run requires both a successful source solver status and 20 delivered tasks. Across 380 RHCR runs, 255 meet both conditions, 4 have source status `ok` but end at the 2000-step limit with fewer than 20 deliveries (`outcome: incomplete`), and 121 have a source solver failure (`outcome: failed`). A failed solver may have delivered all 20 tasks in its exported trace before failing elsewhere; it is still a failed source run. An incomplete/failed run has `metadata.makespan: null`, not a numerical full-problem makespan; its saved observation duration and, where available, last recorded delivery remain distinct. The homepage study CSV and chart use this consistent success definition. Original paths, states, source status, and time measurements are retained.

The bundled `tools/rebuild_rhcr_source_tasks.py` re-applies the transformation without changing already remapped IDs. Run `python tools/regenerate_local_js.py` after data changes to rebuild offline adapters.

---

## v1.05 — Canonical scenario inputs versus run outputs

**A scenario contains problem inputs.** For `lifelong_pickdrop`, tasks specify an `id` and target locations (`pickupNode` and `deliveryNode`), optionally `releaseTime`, `pickupWait`, `deliveryWait` or explicit constraints such as deadlines when sourced. Do not invent unavailable release times. The algorithm's task assignment and observed/planned completion timestamps belong to the **run**.

Example scenario task:

```json
{"id":1,"pickupNode":565,"deliveryNode":585}
```

Example corresponding run field (all optional, populated only if available):

```json
"taskResults": [{
  "taskId": 1, "assignedAgent": 1, "pickupTime": 12, "deliveryTime": 30.5,
  "sourceGridCells": {"pickup": 564, "delivery": 584}
}]
```

Here `sourceGridCells` retains the RHCR logger's zero-based grid indices solely for traceability; the scenario uses graph node IDs and does not duplicate those grid indices. The previous `pickSeq` / `dropSeq` fields are preserved **verbatim** as `taskResults[].sourceSequence` for older PSSIPL datasets; their semantics are not declared standard inputs. Previously scenario-level `auxiliaryWaypointAgents` and `incompleteTaskIds` also live in the corresponding `run.json`. Existing `events` still provide the time-indexed pickup/delivery information used by the viewer; `taskResults` is a convenient per-task summary. All existing plans and metrics are preserved.

For **batch MAPF**, `assignments` are **inputs** defining each agent's fixed start and goal. They therefore remain in `scenario.json`. For lifelong tasks, `assignedAgent` remains a **run output**.

**Updated in v1.06:** RHCR–ECBS task inputs have since been restored from the original input files. The outstanding caveats concern ambiguous IDs for duplicate identical tasks and missing initial positions in 25 failed runs (see above).

**Filtering behavior:** Category limits the available Collection choices, and a previously selected Collection is reset to All collections only if it is not available in the new category. JSON source files are canonical; after any modification regenerate offline local adapters with `python tools/regenerate_local_js.py`.

---

## 1. Roadmap (`map.json`)

An object with `worlds[0].edges`. Each edge needs a unique positive `id`, `from`,
`to`, and `shape` (`[["L",x0,y0,x1,y1]]` or `[["A",cx,cy,r,startDeg,sweepDeg]]`).
The optional `twoway` field indicates whether reverse travel is permitted.
Coordinates are in metres and angles are in degrees.

`safe_locations` may specify positions on roads (`road`, `at`, etc.) and can be
ignored by algorithms that do not use that concept. Its capacity / virtual
semantics are **not universal benchmark rules** at this stage.

## 2. Scenario (`scenario.json`)

Example (task list shortened):

```json
{
  "formatVersion": "mapf-scenario-0.1",
  "id": "S123_fail",
  "type": "lifelong_pickdrop",
  "seed": 123,
  "agents": [
    {"id": 1, "start": {"road": 39, "loc": 0.8}},
    {"id": 2, "start": {"road": 4341, "loc": 0.5}}
  ],
  "tasks": [
    {"id": 1, "pickupNode": 19, "deliveryNode": 13,
     "releaseTime": 0, "pickupWait": 2, "deliveryWait": 3,
     "pickSeq": 1, "dropSeq": 6}
  ],
  "disturbances": [
    {"time": 23.5, "type": "agent_failure", "agent": 8, "permanent": true}
  ]
}
```

`agents[].start` uses a **signed road ID** and normalized location `loc` between
0 and 1, measured in the indicated travel direction. The standard initial poses
here were recovered from the **first `Nagents` `taskSol` entries** in the MATLAB
files (`agvID`, `startRID`, `startLOC`), *not* from the later replanning paths.

`tasks` are sorted by `id`, because their row order in MATLAB varies among
runs even when tasks are identical. `releaseTime`, `pickupWait`, and
`deliveryWait` are in seconds. The original example data also includes
`pickSeq` and `dropSeq`; these are preserved for reproducibility but their
interpretation is **not imposed on other algorithms** by the viewer.

`disturbances` is optional (use `[]` if none). An `agent_failure` stops the
identified agent at its own position at the specified time. Thus the location
of that failed agent is **run-dependent** even if the failure time and agent ID
are the same. No fixed-path failure agent is assumed in the current examples.

## 3. Run (`run.json`)

Minimal example:

```json
{
  "formatVersion": "mapf-viewer-0.6",
  "metadata": {"agents": 2, "makespan": 10.0, "scenarioId": "my_scenario"},
  "plans": [
    {"kind": "task", "agent": 1, "startTime": 0,
     "startRoad": 12, "startLoc": 0.3,
     "timePlan": [[2.0,12,1.0],[4.0,15,1.0]]}
  ]
}
```

Each plan has `kind`, `agent`, `startTime`, `startRoad`, `startLoc`, and `timePlan`.
`timePlan` rows are absolute-time `[seconds, signedEdgeId, normalizedLoc]`
triples. Positive edge ID follows `from -> to` in `map.json`; negative ID is
reverse traversal on a bidirectional edge. For a negative ID, `loc` grows
from 0 to 1 **in the reverse travel direction**. Repeated positions model
waiting. A newer plan replaces an older active plan, but old plans may remain
as history. When both task and recovery plans have the same start time, this
viewer gives precedence to the task plan.

`metadata.makespan` is the **value saved by the algorithm**, not recomputed
from plan endpoints. It is a JSON number for successful runs and the string
`"Infinity"` when the MATLAB source contains `Inf` (which JSON cannot encode
as a number). The viewer prints **∞ s** for `"Infinity"`. For such incomplete
runs, `metadata.duration` is a **separate** observation / playback length,
e.g. 420 s, and is not a makespan.

Other optional run fields: `vehicle` (`length`, `width`, `safetyMargin`),
`events` (`pickup`/`delivery`, time, agent and optional taskId), `stateRuns`,
and `stateLegend`. These can be omitted by other algorithms. This particular
MATLAB export infers pickups and deliveries from channel 8 of `stateData`:
`240 -> 241` is pickup and `241 -> 240` delivery (sample time `Ts`).

`run.json` stores **planned** positions. It is not guaranteed to contain exact
executed trajectories if the simulator slows or stops agents locally. For
`S123_failNoReplan`, some planned positions after failure would collide;
actual execution is not reconstructed. The incomplete run has 8 of 20
deliveries and 420 s of observation.

**Plan-derived package events (v1.09):** In the 190 normal Grid4 PSSIPL
runs with 11-20 agents, the source files contain complete time plans but no
sampled load-state series. The benchmark reconstructs pickup and delivery
arrivals by matching each task's `pickupNode` and `deliveryNode` against the
signed edge endpoints of that task plan. For consistency with existing 0.1 s
load-state logs, a node arrival is assigned to the immediately preceding
sample (`ceil(t/0.1)-1` tenths of a second). 7,599 original sampled events
for runs with 1-10 agents matched this rule. The 7,600 reconstructed events
use `events[].source = "planned-waypoint"` and
`metadata.eventTimeSource = "planned-waypoint (0.1s resolution; not measured execution)"`.
`taskResults[].assignedAgent`, `.pickupTime` and `.deliveryTime` hold the
same plan-derived association/times. In this collection only, full recorded
agent trajectories still cannot be inferred from these events; the animation
is explicitly **planned execution**, not measured motion.

**Virtual SL waypoints and validation:** A batch solver may start from the
same node using a different outgoing edge than the scenario's nominated
`agents[].start.road` (both at loc 0). Such plans have equivalent graph start
positions. PSIPPL may also continue after reaching `agents[].goalNode`,
ending at an intermediate position on a virtual safe-location edge. For batch
validation, reaching the goal at **any recorded waypoint** is sufficient;
requiring the last path point to equal the goal would incorrectly flag these
correct source plans. For interior starting positions, the validator still
requires the same edge and location.

## 4. Multi-run catalog

```json
{
  "version": "0.6",
  "default": "S123_fail",
  "runs": [
    {"id": "S123_fail", "label": "S123 · AGV 8 failure / replanning",
     "scenarioId": "S123_fail", "seed": 123,
     "map": "maps/Mwrh1A_SL3mod2.json",
     "scenario": "scenarios/S123_fail.json",
     "run": "results/S123_fail.json"}
  ]
}
```

On a website (e.g. GitHub Pages), `index.html` fetches `catalog.json` and
the viewer loads the selected `run.json` on demand. When opened with `file://`,
the same HTML pages use `data/local/catalog.js` and one generated local run
adapter at a time; the project does **not** embed every run into HTML.
To update these local adapters after JSON edits, run
`python tools/regenerate_local_js.py` (Python standard library only).

Manual file selection also works without a server: choose map and run JSON;
scenario JSON is optional for viewing legacy or external plans.

## 5. Scope

This first version documents these examples. More universal scenario types
(batch MAPF, prescribed sequences, fixed-path disturbances) and independent
collision / execution validation are future work, not implicit requirements
of the current files.

## Benchmark overview and catalog (v0.7)

The benchmark home page is `index.html`. The interactive run player is
`viewer.html?run=<runId>` (the query is optional). The viewer defaults to the
**Tasks and payload** timeline. Both HTML files include the supplied runs for
offline opening; when hosted using HTTP(S), the catalog and its JSON assets
can be loaded dynamically instead.

The catalog `runs` array additionally accepts the following optional fields:

- `collection`: collection identifier (e.g. `robust-paper`). `collections`
  defines labels and descriptions. A collection is an origin/group of examples,
  not a new MAPF problem category.
- `category` and `categoryLabel`: problem family, e.g. `lifelong` or
  `lifelong-failures`. Other examples may add batch families without changing
  the viewer code.
- `scenarioLabel`, `mapLabel`: overview display names. Scenarios with the same
  `scenarioId` share an input problem; each algorithm can add multiple runs.
- `method`: algorithm label, separate from optional `configuration`. For
  instance, `PSSIPL` + `MCCBS recovery enabled` is one run configuration,
  **not** a claim that MCCBS planned every lifelong transport task.
- `metrics`: display values such as `makespan`, `completedDeliveries`,
  `totalTasks`, `planningLogEntries`, `computationTime`. Missing optional
  metrics are shown as an em dash.

In this sample, `planningLogEntries` is the number of records in the MATLAB
`meta` variable. It is **not** a standardized iteration count. Research groups
should explicitly document how their own planning calls/iterations are counted.
Computational times depend on machine and implementation and are indicative.

`maps/` contains shared geography, `scenarios/` contains input problems, and
`results/` contains algorithm outputs. Only a new catalog entry and data files
are needed to contribute another run on an already known scenario. A scenario
can have multiple method results. The homepage displays one map thumbnail per
map group instead of repeating the same preview for every scenario.


## Second map and historical run (v0.8)

New map: `maps/grid_map_4_tight_g1v3_midnodes_V5.json` (502 straight edges;
one virtual SL). New scenario: `scenarios/grid4_S123_A20_T20.json`
(20 agents, 20 pickup/delivery tasks). New result:
`results/grid4_S123_A20_T20_PSSIPL_legacy.json`.

The source `.mat` has 41 `taskSol` entries and includes 20 distinct initial
agent records in its **first 20 entries**. Six of those initial plans have
nonzero `startT` (first assignment after simulation start). Treat their
recorded `startRID` and `startLOC` as initial *inferred* positions.

`stateData` is empty, and `recoverySol` is absent. Consequently **no
executed movement trace, pickup/delivery timestamps or recovery-only
trajectories are claimed**; optional `events` and `stateRuns` are empty.
MATLAB `makespan = 85.8 s`, yet the last saved task plan reaches about
`136.7 s`. The viewer retains `makespan` as the reported metric and uses
`metadata.duration = 136.7` for this result's playback horizon. This is
not an assertion that all saved plans were executed.

This historical example belongs to the provisional `Additional Examples`
collection rather than implying published equivalence to RHCR-ECBS.
The robot dimensions for this historical example are 0.252 x 0.128 m
(length x width), calculated from user-provided MATLAB half-dimensions
`example.L = 0.1575*0.8` and `example.W = 0.08*0.8`. The safety margin
factor remains 2 from the previous viewer settings. These vehicle dimensions
were supplied separately and are not stored in this old MAT.


## v0.8.1 navigation fix

`index.html` now includes a complete offline copy of `viewer.html` and opens
runs in an in-page viewer, avoiding relative HTML links that fail in some
preview/download environments. Regenerate with `python embed_catalog.py`.


## Imported RHCR–ECBS trace (v0.8.3)

`source_rhcr/grid_map4.rhcr.map` is a 27-row, 37-column text grid with
`@` blocked and `.` traversable. `e` and `r` are interpreted as endpoint and
robot parking cells, respectively (supported by counts 160 and 20 in the
header; their exact source semantics should still be verified).

`source_rhcr/output_paths.txt` contains eight agent lines. Each line consists
of semicolon-separated `cellId,-1,step` triples, where the zero-based grid
cell index is `row * 37 + column`. The second field remains undocumented and
is not used by the converter. Recorded steps run from 0 to 272.

For visualization **we assume**, at the user's suggestion, 0.5 m per grid
cell and 0.5 s per step. Accordingly, the run's `timePlan` timestamps are in
seconds; the last recorded timestamp is 136 s. The log does not verify these
assumptions and **136 s is not a makespan**. The exported run metadata has
`sourceStepSeconds=0.5`, `unitAssumptionsVerified=false`, `makespan=null`.
The *paths file alone* contains no task sequence, delivery counts, search
iteration counts, computation times, or vehicle physical dimensions. From
v0.8.4 onward, a separate `output_tasks.txt` provides the waypoint schedule
used to reconstruct pickups and deliveries below.

The converter creates a new JSON graph with one node per traversable cell
and edges between horizontally/vertically adjacent cells, together with
`scenario.json` (initial positions but no task definitions) and `run.json`
(eight `kind=path` agent paths). For every recorded movement, conversion to
signed road IDs is exact; an additional MAT export with field `rhcrPlans`
contains the same time plans mapped onto the old PSSIPL roadmap's road IDs.
The PSSIPL and RHCR grids differ in topology, so shared road ID mapping is
suitable for inspecting this particular trace, but it does not establish
full graph equivalence or fair experimental comparability.

To regenerate the RHCR import, use `convert_rhcr.py --help`. After conversion,
run `embed_catalog.py` to refresh the embedded offline overview and viewer.


## RHCR–ECBS task waypoints (v0.8.4)

`source_rhcr/output_tasks.txt` is a separate *waypoint schedule*. It begins with
`8`, then one line per agent with semicolon-separated `gridCell,arrivalStep,minimumSteps`
triples. `gridCell = row*37+column` is zero-based. The first triple is the
agent's initial position at step 0; a final `arrivalStep=-1` is a terminal
marker.

**Validation:** All 48 non-initial waypoint entries match the sampled
positions of the corresponding agent in `output_paths.txt` at the exact
recorded step. Their third value matches the shortest number of grid moves
from the previous waypoint in all 48 cases (verified by BFS against the grid).
The second and third fields therefore represent an arrival step and a
minimum travel distance in steps, not an individual planner call count.

For agents 2–8 the `e` endpoint waypoints occur in pairs and are **inferred**
to alternate **pickup → delivery** (20 pairs total). The last `r` waypoint
for each is a return to parking (7 parking returns), not another delivery.
Agent 1 has only one unpaired endpoint (cell 574 at step 34), after which it
waits; this is stored as `auxiliaryWaypoints` and is **not** counted as a
transport task. Pickup/delivery semantics are inferred from the sequence,
not explicitly tagged by the RHCR source.

`scenarios/grid4_RHCR_ECBS_A8_trace.json` now has 20 pairs with pickup and
delivery cell/node/time/step fields. The time units use the **assumed**
`0.5 s per step`. `results/grid4_RHCR_ECBS_A8_trace.json` has 40 pickup /
delivery events and a derived last-delivery timestamp of **110.0 s**
(step 220). The path log continues to 136.0 s (step 272), including returns
to parking. **Neither value is an official reported makespan:** the
`metadata.makespan` field remains `null`. CPU time, search calls, task release
times, and physical RHCR vehicle dimensions are still unavailable.

The viewer shows green `P` and orange `D` map markers for unique task
locations, payload intervals and per-agent pickup/delivery timestamps. The
marker overlay is off by default for other scenarios. The benchmark overview
shows 20/20 inferred deliveries, but does not equate the inferred time with
reported makespan.

Reimport including tasks:

```bash
python convert_rhcr.py --map source_rhcr/grid_map4.rhcr.map \
  --paths source_rhcr/output_paths.txt \
  --tasks source_rhcr/output_tasks.txt --out . \
  --original-roadmap maps/grid_map_4_tight_g1v3_midnodes_V5.json \
  --cellsize 0.5 --step-scale 0.5
python embed_catalog.py
```

For an already converted v0.8.3 bundle, run `python tasks_rhcr_import.py`
to enrich the scenario and run JSON, then `python embed_catalog.py`.

### Additional MATLAB conversion

When `--tasks` and `--original-roadmap` are both provided, the converter also
exports `comparisons/RHCR_tasks_on_PSSIPL_roadmap.json`. Task endpoints are
translated from RHCR grid-cell indices to **actual node IDs of the PSSIPL
JSON roadmap**. All 20 pairs map to existing nodes. The existing MATLAB
`comparisons/RHCR_timePlans_PSSIPL_roadmap.mat` receives an `rhcrTasks`
numeric matrix with columns: `[taskId, agentId, pickupNode, deliveryNode,
pickupStep, deliveryStep, pickupTime_s, deliveryTime_s]`. `rhcrPlans` and
its signed road IDs remain unchanged. This conversion does not prove the
entire RHCR and PSSIPL maps define exactly the same planning problem.


## RHCR single-agent normal case (v0.8.6)

The separately uploaded `output_paths_A1_T20.txt` and `output_tasks_A1_T20.txt`
contain **1 agent, 20 pickup/delivery pairs**, and a 869-step plan.
All 41 noninitial waypoints match their recorded positions and grid shortest-path
distances. Using an unverified 0.5-second time step, last delivery = 415.5 s
and final parking = 434.5 s. Neither is an officially reported makespan.
The task release times, CPU time, planning calls and robot dimensions are not logged.

This case MUST NOT be compared numerically with the PSSIPL A8/T20 normal run:
it has **one agent**, not eight, and the task pairs are different. It is
listed as a standalone additional example. `comparisons/RHCR_A1_vs_PSSIPL_A8.json`
reports the task-pair multiset check.

`comparisons/RHCR_A1_timePlans_PSSIPL_roadmap.mat` contains the one trajectory
re-expressed using PSSIPL signed road IDs, plus its task endpoints using PSSIPL
node IDs. The original source text logs are copied under `source_rhcr/`.


## Paired normal RHCR–ECBS vs PSSIPL, A8/T20 (v0.8.7)

`source_rhcr/output_paths_A8_T20_normal.txt` and `output_tasks_A8_T20_normal.txt`
contain eight trajectories, 20 inferred pickup/delivery pairs, and 40 verified
waypoint events. No failed agents. The RHCR trajectory horizon is 229 steps
(114.5 s, assuming 0.5 s/step); the final delivery is at step 180 (90.0 s).
Every agent has a final return to parking; all 48 waypoint legs were checked
against the path log and minimum grid travel distance. No discrete vertex or
edge-swap conflicts occur in the saved RHCR paths.

All eight agent initial physical positions (by agent ID) and all twenty
pickup/delivery endpoint pairs (including repeated pairs) **exactly match**
`grid4_S123_A8_T20_PSSIPL_normal`, whose reported MATLAB makespan is 92.0 s
and last delivery in stateData is at 91.9 s. The RHCR last delivery is **not**
an official reported makespan and the time conversion is assumed, not verified.
`comparisons/PSSIPL_vs_RHCR_A8_T20_normal.json` documents the evidence.
The agent assignment and service ordering are not required to coincide; the
RHCR log does not record release times, CPU time, planning-call counts, or
robot dimensions. RHCR uses a bidirectional grid and PSSIPL has one-way
sections. Although all movements map onto permitted PSSIPL edges, they do
not use fully matched movement/planning rules.

The overview intentionally groups both runs under one scenario ID, but each
retains its own original geometry and per-run scenario file for the viewer.
`comparisons/RHCR_A8_normal_timePlans_PSSIPL_roadmap.mat` exports the RHCR
trajectories with the PSSIPL signed road IDs plus the tasks with PSSIPL
node IDs.

## 6. Batch MAPF examples (v1.00)

A batch scenario has `type: "batch_mapf"`, no transport tasks, and fixed assignments. Each `agents[]` entry has `id`, `startNode`, `goalNode`, and a roadmap `start` pose; `assignments[]` repeats these fixed goals for easier programmatic use. A batch `run.json` has one `kind: "batch"` plan per successfully planned agent. For unsuccessful prioritized plans, this may be only a prefix set: `metadata.outcome: "no_solution"` and `metadata.plannedAgents` state explicitly that no full joint solution exists. Agents with no paths are displayed stationary at their initial nodes.

`metadata.publishedResults` contains the table entries `tSOC`, `tMKS`, `iterations`, `computationTimeMs`. Corresponding exact source MAT values are in `metadata.totalCost` and `metadata.makespan`, where available. The CPU times are measurements from an optimized C++ solver as quoted from the RAS table and **not** measurements from the saved MATLAB output. For PSIPP/CTC the visualization uses copies of PSIPP plans and must not be mistaken for independent CTC path output.

### Batch result availability and signed road 0 (v1.01)

`run.json.metadata.outcome` may be `published_only` when aggregate study values exist but the source did not provide trajectories. In that case `plans` is empty and start/goal markers do not imply motion. The `publishedResults` subobject records the RAS-table values separately from `sourceMATResults` (if present). A `no_solution` record may contain partial paths but no complete joint plan; the viewer hides these paths until opted in.

For Mwrh1_SL, the map's source edge 0 has been renamed to numeric edge 1000000 to disambiguate signed directions used by the MATLAB output. The converted edge has `sourceRoadId: 0`; the original map is preserved in the optional source archive.

### Batch robot dimensions (v1.02)

`vehicle.halfLength` and `vehicle.halfWidth` preserve the source robot half-dimensions in metres, while `vehicle.length` and `vehicle.width` are **full physical dimensions** for visualization. Msimp: 0.35 × 0.35 m (half), 0.70 × 0.70 m (full). Mwrh1_SL: 0.24 × 0.12 m (half), 0.48 × 0.24 m (full). No extra collision safety margin is inferred for these batch scenes.
