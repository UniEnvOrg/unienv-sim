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

Call `world.render_pipeline.lighting_report()` to inspect the choices before the first frame. The RGB output's `lighting` metadata records the option, why it was chosen, and its fallbacks. Applied fallbacks are also logged once per variant at build.
