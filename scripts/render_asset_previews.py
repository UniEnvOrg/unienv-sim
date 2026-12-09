"""Render asset-viewer previews into a render store that lives outside git (A8).

The store holds one still per (package content hash, renderer, render_epoch) and,
for assets with movable joints, one looping WebM per (content hash, renderer,
render_epoch, MOTION_VERSION)::

    <store>/<content hash>/<renderer>/epoch-<render_epoch>/env-<HDRI sha256[:12]>/still.webp
    .../motion-v<MOTION_VERSION>.webm
    .../<output>.json   (provenance: lighting, exposure, fallbacks, versions)

An existing file is never regenerated or overwritten. Only bumping a renderer's
``render_epoch`` below (by hand, for a significant change to that renderer
integration) or ``MOTION_VERSION`` (when the showcase motion changes) produces new
files; a simulator or renderer library upgrade alone does not. A published
version (A4) keeps its renders beside its sidecar, in the layout below the
content hash: ``packages/<id>/<version>/renders/<renderer>/epoch-<N>/env-<sha>/``.
This script fills a local store for staged packages.

The docs never read a store: ``--export-docs`` uploads the displayed classes'
media of the latest version of each package to the public dataset
``UniEnvOrg/unienv-sim-asset-renders`` (``renders/<id>/<version>/<class>/``, one
commit) and writes the card snapshot ``docs/asset-library/packages.json`` with
URLs pinned to that commit; only the snapshot is committed. ``--dry-run`` lists
the upload. Each class folder's ``render.json`` records the package's visual key:
a hash of everything but a short list of metadata (``package.json`` except its
kind, licence and notice files nothing names, the manifest's licences, hashes,
label and schema; an assembled recipe counts whole, with its parts' visual keys).
When the uploaded media show the same visual key, a metadata-only change reuses
them and only updates the card. Otherwise a version path is replaced, until that
version is published on the Hub; then nothing more is written into it and the
export stops, as it does when a Hub index cannot be read. Published packages come
from A4 repos (``--published dir://PATH`` or ``UNIENV_SIM_ASSETS_PUBLISHED``),
staged ones from ``UNIENV_SIM_ASSETS_LOCAL``.

Run it in the renderer's own environment, with the asset packages on
``UNIENV_SIM_ASSETS_LOCAL`` and the store in ``UNIENV_SIM_ASSET_RENDERS`` (or
``--store``)::

    python scripts/render_asset_previews.py --renderer mujoco.filament --plan
    python scripts/render_asset_previews.py --renderer mujoco.filament --all
    python scripts/render_asset_previews.py --renderer mujoco.filament --ref local://objects/ycb/hammer@1.0.0
    python scripts/render_asset_previews.py --export-docs

``--all`` renders each missing asset in its own subprocess. Videos need ``ffmpeg``
with libvpx-vp9 on ``PATH`` (or ``--ffmpeg``). The camera is framed from the
asset's visual geometry over its whole motion, so it is the same for every renderer.

Every renderer gets one portable studio rig through ``SceneSpec.lighting``: the
pinned CC0 HDRI below as an invisible dome (image-based light and reflections),
one soft key light, a uniform neutral background and a matte floor. Exposure is
absolute: the background is a fixed fraction of the saturation luminance and the
dome and key are scaled from the HDRI's measured mean radiance. A renderer that
cannot realize part of the rig uses the core's reported fallback; those records
are stored with each output and shown on the viewer tab. Download the HDRI once
(``--hdri`` or ``UNIENV_SIM_ASSET_HDRI`` points at it; its SHA-256 is checked).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass
from fnmatch import fnmatch
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit

from unienv_sim.assets.manifest import license_labels, package_tier


@dataclass(frozen=True)
class Renderer:
    label: str
    tab: str | None      # rendering class the viewer shows as a tab; None keeps a route off the cards
    physics: str         # world that hosts the camera; render-only routes pair with it
    render_epoch: int    # bump by hand only for a significant change to this integration
    note: str = ""       # lighting note for the tab when the studio rig does not apply


RENDERERS = {
    "mujoco.gl": Renderer("MuJoCo GL", "Raster · no PBR", "mujoco", 1,
                          "classic lighting: MuJoCo's legacy shading, without the studio HDRI or PBR materials"),
    "mujoco.filament": Renderer("MuJoCo Filament", "Raster · PBR", "mujoco", 1),
    "isaaclab-newton.ovrtx": Renderer("OVRTX", "Ray-traced · PBR", "isaaclab-newton", 1),
    # Rendered once, kept in stores, not shown: the cards compare one renderer per rendering class.
    "mjwarp.raytrace": Renderer("MJWarp ray tracer", None, "mjwarp", 1),
    "genesis.raster": Renderer("Genesis rasterizer", None, "genesis", 1),
    "isaaclab.rtx": Renderer("Isaac Sim RTX (Kit)", None, "isaaclab", 1),
    "blender.cycles": Renderer("Blender Cycles", None, "mujoco", 1),
}
#: The viewer's tabs, in order.
VIEWER = {name: renderer for name, renderer in RENDERERS.items() if renderer.tab}
MOTION_VERSION = 1   # bump only when the showcase motion below changes
RESOLUTION = (640, 480)
FPS, DURATION_S = 24, 3.6
ARM_SWEEP = .15   # share of the way from home to each joint limit
VFOV_DEG, AZIMUTH_DEG, ELEVATION_DEG, MARGIN = 30.0, -38.0, 22.0, .08
STILL_FILL = .72   # the home pose's largest share of the frame width or height
STORE_ENV = "UNIENV_SIM_ASSET_RENDERS"
HDRI_ENV = "UNIENV_SIM_ASSET_HDRI"
#: Pinned like any external; its digest is part of the render key.
HDRI = {"name": "studio_small_09", "source": "https://polyhaven.com/a/studio_small_09", "license": "CC0-1.0",
        "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/studio_small_09_2k.hdr",
        "sha256": "36724313c0fc66dab126ff90f081b85a0b1ef47be65eda1417bd20b033f0573f"}
EXPOSURE_EV100 = 9.0
BACKGROUND = (.40, .405, .42)   # linear share of saturation (sRGB about #aaabae)
KEY_LEVEL = .30   # share of saturation the key adds on a white diffuse surface facing it
KEY_ANGLE_DEG, KEY_AZIMUTH_DEG, KEY_ELEVATION_DEG = 6.0, 50.0, 50.0  # azimuth relative to the camera
FLOOR_ALBEDO = .72


# ----------------------------------------------------------------- packages and keys
@dataclass(frozen=True)
class Package:
    ref: str                 # exact local ref, e.g. local://objects/ycb/hammer@1.0.0
    path: Path
    metadata: dict


def discover(roots=None) -> list[Package]:
    """Listable packages under local roots (``UNIENV_SIM_ASSETS_LOCAL``), deduplicated by exact version.

    A package is never listed or rendered if it, or any part it composes, is
    local-only by licence tier or has a file on the publication denylist.
    """
    roots = os.environ.get("UNIENV_SIM_ASSETS_LOCAL", "").split(os.pathsep) if roots is None else roots
    found = {}
    for root in filter(None, roots):
        for metadata_path in sorted(Path(root).expanduser().rglob("package.json")):
            folder = metadata_path.parent
            if not (folder / "manifest.json").is_file():
                continue
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            ref = f"local://{metadata['id']}@{metadata['version']}"
            found.setdefault(ref, Package(ref, folder, metadata))
    return sorted((p for p in found.values() if _listable(p, found)), key=lambda p: p.ref)


def _listable(package, found, seen=()):
    from unienv_sim_assets.licenses import LicensePolicyError, read_denylist

    if package.ref in seen:
        return False
    if package_tier(license_labels(package.metadata.get("licenses"))) == "local":
        return False
    denylist = read_denylist()
    try:
        for file in sorted(package.path.rglob("*")):
            if file.is_file():
                denylist.check(file.relative_to(package.path).as_posix(), sha256(file.read_bytes()).hexdigest())
    except LicensePolicyError:
        return False
    return all(ref in found and _listable(found[ref], found, (*seen, package.ref)) for ref in part_refs(package))


def part_refs(package: Package) -> list[str]:
    """Exact part refs named by an assembled package's composition recipe."""
    manifest = json.loads((package.path / "manifest.json").read_text(encoding="utf-8"))
    if "composition" not in manifest:
        return []
    recipe = json.loads((package.path / manifest["composition"]).read_text(encoding="utf-8"))
    parts = recipe.get("composition", recipe).get("parts", {})
    return [value["ref"] if isinstance(value, dict) else value for value in parts.values()]


