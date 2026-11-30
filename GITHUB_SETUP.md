# GitHub pilot - Roadmap MAPF Benchmark

The project is a **static** HTML/JavaScript website: no Node, database or
server-side application is needed for GitHub Pages. `index.html`, `viewer.html`,
`catalog.json`, `data/maps/`, `data/scenarios/`, and `data/runs/` all live at the
repository root. Preserve the directory hierarchy when uploading.

## First: private repository for review

1. On GitHub, create an empty repository (suggested name:
   `roadmap-mapf-benchmark`). Start **private** while checking permissions,
   copyright and licences; do not enable Pages yet. Don't initialize with an
   additional README because this folder already contains one.
2. Extract the release ZIP and open the `mapf_v109` **inner** folder (the folder
   containing `index.html`). Publish this folder as the repository **root**.
   Using GitHub Desktop is convenient; Git from the project folder also works:

   ```shell
   git init -b main
   git add .
   git commit -m "Initial MAPF benchmark v1.09"
   git remote add origin https://github.com/<OWNER>/roadmap-mapf-benchmark.git
   git push -u origin main
   ```

3. Verify that `catalog.json` and the `data` directory are visible at the
   repository root. Download/clone and try `index.html` locally. Offline
   support relies on included `data/local/*.js` files.

## When ready: public site

**Important:** GitHub Pages generally publishes a **public website**, even
when it builds from a private repository. Do not enable it until the data and
licensing decisions are ready for public distribution. Availability of Pages
from private repositories depends on the GitHub plan.

1. Repository Settings -> Pages -> Build and deployment -> **Deploy from a
   branch** -> `main` / **`/(root)`** -> Save.
2. The project site URL is normally:
   `https://<OWNER>.github.io/roadmap-mapf-benchmark/`.
3. Try the overview, then a targeted viewer URL:
   `viewer.html?run=Grid4_PSSIPL_S123_A11`. Test *Package stacks*, category
   filtering, method comparison, playback and JSON downloads.
4. Check the browser console if any map or run fails to load. Under HTTPS the
   viewer fetches **canonical JSON**; under `file://` it uses regenerated local
   JS adapters. The folder structure must be identical for both modes.

## Dataset size and workflow

The complete uncompressed project is approximately 190 MB, mostly JSON and
its generated offline copies. The existing ZIP is smaller because JSON
compresses well. Retaining `data/local` in the first public repository is a
simple way to preserve double-click offline support; optimizing duplication
can be a separate later improvement. No solver results are hosted remotely.

When contributing new results, edit canonical JSON / `catalog.json`, run
`python tools/regenerate_local_js.py`, and commit the changed canonical files
**and** the generated adapters. See `examples/IMPORT_GUIDE.md`.

Run checks before pushing:

```shell
python tools/test_validate_run.py
python tools/test_validator_sl.py
python tools/test_reconstructed_package_events.py
python tools/validate_run.py --catalog-entry Grid4_PSSIPL_S123_A11
```

This setup **does not** create a GitHub repository or change its visibility;
those actions require access to the intended GitHub account.
