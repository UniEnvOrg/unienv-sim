# Hosted asset packages and cache

A hosted package contains source files, not generated IR or simulator exports.
Call `Asset.load("path/to/package")` or pass its `manifest.json` directly.

```json
{
  "version": 1,
  "canonical": "*",
  "sources": {
    "*": "robot.urdf",
    "mujoco": {"file": "robot.xml", "strict": false},
    "blender:render": {"options": [
      {"priority": 100, "file": "preview.usda", "name": "preview"},
      {"priority": 0, "file": "robot.urdf", "name": "portable"}
    ]}
  },
  "licenses": {"*": "Apache-2.0", "meshes/logo.obj": "CC0-1.0"},
  "hashes": {}
}
```

Paths are package-relative POSIX paths. A listed hash is a 64-digit SHA-256
of the file and is verified before importing. Include hashes for every file
you publish, including meshes, textures, and included documents. Licenses
are SPDX expressions by file, with `"*"` as the default. Omitted integrity
or license entries are not inferred. `asset.manifest` exposes the declarations
and `asset.consistency` gives the checks on explicit sources. `strict: false`
relaxes that named source check; it does not make a meaning-changing ranked
option eligible. Use `canonical_option` (name or priority) if the canonical
entry is ranked and the top option must not define the asset's meaning.

```sh
python -m unienv_sim assets warm ./assets --backends mujoco genesis
python -m unienv_sim assets warm ./assets --backends blender --no-native
python -m unienv_sim assets prune --max-size 50GiB
python -m unienv_sim assets parity ./assets --out reports/parity.json
```

`warm` primes normal role/variant conversions, then builds a scene with the
installed simulator in a subprocess to prime native preprocessing. Use
`--device` to match your session, `--no-native` to warm only generated files,
and a normal hosting configuration for out-of-process plugins. `parity`
checks each source through import, validation, lossless JSON, and every
export/re-import target; it writes the corpus report and a separate manifest
consistency report. The hosted-asset CI workflow uploads both as artifacts.

Exports and the supported import cache live in `~/.cache/unienv_sim` (honoring
`XDG_CACHE_HOME`), `~/Library/Caches/unienv_sim`, or
`%LOCALAPPDATA%\unienv_sim\Cache`. Set `UNIENV_SIM_CACHE` to override the root.
The cache records last use instead of relying on filesystem atime. A background
check runs at most daily and expires entries unused for 30 days; change this
with `UNIENV_SIM_CACHE_MAX_AGE_DAYS` (nonpositive disables it). `prune` evicts
least recently used entries to its size budget. Don't run `prune` against files
needed by a live hosted session that may reopen them later. Native simulators
own their own preprocessing caches and the core does not evict them.

Large inline triangle meshes also share serialized JSON in a process-local,
least-recently-used cache. Set `UNIENV_SIM_FINGERPRINT_CACHE_BYTES` before
starting the process to limit retained fragment bytes (default 1 GiB, `0`
disables it). This does not cache whole assets or alter their fingerprints.

### Mechanical mount landmarks