def content_hash(ref: str) -> str:
    """The package digest; an assembled package also hashes its parts' digests.

    Published part refs are exact and immutable, but a local part can change in
    place, so the closure, not just the recipe, keys the appearance.
    """
    from unienv_sim_assets import resolve

    package = resolve(ref, offline=True)
    digest = package.digest.removeprefix("sha256:")
    return combine(digest, map(content_hash, part_refs(Package(ref, package.path, {}))))


def combine(digest: str, part_hashes) -> str:
    """The render key of a package from its own digest and its parts' render keys."""
    parts = sorted(part_hashes)
    return sha256(json.dumps([digest, *parts]).encode()).hexdigest() if parts else digest


def store_root(store=None) -> Path | None:
    value = store or os.environ.get(STORE_ENV)
    return Path(value).expanduser() if value else None


def render_dir(root: Path, renderer: str) -> Path:
    """Below ``<store>/<content hash>`` or a published version's ``renders/``."""
    return root / renderer / f"epoch-{RENDERERS[renderer].render_epoch}" / f"env-{HDRI['sha256'][:12]}"


def hdri_path(value=None) -> Path:
    """The local copy of the pinned HDRI, verified against its SHA-256."""
    value = value or os.environ.get(HDRI_ENV)
    if not value:
        raise SystemExit(f"Download {HDRI['url']} and pass --hdri or set ${HDRI_ENV}")
    path = Path(value).expanduser()
    if sha256(path.read_bytes()).hexdigest() != HDRI["sha256"]:
        raise SystemExit(f"{path} does not match the pinned {HDRI['name']} SHA-256")
    return path


def outputs(folder: Path, animated: bool) -> dict[str, Path]:
    files = {"still": folder / "still.webp"}
    if animated:
        files["motion"] = folder / f"motion-v{MOTION_VERSION}.webm"
    return files


def _publish(tmp: Path, final: Path) -> bool:
    """Move a finished file into place unless the key already exists (never overwrite)."""
    final.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(tmp, final)
    except FileExistsError:
        return False
    return True


# ------------------------------------------------------------------ motion and framing
def _load(package: Package):
    """An Embodiment for assembled robots, else the asset; and its kind."""
    if package.metadata.get("kind") == "assembled":
        from unienv_sim_collection.embodiments import Embodiment

        embodiment = Embodiment.from_assembled(package.ref, name="asset")
        return embodiment.asset, embodiment
    from unienv_sim_assets import load

    return load(package.ref), None


def _groups(ir, package, embodiment):
    """(joint names, list of targets) per actuated group, using the collection's control profiles."""
    from unienv_sim_collection.embodiments._profiles import ARMS, EEFS

    if embodiment is not None:
        arms = [arm.joints for arm in embodiment.arms.values()]
        eefs = list(embodiment.eefs.values())
    else:
        identity = package.metadata["id"].rsplit("/", 1)[-1]
        arms = [ARMS[identity].joints] if identity in ARMS else []
        eefs = [EEFS[identity]] if identity in EEFS else []
    groups = [("arm", joints) for joints in arms]
    groups += [("gripper", eef.gripper) if eef.gripper else ("hand", eef.hand.joints) for eef in eefs]
    if not groups:  # articulated objects: every scalar joint goes open -> closed -> open
        joints = tuple(j.name for j in ir.movable_joints if j.type in ("revolute", "prismatic"))
        groups = [("object", joints)] if joints else []
    return groups


def motion(ir, package, embodiment):
    """Deterministic kinematic showcase, (frames, nq), starting and ending at home.

    Home, then each group in turn: an arm sweeps ARM_SWEEP of the way to each
    limit; a gripper closes and reopens, a hand flexes and returns; an articulated object
    goes from its current position to its other limit and back. Followers of
    explicit couplings follow their leaders. A group inside a loop closure
    (e.g. a four-bar gripper) stays still: writing only its driver would break
    the linkage, and a kinematic showcase solves no constraints.
    """
    import numpy as np
    from unienv_sim.state import joint_slices

    slices = joint_slices(ir)
    joints = {j.name: j for j in ir.movable_joints}
    home = np.zeros(sum(n for _, n, _, _ in slices.values()))
    for name, (offset, width, _, _) in slices.items():
        if width == 1:
            home[offset] = joints[name].default_position
        elif width in (4, 7):
            home[offset + width - 4] = 1.  # identity quaternion
    keyframe = ir.keyframes.get("home") or ir.keyframes.get(ir.default_keyframe or "", {})
    for name, value in keyframe.items():
        if name in slices and slices[name][1] == 1:
            home[slices[name][0]] = value
    parent_joint = {j.child: j for j in ir.joints}

    def chain(link):  # joints from the root down to a link
        found = set()
        while link in parent_joint:
            found.add(parent_joint[link].name)
            link = parent_joint[link].parent
        return found

    # Joints strictly inside a loop: on the path between its two links.
    looped = set().union(*(chain(c.link_a) ^ chain(c.link_b) for c in ir.loop_closures))

    def limits(name):
        lim = joints[name].limits
        lo, hi = (lim.lower, lim.upper) if lim is not None else (None, None)
        return (-np.pi if lo is None else lo), (np.pi if hi is None else hi)

    def pose(values):
        q = home.copy()
        for name, value in values.items():
            lo, hi = limits(name)
            q[slices[name][0]] = np.clip(value, lo, hi)
        for c in ir.couplings:
            if c.follower in slices:
                lead = q[slices[c.leader][0]] if c.leader in slices else 0.
                q[slices[c.follower][0]] = c.multiplier * lead + c.offset
        return q

    def h(name):
        return home[slices[name][0]]

    keys = [home]
    for kind, spec in _groups(ir, package, embodiment):
        names = spec.joints if kind == "gripper" else spec
        names = [n for n in names if n in slices and slices[n][1] == 1]
        driven = set(names) | {c.follower for c in ir.couplings if c.leader in names}
        if not names or driven & looped:
            continue
        if kind == "arm":
            keys += [pose({n: h(n) + ARM_SWEEP * (limits(n)[1] - h(n)) for n in names}),
                     pose({n: h(n) + ARM_SWEEP * (limits(n)[0] - h(n)) for n in names}), home]
        elif kind == "gripper":
            at = {u: {n: s * u + o for n, s, o in zip(spec.joints, spec.scale, spec.offset) if n in names}
                  for u in (spec.close, spec.open)}
            keys += [pose(at[spec.close]), pose(at[spec.open]), home]
        else:  # hand flexion toward the upper limits, or an object's far limit
            far = {n: (limits(n)[1] if abs(limits(n)[1] - h(n)) >= abs(limits(n)[0] - h(n)) else limits(n)[0]) for n in names}
            keys += [pose({n: h(n) + (.6 if kind == "hand" else 1.) * (far[n] - h(n)) for n in names}), home]
    if len(keys) == 1:
        return home[None]
    per_segment = max(12, round(FPS * DURATION_S / (len(keys) - 1)))
    ease = (1 - np.cos(np.linspace(0, np.pi, per_segment, endpoint=False))) / 2
    frames = [a + (b - a) * t for a, b in pairwise(keys) for t in ease]
    return np.asarray(frames)  # the loop closes on home, so the last key is not repeated


