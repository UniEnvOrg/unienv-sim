# Blender

`unienv-sim-blender` is a render-only plugin. Choose `blender.cycles` for path-traced frames or `blender.eevee` for rasterized frames. Pair either with a physics world or re-render a [state recording](../guides/recording.md). `bpy` 5.3 uses Python 3.13; see the package README for install commands, then use [remote hosting](../guides/remote-hosting.md) from your task environment.

## Camera outputs

Calibrated cameras accept OpenCV intrinsics `(fx, fy, cx, cy)`, including off-center principal points and unequal focal lengths. RGB is `uint8` sRGB; visual depth is `float32` metres along the optical axis, with +∞ for misses. Normals are world-space Blender render-pass normals rotated into the OpenCV camera frame; smoothing and material normal maps can affect the pass. Segmentation uses Blender's Cryptomatte object IDs and the canonical link/visual identity stored in the asset export. It supplies `seg_visual`, `seg_link` and `seg_entity`; the core derives `seg_class`. Pixel labels use the leading Cryptomatte contributor at 50% coverage or greater, not a blended ID.

Render poses follow the canonical synced bodies, falling back to FK on inputs without body poses. The backend shares one scene and mesh/material set, and re-poses it for each selected row. Masks skip unused rows entirely. This is not a tiled renderer: rendering more rows means more Blender frames. Gaussian splats and deformable surfaces are not supported. The plugin consumes core-exported GLB by default. A role-specific USD export is also supported; set it as the `blender:render` source to use the native USD importer.

## Lighting

The [shared lighting planner](../concepts/lighting-and-alternatives.md) selects a rig per variant. Sun, Point, Spot and rectangular/disk Area lights map to native Blender lights. Dome lighting uses a Blender World shader; an independent, exposure-normalized background is composited behind the native transparent film. This keeps a camera-only sky from also lighting the scene. Photometric values are mapped to exposure-normalized **scene-linear** Blender irradiance/radiant power, not real lamp consumption wattage. Sun irradiance scales with `lux / (1.2 × 2**EV100)`; omnidirectional flux and the analytic on-axis spot intensity are normalized before assigning Blender's Light energy. The Blender spot edge profile differs from the analytic core profile. The World scales texture radiance by `nits / (1.2 × 2**EV100)`. EEVEE's world lighting does not provide Cycles' path-traced environment occlusion.

## Example

```python
--8<-- "examples/remote_blender.py"
```

Output:
```text
rgb: (1, 72, 96, 3) uint8
depth: (1, 72, 96) float32
seg_link: (1, 72, 96) int32
Rendered rows: [0]
```
