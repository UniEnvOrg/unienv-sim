# Edit a recording in Blender

Bake the recording once, then edit the `.blend` with `bpy`. No simulator, shot
spec, translation layer, or background server is needed to work on the result.
Use a Python 3.13 environment with `bpy` 5.3. Installing `unienv-sim-blender`
includes the core `hdf5` storage extra; no video extras are needed to open
an `Episode` and export it.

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

Pass a sequence of open episodes, one aligned segment per environment, or a
mapping from environment ID to episode. Select a subset with `envs=[1, 4, 7]`.
The episodes must share the scene, slot modes, time step, and length. Use
`layout="grid"`, `layout="row"`, or a mapping from global env IDs to XYZ offsets
in metres; `spacing=2.0` is the default. Geometry is linked across environments
when possible; Blender object channels carry per-row scale. Point-cached
meshes are unique per environment. An export will not overwrite an existing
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
Use Save As to preserve the original. `verify_blend` checks the baked local
channels and point-cache samples against replay, without saving or changing
unrelated data. It isn't a pixel verifier for user-edited lighting, meshes,
materials, or compositor effects.

### Point caches and portability

The export packs Blender image assets. Blender 5.3 cannot pack Mesh Cache PC2
files via `pack_all()`. Keep the sibling `preview-cache/` directory with the file
for immediate playback. A compressed copy of each cache is embedded as inert
text in the `.blend`; if the sidecars are lost, open the file and explicitly
call `restore_point_caches(bpy.data.filepath)` from `unienv_sim_blender.export`.
The helper restores missing sidecars locally and does not replace edited ones.
No scripts run automatically when opening the file. The particle activity mask
uses a second point cache so inactive particle slots do not produce geometry.

The exported scene uses Cycles. Its environment is scene-wide and follows the
first selected row's dome and background; direct lights are baked per row and
all rows' lights illuminate the shared scene. To reproduce one environment's
camera lighting without spill from its neighbors, export just that environment.
The default camera uses the first selected row's first recorded camera.

### Other L0 replay sources

Any episode-like source supplies `metadata`, `scene()`, and `len(source)`. Pass
`frame_packet(source, index)` to provide `{"physics": canonical_l0}` and
optional `"render"` parameters in the episode format. `index=None` means the
initial packet; other indices start at zero. The source supplies the same scene,
canonical asset fingerprints, sampled values, and timing as an `Episode`; the
exporter does not need native solver memory or a running physics simulator.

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

Blender 5.3, CPU baking (no rendering): one moving box, one camera and one light,
31 frames. The 16-row cloth case additionally bakes a 4 × 4 cloth mesh per row.
These include asset setup and packing, but not recording input generation.

| Rows | Scene | Export time | .blend | ms / env-frame | .blend bytes / env-frame |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Box, cold process | 0.83 s | 74,622 B | 26.84 | 2,407 |
| 16 | Linked box copies, warm | 0.40 s | 120,144 B | 0.81 | 242 |
| 16 | Linked boxes + cloth, warm | 0.41 s | 130,288 B | 0.83 | 263 |

The last case also produces 95,744 B of PC2 sidecars. Total measured process
peak RSS was 344 MiB. These are small fixtures, not bounds for scene complexity.
