# Lighting and Alternatives

`SceneSpec.lighting` takes either one `Lighting` rig or ranked `Alternatives[Lighting]`. Lighting affects camera rendering, not physics. Every renderer variant in a world makes its own choice.

| Part | What it describes |
| --- | --- |
| `DistantLight` | Illuminance in lux. It shines along the pose's local −Z. |
| `PointLight`, `SpotLight`, `RectLight`, `DiskLight` | Local lights with total power in lumens. Directional emission is along local −Z. |
| `Background` | A color, gradient or texture for rays that miss geometry. It never lights the scene. |
| `DomeLight` | A uniform sky or environment texture that lights the scene. It is also visible if `visible=True` and no separate background is set, subject to renderer support. |

Colors are linear RGB. Background and dome intensities are in nits per unit of color or texture. `Lighting.exposure_ev100` sets camera exposure: a luminance of `1.2 × 2^EV100` nits saturates the shared linear scale. For dome shadows, `cast_shadows=None` (default) uses the renderer's behavior without a fallback; explicit `True` or `False` requests a specific behavior.

Use a 2:1 lat-long image or a 4×3 horizontal cubemap cross for a texture. LDR textures are interpreted as sRGB; Radiance `.hdr` and OpenEXR `.exr` are linear. Core EXR decoding needs the `unienv-sim[hdr]` extra.

## How a rig is selected

1. In `overrides`, pin an option by name or priority. Keys are tried as `backend.variant`, `backend:render`, `backend`, `family:render`, `family`, then `*`. For example, `overrides={"mujoco.gl": "lights-only"}` pins only the GL variant. Unknown keys are errors.
2. Otherwise, the highest-priority option with **no fallback** wins. If none fit natively, take the option with the fewest fallbacks (higher priority breaks ties), or use `select="priority"` to prefer priority in that case.
3. `fallback="strict"` rejects any option needing a fallback, including a pinned option. Lost per-environment variation is never permitted, even for a pin. For example, a randomized light cannot be used on a renderer with shared lights.

Typical fallbacks are area light to spot, spot to point, and textured dome to a uniform sky plus a directional key. The [support matrix](../backends/support-matrix.md#lighting-by-renderer-variant) lists native capabilities; the [design](../design/index.md#lighting) lists the fallback rules. Every option's `Value` fields are sampled on build and reload, not on ordinary reset, so a renderer's choice does not change the draws.

## Example: different rigs in one world

This example makes a small studio texture locally. Filament uses it for illumination and as the visible sky. GL cannot use it for illumination, so it selects the rig that uses the texture as a background and supplies direct lights. The script previews the choices with the MuJoCo plugin installed, without opening a graphics context. Rendering the cameras requires classic GL and headless Vulkan for Filament.

```python
--8<-- "examples/lighting_alternatives.py"
```

Output:

```text
mujoco.filament: studio (100)
mujoco.gl: sky-and-lights (50)
```

Call `world.render_pipeline.lighting_report()` to inspect the choices before the first frame. GL selects `sky-and-lights` without an override: its exposure mapping is reported, but does not count against the rig. After build, `world.build_report()` records the applied decisions, and RGB metadata exposes the same records in `fallbacks`. The `lighting` metadata keeps the option and selection reason.

## Runtime camera and light control

Edit values on `world.render_pipeline`; the next render uses the new values without stepping physics. `set_camera_pose(name, pose, mask=None)` takes position plus a wxyz quaternion, broadcast or one pose per selected row. Mounted cameras take a local offset and keep following their link. `camera_pose(name, mask=None)` returns the current poses in the same frame.

`set_light(name, power=..., mask=...)` (or `illuminance` for a distant light) edits the named source, even if the renderer substitutes another light type. `light(name)` returns the current source values; if selected options disagree, it returns one mapping per option index. `set_dome(intensity=..., rotation=..., color=...)` updates the dome, including a key light extracted as a fallback. Values may be fixed or sampled from core-seeded distributions. Partial masks and per-row light values are rejected if an affected variant shares its lighting across environments. Light types, names and textures cannot be changed this way.

For renderers with `camera_optics` (currently [Genesis Nyx](../backends/genesis.md)), use `CameraSpec(..., optics=CameraOptics(exposure_ev100=8.))` at build or `set_camera_optics(name, exposure_ev100=8.)` at runtime. A one-stop increase in EV100 halves linear brightness. Set `f_stop` and `focus_distance` (metres) together to change focus without changing exposure, or clear both with `None`. `camera_optics(name)` returns the current overrides. Unlike poses, optics are shared by all environments of one camera; there is no row mask, and partial resets preserve them.

Camera edits last until the camera's `resample_on` event (reset by default); light edits last until reload. Set `runtime_control=True` on a camera, light or dome to retain its current value through both. `render_state()` and `write_render_state()` capture and restore writable values. Fields that would rebuild resources without opt-in are not part of the snapshot. See [Recording and Replay](../guides/recording.md) to store them with physics state. Runtime control works with local fused and split renderers; the composer does not yet support remote hosts.

When an edit has to rebuild renderer resources, opt in before building with `runtime_control=True`. This includes
Madrona lights, Nyx domes, visible domes on MuJoCo GL or MJWarp, and Filament changes that replace its image light
or sky cubemap. Native edits, such as changing only Filament dome intensity with no sky, do not require the flag.
A refused edit does not change the retained rig. An authored distribution is itself an opt-in on reload; a visible-sky distribution that replaces a cubemap warns at build. Constant sky yaw does not change the native sky.

```python
--8<-- "examples/runtime_render_control.py"
```

Output:

```text
camera x: [0.0, 0.1]
sun lux: [1200.0, 1200.0]
RGB: (2, 64, 64, 3)
restored camera x: [0.0, 0.0]
```
