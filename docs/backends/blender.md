# Blender

For native settings, see the generated [Blender](native-options/blender.md) option reference.

`unienv-sim-blender` is a render-only plugin. Choose `blender.cycles` for path-traced frames or `blender.eevee` for rasterized frames. Pair either with a physics world or re-render a [state recording](../guides/recording.md). The `bpy` 5.3 pip module is available only for Python 3.13. MuJoCo, MJWarp and MJX also support Python 3.13: use one environment and process to record, open the HDF5 episode and export with Blender. Use [remote hosting](../guides/remote-hosting.md) when the physics backend pins a different Python version (for example, Isaac Sim). See the package README for installation.

<!-- generated sharp bits -->

## Drawing hardware and output arrays

Both variants return NumPy arrays on the host. Cycles can draw on CPU, NVIDIA CUDA or OptiX, AMD HIP, Intel oneAPI, or Apple Metal; CUDA, OptiX and CPU passed conformance here. EEVEE uses the graphics backend configured in the Blender host process: Vulkan is verified, OpenGL is not. A request for a different EEVEE path fails and names the host's configured backend.

For example, `make_world(..., render="blender", render_host=HostConfig(interpreter="/opt/blender-env/bin/python"), render_options={"blender": {"device": {"cycles": "nvidia:optix"}}})` selects OptiX on the host. The default is the first available verified path; select `"cpu"` explicitly to force CPU Cycles. Per-output metadata identifies the actual drawing path, not where the arrays land.

