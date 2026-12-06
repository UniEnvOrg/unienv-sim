# unienv-sim

One scene description, one state / observation / action contract and one control and visualization
stack across simulators (MuJoCo, MuJoCo Warp, MJX, Genesis, Isaac Sim / Lab, Blender), built on
[UniEnv](https://github.com/UniEnvOrg/UniEnv)'s World / WorldNode system. Every backend, first-party
or not, is a plugin package.

Status: core runtime with a CPU-only, in-memory reference plugin. The reference
backend integrates joint targets, has no contacts, and renders link origins as
points. Use `physics="reference"` and optionally `render="reference-camera"`
to exercise fused or split roles with authored IR (`MemoryAsset` in
`unienv_sim._reference.backend`). Run `python -m unienv_sim backends` to inspect
installed plugin declarations without importing their simulator implementations.

Run `python -m pytest packages/unienv-sim/tests --backend reference` from the
repository root with the package installed. The backend-parameterized contract
cases run alongside the core unit tests; they use authored IR in memory while
file-backed asset loading is under development.

See [`docs/design/index.md`](../../docs/design/index.md) for the design and
planned simulator adapters.

## Importing assets

`get_importer("urdf")` and `get_importer("mjcf")` return importers with a
`load(Path(...))` method. The result has an `ir`, source-located `diagnostics`,
and a conversion `loss` report. `AssetError.diagnostics` contains the findings
if import cannot continue. Run `validate_ir(result.ir)` for independent IR
checks. Install the `mjcf` extra for MuJoCo 4 and the `mesh` extra to compute
missing URDF inertials from mesh collision geometry.

MJCF uses the compiled world as the root. Collision masks select collision
geometry; the default-visible geom groups select visuals. A geom can play
both roles. A zero-mass frame or a synthetic intermediate link has no
`Inertial` object. File-backed geometry and texture paths are relative to the
source asset. Unsupported backend-specific elements are reported, not silently
converted to different constraints or drives.

Run the import/validation corpus from existing directories or explicit files:

```sh
python -m unienv_sim.assets.corpus \
  --source menagerie=/path/to/mujoco_menagerie \
  --source robots=/path/to/robot_descriptions --pattern 'robots=**/*.urdf' \
  --workers 8 --timeout 120 --out report.json --compare previous.json
```

Omit `--compare` on the first run. Reports contain per-file outcomes, the
stage for each diagnostic, and stage totals. Each asset runs in a separate
process; a timeout or crash is an asset failure, not a runner failure.
