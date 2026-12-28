# Edit a recording in Blender

Bake the recording once, then edit the `.blend` with `bpy`. No simulator, shot
spec, translation layer, or background server is needed to work on the result.
The `bpy` 5.3 pip module requires Python 3.13. MuJoCo, MJWarp and MJX also
support Python 3.13: you can record, reopen and export in the same process.
Installing `unienv-sim-blender` includes the core `hdf5` storage extra; no
video extras are needed to open an `Episode` and export it.

For a Python environment that does not already have `bpy`, install the
`unienv-sim-blender[sim]` extra. For the standalone Blender 5.3 app, install
into its bundled Python instead. The app supplies `bpy`; do not install the
`sim` extra there. OpenEXR is required by the renderer:

```sh
"<blender>/<ver>/python/bin/python3.x" -m pip install unienv-sim-blender 'OpenEXR>=3.3,<4'
```

Substitute the actual executable path (for example, `5.3/python/bin/python3.13`
under the Blender installation). Run the export code inside the app, such as
with `blender --background --python export_recording.py`.

```python
from unienv_sim.recording import Episode
from unienv_sim_blender.export import export_blend, verify_blend

with Episode("runs/env-0-…") as episode:
    report = export_blend(episode, "preview.blend")
    assert verify_blend(report.path, episode)
    print(report.seconds_per_env_frame, report.bytes_per_env_frame)
```

### Record with MuJoCo and export in one process

From the repository root, install both adapters into the **same Python 3.13 environment**:

```sh
python3.13 -m pip install -e packages/unienv-sim -e 'packages/unienv-sim-blender[sim]' \
  -e 'packages/unienv-sim-mujoco[sim]'
```

For example, with a local `box.urdf` describing a free rigid body:

```python
from unienv_sim import ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.nodes import RecordingNode
from unienv_sim.recording import Episode
from unienv_sim_blender.export import export_blend, verify_blend

scene = SceneSpec(0.02, objects=[ObjectSpec("box", "box.urdf", pose=Pose((0, 0, 1)))])
world = make_world(scene, physics="mujoco")
recorder = RecordingNode(world, directory="runs", level="L0")
env = make_env(world, [recorder])
try:
    env.reset()
    for _ in range(3):
        env.step(None)
finally:
    env.close()  # flush the HDF5 episode before reopening it

recording, = recorder.episodes
with Episode(recording) as episode:
    report = export_blend(episode, "preview.blend", host=False)
    assert verify_blend(report.path, episode, host=False)
```

### Export from another Python environment

If your recording process uses another Python (for example, the
Python 3.12 `unienv-sim` environment), install `unienv-sim-blender[sim]` in a
separate Python 3.13 environment and point the export at its interpreter:

```python
from unienv_sim import HostConfig
from unienv_sim.recording import Episode
from unienv_sim_blender.export import export_blend, verify_blend

host = HostConfig(interpreter="/opt/blender-env/bin/python", call_timeout=600.)
with Episode("runs/env-0-…") as episode:
    report = export_blend(episode, "preview.blend", host=host)
    assert verify_blend(report.path, episode, host=host)
```

The local child process reopens the same on-disk recording; it does not send
HDF5 objects through RPC, run physics, or require a persistent server. Both
interpreters must be able to read the recording and its assets. With no local
`bpy`, an interpreter in `[hosting.blender]` in `unienv_sim.toml` can supply the
same default. Network and Docker hosts are not part of this export API.

Pass a sequence of open episodes, one aligned segment per environment, or a
mapping from environment ID to episode. Select a subset with `envs=[1, 4, 7]`.
The episodes must share the scene, slot modes, time step, and length. Use
`layout="grid"`, `layout="row"`, or a mapping from global env IDs to XYZ offsets
in metres; `spacing=2.0` is the default. Geometry is linked across environments
when possible; Blender object channels carry per-row scale. Cameras of the
same name share their calibration. Baked deformable meshes are unique per row. An export will not overwrite an existing
file. Frame 1 is the pre-action state; frame `n+2` is recorded step `n`. The
`UniEnv Recording` text block lists entities, offsets, and the time mapping.

## Edit and preview with `bpy`

Open the file with scripts disabled. Add production edits outside the `sim`
collection to leave the recorded object, light and camera channels verifiable.
Select the camera for an environment, or add a production camera and make it
active. Blender stores one render resolution and pixel aspect per scene; if
switching to a recorded camera with a different resolution, set the scene's
render size and pixel aspect as well.

```python
import bpy

bpy.ops.wm.open_mainfile(filepath="/absolute/path/preview.blend", load_ui=False,
                        use_scripts=False)
scene = bpy.context.scene
scene.frame_set(20)
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = "/absolute/path/frame-0020.png"
bpy.ops.render.render(write_still=True)
```