An end-effector package can set `[frame] mount_face = "mount_face"` and define
that landmark in `[interface].frames` on the link with the mounting surface.
Place the landmark at the mating centre with local +Z pointing into the tool.
This does not replace the `mount` attachment frame or change approach, opening
or TCP conventions. For a composition, `[frame] mount_face = "g_mount_face"`
and `mount_to = "flange"` (or the adapter's prefixed child frame) tell G13 to
compare the assembled datums at home. The centres must agree within 1 mm and
normals within 1°; clocking, fasteners, surface fit and collision clearance
require separate review.

### Asset-library Frame sheets

Arm sheets mark the interface and named mounting sites at home, with small
triads showing their local axes. End-effector sheets mark authored fingertip,
pad and TCP sites. `[frame]` can also name landmarks using `tips`, `thumb`,
`pads` and `tcp`. A declared link reference is shown as a link origin, not
as a fingertip or pad centre. Missing points are listed on the sheet; no
unlabelled fingers or mesh-derived contact points are drawn. Assembled sheets
use the same declared tool landmarks at the effective assembly pose and add
the assembly's own non-mounting frames. To override the mounted tool's `tips`,
`pads` or `tcp`, name the desired points in the assembly's `[frame]` using
the final, prefixed graft names.

### Test assets in the catalogue

Reference assets for simulator or controller tests can declare
`[metadata.catalog]` with `group = "test"` in `package.toml`. They keep their
physical kind and normal package gates, but appear under **Test assets** in
both the Asset Library and the render catalogue, not in the normal robot or
object sections.

### Camera parts and wrist mounts

A rigid camera part has `kind = "camera"`, ID `robots/parts/cameras/<name>`,
and `[interface] role = "camera"`. Its normal `[frame]` convention describes
its *housing*. Each sensor names an optical `[interface.frames]` entry with a
link and an optional link-local `[x, y, z, qw, qx, qy, qz]` pose. Optical +X
is image right, +Y image down, and +Z forward into the scene. Sensor metadata
is stored in the hashed `package.json`; it does not create a simulator camera.
For example (numbers illustrative):

```toml
[interface]
role = "camera"
frames.left_optical = { link = "housing", pose = [0, -0.03, 0, 0.5, -0.5, 0.5, -0.5] }
frames.mount = { link = "housing" }

[metadata.camera]
optical_axes = "right_down_forward"
mount = { frame = "mount", description = "Bottom 1/4-20 tapped tripod hole" }

[metadata.camera.sensors.left]
frame = "left_optical"
default_mode = "hd720"
modes = [{ name = "hd720", resolution = [1280, 720], fps = 30, fx_fy_cx_cy = [600, 600, 639.5, 359.5], distortion = { model = "none", coefficients = [] }, source = "Vendor datasheet; nominal rectified pinhole approximation" }]
```

Resolution is per sensor in pixels. Intrinsics use zero-based pixel centres;
`none` means an idealized undistorted image, not a claim about the raw lenses.
Other models allowed in package metadata are `brown_conrady` (`k1,k2,p1,p2,k3`),
`inverse_brown_conrady` (same coefficient order), `rational_polynomial`
(`k1,k2,p1,p2,k3,k4,k5,k6`), and `equidistant` (`k1,k2,k3,k4`). Cite the
source and distinguish nominal estimates from factory calibration. Optional
`[metadata.camera.stereo]` names the `left` and `right` sensors and records
`baseline_m` and `source`; the two optical frame poses define the extrinsics.
Two streams, such as colour and depth, may share one optical frame.

A mode can set `max_angle` and `mask` inside `distortion`, independently:

```toml
distortion = { model = "equidistant", coefficients = [0.0, 0.0, 0.0, 0.0], max_angle = 95.0, mask = "masks/left_hd720.png" }
```

`max_angle` is a finite off-axis angle in degrees, in (0, 180] and within the lens's monotonic domain. `mask` is a package-relative path to a 1-bit or 8-bit grayscale PNG at the mode's resolution. Nonzero pixels are valid within the angle limit. Only `none` and `equidistant` are implemented in simulation. A renderer may further restrict the valid area.

A camera may be standalone without a mechanical frame. To graft it, declare
`mount` and attach it as a leaf to a bracket's `camera_mount` (or `child`) frame
or to an arm's `camera_mount` frame. A wrist bracket may attach to an EEF at
its named `camera_mount`; numbered or named `camera_mount_*` variants are
also allowed. `[metadata.camera_mount]` documents the `frame`, expected exact
camera `package`, and `sensor`; this is descriptive, while an assembly's
`[composition]` sets and locks the actual part and pose. An assembly can use a
prefixed frame name in this metadata. G13 checks the calibration shape, optical
frame references, and declared baseline against the authored geometry; it
does not certify a camera's calibration or mechanical fit.

### Fisheye cameras and calibration import

Use a camera package already placed in the scene. `entity` is the scene entity name, not the package ID. The sensor selects its default mode unless you pass `mode`. The example below assumes a local package with a raw `left` stream and a [fisheye-capable renderer](../backends/isaac-lab.md#fisheye-cameras).

```python
from unienv_sim import CameraSpec
from unienv_sim.cameras import read_calibration

left = CameraSpec.from_sensor("./camera", "left", entity="rig",
                              outputs={"rgb": None, "range": None})
# Alternatively, read an individual unit's KB4 calibration.
cal = read_calibration("left.yaml", source="factory calibration, serial 123")
unit = cal.camera("rig_left", mount=left.mount, pose=left.pose, outputs=left.outputs)
```

`from_sensor` uses the optical frame's link and origin, names the camera `rig_left` by default and accepts camera field overrides. For a grafted camera, pass `frame=...` with the assembly's prefixed `Frame`. Select a different named optical frame from the part by passing its name instead.

`read_calibration` accepts OpenCV fisheye YAML/JSON (`camera_matrix`, `distortion_coefficients`), Kalibr (`distortion_model: equidistant`, `sensor="cam0"` by default), and ROS CameraInfo with the same distortion model. Install `unienv-sim[calibration]` for YAML. For untagged OpenCV files, check that the producer used `cv2.fisheye`: four coefficients alone cannot distinguish a pinhole fit from KB4. Other explicit models such as Brown–Conrady are rejected. Preserve `cal.source` in the package mode and distinguish factory values from nominal estimates.