def _points(ir, trajectory, budget=4000):
    """World points of the visual geometry at every frame of the trajectory."""
    import numpy as np
    from unienv_sim.assets._kinematics import rotation
    from unienv_sim.assets.exporters._mesh import geometry
    from unienv_sim.assets.exporters.primitives import Output
    from unienv_sim.assets.ir import Plane
    from unienv_sim.state.kinematics import body_poses_from_joints

    with tempfile.TemporaryDirectory() as scratch:
        out = Output(ir, scratch, role="render", proxy=False, target=None)
        local = {}
        for link in ir.links:
            pts = []
            for geom in link.visuals or link.collisions:
                if isinstance(geom.geometry, Plane):
                    continue
                for mesh in geometry(out, geom.geometry):
                    v = np.asarray(mesh.vertices)
                    v = v[np.linspace(0, len(v) - 1, min(len(v), budget)).astype(int)]
                    pts.append(v @ rotation(geom.origin.quat).T + geom.origin.position)
            if pts:
                local[link.name] = np.concatenate(pts)
    root = np.tile([0., 0, 0, 1, 0, 0, 0], (len(trajectory), 1))
    poses = body_poses_from_joints(ir, root, trajectory if trajectory.shape[1] else None)
    names = [link.name for link in ir.links]
    world = []
    for f in range(len(trajectory)):
        for name, v in local.items():
            p = poses[f, names.index(name)]
            world.append(v @ rotation(p[3:]).T + p[:3])
    return np.concatenate(world)


def framing(points, still=None):
    """Camera pose (OpenCV axes), intrinsics, lift to z=0 and distance.

    Every point of the motion fits with a margin. If the still (home) pose would
    then fill more than STILL_FILL of the frame's width or height, the camera
    backs off along its axis so the cards read at a consistent scale.
    """
    import numpy as np
    from unienv_sim.assets._kinematics import quaternion
    from unienv_sim.scene.spec import Intrinsics, Pose

    lift = -points[:, 2].min()
    points = points + [0, 0, lift]
    still = points if still is None else still + [0, 0, lift]
    w, h = RESOLUTION
    f = h / 2 / np.tan(np.radians(VFOV_DEG) / 2)
    az, el = np.radians(AZIMUTH_DEG), np.radians(ELEVATION_DEG)
    back = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])  # target -> eye
    forward = -back
    right = np.cross(forward, (0, 0, 1.))
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    target = (points.min(0) + points.max(0)) / 2
    for _ in range(3):  # fit the distance, then re-centre the projected box, a few times
        rel = points - target
        x, y, z = rel @ right, rel @ down, rel @ forward
        half_w, half_h = w / 2 * (1 - MARGIN) / f, h / 2 * (1 - MARGIN) / f
        # Smallest distance d at which every point satisfies |x| <= half_w (z + d), likewise for y.
        distance = max(np.max(np.abs(x) / half_w - z), np.max(np.abs(y) / half_h - z), 1e-3)
        eye = target - forward * distance
        depth = (points - eye) @ forward
        u, v = ((points - eye) @ right) / depth, ((points - eye) @ down) / depth
        target = target + (right * (u.max() + u.min()) / 2 + down * (v.max() + v.min()) / 2) * distance
    for _ in range(4):  # perspective makes the fill only roughly inverse in distance
        eye = target - forward * distance
        depth = (still - eye) @ forward
        u, v = ((still - eye) @ right) / depth * f / w, ((still - eye) @ down) / depth * f / h
        fill = max(np.ptp(u), np.ptp(v))
        if fill <= STILL_FILL + 1e-3:
            break
        distance *= fill / STILL_FILL
    eye = target - forward * distance
    quat = quaternion(np.stack([right, down, forward], axis=1))
    return Pose(tuple(eye), tuple(quat)), Intrinsics(f, f, w / 2, h / 2), float(lift), float(distance)


# ------------------------------------------------------------------------ rendering
def studio(hdri: Path):
    """The shared rig and the numbers recorded with every output.

    Option "studio": the HDRI as an invisible dome (image-based light and
    reflections) behind a uniform background. A renderer that cannot hide a
    textured dome or light from it selects "uniform-sky": a visible uniform dome
    in the background's colour, so the background and the ambient level match
    and only the HDRI's reflections are lost. The core picks per renderer
    (fewest fallbacks) and reports what it approximated.
    """
    import numpy as np
    from unienv_sim.scene.alternatives import Alternative, Alternatives
    from unienv_sim.scene.spec import (
        Background,
        DistantLight,
        DomeLight,
        Lighting,
        Pose,
    )
    from unienv_sim.world.light_texture import linear_texture

    env = np.asarray(linear_texture(hdri), dtype=np.float64)[..., :3]
    weight = np.sin((np.arange(env.shape[0]) + .5) / env.shape[0] * np.pi)[:, None]
    mean = float(((env @ (.2126, .7152, .0722)) * weight).sum() / (weight.sum() * env.shape[1]))
    saturation = 1.2 * 2 ** EXPOSURE_EV100  # nits that map to 1.0
    az = np.radians(AZIMUTH_DEG + KEY_AZIMUTH_DEG)
    el = np.radians(KEY_ELEVATION_DEG)
    x, y, z = np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)  # toward the light
    quat = np.array((1 + z, -y, x, 0.))  # rotates +Z onto that direction; the light shines along -Z
    level = float(np.dot(BACKGROUND, (.2126, .7152, .0722)))  # the dome's share of saturation, as the sky
    values = {"hdri": HDRI, "hdri_mean_radiance": round(mean, 4), "exposure_ev100": EXPOSURE_EV100,
              "saturation_nits": saturation, "background_linear": BACKGROUND,
              "dome_intensity": level * saturation / mean, "key_illuminance_lux": KEY_LEVEL * saturation * np.pi,
              "key_angle_deg": KEY_ANGLE_DEG, "key_direction": (x, y, z), "floor_albedo": FLOOR_ALBEDO}
    key = DistantLight("key", pose=Pose(quat=tuple(quat / np.linalg.norm(quat))),
                       illuminance=values["key_illuminance_lux"], angle=KEY_ANGLE_DEG)
    hdri_rig = Lighting(background=Background(color=BACKGROUND, intensity=saturation),
                        dome=DomeLight(texture=str(hdri), intensity=values["dome_intensity"], visible=False),
                        lights=(key,), exposure_ev100=EXPOSURE_EV100)
    uniform = Lighting(background=None, dome=DomeLight(color=BACKGROUND, intensity=saturation, visible=True),
                       lights=(key,), exposure_ev100=EXPOSURE_EV100)
    return Alternatives(Alternative(100, hdri_rig, "studio"), Alternative(50, uniform, "uniform-sky")), values


