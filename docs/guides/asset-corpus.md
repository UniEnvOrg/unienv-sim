# Running the Asset Corpus

Importers have to survive the assets people actually publish. The asset corpus runs collections of published assets (MuJoCo Menagerie, `robot_descriptions`, Google Scanned Objects, YCB, ...) through the asset pipeline, each asset in its own process, and reports what breaks. It is the regression gate for importer and exporter changes: a change is judged by what newly fails and newly passes on the same corpus.

## Stages

Each asset goes through these stages in order, stopping at the first that fails:

| Stage | What it does |
| --- | --- |
| `import` | File → IR, collecting diagnostics |
| `ir-json` | Optional (`--ir-json`): an exact round trip through the lossless IR JSON |
| `validate` | IR invariants: a connected tree, unique names, valid inertia, ordered limits, referenced files exist |
| `export` | IR → every registered exporter target, for the combined, physics-only and render-only roles (IR JSON once); native file validation runs here |
| `reimport` | Each export → IR again, compared with the first IR: names, tree, joint types and limits, inertia, forward kinematics at random configurations. Targets without an importer report a skip. |
| `load` | Each export loaded by a native loader: `mujoco` (MJCF), `genesis` (URDF + GLB) or `usd` |

`--through STAGE` sets the last stage (default `validate`). Export and later stages need the `mjcf`, `mesh` and `usd` extras; `load` needs the simulators it loads into.

## Command line

```bash
python -m unienv_sim.assets.corpus \
  --source menagerie=path/to/mujoco_menagerie \
  --pattern 'menagerie=franka_fr3/fr3.xml' --pattern 'menagerie=robotiq_2f85/2f85.xml' \
  --workers 4 --out baseline.json
```

| Option | Meaning |
| --- | --- |
| `--source [NAME=]LOCATION` | A local directory or `git:<url>[@<branch-or-tag>]`; repeatable |
| `--pattern NAME=GLOB` | Select files under a named source; repeatable. Without patterns, every URDF, MJCF, USD, glTF and IR JSON file under the source is used (`.xml` only when its root element is `<mujoco>`). |
| `--out PATH` | The JSON report |
| `--compare PATH` | A previous report: print what newly fails, newly passes, was added or removed, or changed stage |
| `--through STAGE` | The last stage to run |
| `--ir-json` | Include the IR JSON round trip |
| `--backend NAME` | The native loaders for `--through load` (repeatable; default: all) |
| `--repair inertia` | Apply `repair_inertia` after import |
| `--strict-features` | Also compare drives, joint slices, collision and PBR properties on reimport |
| `--combined-only` | Check every target, but only its combined role |
| `--continue-partial-exports` | Reimport the targets that exported even if others failed |
| `--workers`, `--timeout` | Parallel processes (default up to 8) and the per-asset timeout in seconds (default 120) |
| `--journal PATH` | Append each completed asset to a JSON Lines file as it finishes |
| `--cache-dir`, `--start-method` | Where `git:` sources are cloned; the multiprocessing start method |

A timeout or crash is an asset failure, not a runner failure: the report records it and the run continues.

## A run

We ran four Menagerie models (FR3, UR5e, Kinova Gen3, Robotiq 2F-85) first through `validate`, then through every stage with MuJoCo loading, compared with the first run:

```bash
python -m unienv_sim.assets.corpus --source menagerie=$MENAGERIE_DIR \
  --pattern 'menagerie=franka_fr3/fr3.xml' --pattern 'menagerie=universal_robots_ur5e/ur5e.xml' \
  --pattern 'menagerie=robotiq_2f85/2f85.xml' --pattern 'menagerie=kinova_gen3/gen3.xml' \
  --workers 4 --out baseline.json

python -m unienv_sim.assets.corpus --source menagerie=$MENAGERIE_DIR  ...same patterns... \
  --ir-json --through load --backend mujoco --workers 4 --out report.json --compare baseline.json
```

The second run prints the summary by stage and diagnostic code, then the comparison (export loss codes shortened):

```text
{
  "export":   { "EXPORT_LOSS_ACTUATOR": 80, "EXPORT_LOSS_TENDON": 6, ..., "USD_STAGE_VALIDATED": 12, "failed": 0, "passed": 4 },
  "import":   { "MJCF_GEOM_CONVENTION": 4, "MJCF_TENDON_TRANSMISSION_REDUCED": 1, "UNSUPPORTED_ELEMENT": 6, "failed": 0, "passed": 4 },
  "ir-json":  { "failed": 0, "passed": 4 },
  "load":     { "CORPUS_NATIVE_LOAD_PASSED": 9, "failed": 0, "passed": 3 },
  "reimport": { "CORPUS_PARITY_LOSS": 113, "CORPUS_PARITY_MISMATCH": 3, ..., "failed": 1, "passed": 3 },
  "validate": { "failed": 0, "passed": 4 }
}
{
  "added": [],
  "changed_stage": [],
  "newly_fail": ["menagerie:robotiq_2f85/2f85.xml"],
  "newly_pass": [],
  "removed": []
}
```

"Newly fail" here means the 2F-85 failed a stage the baseline didn't run. Its three `CORPUS_PARITY_MISMATCH` errors are in the report's per-asset `diagnostics`:

```text
CORPUS_PARITY_MISMATCH urdf+glb/both: unexpected bodies: ['left_follower__pivot', 'right_follower__pivot']
CORPUS_PARITY_MISMATCH urdf+glb/physics: unexpected bodies: ['left_follower__pivot', 'right_follower__pivot']
CORPUS_PARITY_MISMATCH urdf+glb/render: unexpected bodies: ['left_follower__pivot', 'right_follower__pivot']
```

The URDF export represents the gripper's offset-pivot follower joints with extra pivot links, which the reimported IR then reports as unexpected bodies. That is the kind of finding the corpus is for: a real, specific, reproducible parity gap in one exporter, found without writing a test for that gripper.

## The report

`report.json` has `outcomes` (per asset: passed and failed stages, timing per stage, every diagnostic with the stage that produced it), `summary` (the counts printed above), `targets` (outcomes per export target and role) and a `version`. `CorpusReport.from_json(path)`, `.summary()` and `.compare(previous)` (in `unienv_sim.assets.corpus`) give the same from Python, and `run_corpus(sources, stages=...)` runs a corpus programmatically.
