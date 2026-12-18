# Roadmap MAPF Benchmark

**[Open the interactive benchmark](https://gregorkl.github.io/roadmap-mapf-benchmark/)** · [Methods and references](https://gregorkl.github.io/roadmap-mapf-benchmark/methods.html) · [Data format](FORMAT.md)
**[Preview v1.12 (development branch)](https://raw.githack.com/GregorKl/roadmap-mapf-benchmark/preview-v1.12/index.html)** — temporary browser preview of changes before merging to `main`. This uses a third-party HTML proxy (raw.githack.com), not the official GitHub Pages site. You may need to confirm the destination on first visit. The `preview-v1.12` alias is synchronized from `feature/v1.12-fixes` when changes are ready for review; the public site remains unchanged.


An interactive collection of **multi-agent path finding (MAPF)** scenarios and solutions on roadmaps. The benchmark includes **batch MAPF**, **lifelong pickup-and-delivery planning**, and **recovery after unexpected agent failures**. Visitors can compare method results, animate time-stamped paths, inspect scenarios, and download JSON data.

**Dataset version:** v1.09 · **866 runs** · **812 distinct input scenarios**. The browser viewer is a static website requiring no account or installation.

## Benchmark collections

| Problem category | Available data |
| --- | --- |
| **Lifelong MAPF — Grid4** | 19 task sets × 20 fleet sizes × two approaches (PSSIPL and RHCR–ECBS): **760 runs**. |
| **Lifelong MAPF — large-scale** | One Mwrh1A 4×4 scenario with **100 agents and 200 tasks**. |
| **Robust Recovery — Grid4** | **6 runs** illustrating unexpected failures. |
| **Robust Recovery — Mwrh1A** | 11 normal/recovery pairs plus a failure-without-replanning demonstration: **23 runs**. |
| **Batch MAPF — Msimp and Mwrh1_SL** | Five fixed start-to-goal scenarios and **22 method results**. |
| **Batch MAPF — selected Mwrh1, Mwrh2, Mgame** | **18 scenarios**, each with PSIPP, PSIPPL and CCBS: **54 runs**. |

A **Lifelong MAPF — Prescribed Delivery Order** category is reserved for future additions; no results are currently included.

Results do not always share identical road topology, safe-location rules, robot footprints or solver assumptions. Consult method- and run-specific notes before making numerical comparisons.

## Getting started

**Online:** Open the [interactive benchmark](https://gregorkl.github.io/roadmap-mapf-benchmark/), choose a problem category, collection and run, and open the animation. Individual scenario and run JSON files can be viewed or downloaded. See the [methods page](https://gregorkl.github.io/roadmap-mapf-benchmark/methods.html) for relevant publications.

**Offline:** Clone or download this repository, preserve the folder structure, and open `index.html` in a desktop browser. Generated adapters in `data/local/` allow browsing without an HTTP server. Alternatively, launch `python -m http.server 8000` in the repository root and visit `http://localhost:8000`.

## Data layout

The benchmark separates **problem inputs** from **method outputs**, allowing multiple algorithms to solve the same scenario:

| Path | Content |
| --- | --- |
| `catalog.json` | Index of methods, scenarios, runs and files. |
| `data/maps/` | Roadmap geometry, travel directions and optional safe-location information. |
| `data/scenarios/` | Input scenarios: available starts, task lists and disturbances. |
| `data/runs/` | Run outputs: paths, tasks, events, metrics and available sampled states. |
| `data/local/` | Generated JS adapters for `file://` usage; **not separate results**. |

The original Grid4 RHCR task-input lists used to reconstruct scenario inputs are under `data/source_tasks/`. The detailed exchange specification is in [FORMAT.md](FORMAT.md).

## Contributing a new method

A new algorithm can reuse an existing **map and input scenario** and provide its own **run JSON**. Import is currently file-based, not a browser upload.

Start with [the minimal valid batch example](examples/minimal_batch_run.json) and [contributor instructions](examples/IMPORT_GUIDE.md). The structural validator uses the Python standard library:

```bash
python tools/validate_run.py --catalog-entry Msimp_A3_PSIPP
```

After adding or changing canonical JSON and `catalog.json`, regenerate offline adapters:

```bash
python tools/regenerate_local_js.py
```

Optional collision-proximity checks are **diagnostic only** and do not certify collision freedom for every planner's geometric or temporal assumptions.

## Interpreting the results

- **Completion and makespan are distinct.** In an incomplete RHCR run, the full-problem makespan is unavailable. Some failure-recovery examples retain a finite time for delivering every *still-deliverable* task even if the overall completion percentage is below 100%.
- **A stored plan is not necessarily executed motion.** Following a failure, an invalidated old plan may still exist in the source data. The viewer marks certain invalidated continuations with `?` and holds the last known planned pose as a visualization convention, **not measured telemetry**. In the no-recovery demonstration, displayed post-failure plans are not necessarily physically executable.
- Some pickup/delivery times, notably Grid4 PSSIPL runs with 11–20 agents, are **derived from time plans**, not sampled simulator states. Their provenance is recorded in the JSON.
- Certain **PSIPP/CTC** comparison entries use published metrics and **proxy PSIPP paths**, not independent CTC trajectories. Partial and failed solver runs are explicitly labeled.
- Original MATLAB source archives are **not included in this public repository**. Canonical run and scenario JSON files are available for download.

More details and transformation limitations are documented in [FORMAT.md](FORMAT.md) and [CHANGELOG.md](CHANGELOG.md).

## References and citation

See the [methods and references page](https://gregorkl.github.io/roadmap-mapf-benchmark/methods.html) for the corresponding planning papers. When reporting comparisons, cite the relevant method publications and identify this repository and dataset version. A separate benchmark DOI has not been specified.

[Version history](CHANGELOG.md) · [Data format](FORMAT.md) · [Contributing results](examples/IMPORT_GUIDE.md)

**Licensing:** No explicit software/data license is currently declared in this repository. Public visibility alone does not grant reuse or redistribution rights; clarify licensing before third-party reuse.
