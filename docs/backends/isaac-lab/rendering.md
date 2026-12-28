# Isaac Lab: rendering

Renderer choice, OVRTX behaviour and limits, and fisheye cameras, for both Isaac Lab backends. See the [Isaac Lab overview](../isaac-lab.md) for installation.

## Choose a Newton renderer

```python
world = make_world(scene, physics="isaaclab-newton")  # OVRTX
world = make_world(scene, physics="isaaclab-newton", renderer="warp")
world = make_world(scene, physics="isaaclab-newton", renderer="optix")
```

A camera output can also name `isaaclab-newton.ovrtx`, `isaaclab-newton.warp`
or `isaaclab-newton.optix` explicitly. Missing wheels and unavailable hardware are typed
errors; there is no silent fallback. Physics-only scenes do not load OVRTX.

Install `unienv-sim-isaaclab[newton]` with the NVIDIA package index
(`--extra-index-url https://pypi.nvidia.com`). Isaac Lab 3.1.0 pins
`ovrtx==0.7.0.1794596436` and `ovstage==0.4.0.1794520352`. Both wheels are governed by
the [NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and the [Product Specific Terms for Omniverse](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-omniverse/).
`ovphysx` is not required for Newton rendering. See the [OVRTX 0.7.0 driver requirements](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html).
For installations that cannot use those wheels, `[newton-warp]` and
`renderer="warp"` do not require them.

OVRTX is synchronous by default. Set
`SceneSpec(render=RenderSpec(backends={"isaaclab-newton": {"ovrtx": {"async_rendering": True}}}), ...)`
to pipeline capture. Once primed, frames lag by one capture (not one physics
step); the first capture and the first after reset are fresh. A masked reset
retires and primes the whole tiled camera product, not just the reset rows. The supported
Lab configuration uses a detached OVRTX stage. Leave both
`ISAAC_LAB_OVRTX_USE_OVSTAGE` and `ISAAC_LAB_SHARE_OVSTAGE` unset. In synchronous mode, an explicit camera pose or light edit
invalidates native temporal history. Cameras requested in the same pass are
prepared and captured together. A first capture after a rebuild starts with
fresh history, including when a light snapshot is restored before any capture.

**Lighting:** with OVRTX 0.7, batched cameras support per-environment distant,
point, spot, rectangle and disk lights. Lab assigns cloned camera selectors. The adapter places one light per clone
at its world offset with the corresponding `omni:scenePartition` token and
[the light primvar](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#lighting).
The primvar alone does not isolate illumination. All clones share one dome.
Tiled RGB is not bit-identical to separate captures. A close-up mixed-colour
rectangle/disk test showed up to 2/255 in a nominally dark colour channel;
the wide-room test showed zero on unlit tiles.

OVRTX uses the native dome as its sky when no separate background is requested. A fixed solid background uses
Lab's camera setting and leaves the dome light intact. Independent texture and
gradient backgrounds are reduced to a colour; per-row colours are not supported.

OVRTX uses the portable latitude–longitude convention: +X at the
central meridian, +Z at the north pole, and positive rotation about +Z. The
native dome reflects longitude relative to that convention, so at build the
adapter reindexes the texels into a separate losslessly compressed EXR. RGB's
build ledger records this as **baked**; the dome's sky, lighting, and rotation
still run natively. The source HDRI is not modified, even when another renderer
uses it in the same scene. The OVRTX installation extras include
`unienv-sim[hdr]` for the conversion. This change does not alter cubemap handling.

#### OVRTX ray offset

OVRTX uses two extra specular or transmission bounces so objects inside glass
remain visible; with two 128×128 RGB and depth cameras in each of 64 environments,
median frame time changed by −0.6% without glass (within noise) and +5.6% with
a filled glass jar.

UniEnv sets `omni:rtx:geometry:rayOffset` once at build: **5 µm** when all
placed entity origins and environment origins are within ±16 m on each axis,
**30 µm** for larger layouts, including many-world scenes that cross that limit.
Surfaces closer together than the offset can disappear behind glass. Moving an
object later does not change the offset. UniEnv sets it and ambient intensity
(**0**) through Lab's `CameraCfg.render_settings` and checks the values on
every product at setup. On a batched render, the adapter also disables
`showAllPartitionsByDefault` on the detached scene's `RenderSettings`:
otherwise a camera can see neighbouring clones across large overlapping floors.
With the automatic offset (`0`),
OVRTX 0.7.0 can darken surfaces near the first camera in a tiled submission.
Large partition bounds trigger this even if the objects expanding the bounds
are outside the view. Two identical views of white boxes under a dome gave
mean RGB 166 and 188 out of 255 after adding four 0.1 mm cubes at the corners
of an 18 m square in each partition. Both views gave 188 with the explicit
offset. OVRTX 0.5.1 did not show that discrepancy.

Single-view RGB can change slightly too. The larger offset exceeds the
float32 spacing at 100 m but is small enough to preserve contact shadows on
sub-millimetre details. It does not change camera clipping, depth or IDs.
Revisit this workaround when the automatic setting passes the large-partition
shading regression on all supported SDKs, including at large world offsets.

#### OVRTX partition bounds

OVRTX 0.7 updates [partition bounds](https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/scene_partitions.html#supported-object-types)
when vertices move. Split cloth replay writes both surfaces directly in world
space, including masked updates. No moving mesh origin is needed.

Keep visible bodies near the workspace. A distant body can expand the partition
bounds enough to displace nearby objects in RGB, depth and IDs (about 1 mm
at 100 km in one scene). On both Isaac Lab backends, the renderer now replaces
inactive slot links with tiny copies below the scene, including in split replay.
This leaves physical parking poses and recorded state unchanged.
In debug mode OVRTX warns once if an active link is more than 10 km from its environment origin.

### Gaussian splats on Newton Warp

For RGB with degree-zero Gaussian splats use `isaaclab-newton.warp`.
Reading 3DGS PLY files requires Open3D: add the `splats` extra to your install,
for example `unienv-sim-isaaclab[newton-warp,splats]`. Neither OVRTX nor
OptiX renders Gaussian splats.

### `isaaclab-newton.optix`

Use an RTX GPU and an OptiX-capable driver. Install
`unienv-sim-isaaclab[optix]` with the NVIDIA package index. The same
Lab 3.1 environment can serve OVRTX, Warp and OptiX (tested with
Newton 1.9.0, Warp 1.20.1 and warp-optix 0.3.3). Choose `renderer="optix"`
explicitly. There is no automatic fallback if the runtime is unavailable.

The [Newton OptiX renderer](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
runs camera queries eagerly. It supports rigid geometry only: no particles,
deformables or Gaussian splats. It shares Warp's calibrated, unshadowed RGB,
metric depth and label palette. Geometric normals are derived from depth.

Newton gives each OptiX world a cube of half-width *E* centred on the simulation
origin. If a shape's bounding sphere crosses a face, **the whole shape disappears**
until it returns. In a scene with `park` slots we exclude the offstage poses when
sizing this cube at the first draw. Instead, we allow for the largest visible
choice at each slot, double the largest local reach, use at least `env_spacing`,
then add the largest absolute component of all environment origins. Without parked
choices Newton keeps its automatic sizing.

If objects travel far, reserve more space up front, for example
`SceneSpec(..., render=RenderSpec(backends={"isaaclab-newton": {"optix": {"extent": 10.0}}}))`.
This replaces the local allowance with **10 metres from each environment origin**
(not a diameter); *E* still includes the clone offsets. Allow space for each
shape's radius. A warning reports hidden active shapes on full reset, full reload
or close, or on each affected draw with `debug=True`. A separate render-only
world reports at full reload or close; set `UNIENV_SIM_DEBUG=1` in the renderer
process to check each draw.

Larger cells reduce float32 precision. For a close-up of a mug at 1,024 environments
and 4 m spacing (maximum origin offset 124 m), we measured these maximum depth
differences from Warp on shared interior pixels, excluding silhouettes and
neighbouring depth jumps over 5 mm:

| *E* (m) | 125 | 128 | 250 | 500 | 1,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Maximum difference (mm) | 0.51 | 0.51 | 1.13 | 2.43 | 2.78 |

These are measurements, not bounds. A ray at the mug rim can switch to the far
wall of the mug. In a two-box view across 256 environments, the maximum on all
shared hits was 0.93 mm at *E* = 120.78 m (4 m spacing) and 0.21 mm at *E* = 30.78 m
(`options={"env_spacing": 1.0}`). Only reduce spacing if the scene fits.

#### Newton renderer comparison

One 128 × 128 RGB + depth camera per environment on an RTX PRO 6000 Blackwell
Max-Q, with four boxes or four 5,120-triangle spheres on a table. Each cell
shows **ms per batch / MiB**: the median of 30 synchronized renders after 10
warm-ups, then resident GPU memory for the whole process, including physics.
One object moved between draws; pose writes and setup were not timed.

| Scene | Environments | Warp | OptiX | OVRTX |
| --- | ---: | ---: | ---: | ---: |
| Boxes | 64 | 1.15 / 910 | 1.53 / 1,290 | 15.73 / 4,634 |
| Boxes | 256 | 1.76 / 1,324 | 1.87 / 1,704 | 21.97 / 6,105 |
| Boxes | 1024 | 9.38 / 2,984 | 8.66 / 3,364 | 56.00 / 12,384 |
| Meshes | 64 | 1.17 / 910 | 1.51 / 1,290 | 15.42 / 4,634 |
| Meshes | 256 | 2.30 / 1,324 | 1.93 / 1,704 | 20.82 / 6,105 |
| Meshes | 1024 | 11.33 / 2,984 | 8.72 / 3,364 | 59.02 / 12,384 |

Here Warp used the least memory, OptiX was fastest at 1,024 environments,
and the default OVRTX traded time and memory for physically based shading.

## Fisheye cameras

Use `CameraSpec(..., distortion=Distortion("equidistant", (k1, k2, k3, k4)))` with explicit `Intrinsics`. All four variants render RGB, optical depth, range and labels natively. The adapter shifts both principal-point coordinates by +0.5 for native pixel sampling and authors all coefficients, including zeros. See [camera conventions](../../concepts/worlds-and-renderers.md#camera-conventions) and [calibration import](../../guides/hosted-assets.md#fisheye-cameras-and-calibration-import).

| Variant | Equidistant coverage | Native rule |
| --- | --- | --- |
| `isaaclab-newton.warp`, `isaaclab-newton.optix` | Full | OpenCV fisheye |
| `isaaclab-newton.ovrtx`, `ovphysx.ovrtx` | Full for square-pixel ideal lenses and accepted KB4 fits; partial otherwise | FTheta when eligible; OpenCV fallback requires θ < 90° |

On OVRTX routes, square pixels (`abs(fx - fy) <= 1e-9 * fx`) allow the public USD FTheta model. The ideal inverse is exact: `θ = radius_px / fx`. For nonzero KB4 coefficients, the adapter fits the inverse quartic over the radius interval covered by valid pixels and accepts it only if the maximum radial error is ≤ 0.3 px. An excessive error triggers a warning and selects OpenCV fisheye, as do unequal focal scales. With `fx = fy = 400` at 1280×720, the ideal lens reaches 105.08° at a corner. For `k1=0.05, k2=-0.01` the fit error is 0.1182 px.

The pipeline intersects native limits with the authored mask and warns with the lost pixel count and fraction. Check `world.build_report()["lens_limits"][camera_name][renderer]` or the output's metadata: `backend_lens_path`, `backend_lens_fit_error_px` for fitted or rejected lenses, and `backend_lens_rule` and `backend_max_angle_deg` for partial coverage. Use that output's `valid` mask, since routes may differ.

OVRTX 0.7 measures ray distance from the optical centre, including off-axis hits. The adapter reports this range directly. Raw FTheta Z is absolute even for rear hits: the portable `depth` is NaN for those hits. For fitted rays forward Z uses native range times the authored KB4 ray's Z component. Use `range` for the full valid image.

### OVRTX RGB on RTX 3080

On the dual-GPU test host, the initial run returned black RGB on an RTX 3080
with driver **595.99.02** and OVRTX **0.5.1.385782**; depth and link labels
were correct. The same 3080, driver, and wheel produced color when the process
could access only the 3080. This is not an Ampere RGB limitation. The verified
workaround is single-device visibility and consistent device selection; the
original failing condition has not been isolated to one driver or SDK setting.

Both `ovphysx.ovrtx` and `isaaclab-newton.ovrtx` refuse RGB with a typed
`UnsupportedError` on the measured Linux configuration: driver 595.99.02,
RTX 3080 selected and an RTX PRO 6000 Blackwell Max-Q still visible to NVML
(`nvidia-smi`). The guard is independent of the SDK version: the failure was
also observed on OVRTX 0.7.0.1794596436. It does not refuse geometry-only
outputs. A standalone OVRTX SDK probe with no physics or Lab also returned
black LDR and near-zero HDR from `RealTimePathTracing`, with correct depth
and albedo. The same scene rendered correctly on Blackwell, and in standalone
`PathTracing` on the 3080.
The adapter does not silently switch render modes.

Reproduce with `unienv_sim.conformance.scenes.grey_card(path)` at the origin,
a camera at `(0, 0, 2)` with wxyz `(0, 1, 0, 0)`, and `Intrinsics(160, 160, 80, 80)`.
Keep the default dome. Use a downward distant light at 1,800 lux and a solid RGB background
`(0.05, 0.1, 0.2)` at 614.4 nits. With `ovphysx.ovrtx`, the isolated 3080 gave
RGB max 192 in both the RGB-only camera request and the RGB, depth, and
`seg_link` request. The latter returned 1,296 card pixels at 1.99 m. Both
requests authored `RealTimePathTracing`, not Minimal mode. The default color
route can still request depth internally for its camera processing, even when
the caller asks for RGB only. A 640×480 RGB-only `isaaclab-newton.ovrtx` card
preview also matched the published Blackwell frame at the same camera and
asset digest (mean absolute RGB difference 0.98 on the 0–255 scale).

Use a single-GPU host or isolate the selected GPU by physical UUID, for
example with NVIDIA CDI. On a multi-GPU host, `CUDA_VISIBLE_DEVICES` alone
does not constrain Vulkan device visibility. Set OVRTX's `active_cuda_gpus`
and the USD render product's `deviceIds` to the same visible CUDA ordinal
(`"0"` and `[0]` when only one GPU is visible). Verify OVRTX's CUDA-to-Vulkan
mapping and active physical GPU before relying on RGB. An unrestricted host
with only the environment variable is not a verified substitute.

**Without a container on Linux x86-64**, launch a fresh renderer process
from the checkout. First identify the card by name; the example assumes
`nvidia-smi` index 1 is the 3080. The first wrapped command should list
only that card. Replace the second command with your renderer invocation.

```sh
nvidia-smi --query-gpu=index,name,uuid --format=csv,noheader
uuid=$(nvidia-smi -i 1 --query-gpu=uuid --format=csv,noheader)
python3 scripts/ovrtx_gpu.py "$uuid" nvidia-smi -L
python3 scripts/ovrtx_gpu.py "$uuid" python render.py
```

The launcher uses the physical UUID to find `/dev/nvidiaN`, sets
`CUDA_VISIBLE_DEVICES` to the UUID, and uses Linux Landlock to deny opens of
other numbered NVIDIA devices in the command and its descendants. No root,
Docker or user namespaces are needed. Use `cuda:0` inside the process.
On the test host NVML and CUDA then saw only the 3080, and Vulkan listed the
3080 and a software renderer. The 160×160 card returned RGB max 192 with
OvPhysX on OVRTX 0.5.1 and 191 with Newton on 0.7.0. Under the same launcher
on both GPUs, 640×360 Newton 0.7.0 frames differed by a mean absolute 0.02
RGB levels on the card and 0.77 on a procedural sponge on an oak table
(0–255 scale).

This is a headless device-selection aid, **not a security boundary**.
It needs `/proc/driver/nvidia/gpus` and Landlock ABI ≥1; use ABI ≥2 for
cross-directory renames such as USD export cache writes. It does not hide
`/proc/driver/nvidia` entries, filter DRM nodes or revoke already open file
descriptors. Landlock grants file access under existing top-level directories
and `/dev` entries, not new siblings. The process cannot gain privileges via
exec. Run the wrapper on the renderer host, not just the client.