CPU Cycles uses Blender’s CPU compositor to write camera passes. The hosted RGB/depth test passes with CUDA hidden and no working Vulkan ICD. On Blender 5.3, the pass graph is installed through the [compositor effects stack](https://developer.blender.org/docs/release_notes/5.3/compositor/).


Cycles and EEVEE render rods, cloth and volumes from the physics world's canonical `vertex_pos`. The hosted renderer receives updated vertices for each selected environment; `seg_visual` labels the surface as `entity/surface/surface`. Particle systems use canonical `pos` and `active` instead. Geometry Nodes reconstructs a liquid isosurface (points → density volume → mesh); granular, snow and elastoplastic particles draw as icospheres. These are visual approximations, not native solver surfaces or a physically calibrated liquid shader. Depth, normals and labels describe the visible reconstructed surface; only active slots contribute.

## Camera outputs

Calibrated cameras accept OpenCV intrinsics `(fx, fy, cx, cy)`, including off-center principal points and unequal focal lengths. RGB is `uint8` sRGB; visual depth is `float32` metres along the optical axis, with +∞ for misses. Normals are world-space Blender render-pass normals rotated into the OpenCV camera frame; smoothing and material normal maps can affect the pass. Segmentation uses Blender's Cryptomatte object IDs and the canonical link/visual identity stored in the asset export. It supplies `seg_visual`, `seg_link` and `seg_entity`; the core derives `seg_class`. Pixel labels use the leading Cryptomatte contributor at 50% coverage or greater, not a blended ID.

Render poses follow the canonical synced bodies, falling back to FK on inputs without body poses. The backend shares one scene and mesh/material set, and re-poses it for each selected row. Masks skip unused rows entirely. This is not a tiled renderer: rendering more rows means more Blender frames. `SplatSpec` uses Blender 5.3 native Gaussian point clouds for RGB and alpha-thresholded metric depth (`.ply` or `.spz`). Use the same variant for splat RGB and depth, including with a ranked splat backdrop. Native splat normals and canonical splat segmentation are not declared; route rigid-only normals or labels to a separate variant with no splat backdrop. Those passes report `includes_splats=False`. A ranked static mesh backdrop draws in depth and segmentation without entering physics.

The plugin consumes core-exported GLB by default. A `blender:render` GLB or USD may instead supply an authored model. Its mesh or nearest link ancestor must name the canonical link (or use the asset's `body_map`), and the mesh must name its canonical visual if the link has more than one. A consistency-checked single-link/single-visual GLB may have multiple mesh parts; name its scene after the canonical link. USD authoring can put the geometry under a correspondingly named rigid prim. Indexed core exports and glTF `unienv_link`/`unienv_visual` extras continue to work. Use `strict=False` only for a render-only source whose canonical correspondence you have independently verified.

Base color, metallic/roughness, tangent-space normals, emission and alpha are handled through Blender's material importers. On supplied **glTF**, the adapter wires the importer's export-only occlusion texture into the Principled base color. This approximates AO in direct as well as indirect light. Portable materials bake AO into base color before import. Supplied USD shader graphs are preserved verbatim; native non-Principled glTF graphs are also left unchanged.

## Lighting

The [shared lighting planner](../concepts/lighting-and-alternatives.md) selects a rig per variant. Sun, Point, Spot and rectangular/disk Area lights map to native Blender lights. Dome lighting uses a Blender World shader; an independent, exposure-normalized background is composited behind the native transparent film. This keeps a camera-only sky from also lighting the scene. Photometric values are mapped to exposure-normalized **scene-linear** Blender irradiance/radiant power, not real lamp consumption wattage. Sun irradiance scales with `lux / (1.2 × 2**EV100)`; omnidirectional flux and the analytic on-axis spot intensity are normalized before assigning Blender's Light energy. The Blender spot edge profile differs from the analytic core profile. For normalized rect/disk emitters, the adapter preserves authored flux as size changes. Grey-card probes verify the far-field brightness of both shapes at two sizes; the spot-profile and EEVEE penumbra probes measure the native falloff rather than claiming an exact match. Camera calibration and light settings that Blender would silently clamp are rejected on build (or when applying a runtime light edit). The World scales texture radiance by `nits / (1.2 × 2**EV100)`. For an explicit textured-dome shadow request, EEVEE uses screen ray tracing with AO-only Fast GI and extracts a native shadow-casting sun from directional HDR peaks. This is view-dependent; Cycles supplies actual environment visibility and supports toggling textured shadows. Uniform worlds keep the engine's native behavior (occluded in Cycles, unoccluded in EEVEE). Explicit EEVEE native options can override the screen-ray and Fast GI settings. Scalar `eevee.ray_tracing_options` fields are available as a nested object. EEVEE's Metal option is declared for compatible macOS hosts but has not been verified here.

## Native RGB compositing

A declared, recordable addition can target one variant, including on a host:

```python
NativeElement("beauty_exposure", "blender.cycles", "compositor",
              {"output": "rgb", "exposure_ev": 0.5})
```

The explicit `output="rgb"` opts the route into the effect. The subgroup survives pass reconfiguration and cannot affect depth, normals or segmentation. The disposition is in `world.build_report()`; the live subgroup is only accessible in the renderer process. For an installed host-side node that can access the real `bpy` scene, see [`HostNode` with `NodeVariants`](../guides/remote-hosting.md#run-configured-nodes-on-the-host).

## Example

Set `BLENDER_PYTHON` to the absolute path to the Blender host interpreter.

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

## Measured performance

Warm end-to-end time per rendered row in ms (batch wall time divided by rows), including transport, on an RTX PRO 6000 Blackwell Max-Q, CUDA Cycles (4 samples, OpenImageDenoise) and Vulkan EEVEE (4 samples). One moving rigid asset, RGB + depth + link IDs, two timed batches per cell. These are workload-specific measurements, not throughput guarantees.

| Env rows | Cycles 320×240 | Cycles 640×480 | EEVEE 320×240 | EEVEE 640×480 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 229 | 879 | 57 | 137 |
| 8 | 244 | 777 | 49 | 102 |
| 64 | 221 | 800 | 55 | 104 |

The pose-sync RPC alone took 0.36–0.59 ms median across those masks. Fused rendering has no `sync()` call or state transfer. Reproduce with `scripts/benchmark_remote_blender.py`.

The separate `scripts/benchmark_blender_placement.py` microbenchmark used 32 linked objects. At 8 and 64 rows, one re-posed set took 0.23 and 0.41 ms per placement/dependency-graph update, versus 1.96 and 4.13 ms for switching between per-env collections. Re-posing kept 32 object blocks instead of 256 or 2,048. The timed placement stage excludes rasterization and serialization, which dominate the end-to-end numbers.

## Recording export and overview

Blender smooth-shades deformable meshes and particle surfaces by default. Normals
follow the current deformed vertices; changing the shading does not change the
mesh topology, UV seams or physics. For a facet view, use
`render_options={"blender": {"deformable_shading": "flat"}}`.

See [Edit a recording in Blender](../guides/blender-recording-export.md) for `.blend` baking, verification, preview rendering, and the optional live grid camera.
