# unienv-sim

One scene description, one state / observation / action contract and one control and visualization
stack across simulators (MuJoCo, MuJoCo Warp, MJX, Genesis, Isaac Lab, Blender), built on
[UniEnv](https://github.com/UniEnvOrg/UniEnv)'s World / WorldNode system. Every backend, first-party
or not, is a plugin package.

Status: core runtime with a CPU-only, in-memory reference plugin. The reference
backend integrates joint targets, has no contacts, and renders link origins as
points. Use `physics="reference"` and optionally `render="reference-camera"`
to exercise fused or split roles with authored IR (`MemoryAsset` in
`unienv_sim._reference.backend`). Run `python -m unienv_sim backends` to inspect
installed plugin declarations without importing their simulator implementations.

Run `python -m pytest packages/unienv-sim/tests` from the repository root for
core unit tests. For the backend-parameterized contract checks, see
[Backend conformance](#backend-conformance) below.

See [Backends](../../docs/backends/index.md) for the simulator adapters and
[`docs/design/index.md`](../../docs/design/index.md) for the original design.

## Importing assets

`get_importer("urdf")`, `get_importer("mjcf")`, `get_importer("usd")`, and
`get_importer("gltf")` return importers with a `load(Path(...))` method. The result has an `ir`, source-located `diagnostics`,
and a conversion `loss` report. `AssetError.diagnostics` contains the findings
if import cannot continue. Run `validate_ir(result.ir)` for independent IR
checks. Install the `mjcf` extra for MuJoCo 4 and the `mesh` extra to compute
missing URDF inertials from mesh collision geometry or import glTF. Install
`usd` for composed USD stages and UsdPhysics/UsdPreviewSurface import. A glTF
scene is imported as one rigid object, retaining embedded materials and
requesting convex decomposition for collision. USD MDL shaders fall back to
`displayColor` when present and emit a warning.

Authored IR elements carry optional `SourceLocation` metadata. XML uses one-based
line and column; USD uses the source layer and composed prim path; glTF uses
scene, node, mesh, and material indices where the IR element maps to them. JSON
retains the locations, but content hashes and physical parity do not depend on
where the source was stored. Diagnostics render in compiler format and preserve
raw library errors and their exception causes in `Diagnostic.native`. Corpus
records also carry the stage; parity findings include the target, role,
source location, compared field and values, and the tolerance used.

The canonical, lossless format is IR JSON plus referenced meshes and textures,
not USD with a sidecar. Pass `repair="inertia"` to `Asset.load` to opt into
recomputing invalid authored inertials from collision volumes. The default leaves
authored values untouched for validation. Static overrides can target exact
names or `re:` patterns; distribution-valued fields remain for the scene sampler.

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
  --ir-json --workers 8 --timeout 120 --out report.json --compare previous.json
```

Omit `--compare` on the first run. Reports contain per-file outcomes, the
stage for each diagnostic, and stage totals. Each asset runs in a separate
process; a timeout or crash is an asset failure, not a runner failure. Use
`--repair inertia` for a separate repair run, or pass picklable `stage_functions`
to `run_corpus` to provide custom export/reimport/load checks.

## Exporting assets and scenes

```python
from unienv_sim.assets import Asset, export_scene

arm = Asset.load("arm.urdf")
result = arm.export("mjcf", "out/arm", role="physics")
print(result.path, result.loss.features())

# One environment, sampled by the core scene sampler:
# export_scene(scene, "usd", "out/scene", env_id=0, seed=42)
```

`Asset.load` also accepts a backend-keyed mapping (e.g. `{"*": "arm.urdf",
"mjx:physics": "arm_mjx.xml"}`). `"*"` is canonical by default; a map without it
needs `canonical=`. Use `joint_map` and `body_map` for native name aliases.
Supplied files are checked against the canonical kinematics and, for physics,
inertia. `strict=False` records and warns about differences or missing importers.
If the supplied format matches, `handle.file(target)` uses that file verbatim;
its backend must apply `handle.overrides`. Otherwise the handle generates the
requested representation lazily. Generated handle files are cached under
`$XDG_CACHE_HOME/unienv_sim/exports` (default `~/.cache/unienv_sim/exports`).
`handle.proxy(target)` generates a separate untextured proxy variant. Optional
`visual_quality` and `collision_quality` caps are independent and default to
`lossless`; install `unienv-sim[export-quality]` for other presets.
For local MJCF with a complete dependency list, `Asset.load` also caches the
canonical IR under `$XDG_CACHE_HOME/unienv_sim/imports` (default
`~/.cache/unienv_sim/imports`). Changes to the source, its includes, or native
resources invalidate that entry. Set `UNIENV_SIM_DISABLE_IMPORT_CACHE=1` to
force native parsing; this does not disable the export cache.

From this package directory, use `python benchmarks/import_time.py model.xml
--backend mujoco --out timings.jsonl` to measure a cold and warm startup and a
native baseline. The benchmark starts fresh processes, isolates UniEnv Sim's
caches while retaining native/JIT caches, and records import, world assembly,
compile, and first reset separately. By default it also measures each export
format; `--targets ''` skips those measurements, and `--profile-dir profiles`
writes per-process `cProfile` data.

| Target | Content and key limits |
| --- | --- |
| `mjcf` | Native MuJoCo 4 spec, compiled before writing; fixed tendons, sites, linear equalities, and PBR layers. Mesh collision uses convex hulls, and restitution is an approximation. Render-only MJCF stores the link hierarchy at its default pose without dynamic joints (MuJoCo otherwise requires inertials). |
| `urdf+glb` | URDF tree with mimic joints, portable GLB visuals and collision geometry. Standard URDF cannot encode loop closures, tendons, actuators or contact filtering. |
| `usd` | Z-up UsdPhysics and UsdPreviewSurface; USD layers are reopened and validated. Tendons, couplings and backend-specific contact parameters are not authored. |
| `gltf` | Visual-only GLB at the default configuration. Articulation and physics are not carried by the GLB. |
| `ir-json` | Lossless canonical IR and its resources, including original reference strings. Open `asset.ir.json` with `Asset.load`. This target always includes both roles. |

`export_scene` writes a single MJCF or USD stage, or a `scene.json` manifest
pointing to per-entity URDFs or IR bundles. Manifest file paths are relative
to the manifest. The IR JSON scene includes the sampled placements and an
editable scene document with its original distributions, including all slot
choices. Backend-native overrides are not stored verbatim in that document;
it references bundled canonical IRs. Rigid scene export reports unsupported
features such as deformables, splats and anisotropic object scaling.

With the `mjcf`, `mesh`, and `usd` extras installed, pass `--through export`
or `--through reimport` to the corpus CLI. The export stage checks combined,
physics-only and render-only variants (IR JSON once). Reimport compares
registered targets against the input IR; targets without importers report a
skip, and native file validation still runs during export. Add
`--strict-features` for drive, joint-slice, collision-filter and explicit PBR
comparison, `--continue-partial-exports` to audit surviving targets after a
sibling target fails, and `--journal results.jsonl` to retain completed outcomes
while a run is in progress. `--combined-only` checks all targets once, instead
of checking all three roles. Use `--through load` (optionally with repeated
`--backend mujoco`, `--backend usd` or `--backend genesis`) to open generated
models in native MuJoCo, check the USD stage with pxr, or build a Genesis CPU
scene. Genesis requires its optional runtime and is best run on a subset.

## End-effector control

```python
from unienv_sim import make_env
from unienv_sim.controllers import EEFPoseController

# world was created from a scene with an `arm` entity and position actuators.
eef = EEFPoseController(world, "eef", "arm", "attachment_site",
                        mode="delta", frame="base", rotation="axis_angle")
env = make_env(world, [eef])
env.reset()
# With one action node, env.step takes the batched EEF array directly.
# For one link and no gripper, each row is [dx, dy, dz, rx, ry, rz].
```

The action shape is `(N, L * (3 + R) + G)` for `L` links/IR frames, `R=3`
(rotation vector in radians) or `R=4` (wxyz quaternion), and `G` gripper joints.
Each link's xyz+rotation is contiguous in the requested link order. The
optional gripper tail is always **absolute joint position** in the requested
order, even in delta mode. A delta is relative to the measured pose; rotations
compose on the left in the requested frame without rotating the TCP's position.
If `joints` is omitted, the controller uses the position-actuated ancestors of
the links, excluding the gripper joints. It commands the actuators in canonical
actuator order and intersects position control ranges with joint limits.

For explicit joint-space recovery, set `home_joint_speed` to a positive speed
in rad/s (revolute) or m/s (prismatic). This adds one last scalar, `joint_home`,
after any gripper targets. A value of `0` leaves the normal pose command in
control; a value of `1` commands the authored `home` keyframe's arm joints
(or the reference coordinate for each missing joint). `home_joints` in the
action metadata names the clamped targets. The joint command starts from the
last commanded joint target and obeys both speed limits. Gripper targets are
unchanged. Pose diagnostics are zero on home-command rows; observe joint
positions to check arrival. This is not a collision-free planner: retreat to
clearance before invoking it. Existing action layouts are unchanged unless
the option is enabled.

The bundled backends default to `solver="portable"`: mink for one environment,
PyRoki for larger worlds. Backend packages include the `ik` extra; install
`unienv-sim[ik]` explicitly if using the reference backend without them.
`solver="native"` opts into a registered override, and a `Solver` instance can
also be passed. Action metadata records the actual solver. Portable IK and
native Genesis retry missed poses from home and rate-limit home-retry commands
when `max_joint_speed` is unset.
The generic node exposes `position_error` (m) and `rotation_error` (rad) at
commanded q, per link, and `unreachable` per environment (residual above 1 mm
or 0.01 rad). The flag is a result of the local solve, not a global reachability
certificate. Portable IK does not compute collision-free motion; it optimizes
scalar joints and uses current coordinates for passive ancestors, including
floating bases.

### Backend integration

Register the replacement node under `PhysicsRole.overrides["EEFPoseController"]`
or under `<backend>:EEFPoseController` in `unienv_sim.components`. The callable
gets the original constructor arguments with `solver="native"` and must keep
the action/target contract, including the concrete solver name in metadata.
For example, a native override may subclass `EEFPoseController` and pass a
backend-specific `Solver` instance to its base constructor. This reuses frame,
rotation, gripper and limit handling. `PortableIK`, `MinkIK` and `PyRokiIK`
are available as solver instances.

The generic controller warm start is `state[entity]["controller"][node_name]`,
a batched array of the last joint solution in canonical controlled joint order.
It starts from current joints on reset, and the portable solver considers the
saved candidate if both current- and home-seeded attempts miss. To expose this optional L1 field,
wrap the backend's state space with `overlay_controller_space`, overlay state
with `overlay_controller_state(native_state, mask)` **outside** the native cache,
and use `stage_controller_write(fields, mask)` to get the remaining native
fields and a commit callback. Invoke the callback after the native write
succeeds. The reference and MuJoCo backends implement these helpers; backends
without them can run the controller but cannot record/restore its warm start.

Backend authors can use `check_controller_contract` and
`track_reference_trajectories` from `unienv_sim.conformance.controllers`.
See [control validation](../../docs/design/control-validation.md) for timings,
tracking results, and commands to reproduce them.

## Backend conformance

Install `unienv-sim[conformance]` and the backend you want to test, then run:

```sh
pytest --pyargs unienv_sim.conformance --backend reference --report reference.json
MUJOCO_GL=egl pytest --pyargs unienv_sim.conformance --backend mujoco --report mujoco.json
MUJOCO_GL=egl pytest --pyargs unienv_sim.conformance --backend mujoco,genesis -k test_report_only_drift --report drift.json
```

By default the kit writes `conformance-<backend(s)>.json` in the directory
where you invoked pytest (for example, `conformance-mujoco.json`). Multiple
backend names are joined with `-` in the requested order. `--report PATH`
overrides that location. Ordinary pytest runs that do not collect the kit do
not create a report. The report includes core/plugin versions, capabilities,
test outcomes and skip reasons, and render-device metadata where available. With two names, the kit compares L0 trajectories from the same L1
start and actuator commands at matching control ticks; MuJoCo is the default
anchor when present. Use `--drift-anchor NAME` to select the anchor
explicitly. Drift RMS and maximum errors are **reported, not gated**. The
`reference` backend is a kinematic contract test double, not another physical
engine: discrepancies such as the reference box not falling are expected.

Bundled project-authored fixtures include an actuated two-link arm, a box
with known mass and inertia, a tendon/coupled finger, a closed loop, plus
fixtures for generalized coordinates and contacts. The optional FR3 is not
vendored (its directory is about 57 MB); clone
[MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) and
point `Asset.load` at `franka_fr3/fr3.xml`. Retain that asset's Apache-2.0
`LICENSE` if redistributing it. To test PBR assets outside the bundled suite,
download a CC0 mug model with its full maps from
[Poly Haven's model library](https://polyhaven.com/models). No third-party
meshes are required for the kit. The kit distinguishes unclaimed capabilities
from advertised extensions that have no bundled probe; the latter are reported
as unverified skips, not passing results.

## Browser viewer and debug drawing

Install `unienv-sim[viz]` for Viser and GLB visualization, and
`unienv-sim[overlay]` to composite debug camera images on CUDA. CPU overlays
use NumPy. Both rasterizers draw arrows, frames, points, lines, spheres,
triangle meshes and text, with 2×2 coverage sampling. Debug RGB is independent
of clean RGB; only the nearest debug surface at each coverage sample blends
with the scene image. Camera depth is in metres along the OpenCV optical axis
(with `+inf` for background).

```python
from unienv_sim.viz import Viewer

env.reset()
with Viewer(world, env, layout="grid", cameras=["front"],
            plots={"joint 0": ("joint_position", 0)}) as viewer:
    print(viewer.url)
    while running:
        viewer.tick(policy_action())  # handles reset, pause, and single-step on this thread
```

Use `Viewer(world)` and `viewer.update(observation=obs, reward=reward)` to attach
read-only to an existing loop. With an env attached, `viewer.poll_controls()`
and `viewer.paused` let an existing loop handle the buttons itself. An explicit
`images` argument to `update` can reuse images that a loop has already rendered.
Panels show RGB outputs for the selected env. Select which envs to send with a
boolean `mask`; the default cap is 32. Use `layout="single"` to show one at a time,
or `layout="grid", instanced=True, max_envs=64` to share GLBs across a large grid.
Observation plot paths index mappings first and then scalar components within a
selected env. Viser binds to `127.0.0.1` by default; use an SSH port forward to
view a server running on a remote host without opening a public port.

```python
# In a node's pre/post step hook or in your own world loop:
world.viz.arrow(start, end, color=(1, 0, 0, 1), mask=env_mask,
                persistent=True, name="goal")
world.viz.clear("goal")
```

`world.viz` does not touch any drawing arguments unless a viewer, an
`rgb_debug` camera output, or another subscribed consumer is active. Native
windows can use `unsubscribe = world.viz.subscribe()` and read
`world.viz.primitives()` until they close. Coordinates are in world metres
(poses are xyz+wxyz); geometry is shared, fully batched or packed in mask
order. Nonpersistent drawings are valid for one control frame. `make_env`
expires the previous frame's drawings before the next step/reset; to include
transient drawing in a `CameraNode` observation, issue it from within the
control step. When driving a world directly, call `world.viz.end_frame()`
after all the frame's renderers/viewers have read it.

Configure `CameraSpec.outputs={"rgb": "backend.color", "depth": "backend.depth",
"rgb_debug": "overlay"}` to composite by depth. The overlay needs explicit
pinhole intrinsics and can use depth from another conformant renderer. A named
separate-pass renderer can provide `rgb_debug` natively instead; `None` tries
the default renderer's separate pass before falling back to the overlay. Native
renderers can have primitive-specific limits (for example, MuJoCo's meshes are
wireframes in the native pass, and native text is only supported by its GL
variant).

The viewer updates rigid links with body poses or FK, shows only active slot
choices, and updates `vertex_pos` meshes in canonical vertex order. Rest
surfaces are loaded from the asset's `deformable_rest` file (a triangle mesh,
or an NPZ containing `faces`, `triangles` or `tets`). Without surface topology,
deformables and particle systems are shown as points; active particle masks
are respected. Viser reads the DC color of standard 3DGS `.ply` splats. Runtime
material/scale randomization, USD ParticleField splats and a recording scrubber
are not part of this viewer.

### Remote frame streaming

Use UniEnv's normal `RemoteServer` and `RemoteClient` result subscriptions. A
render-free viewer process loads the same `SceneSpec` and assets using
`Viewer.from_scene(scene, num_envs=...)`. The simulator can attach a snapshot to
`info["viewer"]` returned by a remotely stepped env. If the simulator runs its
own loop, use `RemoteServer.publish` to send ordinary step results:

```python
# Simulator process (server.register("sim", env, publish_results=False))
from unienv_sim.viz.remote import capture_frame

result = env.step(action)
result[-1]["viewer"] = capture_frame(world, mask=env_mask, cameras=["front"])
server.publish("sim", "step", result)

# Viewer process (client = RemoteClient.connect(address))
with Viewer.from_scene(scene, num_envs=num_envs, mask=env_mask) as viewer:
    with client.subscribe("sim") as subscription:
        for event in subscription:
            if event.kind == "step":
                obs, reward, _, _, info = event.value
                viewer.update_remote(info["viewer"], observation=obs, reward=reward)
```

Match the viewer's env selection to the streamed mask. Camera streams are
explicit to avoid extra rendering on training hosts. Keep a `world.viz`
subscription open on the simulator if the remote viewer is the only debug
drawing consumer. Clients following a running training loop should stay
read-only; if the env is stepped by the viewer instead, pass a `RemoteEnv` that
returns `info["viewer"]` to `Viewer.from_scene` and use `viewer.tick(action)`.

as unverified skips, not passing results. Physics backends also run the EEF
mode/frame/rotation/gripper contract and a short tracking probe. These use
the backend's default solver (including portable IK via the `conformance` extra).
Controller measurements are included in `controller` entries in the JSON report.
