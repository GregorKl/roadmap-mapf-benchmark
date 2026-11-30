Roadmap MAPF Benchmark v1.09
============================
Extract the ZIP and open index.html. No server or Internet required.
For physical JSON datasets, browse catalog.json and data/{maps,scenarios,runs}/.
Each run has separate View JSON and Download JSON links in the GUI.

The local GUI uses generated JS adapters, loaded only when needed.
These adapters mirror the canonical JSON files. If JSON is updated,
run python tools/regenerate_local_js.py before using the offline GUI.

For more details, read README.md and FORMAT.md.

Contributor template: examples/minimal_batch_run.json
Contributor instructions: examples/IMPORT_GUIDE.md
Input validator: python tools/validate_run.py --help

GitHub pilot instructions: GITHUB_SETUP.md