Or use `blender -b preview.blend -o /absolute/path/preview- -F PNG -f 20`.
Exports open as ordinary Blender projects with the recording scene active.
Export stages the final save in an isolated Blender process, so it does not open
or replace the caller's project. Save normally or use Save As to preserve the original. `verify_blend` reads
the saved file, even when it is open in the current Blender session. It checks
baked transforms, visibility, light types, channels and links, point samples,
and scene timing.
Drivers, NLA, action overrides, rotation-mode edits and frame remapping in the
recorded channels fail verification. It does not certify material, mesh
appearance, camera optics or arbitrary production edits.

### Geometry caches and portability

The default is a single movable `.blend` with local images and native
[packed Geometry Nodes bakes](https://developer.blender.org/docs/release_notes/4.3/geometry_nodes/#packed-bakes)
for deformable surfaces and particle positions/activity. Smooth shading is the
default for cloth, volume surfaces, rods and particle-reconstructed surfaces.
Blender recomputes normals from the evaluated geometry at each frame. To inspect
the facets, pass `export_blend(..., deformable_shading="flat")`. The samples survive
ordinary saves and reopen without scripts, sidecars, or a recovery step.
For very large caches, use `pack_caches=False`: keep the native
`preview-cache/` directory next to `preview.blend` when moving or sharing it.
The bundle uses Blender's native bake format, not PC2. If the external cache
is missing, `verify_blend` raises `BlendMismatch` and names the missing directory.

The export defaults to Cycles. Pass `variant="eevee"` for the raster preview
engine with working Blender graphics. In both engines, identical suns across all
selected rows and frames share one unlinked light in `sim/shared_lights`.
Local lights and suns that differ between rows are linked to their own environment
collection for both illumination and shadow blockers. The shared World uses
the first selected row's dome and camera sky. A shared sun can cast shadows
between rows, and indirect light can bounce between nearby rows; allow enough
spacing. The default camera is the first selected row's first recorded camera.
Blender 5.3 reserves one of its 64 linking sets for the default. Grids lit only
by identical suns or the World can exceed 63 rows. If more than 63 rows have
local or differing lights, export smaller subsets. See the
[light linking manual](https://docs.blender.org/manual/en/5.0/render/lights/light_linking.html)
and [Cycles 4.0 release notes](https://developer.blender.org/docs/release_notes/4.0/cycles/);
Blender 5.3 reports the 64-set cap when evaluating the linked scene.
EEVEE supports object light linking; this does not isolate the global World
or screen-space indirect lighting. Its export sky uses the camera branch of
the Light Path node, with the [EEVEE shader limitations](https://docs.blender.org/manual/en/5.3/render/eevee/limitations/nodes_support.html)
in reflections and refractions.

### Other L0 replay sources

Any episode-like source supplies `metadata`, `scene()`, and `len(source)`. Pass
`frame_packet(source, index)` to provide `{"physics": canonical_l0}` and
optional `"render"` parameters in the episode format. `index=None` means the
initial packet; other indices start at zero. The source supplies the same scene,
canonical asset fingerprints, sampled values, and timing as an `Episode`; the
exporter does not need native solver memory or a running physics simulator.
Custom callbacks are local; the hosted path only accepts disk-backed `Episode`s.

## Live overview

Designate an unmounted RGB and/or depth camera in the Blender render options:

```python
render_options = {"blender": {"overview": {
    "camera": "overview", "layout": "grid", "spacing": 2.0, "max_envs": 16,
}}}
```

The named camera keeps its authored orientation, recenters over the selected
rows, and backs away to frame their offsets. Author its initial pose with enough
clearance to frame one environment. The route renders one overview per selected
batch and repeats it over the selected output rows to preserve the camera
array contract. The first selected row supplies the lighting rig. Other
cameras retain ordinary per-environment placement and masks.

### Example cost

Blender 5.3, CPU baking without rendering. Rigid rows hold one moving box and
one camera; the 256-row case has no direct lights. The cloth cases add a
40 × 40 vertex surface per environment. These timings include scene setup,
baking and the original library write, but not generating the recording or
starting the isolated process now used for the final project save.

| Rows × frames | Contents | Seconds | .blend | External cache | ms / env-frame | Total bytes / env-frame |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 × 31 | Box (cold process) | 0.66 | 74,671 B | — | 21.13 | 2,409 |
| 16 × 31 | Linked boxes and lights | 0.24 | 117,476 B | — | 0.49 | 237 |
| 256 × 31 | Linked boxes, dome only | 2.08 | 505,473 B | — | 0.26 | 64 |
| 16 × 101 | Boxes and packed cloth | 2.66 | 2,026,066 B | — | 1.64 | 1,254 |
| 16 × 101 | Boxes and external cloth | 2.61 | 259,556 B | 35,314,416 B | 1.61 | 22,014 |

Peak RSS in this run was 513 MiB. The input cloth motion is smooth; compressed
`.blend` size depends on the trajectory, and the external format also includes
native frame metadata. These measurements are not size or time bounds.