def _scene(asset, embodiment, camera_pose, intrinsics, lift, renderer, lighting):
    from unienv_sim import Asset, CameraSpec, ObjectSpec, Pose, RobotSpec, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, VisualGeom
    from unienv_sim.scene.spec import PhysicsSpec

    base = Pose((0., 0., lift))
    if embodiment is not None:
        subject = embodiment.robot_spec(base_pose=base)
        robots, objects = [subject], []
    elif asset.ir.movable_joints:
        robots, objects = [RobotSpec("asset", asset, base_pose=base)], []
    else:
        robots, objects = [], [ObjectSpec("asset", asset, pose=base, fixed=True)]
    # A matte floor in the background's grey, visual only, to catch the contact shadow.
    floor = Box((40., 40., .02))
    albedo = (*(FLOOR_ALBEDO * c / max(BACKGROUND) for c in BACKGROUND), 1.)
    floor_ir = AssetIR("floor", "base", (Link("base", visuals=(
        VisualGeom("floor", floor, material=PBRMaterial(base_color=albedo, roughness=1., metallic=0.)),)),))
    objects.append(ObjectSpec("floor", Asset(floor_ir), pose=Pose((0., 0., -.01)), fixed=True))
    camera = CameraSpec("preview", resolution=RESOLUTION, intrinsics=intrinsics, pose=camera_pose,
                        outputs={"rgb": renderer}, near=.01, far=100.)
    return SceneSpec(.02, robots=robots, objects=objects, cameras=[camera], lighting=lighting,
                     physics=PhysicsSpec(gravity=(0., 0., 0.)))


def render_one(ref: str, renderer: str, store: Path, ffmpeg: str | None, physics: str | None = None,
               hdri: str | None = None) -> dict:
    """Render one asset with one renderer, writing only keys that do not exist yet."""
    import numpy as np
    from PIL import Image
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import host, initialize

    package = next(p for p in discover() if p.ref == ref)
    digest = content_hash(ref)
    asset, embodiment = _load(package)
    trajectory = motion(asset.ir, package, embodiment)
    files = outputs(render_dir(store / digest, renderer), animated=len(trajectory) > 1)
    todo = {k: v for k, v in files.items() if not v.exists()}
    if not todo:
        return {"ref": ref, "renderer": renderer, "skipped": sorted(files)}
    lighting, studio_values = studio(hdri_path(hdri))
    pose, intrinsics, lift, distance = framing(_points(asset.ir, trajectory), _points(asset.ir, trajectory[:1]))
    started = time.time()
    world = make_world(_scene(asset, embodiment, pose, intrinsics, lift, renderer, lighting),
                       physics=physics or RENDERERS[renderer].physics, seed=0)
    try:
        initialize(world)
        entity = "asset"
        frames = []
        wanted = range(len(trajectory)) if "motion" in todo else range(1)
        for i in wanted:
            if trajectory.shape[1]:
                q = world.backend.asarray(trajectory[i:i + 1], device=world.device)
                world.write_state({entity: {"joint_pos": q}})
            data = world.render_pipeline.render(["preview"])["preview"]
            frames.append(np.ascontiguousarray(host(data["rgb"])[0][..., :3]).astype(np.uint8))
        metadata = world.render_pipeline.output_metadata("preview", "rgb")
        # The core's own records: the selected rig and every lighting fallback it applied.
        meta_lighting = {"selection": metadata.get("lighting"),
                         "fallbacks": [f for f in metadata.get("fallbacks", []) if "lighting." in json.dumps(f, default=str)]}
    finally:
        world.close()
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        scratch = Path(scratch)
        written = []
        if "still" in todo:
            Image.fromarray(frames[0]).save(scratch / "still.webp", quality=90, method=6)
            written += ["still"] if _publish(scratch / "still.webp", todo["still"]) else []
        if "motion" in todo:
            raw = scratch / "motion.webm"
            subprocess.run([ffmpeg or shutil.which("ffmpeg") or "ffmpeg", "-loglevel", "error", "-y",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{RESOLUTION[0]}x{RESOLUTION[1]}",
                            "-r", str(FPS), "-i", "-", "-an", "-c:v", "libvpx-vp9", "-crf", "35", "-b:v", "0",
                            "-row-mt", "1", "-pix_fmt", "yuv420p", str(raw)],
                           input=b"".join(f.tobytes() for f in frames), check=True)
            written += ["motion"] if _publish(raw, todo["motion"]) else []
        record = {"ref": ref, "content_hash": digest, "renderer": renderer,
                  "render_epoch": RENDERERS[renderer].render_epoch, "motion_version": MOTION_VERSION,
                  "physics": physics or RENDERERS[renderer].physics, "frames": len(frames), "fps": FPS,
                  "resolution": RESOLUTION, "camera": {"pose": [*pose.position, *pose.quat], "distance": distance},
                  "studio": studio_values, "lighting": meta_lighting, "seconds": round(time.time() - started, 1),
                  "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "versions": _versions(renderer)}
        for key in written:  # provenance next to each output: <output>.json
            (scratch / f"{key}.json").write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
            _publish(scratch / f"{key}.json", todo[key].with_suffix(".json"))
    return {"ref": ref, "renderer": renderer, "written": written,
            "sizes": {k: todo[k].stat().st_size for k in written}, "frames": len(frames)}


def _versions(renderer):
    from importlib.metadata import PackageNotFoundError, version

    names = {"mujoco": ("mujoco",), "mjwarp": ("mujoco", "mujoco-warp"), "genesis": ("genesis-world",),
             "isaaclab": ("isaaclab", "isaacsim"), "isaaclab-newton": ("isaaclab", "newton", "ovrtx"),
             "blender": ("bpy",)}[renderer.split(".")[0]]
    found = {}
    for name in names:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            pass
    return found  # recorded for provenance only; a version bump alone never re-renders


def plan(renderer: str, store: Path):
    """(ref, missing outputs) for every staged package and this renderer."""
    rows = []
    for package in discover():
        asset, embodiment = _load(package)
        animated = len(motion(asset.ir, package, embodiment)) > 1
        files = outputs(render_dir(store / content_hash(package.ref), renderer), animated)
        rows.append((package.ref, sorted(k for k, v in files.items() if not v.exists())))
    return rows

# ------------------------------------------------------------------ docs export
DOCS = Path(__file__).resolve().parents[1] / "docs" / "asset-library"
SNAPSHOT, MEDIA = "packages.json", "renders"
#: Public dataset for card media; NC renders go here too, labelled with their package's licences.
RENDERS_REPO = "UniEnvOrg/unienv-sim-asset-renders"
CARD = """---
license: other
pretty_name: unienv-sim asset renders
---
# unienv-sim asset renders

Renders of [unienv-sim](https://unienvorg.github.io/unienv-sim/) asset packages, shown on the docs' Asset Library page.
Each render's licence follows its package's licence; renders of non-commercial (NC) packages are marked NC in
[`renders/README`](renders/README). For citation, see [unienvorg.github.io](https://unienvorg.github.io).

Files are `renders/<package id>/<version>/<rendering class>/still.webp` and, for assets with joints, `motion.webm`
(a kinematic showcase), with `render.json` recording what they show. A version path can be re-rendered until that
package version is published, and is frozen from then on; the docs pin a commit, so a page keeps the media it was
built with.
"""
README_HEAD = ("# Licences of the renders\n\nEach render is licensed like the package it shows; NC marks packages "
               "licensed for non-commercial use only.\n\n| Package | Version | Licences | Tier | Attribution |\n|---|---|---|---|---|\n")
REPOS = {"public": "UniEnvOrg/unienv-sim-assets", "nc": "UniEnvOrg/unienv-sim-assets-nc"}
PLAIN = {"light.angle": "hard key shadow", "dome.texture": "HDRI reduced to ambient and a key",
         "dome.visibility": "HDRI visible as the background", "background.color": "background colour dropped"}
APPROXIMATE = {"approximated", "baked", "dropped", "refused"}  # "mapped" (EV100 exposure) matches exactly
#: Bakes the core reports that change no pixel: RTX's dome orientation is a lossless texel reindex.
EXACT_BAKES = {"output.isaac.dome_latlong_orientation"}
#: An absolute local path (POSIX, home-relative or Windows drive); such text never reaches the docs.
LOCAL_PATH = re.compile(r"(?<![\w.:/])(?:/[\w.~+-]+){2,}|(?<![\w/])~/|\b[A-Za-z]:\\|\bfile:", re.IGNORECASE)
PARITY_FIELDS = ("status", "variant", "rung", "cause", "tracking")
#: Licence and notice files (LICENSE, unienv/LICENSE, LICENSE-Wuji, NOTICE): left out of the visual key
#: unless another file of the package names them.
LICENCE_FILE = re.compile(r"(?:^|/)(?:licen[cs]e|copying|notice)(?:[-_.][^/]*)?$", re.IGNORECASE)
#: Manifest fields that draw nothing: per-file hashes (the bytes count instead), licences, the label, the schema.
MANIFEST_METADATA = {"hashes", "licenses", "name", "version"}
#: Per class folder on the renders dataset: what its media show (visual key, render key, epoch, note).
RECORD = "render.json"


def class_key(renderer: Renderer) -> str:
    return re.sub(r"[^a-z0-9]+", "-", renderer.tab.lower()).strip("-")


def _say(message):
    print(f"export-docs: {message}", file=sys.stderr)


def _public(text, what, pid):
    if LOCAL_PATH.search(text):
        _say(f"{what} of {pid} holds a local path; left out")
        return False
    return True


def _annotations(metadata):
    values = (metadata.get("metadata") or {}).get("language_annotations") or []
    return [a for a in values if isinstance(a, str) and _public(a, "an annotation", metadata["id"])]


def _source_url(url):
    """An http(s) link without credentials, query or fragment, else None."""
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
        if parts and parts.scheme in ("https", "http") and parts.hostname and not (parts.username or parts.password):
            return f"{parts.scheme}://{parts.netloc}{parts.path}"
    except ValueError:
        pass
    return None


def _title(metadata):
    """An explicit name or description; for an opaque catalogue code, its annotations' shared phrase."""
    extra = metadata.get("metadata") or {}
    for value in (metadata.get("name"), extra.get("name"), metadata.get("description"), extra.get("description")):
        if isinstance(value, str) and value.strip() and _public(value, "the name", metadata["id"]):
            return value.strip()[0].upper() + value.strip()[1:]
    slug = metadata["id"].rsplit("/", 1)[-1]
    if "_" not in slug and any(c.isdigit() for c in slug) and (phrase := _shared_phrase(_annotations(metadata))):
        return phrase[0].upper() + phrase[1:]
    pretty = lambda w: " ".join(t.upper() if any(c.isdigit() for c in t) else t.capitalize() for t in w.split("_"))
    return " × ".join(map(pretty, slug.split("__")))


def _shared_phrase(annotations):
    """The longest run of two or more words that appears in at least two annotations."""
    seen, best = {}, ""
    for i, text in enumerate(annotations):
        words = text.lower().split()
        for n in range(2, len(words) + 1):
            for k in range(len(words) - n + 1):
                seen.setdefault(" ".join(words[k:k + n]), set()).add(i)
    for phrase, where in seen.items():
        if len(where) > 1 and (len(phrase.split()), len(phrase)) > (len(best.split()), len(best)):
            best = phrase
    return best


def _caret(version):
    """The widest compatible selector: ``^0.<minor>`` before 1.0 (minors may break), else ``^<major>``."""
    from unienv_sim_assets.ref import Version

    parsed = Version.parse(version)
    return f"^0.{parsed.minor}" if parsed.major == 0 else f"^{parsed.major}"


def _lighting_note(record: Path) -> str:
    """Approximations the core reported for this renderer's lighting, in neutral words."""
    if not record.is_file():
        return ""
    lighting = json.loads(record.read_text(encoding="utf-8")).get("lighting") or {}
    parts = []
    if (lighting.get("selection") or {}).get("option") not in (None, "studio"):
        parts.append("uniform sky in place of the HDRI environment")
    for item in lighting.get("fallbacks") or []:
        if item.get("category") in APPROXIMATE and item.get("rule_id") not in EXACT_BAKES:
            parts.append(PLAIN.get(item.get("feature"), "other lighting features approximated"))
    return "approx. lighting: " + "; ".join(dict.fromkeys(parts)) if parts else ""


def _published(roots):
    """{(id, version): (Package, sidecar)} for the latest unyanked version in each A4 repo."""
    from unienv_sim_assets.ref import AssetRef, Version

    found = {}
    for root in roots:
        base = Path(root.removeprefix("dir://")).expanduser()
        index = json.loads((base / "index.json").read_text(encoding="utf-8"))
        for pid, versions in sorted(index["packages"].items()):
            live = [v for v, row in versions.items() if row.get("yanked") is None]
            if not live:
                continue
            version = max(live, key=lambda v: Version.parse(v).precedence)
            folder = base / "packages" / pid / version
            sidecar = json.loads((folder / "sidecar.json").read_text(encoding="utf-8"))
            if sidecar["digest"] != versions[version]["digest"]:
                _say(f"{pid}@{version}: sidecar digest differs from the index; skipped")
                continue
            metadata = {**_archived_metadata(folder, sidecar), "licenses": sidecar["file_licenses"],
                        **{key: sidecar[key] for key in ("id", "version", "kind", "attribution", "parity")}}
            ref = str(AssetRef(pid, version, REPOS[sidecar["tier"]], sidecar["digest"]))
            found.setdefault((pid, version), (Package(ref, folder, metadata), sidecar))
    return found


def _archived_metadata(folder, sidecar):
    """The package's own package.json (name, description, annotations), read from its archive."""
    for archive in sidecar.get("archives") or []:
        with zipfile.ZipFile(folder / archive["name"]) as bundle:
            if "package.json" in bundle.namelist():
                return json.loads(bundle.read("package.json"))
    return {}


def _key(ref):
    from unienv_sim_assets.ref import parse_ref

    parsed = parse_ref(ref)
    return parsed.id, (parsed.spec or "").removeprefix("=")


def _part_refs(package, sidecar):
    return list(sidecar["parts"].values()) if sidecar else part_refs(package)


def _render_key(package, sidecar, packages):
    """The store key: the resolver digest for a staged package, the sidecar digest when published."""
    if sidecar is None:
        return content_hash(package.ref)
    parts = [packages[_key(ref)] for ref in _part_refs(package, sidecar)]
    return combine(sidecar["digest"].removeprefix("sha256:"), (_render_key(*part, packages) for part in parts))


def _files(package, sidecar):
    """{path: bytes} of a staged package tree, or of a published version's archives."""
    if sidecar is None:
        return {f.relative_to(package.path).as_posix(): f.read_bytes() for f in sorted(package.path.rglob("*")) if f.is_file()}
    found = {}
    for archive in sidecar.get("archives") or []:
        with zipfile.ZipFile(package.path / archive["name"]) as bundle:
            found.update({name: bundle.read(name) for name in bundle.namelist() if not name.endswith("/")})
    return found


def _recipe(recipe, packages):
    """A composition recipe with every field, mounts and frames with their defaults filled in, and
    each part ref replaced by that part's visual key (overrides and other part fields are kept)."""
    from unienv_sim.assets.composition import Mount
    from unienv_sim.assets.ir import Frame
    from unienv_sim.scene._codec import decode, encode

    recipe = recipe.get("composition", recipe)

    def part(value):
        value = value if isinstance(value, dict) else {"ref": value}
        return {**value, "ref": _visual_key(*packages[_key(value["ref"])], packages)}

    return {**recipe, "parts": {role: part(value) for role, value in recipe.get("parts", {}).items()},
            "mounts": encode(decode(recipe.get("mounts", []), tuple[Mount, ...]), tuple[Mount, ...]),
            "frames": encode(decode(recipe.get("frames", []), tuple[Frame, ...]), tuple[Frame, ...]),
            "keyframes": recipe.get("keyframes") or {}, "default_keyframe": recipe.get("default_keyframe", "home")}


def _visual_key(package, sidecar, packages) -> str:
    """A hash of everything a render could draw, leaving out only a short list of metadata.

    Every file's bytes count, except ``package.json``, ``manifest.json`` (its fields count below) and
    licence or notice files that no other file names. Every manifest field counts except
    ``MANIFEST_METADATA``. An assembled package's recipe counts whole, each part ref replaced by that
    part's visual key. From ``package.json`` only ``kind`` counts (it selects the showcase motion)."""
    files = _files(package, sidecar)
    manifest = json.loads(files.pop("manifest.json"))
    kind = json.loads(files.pop("package.json", b"{}")).get("kind")
    recipe = manifest.get("composition")
    raw_recipe = json.loads(files.pop(recipe)) if recipe else None
    fields = {k: v for k, v in manifest.items() if k not in MANIFEST_METADATA and v not in (None, {}, [])}
    named = b"\n".join([json.dumps(fields).encode(), json.dumps(raw_recipe).encode(),
                        *(data for path, data in files.items() if not LICENCE_FILE.search(path))])
    drawn = {path: sha256(data).hexdigest() for path, data in sorted(files.items())
             if not LICENCE_FILE.search(path) or path.encode() in named or path.rsplit("/", 1)[-1].encode() in named}
    document = {"kind": kind, "files": drawn, "manifest": fields,
                "composition": _recipe(raw_recipe, packages) if raw_recipe is not None else None}
    return sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _hub_published(api) -> set:
    """(id, version) of every package version in the Hub asset repos' indexes; their render paths are
    frozen. Only a 404 (no such repo or no index) publishes nothing; any other failure to read an index
    (gated, unauthorized, network) stops the export rather than risk writing into a frozen path."""
    from huggingface_hub.utils import (
        EntryNotFoundError,
        GatedRepoError,
        RepositoryNotFoundError,
    )

    found = set()
    for repo in REPOS.values():
        try:
            index = json.loads(Path(api.hf_hub_download(repo, "index.json", repo_type="dataset")).read_text(encoding="utf-8"))
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if (isinstance(exc, (RepositoryNotFoundError, EntryNotFoundError)) and not isinstance(exc, GatedRepoError)
                    and status == 404):
                continue
            raise SystemExit(f"export-docs: cannot read the {repo} index ({type(exc).__name__}, {status}); "
                             "stopping") from exc
        found |= {(pid, version) for pid, versions in index.get("packages", {}).items() for version in versions}
    return found


def _card(package, sidecar, packages, store, files):
    """One package's snapshot entry; adds the media it shows to ``files`` (docs path -> source)."""
    meta, pid = package.metadata, package.metadata["id"]
    published = sidecar is not None
    parts = [packages.get(_key(ref), (None,))[0] for ref in _part_refs(package, sidecar)]
    labels = set(license_labels(meta.get("licenses")))
    rows = [{"file": pattern, "license": label} for pattern, label in sorted((meta.get("licenses") or {}).items())]
    for part in parts:
        part_labels = license_labels(part.metadata.get("licenses")) if part else ()
        labels |= set(part_labels)
        rows.append({"part": f"{part.metadata['id']}@{part.metadata['version']}" if part else "missing part",
                     "license": ", ".join(part_labels)})
    tier = sidecar["tier"] if published else package_tier(labels)
    nc = any(package_tier(license_labels(p.metadata.get("licenses"))) == "nc" for p in [package, *filter(None, parts)])
    try:
        digest = _render_key(package, sidecar, packages)
    except (OSError, ValueError, KeyError) as exc:  # a broken package still gets a card, without renders
        _say(f"cannot hash {pid}: {type(exc).__name__}")
        digest = None
    try:
        visual = _visual_key(package, sidecar, packages)
    except (OSError, ValueError, KeyError) as exc:  # then uploaded media are never reused for it
        _say(f"cannot compute the visual key of {pid}: {type(exc).__name__}")
        visual = None
    roots = [*([package.path / "renders"] if published else []), *([store / digest] if store and digest else [])]
    media = {}
    for route, renderer in VIEWER.items():
        found = [outputs(render_dir(root, route), animated=True) for root in roots]
        hit = next((f for f in found if f["still"].is_file()), None)
        if hit is None:
            continue
        folder = Path(MEDIA, *pid.split("/"), meta["version"], class_key(renderer))
        entry = {"still": (folder / "still.webp").as_posix(), "motion": None, "render_key": digest,
                 "visual_key": visual, "note": renderer.note or _lighting_note(hit["still"].with_suffix(".json"))}
        files[entry["still"]] = hit["still"]
        if hit["motion"].is_file():
            entry["motion"] = (folder / "motion.webm").as_posix()
            files[entry["motion"]] = hit["motion"]
        media[class_key(renderer)] = entry
    annotations = _annotations(meta)
    title = _title(meta)
    short = [a for a in annotations if len(a) <= 48 and a.lower() != title.lower()]
    attribution, source = meta.get("attribution") or {}, None
    if attribution.get("url"):
        if (url := _source_url(attribution["url"])) is None:
            _say(f"source URL of {pid} is not a plain http(s) URL; left out")
        else:
            rev = str(attribution.get("rev") or "")
            source = {"url": url, "rev": rev[:8] if re.fullmatch(r"[0-9a-fA-F]{7,64}", rev) else ""}
    parity = {backend: {f: str(row[f]) for f in PARITY_FIELDS
                        if row.get(f) not in (None, "") and _public(str(row[f]), f"parity {f}", pid)}
              for backend, row in (meta.get("parity") or {}).items() if isinstance(row, dict)}
    return {
        "id": pid, "version": meta["version"], "kind": meta.get("kind", ""), "title": title,
        "subtitle": next((a for a in reversed(short) if title.lower() in a.lower()), short[-1] if short else ""),
        "annotations": annotations, "tier": tier, "nc": nc, "licenses": sorted(labels), "license_rows": rows,
        "license_complete": bool(license_labels(meta.get("licenses"))) and all(
            p is not None and license_labels(p.metadata.get("licenses")) for p in parts),
        "source": source, "attribution": _attribution(meta), "parity": parity, "published": published,
        "snippet": {"repo": REPOS[tier], "ref": f"{pid}@{_caret(meta['version'])}",
                    "local": None if published else f"local://{pid}@{meta['version']}"},
        "media": media, "visual_key": visual,
    }


def _blob_sha(data: bytes) -> str:
    from hashlib import sha1

    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _remote(api, repo):
    """(head commit or None, {path: (sha256 or None, git blob sha)}) of the renders dataset."""
    from huggingface_hub.utils import RepositoryNotFoundError

    try:
        head = api.repo_info(repo, repo_type="dataset").sha
    except RepositoryNotFoundError:
        return None, {}
    files = {item.path: ((item.lfs or {}).get("sha256"), item.blob_id)
             for item in api.list_repo_tree(repo, repo_type="dataset", recursive=True, expand=True, revision=head)
             if hasattr(item, "blob_id")}
    return head, files


def _same(remote, data: bytes) -> bool:
    sha, blob = remote
    return sha == sha256(data).hexdigest() if sha else blob == _blob_sha(data)


def _attribution(metadata) -> str:
    """The package's attribution text and every source URL it names, sanitized, on one table line."""
    attribution, urls = metadata.get("attribution") or {}, []

    def walk(value):
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and value.startswith(("https://", "http://")) and (url := _source_url(value)):
            urls.append(url)

    walk(attribution)
    text = attribution.get("text") if isinstance(attribution.get("text"), str) else ""
    text = " ".join(text.split()) if text and _public(text, "attribution text", metadata["id"]) else ""
    links = ", ".join(f"<{url}>" for url in dict.fromkeys(urls) if url not in text)
    if not text and not links and attribution.get("parts"):
        text = "Composed of the part packages listed in this table."
    return " ".join(filter(None, [text, f"Sources: {links}." if links else ""])).replace("|", "\\|")


def _readme(api, repo, head, cards) -> str:
    """renders/README: the previous rows (versions are immutable) plus this export's packages."""
    rows = {}
    if head is not None:
        try:
            text = Path(api.hf_hub_download(repo, "renders/README", repo_type="dataset", revision=head)).read_text(encoding="utf-8")
            rows = {tuple(line.split("|")[1:3]): line for line in text.splitlines() if line.startswith("| `")}
        except Exception:  # noqa: BLE001 -- a missing or unreadable README is rebuilt from this export
            rows = {}
    for card in cards:
        if card["media"]:
            tier = "NC" if card["tier"] == "nc" or card["nc"] else "public"
            line = (f"| `{card['id']}` | {card['version']} | {', '.join(card['licenses']) or 'none recorded'} | {tier} "
                    f"| {card['attribution']} |")
            rows[tuple(line.split("|")[1:3])] = line
    return README_HEAD + "\n".join(rows[key] for key in sorted(rows)) + "\n"


def _identity(visual_key, route) -> dict:
    """What makes two renders of one class interchangeable: the same drawn inputs, renderer epoch,
    showcase motion and studio HDRI."""
    return {"visual_key": visual_key, "renderer": route, "render_epoch": RENDERERS[route].render_epoch,
            "motion_version": MOTION_VERSION, "env": HDRI["sha256"][:12]}


def _record(entry, route) -> dict:
    return {**_identity(entry["visual_key"], route), "render_key": entry["render_key"],
            "motion": entry["motion"] is not None, "note": entry["note"]}


def _record_bytes(entry, route) -> bytes:
    return (json.dumps(_record(entry, route), indent=1, sort_keys=True) + "\n").encode()


def export_docs(store: Path | None, published_roots=(), docs: Path = DOCS, repo: str = RENDERS_REPO,
                dry_run: bool = False, exclude=(), hold=()) -> dict:
    """Upload the displayed media of each package's latest version to the renders dataset in one
    commit, then write the card snapshot with URLs pinned to that commit.

    Per class folder: identical bytes are reused; media whose ``render.json`` shows this package's
    visual key are kept even when this store has none or rendered other bytes (a metadata-only
    change); anything else is uploaded, replacing the folder unless the package version is
    published on the Hub, where the folder is frozen and the export stops."""
    from huggingface_hub import CommitOperationAdd, HfApi
    from unienv_sim_assets.ref import Version

    packages = _published(published_roots)
    for package in discover():
        packages.setdefault(_key(package.ref), (package, None))
    latest = {}
    for (pid, version), entry in packages.items():  # the latest version; published wins a tie
        if any(fnmatch(pid, pattern) for pattern in exclude):
            continue
        rank = (Version.parse(version).precedence, entry[1] is not None)
        if pid not in latest or rank > latest[pid][0]:
            latest[pid] = (rank, entry)
    files = {}
    cards = [_card(package, sidecar, packages, store, files)
             for _, (package, sidecar) in sorted(latest.values(), key=lambda item: item[1][0].metadata["id"])]
    for card in cards:  # held: listed, but no media uploaded or shown yet
        if any(fnmatch(card["id"], pattern) for pattern in hold):
            prefix = f"{MEDIA}/{card['id']}/"
            files = {path: source for path, source in files.items() if not path.startswith(prefix)}
            card["media"] = {}
    api = HfApi()
    head, remote = _remote(api, repo)
    frozen, records = _hub_published(api), {}

    def record_at(folder):  # the uploaded render.json of a class folder, or None
        path = f"{folder}/{RECORD}"
        if path in remote and path not in records:
            try:
                records[path] = json.loads(Path(api.hf_hub_download(repo, path, repo_type="dataset", revision=head))
                                           .read_text(encoding="utf-8"))
            except (OSError, ValueError):
                records[path] = None
        return records.get(path)

    held = {card["id"] for card in cards if any(fnmatch(card["id"], pattern) for pattern in hold)}
    routes = {class_key(renderer): route for route, renderer in VIEWER.items()}
    new, reused, kept, replaced, conflicts = {}, 0, [], [], []
    for card in (card for card in cards if card["id"] not in held):
        for key, route in routes.items():
            folder = f"{MEDIA}/{card['id']}/{card['version']}/{key}"
            entry = card["media"].get(key)
            ours = {path: files[path].read_bytes() for path in (entry or {}).values() if path in files}
            state = {path: "new" if path not in remote else "same" if _same(remote[path], data) else "differs"
                     for path, data in ours.items()}
            record = record_at(folder)
            writes = {}
            if entry and all(value == "same" for value in state.values()):  # these very bytes are uploaded
                reused += len(state)
                if record != _record(entry, route):
                    writes[f"{folder}/{RECORD}"] = _record_bytes(entry, route)
            elif record and card["visual_key"] and record == {**record, **_identity(card["visual_key"], route)}:
                # what is drawn did not change (metadata only): keep the uploaded media, update only the card
                card["media"][key] = {"still": f"{folder}/still.webp",
                                      "motion": f"{folder}/motion.webm" if record.get("motion") else None,
                                      **{k: record.get(k) for k in ("render_key", "visual_key", "note")}}
                kept.append(folder)
            elif entry:
                if any(value == "differs" for value in state.values()) or record is not None:
                    replaced.append(folder)
                writes = {path: ours[path] for path, value in state.items() if value != "same"}
                writes[f"{folder}/{RECORD}"] = _record_bytes(entry, route)
            if writes and (card["id"], card["version"]) in frozen:  # nothing, render.json included, enters it
                conflicts.append(folder)
            else:
                new.update(writes)
    if conflicts:
        raise SystemExit("export-docs: these package versions are published on the Hub, so their render paths are "
                         "frozen, and this export would write into them (bump the package version):\n  "
                         + "\n  ".join(conflicts))
    for path, text in (("README.md", CARD), ("renders/README", _readme(api, repo, head, cards))):
        if path not in remote or not _same(remote[path], text.encode()):
            new[path] = text.encode()
    summary = {"repo": repo, "parent": head, "packages": len(cards), "media": len(files), "reused": reused,
               "kept": kept, "replaced": replaced, "upload": sorted(new), "upload_mb": round(sum(map(len, new.values())) / 2**20, 2)}
    if dry_run:
        return summary
    if head is None:
        api.create_repo(repo, repo_type="dataset", private=False, exist_ok=True)
        head, _ = _remote(api, repo)
    sha = head
    if new:
        commit = api.create_commit(repo, [CommitOperationAdd(path, data) for path, data in sorted(new.items())],
                                   commit_message=f"Asset renders for {len(cards)} packages", repo_type="dataset",
                                   parent_commit=head)
        sha = commit.oid
    pin = lambda path: f"https://huggingface.co/datasets/{repo}/resolve/{sha}/{path}"
    for card in cards:
        for entry in card["media"].values():
            entry["still"] = pin(entry["still"])
            entry["motion"] = pin(entry["motion"]) if entry["motion"] else None
    classes = [{"key": class_key(r), "label": r.tab, "renderer": r.label, "route": route, "render_epoch": r.render_epoch}
               for route, r in VIEWER.items()]
    snapshot = {"schema": 1, "renders": {"repo": repo, "commit": sha}, "classes": classes, "packages": cards}
    (docs / SNAPSHOT).write_text(json.dumps(snapshot, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**summary, "commit": sha}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--renderer", choices=sorted(RENDERERS))
    parser.add_argument("--store", help=f"render store root (default: ${STORE_ENV})")
    parser.add_argument("--physics", help="override the world that hosts the camera")
    parser.add_argument("--ffmpeg", help="ffmpeg with libvpx-vp9 (default: from PATH)")
    parser.add_argument("--hdri", help=f"local copy of the pinned HDRI (default: ${HDRI_ENV})")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--ref", help="exact local ref of one staged package")
    what.add_argument("--all", action="store_true", help="every staged package, one subprocess each")
    what.add_argument("--plan", action="store_true", help="list missing outputs and exit")
    what.add_argument("--export-docs", action="store_true",
                      help=f"upload card media to {RENDERS_REPO} and write docs/asset-library/{SNAPSHOT}")
    parser.add_argument("--dry-run", action="store_true", help="with --export-docs: list the upload, write nothing")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                        help="with --export-docs: leave packages whose id matches out (repeatable)")
    parser.add_argument("--hold", action="append", default=[], metavar="GLOB",
                        help="with --export-docs: list matching packages without media for now (repeatable)")
    parser.add_argument("--published", help="A4 repos (dir://PATH, os.pathsep-separated; default: $UNIENV_SIM_ASSETS_PUBLISHED)")
    args = parser.parse_args(argv)
    store = store_root(args.store)
    if args.export_docs:
        value = args.published or os.environ.get("UNIENV_SIM_ASSETS_PUBLISHED", "")
        roots = [p for p in re.split(rf"{re.escape(os.pathsep)}(?!//)", value) if p]  # keeps dir://
        print(json.dumps(export_docs(store, roots, dry_run=args.dry_run, exclude=args.exclude, hold=args.hold), indent=1), flush=True)
        return 0
    if args.renderer is None:
        parser.error("--renderer is required to render or plan")
    if store is None:
        parser.error(f"set --store or ${STORE_ENV}")
    store.mkdir(parents=True, exist_ok=True)
    if args.plan:
        for ref, missing in plan(args.renderer, store):
            print(f"{ref:60s} {', '.join(missing) or 'complete'}")
        return 0
    if args.ref:
        print(json.dumps(render_one(args.ref, args.renderer, store, args.ffmpeg, args.physics, args.hdri)), flush=True)
        return 0
    status = 0
    for ref, missing in plan(args.renderer, store):
        if not missing:
            continue
        cmd = [sys.executable, __file__, "--renderer", args.renderer, "--store", str(store), "--ref", ref,
               *(["--ffmpeg", args.ffmpeg] if args.ffmpeg else []), *(["--physics", args.physics] if args.physics else []),
               *(["--hdri", args.hdri] if args.hdri else [])]
        rc = subprocess.run(cmd, check=False).returncode
        print(f"{ref} {args.renderer} exit={rc}", flush=True)
        status = status or rc
    return status


if __name__ == "__main__":
    sys.exit(main())
