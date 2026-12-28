"""Render asset-viewer previews into a render store that lives outside git (A8).

The store holds one still per (package content hash, renderer, render_epoch) and,
for assets with movable joints, one looping WebM per (content hash, renderer,
render_epoch, MOTION_VERSION)::

    <store>/<content hash>/<renderer>/epoch-<render_epoch>/env-<HDRI sha256[:12]>/still.webp
    .../motion-v<MOTION_VERSION>.webm
    .../<output>.json   (provenance: lighting, exposure, fallbacks, versions)

Rooms use ``env-layout``: the baked lighting and dome are part of the
pinned layout closure, not the object studio. Layouts have stills only,
without the Frame overlay (which requires a single asset's root frame).

An existing file is never regenerated or overwritten. Only bumping a renderer's
``render_epoch`` below (by hand, for a significant change to that renderer
integration) or ``MOTION_VERSION`` (when the showcase motion changes) produces new
files; a simulator or renderer library upgrade alone does not. A published
version (A4) keeps its renders beside its sidecar, in the layout below the
content hash: ``packages/<id>/<version>/renders/<renderer>/epoch-<N>/env-<sha>/``.
This script fills a local store for staged packages.

The docs never read a store: ``--export-docs`` uploads the displayed classes'
media of the latest published stable version of each package to the public dataset
``UniEnvOrg/unienv-sim-asset-renders`` (``renders/<id>/<version>/<class>/``),
reads those bytes back, then publishes the live, sharded catalogue under
``catalog/`` in a final commit. Its URLs pin the last verified media commit. The docs
build only static page shells. ``--dry-run`` lists both sets of operations.
Each class folder's ``render.json`` records the render key it shows:
the exact package digest (with its resolved external locks; for an assembled
package, also its parts' digests). An unpublished version whose digest changed is
re-rendered and its folder replaced; a version published on the Hub is add-only:
a class folder it does not have yet may be added (showing the published digest),
but a change to any existing file stops the export (except a re-render at a higher renderer epoch of
the published digest, or a one-time correction listed in ``CORRECTIONS``; any existing folder of a published
version examined by the export that shows another render key is reported as ``published_mismatch``;
use ``--audit-all-render-records`` to scan every published version), as does a Hub index that
cannot be read or is not a valid schema 1 index. Published packages come
from A4 repos (``--published dir://PATH`` or ``UNIENV_SIM_ASSETS_PUBLISHED``),
staged ones from ``UNIENV_SIM_ASSETS_LOCAL`` (with parity rows from their release stage sidecars,
``--stages`` or ``UNIENV_SIM_ASSETS_STAGES``, when package.json has none). A staged composite whose parts are
Hub refs pinned by digest is listed when those parts are staged with exactly those
digests; it renders once the resolver can load the parts (published, or in its store).

Run it in the renderer's own environment, with the asset packages on
``UNIENV_SIM_ASSETS_LOCAL`` and the store in ``UNIENV_SIM_ASSET_RENDERS`` (or
``--store``)::

    python scripts/render_asset_previews.py --renderer mujoco.filament --plan
    python scripts/render_asset_previews.py --renderer mujoco.filament --all
    python scripts/render_asset_previews.py --renderer mujoco.filament --ref local://objects/ycb/hammer@1.0.0
    python scripts/render_asset_previews.py --export-docs

``--all`` renders the missing assets in one renderer process, a fresh world per card (so the imports and
renderer start-up are paid once); after a failure, or with ``--one-process-per-card``, the assets still missing
are rendered one subprocess each. Each card's JSON line carries the process's ``rss_mb`` and ``peak_rss_mb``, so
memory growth over a long batch shows card by card. Videos need ``ffmpeg``
with libvpx-vp9 on ``PATH`` (or ``--ffmpeg``). The camera is framed from the
asset's visual geometry over its whole motion, so it is the same for every renderer.

Packages without geometry (``hdri``, ``texture``) take no simulator: the ``media.preview`` route stores their
own image as the card still, an HDRI as a tonemapped lat-long panorama and a texture as its swatch::

    python scripts/render_asset_previews.py --renderer media.preview --all

Outside layouts, renderers share a studio rig through ``SceneSpec.lighting``: the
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
import contextlib
import gc
from functools import lru_cache, wraps
from itertools import groupby
import json
import os
import posixpath
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from fnmatch import fnmatch
from hashlib import sha256
from itertools import chain
from pathlib import Path
from urllib.parse import urlsplit

from unienv_sim.assets import prepare_usd_import, render_realization
from unienv_sim.assets.manifest import license_labels, package_tier
from unienv_sim_assets.publish._render_corrections import (
    NATIVE_VISUAL_CORRECTIONS, NESTED_VISUAL_CORRECTIONS, TRANSMISSION_STILLS, nested_still, transmissive,
)


@dataclass(frozen=True)
class Renderer:
    label: str
    tab: str | None      # rendering class the viewer shows as a tab; None keeps a route off the cards
    physics: str         # world that hosts the camera; render-only routes pair with it
    render_epoch: int    # bump by hand only for a significant change to this integration
    note: str = ""       # lighting note for the tab when the studio rig does not apply


OVPHYSX_STILL = "ovphysx.ovrtx"
OVPHYSX_STILL_EPOCH = 2  # coordinated with publish.ovrtx; the epoch-1 pilot is not release evidence


RENDERERS = {
    # Epoch 5 decodes sRGB base maps before classic GL lighting.
    "mujoco.gl": Renderer("MuJoCo GL", "Raster · no PBR", "mujoco", 5,
                          "classic lighting: MuJoCo's legacy shading with approximate metal highlights, without the studio HDRI"),
    # Direct HDR image light with diffuse SH and prefiltered reflections.
    "mujoco.filament": Renderer("MuJoCo Filament", "Raster · PBR", "mujoco", 3),
    "isaaclab-newton.ovrtx": Renderer("OVRTX", "Ray-traced · PBR", "isaaclab-newton", 3),
    # Still-only fallback for the Newton tab, not a separate rendering class.
    OVPHYSX_STILL: Renderer("OVRTX (OvPhysX)", None, "ovphysx", OVPHYSX_STILL_EPOCH),
    # Not a renderer comparison: the package's G13 frame declarations drawn on its home pose.
    "g13.frame": Renderer("G13 frame sheet", "Frame", "mujoco", 2),
    # Rendered once, kept in stores, not shown: the cards compare one renderer per rendering class.
    "mjwarp.raytrace": Renderer("MJWarp ray tracer", None, "mjwarp", 1),
    "genesis.raster": Renderer("Genesis rasterizer", None, "genesis", 1),
    "blender.cycles": Renderer("Blender Cycles", None, "mujoco", 1),
    # No simulator: the package's own image (an HDRI as a tonemapped panorama, a texture as its swatch).
    "media.preview": Renderer("Package image", None, "none", 1),
    # One still per declared keyframe pose (assemblies: their effective keyframes, overrides applied), drawn by
    # KEYFRAME_RENDERER with the studio rig; shown as a pose selector on the card, not as a renderer tab.
    "mujoco.filament.keyframe": Renderer("MuJoCo Filament", None, "mujoco", 1),
}
#: A route's epoch for one kind, where a change redrew only that kind's cards: (route, kind) -> render_epoch.
KIND_EPOCHS = {("g13.frame", "eef"): 4, ("g13.frame", "arm"): 3,
               ("g13.frame", "assembled"): 3}  # adaptive contrast supersedes each previous Frame epoch


# Only these already-published camera closures need a Frame cache bust. New
# camera packages get overlays on their first render without an epoch bump.
OPTICAL_FRAME_KEYS = frozenset({
    "4dafd4052d65f693ffe1b89bd6d9747d22ea7140a4ad8c520791d534eac1b381",  # D405
    "e2c2611529cb7ff1eb45d72799f6ff64234d0a83398574383273bd760c7563bd",  # ZED Mini
    "89d3e79d1debcada6eee0c14c4edf6c6498a67b970cafc3edf6eec88e104832a",  # ZED 2
    "97f42e1f3df0633cbb6e30561619420f791110828f577b47cfcd94fb65695ca4",  # DROID
    "6fe4a0a8ea3752015489ff3dbc9d3e006de7581b11c23d9ec5d8014fc71a02ab",  # FR3 × ALOHA D405
})


# Only the three reviewed SimReady correction keys; generic importer behavior
# is not blanket clearance to replace render evidence for other packages.
USD_FACE_MATERIAL_KEYS = frozenset({
    "e47694b62ea1b9e5291b9fa65e8fa44f7e0f2e9d3e46ec1f2e23159dca2c6372",  # box_cube_a03
    "022d095821393e9fb8d86e4a671499545ed8aebc7cd9d4aace6df464ee460091",  # box_flat_a08
    "a5f9a86b2efce46eb1353c63a4a617a8f5216671b46f28debc14ef0f16c9095b",  # box_flat_white_b14
})


def _subset_proof(render_key, route):
    return ({"usd_face_materials": "portable-subsets-v1"}
            if route in ("mujoco.gl", "g13.frame") and render_key in USD_FACE_MATERIAL_KEYS else {})


def _subset_producer(asset, render_key, route):
    proof = _subset_proof(render_key, route)
    if proof:
        prepare_usd_import()
        from pxr import Tf, Usd
        from unienv_sim.assets._native_visual import Ineligible, _source_mesh

        ir = asset.ir
        provenance = ir.provenance
        message = f"{render_key}/{route}: expected subset-preserving portable USD input"
        split = [link for link in ir.links if len(link.visuals) > 1]
        if not provenance or provenance.importer != "usd" or not split:
            raise ValueError(message)
        # Use the same structural subset check as native visual alignment,
        # not the exact version of the importer that first preserved subsets.
        try:
            stage = Usd.Stage.Open(provenance.source_path)
            for link in split:
                _source_mesh(stage, link, ir)
        except (Ineligible, Tf.ErrorException) as exc:
            raise ValueError(f"{message}: {exc}") from exc
    return proof


def _matches_subset_proof(record, render_key, route):
    return all(record.get(k) == v for k, v in _subset_proof(render_key, route).items())


# Static raster epochs must skip the legacy motion epoch (old static + 1).
TEXTURE_TRANSFORM_EPOCH_STEP = {"mujoco.gl": 2, "mujoco.filament": 2, "g13.frame": 1}
_TEXTURE_PROOF = {"usd_texture_transform": "ordinary-v1"}


# Reserved static slots available only with an explicit, pinned list. No route default changes.
RERENDER_EPOCHS = {"mujoco.gl": 9, "mujoco.filament": 7}


@dataclass(frozen=True)
class RerenderList:
    pins: dict[str, tuple[str, str]]
    marker: dict[str, str]

    @classmethod
    def read(cls, path, reason):
        import csv
        import io
        from unienv_sim_assets.ref import Version

        if not reason or not reason.strip() or not _public(reason, "rerender reason", "catalogue"):
            raise ValueError("--rerender-list requires a public, nonempty --reason")
        data = Path(path).read_bytes()
        rows = csv.DictReader(io.StringIO(data.decode("utf-8")), delimiter="\t", strict=True)
        fields = rows.fieldnames or []
        if len(set(fields)) != len(fields) or not {"id", "version", "digest"} <= set(fields):
            raise ValueError("Expected TSV with id, version and digest columns")
        pins = {}
        for row in rows:
            pid, version, digest = row["id"], row["version"], row["digest"]
            if (None in row or None in row.values() or pid in pins or not re.fullmatch("sha256:[0-9a-f]{64}", digest)
                    or _key(f"local://{pid}@{version}") != (pid, version)):
                raise ValueError(f"Invalid or duplicate rerender pin: {pid}")
            Version.parse(version)
            pins[pid] = (version, digest[7:])
        if not pins:
            raise ValueError("Empty rerender list")
        return cls(pins, {"reason": reason, "list_sha256": sha256(data).hexdigest()})


def _importer(asset):
    source = getattr(asset.ir, "provenance", None)
    if source and source.importer and source.importer_version:
        return {"importer": source.importer, "importer_version": source.importer_version}
    return {}


def _provenance(record):
    fields = ("importer", "importer_version", "ovrtx_transmission")
    if "proof" in record.get("reused_from", {}):
        fields += ("reused_from",)
    return {k: record[k] for k in fields if k in record}


def _transformed_asset(asset, route):
    provenance = getattr(asset.ir, "provenance", None)
    # Only v32 keys had pre-fix renders. Reflected-joint v33 keys were new after the fix.
    return (route in TEXTURE_TRANSFORM_EPOCH_STEP and provenance is not None
            and provenance.importer == "usd" and provenance.importer_version == "32")


def _transformed_record(record, route):
    return (route in TEXTURE_TRANSFORM_EPOCH_STEP
            and (record or {}).get("usd_texture_transform") == _TEXTURE_PROOF["usd_texture_transform"])


def render_epoch(route: str, kind: str | None = None, *, render_key: str | None = None, transformed=False) -> int:
    if correction := nested_still(render_key, route):
        return correction["render_epoch"]
    if route == render_realization.ROUTE and render_key in NATIVE_VISUAL_CORRECTIONS:
        return render_realization.STILL_EPOCH
    epoch = KIND_EPOCHS.get((route, kind), RENDERERS[route].render_epoch)
    if transformed:
        epoch += TEXTURE_TRANSFORM_EPOCH_STEP.get(route, 0)
    return epoch + bool(_subset_proof(render_key, route)) + (route == "g13.frame" and render_key in OPTICAL_FRAME_KEYS)


#: The viewer's tabs, in order.
VIEWER = {name: renderer for name, renderer in RENDERERS.items() if renderer.tab}
FRAME = "g13.frame"
#: Kinds without geometry: their card shows the package's own image, from the PREVIEW route, not renders.
MEDIA_KINDS = frozenset({"hdri", "texture", "material"})
PREVIEW, PREVIEW_CLASS = "media.preview", "preview"
KEYFRAME, KEYFRAME_RENDERER, KEYFRAME_CLASS = "mujoco.filament.keyframe", "mujoco.filament", "keyframe-"
KEYFRAME_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
KEYFRAME_KINDS = frozenset({"arm", "eef", "assembled"})
PANORAMA = (640, 320)   # an HDRI's lat-long thumbnail
SWATCH = 512            # a texture swatch's longer side
PREVIEW_KEY = .18       # an HDRI preview's exposure maps its log-average luminance to this (Reinhard's key)
MOTION_VERSION = 1   # historical store/video identity, retained for remote compatibility
SIMULATED_MOTION_VERSION = 2
SIMULATED_MOTION_EPOCH = 2  # minimum; animated classes always advance from their prior epoch


def _simulated_epoch(route, kind, *, render_key=None, transformed=False):
    return max(render_epoch(route, kind, render_key=render_key, transformed=transformed) + 1, SIMULATED_MOTION_EPOCH)


RESOLUTION = (640, 480)
FPS, DURATION_S = 24, 3.6
#: libvpx-vp9 speed settings (quality is set by -crf): preset 4 with 8 threads encodes a showcase clip about 2.3x
#: faster than libvpx's default preset 0, at SSIM -0.0007; clips grow 2-9% (OVRTX, GL) to about 40% (Filament).
VP9_SPEED = ("-row-mt", "1", "-threads", "8", "-cpu-used", "4")
#: Muxer flags for byte-reproducible clips: without them each run writes a fresh WebM segment UID, so re-rendering
#: the same frames gives different bytes (and a different sha256 on the Hub). The encoded frames are unchanged.
WEBM_BITEXACT = ("-fflags", "+bitexact")
#: Routes rendered with TorchScript off (PYTORCH_JIT=0): Isaac Lab's import compiles torch.jit.script functions
#: (about 10 s per process) that a preview render never needs compiled; the outputs are unchanged.
NO_TORCH_JIT = frozenset({"isaaclab-newton.ovrtx", OVPHYSX_STILL})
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
    path: Path | None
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


def _find(ref: str) -> Package:
    """The staged package ``ref`` names, without scanning the library. The resolver selects it and every part its
    recipe names (its root order, each ``<root>/<id>`` contained in its root after symlinks), and that selection is
    what is screened by ``discover``'s rules (licence tier, denylist, parts): the trees that will be rendered. A
    local package must also lie in one of ``discover``'s roots (``UNIENV_SIM_ASSETS_LOCAL``)."""
    from unienv_sim_assets import (
        GatedAccessRequired,
        IntegrityError,
        PackageNotFound,
        resolve,
    )
    from unienv_sim_assets.ref import parse_ref

    roots = [Path(r).expanduser().resolve() for r in os.environ.get("UNIENV_SIM_ASSETS_LOCAL", "").split(os.pathsep)
             if r]
    found = {}

    def refuse(why):
        raise SystemExit(f"{ref}: not a listable staged package ({why})")

    def add(text):  # keyed by the ref as written, so _listable's part lookup finds the resolved tree
        if text in found:
            return
        try:
            resolved = resolve(text, offline=True)
        except (PackageNotFound, IntegrityError, GatedAccessRequired, PermissionError) as exc:
            refuse(f"{text}: {exc}")
        path = Path(resolved.path).resolve()
        if parse_ref(text).local and not any(path.is_relative_to(root) for root in roots):
            refuse(f"{text} resolves to {path}, outside UNIENV_SIM_ASSETS_LOCAL")
        if not (path / "package.json").is_file():
            refuse(f"{text}: {path} has no package.json")
        found[text] = package = Package(text, path, json.loads((path / "package.json").read_text(encoding="utf-8")))
        for part in part_refs(package):
            add(part)

    add(ref)
    if not _listable(found[ref], found):
        refuse("local-only licence, a denylisted file, or a part that is not listable")
    return found[ref]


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
    parts = [_staged_part(ref, found) for ref in part_refs(package)]
    return all(part is not None and _listable(part, found, (*seen, package.ref)) for part in parts)


def _staged_part(ref, found):
    """The staged package a part ref names: a local ref itself, or for a Hub ref pinned by digest (a
    composite staged for release), the staged package of that id and version with exactly that digest."""
    from unienv_sim_assets import resolve
    from unienv_sim_assets.ref import parse_ref

    if ref in found:
        return found[ref]
    parsed = parse_ref(ref)
    local = found.get(f"local://{parsed.id}@{(parsed.spec or '').removeprefix('=')}")
    if local is None or not parsed.digest:
        return None
    return local if resolve(local.ref, offline=True).digest == parsed.digest else None


def part_refs(package: Package) -> list[str]:
    """Exact part refs named by a composition or layout recipe."""
    if package.metadata.get("kind") == "layout" or _key(package.ref)[0].startswith("layouts/"):
        from unienv_sim_assets.layout import read_layout

        return list(read_layout(package.path / "layout.json", pinned=True).parts.values())
    manifest = json.loads((package.path / "manifest.json").read_text(encoding="utf-8"))
    if "alias" in manifest:
        return [manifest["alias"]["of"]]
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
    parts = part_refs(Package(ref, package.path, {}))
    if (parts and not package.id.startswith("layouts/")
            and "alias" in json.loads((package.path / "manifest.json").read_bytes())):
        return content_hash(parts[0])
    return combine(digest, map(content_hash, parts))


def combine(digest: str, part_hashes) -> str:
    """The render key of a package from its own digest and its parts' render keys."""
    parts = sorted(part_hashes)
    return sha256(json.dumps([digest, *parts]).encode()).hexdigest() if parts else digest


def store_root(store=None) -> Path | None:
    value = store or os.environ.get(STORE_ENV)
    return Path(value).expanduser() if value else None


def _render_environment(kind):
    return "layout" if kind == "layout" else HDRI["sha256"][:12]


def render_dir(root: Path, renderer: str, kind: str | None = None, *, epoch=None, render_key=None) -> Path:
    """Below ``<store>/<content hash>`` or a published version's ``renders/``."""
    effective = epoch or render_epoch(renderer, kind, render_key=render_key or root.name)
    env = _render_environment(kind)
    return root / renderer / f"epoch-{effective}" / f"env-{env}"


def hdri_path(value=None) -> Path:
    """The local copy of the pinned HDRI, verified against its SHA-256."""
    value = value or os.environ.get(HDRI_ENV)
    if not value:
        raise SystemExit(f"Download {HDRI['url']} and pass --hdri or set ${HDRI_ENV}")
    path = Path(value).expanduser()
    if sha256(path.read_bytes()).hexdigest() != HDRI["sha256"]:
        raise SystemExit(f"{path} does not match the pinned {HDRI['name']} SHA-256")
    return path


def outputs(folder: Path, animated: bool, *, motion_version=MOTION_VERSION) -> dict[str, Path]:
    files = {"still": folder / "still.webp"}
    if animated:
        files["motion"] = folder / f"motion-v{motion_version}.webm"
    return files


def _committed(media: Path) -> bool:
    """A store output exists once its provenance record (``<output>.json``) does: ``_commit`` writes it last."""
    return media.is_file() and media.with_suffix(".json").is_file()


def _aligned_still(still, digest, *, expected=None, hashes=None):
    # Metadata is the final commit; a portable/legacy record does not count at this path.
    metadata = json.loads(still.with_suffix(".json").read_bytes())
    return render_realization.validate(metadata, digest, source=expected, hashes=hashes)


def _native_still_source(asset, digest, route, animated, physics):
    if route != render_realization.ROUTE:
        return None
    proof = (render_realization.expected(asset)
             if not animated and physics == render_realization.PHYSICS else None)
    if proof is None and digest in NATIVE_VISUAL_CORRECTIONS:
        raise ValueError(f"{digest}: historical still is held; exact native alignment on loaded Newton is required")
    return proof


def _layout_proof(record):
    lighting = record.get("lighting")
    return (record.get("frames") == 1 and record.get("motion_version") == MOTION_VERSION
            and isinstance(lighting, dict) and "baked" in lighting)


def _ready_render(media, ready, key, route, epoch, kind=None):
    if not ready(media):
        return False
    glass = route in TRANSMISSION_STILLS and epoch == TRANSMISSION_STILLS[route]["render_epoch"]
    correction = TRANSMISSION_STILLS[route] if glass else nested_still(key, route)
    if correction and epoch <= correction["render_epoch"]:
        # A paired still or a legacy clip is not evidence of this static fix.
        from unienv_sim_assets.publish.ovrtx import _check_still

        if epoch != correction["render_epoch"] or media.name != "still.webp":
            return False
        try:
            _check_still(media, media.with_suffix(".json"), key, expected_route=route, expected_transmission=glass)
        except (OSError, ValueError, TypeError, AttributeError):
            return False
        return True
    # Epoch 5 also held simulated GL clips before the sRGB fix. Never reuse
    # their paired still as a static render, even when its epoch matches.
    static_gl = route == "mujoco.gl" and epoch == render_epoch(route, kind, render_key=key)
    transformed = (route in TEXTURE_TRANSFORM_EPOCH_STEP and kind != "layout"
                   and epoch >= render_epoch(route, kind, render_key=key, transformed=True))
    if not transformed and not static_gl and kind != "layout" and not _subset_proof(key, route):
        return True
    try:
        record = json.loads(media.with_suffix(".json").read_bytes())
        if transformed:
            if not _transformed_record(record, route):
                return False
            if route != FRAME:
                static = render_epoch(route, kind, render_key=key, transformed=True)
                version = MOTION_VERSION if epoch == static else SIMULATED_MOTION_VERSION
                if record.get("motion_version") != version:
                    return False
        if static_gl and record.get("motion_version") != MOTION_VERSION:
            return False
        if kind == "layout" and not _layout_proof(record):
            return False
        return ((record.get("content_hash"), record.get("renderer"), record.get("render_epoch")) == (key, route, epoch)
                and _matches_subset_proof(record, key, route))
    except (OSError, ValueError, AttributeError):
        return False


def _needs_current_render(media, key, route, epoch, kind=None):
    if not _committed(media):
        return True
    if not _ready_render(media, _committed, key, route, epoch, kind):
        raise ValueError(f"{key}/{route}: conflicting receipt at epoch {epoch}; use a clean store")
    return False


@contextlib.contextmanager
def _key_lock(final: Path):
    """An exclusive lock on one output key across processes (a ``.<name>.lock`` file next to it, kept)."""
    try:
        import fcntl  # POSIX; renders run on Linux
    except ImportError:
        yield
        return
    with open(final.with_name(f".{final.name}.lock"), "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _commit(media: Path, record: Path, final: Path) -> bool:
    """Expose one finished output (media and record, both complete in scratch): the media, then its record as the
    commit marker, under the key's lock. A committed output is never replaced. What an interrupted commit left is:
    its record goes first, so a record only ever sits next to the media it was written for."""
    final.parent.mkdir(parents=True, exist_ok=True)
    with _key_lock(final):
        if _committed(final):  # checked under the lock: another writer may have committed this key meanwhile
            return False
        final.with_suffix(".json").unlink(missing_ok=True)
        os.replace(media, final)
        os.replace(record, final.with_suffix(".json"))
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
    from unienv_sim_collection.embodiments._profiles import EEFS, arm_profiles

    if embodiment is not None:
        arms = [arm.joints for arm in embodiment.arms.values()]
        eefs = list(embodiment.eefs.values())
    else:
        identity = package.metadata["id"].rsplit("/", 1)[-1]
        arms = [arm.joints for arm in arm_profiles(identity)]
        eefs = [EEFS[identity]] if identity in EEFS else []
    groups = [("arm", joints) for joints in arms]
    groups += [("gripper", eef.gripper) if eef.gripper else ("hand", eef.hand.joints) for eef in eefs]
    if not groups:  # articulated objects: every scalar joint goes open -> closed -> open
        joints = tuple(j.name for j in ir.movable_joints if j.type in ("revolute", "prismatic"))
        groups = [("object", joints)] if joints else []
    return groups


def _motion_keys(ir, package, embodiment):
    """Authored home and showcase commands; no interpolated poses are rendered."""
    import numpy as np
    from unienv_sim.state import joint_slices

    slices = joint_slices(ir)
    joints = {j.name: j for j in ir.movable_joints}
    home = np.zeros(sum(n for _, n, _, _ in slices.values()))
    for name, (offset, width, _, _) in slices.items():
        if width == 1:
            home[offset] = joints[name].default_position
        elif width in (4, 7):
            home[offset + width - 4] = 1.
    keyframe = ir.keyframes.get("home") or ir.keyframes.get(ir.default_keyframe or "", {})
    for name, value in keyframe.items():
        if name in slices and slices[name][1] == 1:
            home[slices[name][0]] = value

    def limits(name):
        lim = joints[name].limits
        lo, hi = (lim.lower, lim.upper) if lim is not None else (None, None)
        return (-np.pi if lo is None else lo), (np.pi if hi is None else hi)

    def h(name):
        return home[slices[name][0]]

    keys = []
    drives = {a.joint for a in ir.actuators}
    followers = {c.follower for c in ir.couplings}
    for group, (kind, spec) in enumerate(_groups(ir, package, embodiment), 1):
        names = spec.joints if kind == "gripper" else spec
        names = [n for n in names if n in slices and slices[n][1] == 1 and (n not in followers or n in drives)]
        if not names:
            continue
        label = f"{kind} {group}"

        def key(label_suffix, values):
            q = home.copy()
            for name, value in values.items():
                q[slices[name][0]] = np.clip(value, *limits(name))
            keys.append((f"{label} {label_suffix}", q, tuple(names)))

        if kind == "arm":
            for label_suffix, limit in (("sweep +", 1), ("sweep −", 0)):
                key(label_suffix, {n: h(n) + ARM_SWEEP * (limits(n)[limit] - h(n)) for n in names})
        elif kind == "gripper":
            at = {u: {n: m * u + b for n, m, b in zip(spec.joints, spec.scale, spec.offset) if n in names}
                  for u in (spec.open, spec.close)}
            if any(not np.isclose(np.clip(at[spec.open][n], *limits(n)), h(n)) for n in names):
                key("open", at[spec.open])
            key("close", at[spec.close])
            key("reopen", at[spec.open])
        else:
            def toward(n):
                lo, hi = limits(n)
                far = hi if abs(hi - h(n)) >= abs(lo - h(n)) else lo
                return h(n) + (.6 if kind == "hand" else 1.) * (far - h(n))

            key("flex" if kind == "hand" else "far limit", {n: toward(n) for n in names})
        if not np.array_equal(keys[-1][1], home):
            key("return home", {})
    return home, keys


def motion(asset, package, embodiment):
    """Return recorded qpos at video cadence, and measured showcase diagnostics."""
    from _showcase_motion import simulate

    home, keys = _motion_keys(asset.ir, package, embodiment)
    if not keys:
        return home[None], {}
    passive_object = package.metadata.get("kind") not in KEYFRAME_KINDS | {"mount"}
    return simulate(asset, home, keys, FPS, DURATION_S, passive_object=passive_object)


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
def studio(hdri: Path, *, gl_bounds=None):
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
    key_position = (0., 0., 0.)
    if gl_bounds is not None:
        # A directional light's position does not change its lighting, but classic MuJoCo
        # uses it as the origin of the shadow camera. Start upstream of the whole swept
        # asset; a key at the object origin clips the half behind its near plane.
        lo, hi = gl_bounds
        key_position = tuple((lo + hi) / 2 + max(np.linalg.norm(hi - lo), 1.) * np.array((x, y, z)))
        values["key_position"] = key_position
    key = DistantLight("key", pose=Pose(key_position, tuple(quat / np.linalg.norm(quat))),
                       illuminance=values["key_illuminance_lux"], angle=KEY_ANGLE_DEG)
    hdri_rig = Lighting(background=Background(color=BACKGROUND, intensity=saturation),
                        dome=DomeLight(texture=str(hdri), intensity=values["dome_intensity"], visible=False),
                        lights=(key,), exposure_ev100=EXPOSURE_EV100)
    uniform = Lighting(background=None, dome=DomeLight(color=BACKGROUND, intensity=saturation, visible=True),
                       lights=(key,), exposure_ev100=EXPOSURE_EV100)
    return Alternatives(Alternative(100, hdri_rig, "studio"), Alternative(50, uniform, "uniform-sky")), values


def _studio_floor(renderer=None):
    from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, Plane, VisualGeom

    # The 40 m box inflates mjModel.stat.extent and thus the directional shadow
    # map's width, leaving only blocky shadow texels for a small subject. A native
    # infinite plane covers the view without adding finite bounds to that extent.
    geometry = Plane() if renderer == "mujoco.gl" else Box((40., 40., .02))
    albedo = (*(FLOOR_ALBEDO * c / max(BACKGROUND) for c in BACKGROUND), 1.)
    return AssetIR("floor", "base", (Link("base", visuals=(VisualGeom(
        "floor", geometry, material=PBRMaterial(base_color=albedo, roughness=1., metallic=0.)),)),))


def _standing_rotation(package):
    """Use the authored standing rotation from the resolved, digest-bound package metadata."""
    import numpy as np
    from unienv_sim.assets._kinematics import rotation

    name = "legacy_standing_quaternion_wxyz"
    meta = package.metadata.get("metadata", {})
    if name not in meta:
        return None
    value = meta[name]
    if (not isinstance(value, list) or len(value) != 4 or any(type(v) not in (int, float) for v in value)
            or not np.isfinite(value).all() or not np.isclose(np.linalg.norm(value), 1., atol=1e-8, rtol=0.)):
        raise ValueError(f"{package.ref}: expected a unit wxyz quaternion in {name}")
    up = package.metadata.get("frame", {}).get("up")
    axes = {axis: np.eye(3)[i] * sign for i, letter in enumerate("xyz")
            for sign, axis in ((1, "+" + letter), (-1, "-" + letter))}
    if up not in axes or not np.allclose(rotation(value) @ axes[up], (0., 0., 1.), atol=1e-8, rtol=0.):
        raise ValueError(f"{package.ref}: {name} does not rotate the declared up axis to +Z")
    return tuple(value)


def _scene(asset, embodiment, camera_pose, intrinsics, lift, renderer, lighting, *, standing=None):
    from unienv_sim import Asset, CameraSpec, ObjectSpec, Pose, RobotSpec, SceneSpec
    from unienv_sim.scene.spec import PhysicsSpec

    base = Pose((0., 0., lift), standing) if standing is not None else Pose((0., 0., lift))
    if embodiment is not None:
        subject = embodiment.robot_spec(base_pose=base)
        robots, objects = [subject], []
    elif asset.ir.movable_joints:
        robots, objects = [RobotSpec("asset", asset, base_pose=base)], []
    else:
        robots, objects = [], [ObjectSpec("asset", asset, pose=base, fixed=True)]
    # A matte floor in the background's grey, visual only, to catch the contact shadow.
    floor_z = 0. if renderer == "mujoco.gl" else -.01  # both contact surfaces are at z=0
    objects.append(ObjectSpec("floor", Asset(_studio_floor(renderer)), pose=Pose((0., 0., floor_z)), fixed=True))
    camera = CameraSpec("preview", resolution=RESOLUTION, intrinsics=intrinsics, pose=camera_pose,
                        outputs={"rgb": renderer}, near=.01, far=100.)
    return SceneSpec(.02, robots=robots, objects=objects, cameras=[camera], lighting=lighting,
                     physics=PhysicsSpec(gravity=(0., 0., 0.)))


def _refuse_blank(frames, todo, renderer: str, device) -> None:
    """Refuse to commit a still, or a motion, whose frames are all one value: a renderer that draws nothing (e.g.
    OVRTX on a GPU it cannot use) still returns frames, and a blank output would otherwise be committed as done."""
    import numpy as np

    blank = [key for key, part in (("still", frames[:1]), ("motion", frames)) if key in todo
             and np.all(np.stack(part) == part[0].flat[0])]
    if blank:
        raise RuntimeError(f"{renderer}: {' and '.join(blank)} rendered as one value ({frames[0].flat[0]}) on device "
                           f"{device} (CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES', 'unset')}); "
                           "not committed")


def _encode_motion(ffmpeg: str | None, frames, out: Path) -> None:
    """Encode RGB frames (H x W x 3 uint8, RESOLUTION) as the showcase VP9 WebM; same frames give the same bytes."""
    subprocess.run([ffmpeg or shutil.which("ffmpeg") or "ffmpeg", "-loglevel", "error", "-y",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{RESOLUTION[0]}x{RESOLUTION[1]}",
                    "-r", str(FPS), "-i", "-", "-an", "-c:v", "libvpx-vp9", "-crf", "35", "-b:v", "0",
                    *VP9_SPEED, "-pix_fmt", "yuv420p", *WEBM_BITEXACT, str(out)],
                   input=b"".join(f.tobytes() for f in frames), check=True)


def _loaded_trajectory(trajectory, authored, loaded):
    """Pack showcase poses against the loaded world, which can weld a scene base."""
    from unienv_sim.state import joint_slices

    source, runtime = joint_slices(authored), joint_slices(loaded)
    missing = source.keys() - runtime.keys()
    if missing - {authored.scene_base} or runtime.keys() - source.keys():
        raise ValueError("Loaded showcase joint names differ from the authored asset")
    columns = []
    for name, (_, width, _, _) in runtime.items():
        start, authored_width, _, _ = source[name]
        if width != authored_width:
            raise ValueError(f"Loaded showcase joint width differs for {name!r}")
        columns.extend(range(start, start + width))
    return trajectory[:, columns]


def _layout_camera(scene, shell):
    """Bounds in room coordinates, before any backend settles the loaded actors."""
    import numpy as np
    from unienv_sim.assets._kinematics import rotation
    from unienv_sim.scene import RobotSpec
    from unienv_sim.state.layout import joint_reference_position
    from unienv_sim_assets.layout import ProceduralShell, layout_review_camera

    floors, subjects, doors, decor = [], [], [], []
    for spec in (*scene.objects, *scene.robots):
        if spec.name == shell.name and isinstance(shell, ProceduralShell):
            # Only the room floor, not its dark hall beyond the doorway.
            half = np.asarray(shell.size[:2]) / 2
            floors.append((-half, half))
            continue
        ir = spec.asset.ir
        pose = spec.base_pose if isinstance(spec, RobotSpec) else spec.pose
        initial = getattr(spec, "initial_joint_positions", {})
        q = [initial.get(j.name, joint_reference_position(j)) for j in ir.movable_joints]
        trajectory = np.hstack(q)[None] if q else np.empty((1, 0))
        points = _points(ir, trajectory) @ rotation(pose.quat).T + pose.position
        lo, hi = points.min(0), points.max(0)
        if spec.name == shell.name:
            floors.append((lo[:2], hi[:2]))
        elif re.fullmatch(r"door(?:_\d+)?", spec.name):
            doors.append((lo, hi))
        elif re.fullmatch(r"(?:wall_art|rug|ceiling_light|wall_light)(?:_\d+)?", spec.name):
            decor.append((lo, hi))
        else:
            subjects.append((lo, hi))
    return layout_review_camera(floors, subjects, doors=doors, decor=decor, resolution=RESOLUTION)


def _render_layout(package, renderer, store, physics):
    """Replay the pinned layout, including its authored joints, lights, exposure and dome."""
    import numpy as np
    from PIL import Image
    from unienv_sim import SceneSpec, make_world
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_assets import resolve
    from unienv_sim_assets.layout import read_layout
    from unienv_sim_collection.scenes import build_room

    # Pass an exact pin to build_room even when the CLI received a selector.
    ref = resolve(package.ref, offline=True).ref
    digest = content_hash(ref)
    physics = physics or RENDERERS[renderer].physics
    if physics != RENDERERS[renderer].physics:
        raise ValueError(f"Layout route {renderer} requires {RENDERERS[renderer].physics} physics")
    target = render_dir(store / digest, renderer, "layout") / "still.webp"
    epoch = render_epoch(renderer, "layout", render_key=digest)
    if not _needs_current_render(target, digest, renderer, epoch, "layout"):
        return {"ref": ref, "renderer": renderer, "skipped": ["still"]}
    started = time.time()
    layout = read_layout(package.path / "layout.json", pinned=True)
    world = make_world(SceneSpec(.01), physics=physics, renderer=renderer.split(".")[1], seed=1,
                       device="cuda" if renderer == "isaaclab-newton.ovrtx" else "cpu")
    try:
        build_room(world, ref)
        camera = _layout_camera(world.scene.snapshot(), layout.shell)
        world.scene.add_camera(camera)
        initialize(world, seed=1)
        if renderer == "mujoco.gl":
            for _ in range(10):
                world.step()
        data = world.render_pipeline.render([camera.name])[camera.name]
        frame = np.ascontiguousarray(host(data["rgb"])[0, ..., :3], dtype=np.uint8)
        metadata = world.render_pipeline.output_metadata(camera.name, "rgb")
        if metadata.get("renderer") != renderer or world.backend_name != physics:
            raise RuntimeError(f"Layout did not realize the requested {renderer} route")
        _refuse_blank([frame], {"still"}, renderer, world.device)
        lighting = {"selection": metadata.get("lighting"), "baked": getattr(layout, "lighting", None),
                    "fallbacks": [f for f in metadata.get("fallbacks", []) if "lighting." in json.dumps(f, default=str)]}
    finally:
        world.close()
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        still = Path(scratch) / "still.webp"
        Image.fromarray(frame).save(still, quality=90, method=6)
        record = {"ref": ref, "content_hash": digest, "renderer": renderer, "render_epoch": epoch,
                  "physics": physics, "physics_realized": True, "render_mode": "loaded", "frames": 1,
                  "motion_version": MOTION_VERSION, "resolution": RESOLUTION, "lighting": lighting,
                  "camera": {"pose": [*camera.pose.position, *camera.pose.quat], "fx": camera.intrinsics.fx},
                  "seconds": round(time.time() - started, 1), "versions": _versions(renderer),
                  "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        receipt = still.with_suffix(".json")
        receipt.write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
        written = ["still"] if _commit(still, receipt, target) else []
    return {"ref": ref, "renderer": renderer, "written": written, "sizes": {"still": target.stat().st_size}, "frames": 1}


def render_one(ref: str, renderer: str, store: Path, ffmpeg: str | None, physics: str | None = None,
               hdri: str | None = None, *, still_only: bool = False, rerender=None) -> dict:
    """Render one asset with one renderer, writing only outputs not committed yet, all or none of them."""
    import numpy as np
    from PIL import Image
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import host, initialize

    if rerender and (renderer not in RERENDER_EPOCHS or not still_only or physics or hdri):
        raise ValueError("Listed rerenders require default GL or Filament stills")
    if renderer == OVPHYSX_STILL and (not still_only or physics not in (None, "ovphysx")):
        raise ValueError(f"{OVPHYSX_STILL} requires --still-only and OvPhysX physics")
    if renderer == PREVIEW:
        return render_media(ref, store)
    if renderer == FRAME:
        return render_frame(ref, store)
    if renderer == KEYFRAME:
        return render_keyframes(ref, store, physics, hdri)
    package = _find(ref)
    if rerender:
        pid, version = _key(package.ref)
        if (rerender.pins.get(pid) != (version, _own_digest(package, None)) or package.metadata.get("kind") == "layout"
                or not _applies(package, renderer)):
            raise ValueError(f"Invalid rerender pin: {ref}")
    if not _applies(package, renderer):
        return {"ref": ref, "renderer": renderer, "not_applicable": package.metadata.get("kind")}
    if package.metadata.get("kind") == "layout":
        return _render_layout(package, renderer, store, physics)
    digest = content_hash(ref)
    asset, embodiment = _load(package)
    home, keys = _motion_keys(asset.ir, package, embodiment)
    # Still, motion and aligned visual evidence have disjoint cache identities.
    animated = bool(keys) and not still_only
    kind = package.metadata.get("kind")
    physics = physics or RENDERERS[renderer].physics
    expected = _native_still_source(asset, digest, renderer, animated, physics)
    correction = {} if animated else nested_still(digest, renderer)
    if not animated and renderer in TRANSMISSION_STILLS and transmissive(asset):
        correction.update(TRANSMISSION_STILLS[renderer])
    if correction and (physics != RENDERERS[renderer].physics or expected is not None):
        raise ValueError("OVRTX still correction requires the original loaded renderer/physics pair")
    transformed = _transformed_asset(asset, renderer)
    epoch = (_simulated_epoch(renderer, kind, render_key=digest, transformed=transformed) if animated else
             render_realization.STILL_EPOCH if expected is not None else
             correction["render_epoch"] if correction else
             render_epoch(renderer, kind, render_key=digest, transformed=transformed))
    if rerender:
        if not _importer(asset):
            raise ValueError(f"Missing importer provenance for {ref}")
        epoch = RERENDER_EPOCHS[renderer]
    subset_proof = _subset_producer(asset, digest, renderer)
    animation_version = SIMULATED_MOTION_VERSION if animated else MOTION_VERSION
    folder = render_dir(store / digest, renderer, kind, epoch=epoch)
    files = outputs(folder, animated=animated, motion_version=animation_version)
    if rerender and _committed(files["still"]):
        receipt = json.loads(files["still"].with_suffix(".json").read_bytes())
        expected_fields = {"ref": ref, "content_hash": digest, "renderer": renderer, "render_epoch": epoch,
                           "motion_version": MOTION_VERSION, "frames": 1, "rerender": rerender.marker, **_importer(asset)}
        if any(receipt.get(k) != v for k, v in expected_fields.items()):
            raise ValueError(f"Wrong cached rerender provenance for {ref}")
        return {"ref": ref, "renderer": renderer, "skipped": ["still"]}
    todo = {k: v for k, v in files.items() if _needs_current_render(v, digest, renderer, epoch)}
    if not todo:
        if expected is not None:
            _aligned_still(files["still"], digest, expected=expected)
        return {"ref": ref, "renderer": renderer, "skipped": sorted(files)}
    started = time.time()
    trajectory, showcase = motion(asset, package, embodiment) if animated else (home[None], {})
    points = _points(asset.ir, trajectory)
    still_points = _points(asset.ir, trajectory[:1])
    standing = _standing_rotation(package) if renderer == OVPHYSX_STILL else None
    if standing is not None:
        from unienv_sim.assets._kinematics import rotation

        basis = rotation(standing).T
        points, still_points = points @ basis, still_points @ basis
    pose, intrinsics, lift, distance = framing(points, still_points)
    floor_offset = np.array((0., 0., lift))
    gl_bounds = (points.min(0) + floor_offset, points.max(0) + floor_offset) if renderer == "mujoco.gl" else None
    lighting, studio_values = studio(hdri_path(hdri), gl_bounds=gl_bounds)
    visual = {}
    refusal = None
    if still_only and renderer == "isaaclab-newton.ovrtx" and physics == "isaaclab-newton":
        from _visual_ovrtx import contact_pair_refusal, pid_refusal

        refusal = pid_refusal(asset) or contact_pair_refusal(asset, digest)
    if refusal and correction:
        raise RuntimeError("A detached fallback cannot prove the OVRTX still correction")
    if refusal and expected is not None:
        raise RuntimeError("A detached fallback cannot provide native aligned evidence")
    if refusal:
        from _visual_ovrtx import capture
        from unienv_sim.state import joint_slices

        keyframe = "home" if "home" in asset.ir.keyframes else asset.ir.default_keyframe
        positions = {name: tuple(home[start:start+width]) for name, (start, width, _, _) in joint_slices(asset.ir).items()}
        with tempfile.TemporaryDirectory(dir=store) as usd_dir:
            frame, meta_lighting = capture(usd_dir, asset.ir, _studio_floor(), positions, pose,
                                           intrinsics, lift, RESOLUTION, lighting, renderer)
        frames, device = [frame], "OVRTX SDK"
        visual = {"render_mode": "visual-only", "physics_realized": False, "drive_realization": "none",
                  "keyframe": keyframe, "loaded_route_refusal": refusal}
    else:
        placement = {"standing": standing} if standing is not None else {}
        scene = _scene(asset, embodiment, pose, intrinsics, lift, renderer, lighting, **placement)
        world = make_world(scene, physics=physics, seed=0)
        try:
            initialize(world)
            entity = "asset"
            frames = []
            wanted = range(len(trajectory)) if "motion" in todo else range(1)
            if trajectory.shape[1]:
                trajectory = _loaded_trajectory(trajectory, asset.ir, world.asset_ir(entity))
            for i in wanted:
                if trajectory.shape[1]:
                    q = world.backend.asarray(trajectory[i:i + 1], device=world.device)
                    world.write_state({entity: {"joint_pos": q}})
                data = world.render_pipeline.render(["preview"])["preview"]
                frames.append(np.ascontiguousarray(host(data["rgb"])[0][..., :3]).astype(np.uint8))
            metadata = world.render_pipeline.output_metadata("preview", "rgb")
            actual = metadata.get("render_asset_realizations", {}).get(entity)
            if expected is not None or actual is not None:
                if expected is None or actual is None or world.backend_name != render_realization.PHYSICS or metadata.get("renderer") != renderer:
                    raise RuntimeError("Native aligned still requires the expected loaded Newton OVRTX realization")
                visual = {"render_mode": "loaded", "physics_realized": True, "render_api": metadata["render_api"],
                          "render_realization": actual}
                render_realization.validate({"content_hash": digest, "physics": physics, "renderer": renderer,
                                             "frames": len(frames), "motion_version": animation_version,
                                             "render_epoch": epoch, **visual}, digest, source=expected)
            if renderer == OVPHYSX_STILL or correction:
                if (world.backend_name != RENDERERS[renderer].physics or metadata.get("renderer") != renderer
                        or metadata.get("render_api") != "ovrtx" or len(frames) != 1):
                    raise RuntimeError(f"{renderer} still requires loaded physics and the native OVRTX renderer")
                visual = {"render_mode": "loaded", "physics_realized": True, "render_api": "ovrtx", **correction}
            # The core's own records: the selected rig and every lighting fallback it applied.
            meta_lighting = {"selection": metadata.get("lighting"),
                             "fallbacks": [f for f in metadata.get("fallbacks", []) if "lighting." in json.dumps(f, default=str)]}
            device = world.device
        finally:
            world.close()
    _refuse_blank(frames, todo, renderer, device)
    with tempfile.TemporaryDirectory(dir=store) as scratch:  # every output complete here before any is committed
        scratch = Path(scratch)
        media = {"still": scratch / "still.webp", "motion": scratch / "motion.webm"}
        if "still" in todo:
            Image.fromarray(frames[0]).save(media["still"], quality=90, method=6)
        if "motion" in todo:
            _encode_motion(ffmpeg, frames, media["motion"])
        record = {"ref": ref, "content_hash": digest, "renderer": renderer,
                  "render_epoch": epoch, **_importer(asset), **subset_proof, **(_TEXTURE_PROOF if transformed else {}),
                  **({"rerender": rerender.marker} if rerender else {}),
                  "motion_version": animation_version, **({"showcase": showcase} if showcase else {}),
                  # `physics` is the legacy route identifier read by the G11 still binder;
                  # physics_realized=false is explicit when no simulator was launched.
                  "physics": physics, **visual, "frames": len(frames), "fps": FPS,
                  **({"preview_pose": {"position": [0., 0., lift], "quat_wxyz": standing,
                                       "rotation_source": "package.json:metadata.legacy_standing_quaternion_wxyz"}}
                     if standing is not None else {}),
                  "resolution": RESOLUTION, "camera": {"pose": [*pose.position, *pose.quat], "distance": distance},
                  "studio": studio_values, "lighting": meta_lighting, "seconds": round(time.time() - started, 1),
                  "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "versions": _versions(renderer)}
        for key in todo:  # provenance next to each output: <output>.json
            (scratch / f"{key}.json").write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
        written = [key for key in todo if _commit(media[key], scratch / f"{key}.json", todo[key])]
    return {"ref": ref, "renderer": renderer, "written": written,
            "sizes": {k: todo[k].stat().st_size for k in written}, "frames": len(frames)}


def _versions(renderer):
    from importlib.metadata import PackageNotFoundError, version

    names = {"mujoco": ("mujoco",), "mjwarp": ("mujoco", "mujoco-warp"), "genesis": ("genesis-world",),
             "isaaclab-newton": ("isaaclab", "newton", "ovrtx"),
             "ovphysx": ("isaaclab", "ovphysx", "ovrtx", "ovstage"),
             "blender": ("bpy",), "g13": ("mujoco", "unienv-sim-assets"),
             "media": ("pillow", "numpy", "unienv-sim")}[renderer.split(".")[0]]
    found = {}
    for name in names:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            pass
    return found  # recorded for provenance only; a version bump alone never re-renders


def plan(renderer: str, store: Path, *, still_only=False, physics=None):
    """(ref, missing outputs) for every staged package and this renderer."""
    rows = []
    for package in discover():
        if not _applies(package, renderer):
            continue
        if renderer == KEYFRAME:
            asset, _ = _load(package)
            names = _keyframe_names(asset.ir)
            folder = render_dir(store / content_hash(package.ref), KEYFRAME, package.metadata.get("kind"))
            if names:
                rows.append((package.ref, [n for n in names if not _committed(_keyframe_still(folder, n))]))
            continue
        animated, expected, transformed, glass = False, None, False, False
        digest = content_hash(package.ref)
        if package.metadata.get("kind") != "layout" and (
                (not still_only and renderer not in (FRAME, PREVIEW)) or renderer in TRANSMISSION_STILLS
                or renderer in TEXTURE_TRANSFORM_EPOCH_STEP):
            asset, embodiment = _load(package)
            transformed = _transformed_asset(asset, renderer)
            glass = renderer in TRANSMISSION_STILLS and transmissive(asset)
            if not still_only and renderer != FRAME:
                _, keys = _motion_keys(asset.ir, package, embodiment)
                animated = bool(keys)
            if renderer != FRAME:
                expected = _native_still_source(asset, digest, renderer, animated, physics or RENDERERS[renderer].physics)
        kind = package.metadata.get("kind")
        epoch = (_simulated_epoch(renderer, kind, render_key=digest, transformed=transformed) if animated else
                 render_realization.STILL_EPOCH if expected is not None else
                 TRANSMISSION_STILLS[renderer]["render_epoch"] if glass else
                 render_epoch(renderer, kind, render_key=digest, transformed=transformed))
        version = SIMULATED_MOTION_VERSION if animated else MOTION_VERSION
        files = outputs(render_dir(store / digest, renderer, kind, epoch=epoch), animated, motion_version=version)
        if expected is not None and _committed(files["still"]):
            _aligned_still(files["still"], digest, expected=expected)
        rows.append((package.ref, sorted(k for k, v in files.items()
                                        if not _ready_render(v, _committed, digest, renderer, epoch, kind))))
    return rows

# ------------------------------------------------------------------ keyframe poses
def _keyframe_token(name: str) -> str:
    """Keep simple names readable; give arbitrary IR names safe, disjoint path segments."""
    return name if KEYFRAME_NAME.fullmatch(name) else "~" + sha256(name.encode("utf-8")).hexdigest()


def _keyframe_still(folder: Path, name: str) -> Path:
    return folder / _keyframe_token(name) / "still.webp"


def _keyframe_names(ir) -> list[str]:
    return sorted(ir.keyframes, key=lambda name: name != ir.default_keyframe)


def _keyframe_poses(ir) -> list:
    """Canonical joint positions from the effective IR, with omitted coupled followers resolved."""
    import numpy as np
    from unienv_sim.state.layout import joint_reference_position, joint_slices

    scalar = {name: offset for name, (offset, width, _, _) in joint_slices(ir).items() if width == 1}
    base = np.asarray([value for joint in ir.movable_joints for value in joint_reference_position(joint)], dtype=float)
    poses = []
    for name in _keyframe_names(ir):
        values, q = ir.keyframes[name], base.copy()
        for joint, value in values.items():
            if joint not in scalar:
                raise ValueError(f"{name!r} keyframe: {joint!r} is not a scalar movable joint")
            q[scalar[joint]] = value
        followers = [c for c in ir.couplings if c.follower in scalar and c.follower not in values]
        for _ in followers:  # settle chains regardless of declaration order
            for c in followers:
                lead = q[scalar[c.leader]] if c.leader is not None else 0.
                q[scalar[c.follower]] = c.multiplier * lead + c.offset
        poses.append((name, q))
    return poses


def render_keyframes(ref: str, store: Path, physics: str | None = None, hdri: str | None = None) -> dict:
    """The keyframe stills: one per declared keyframe pose, all from one camera that frames every pose."""
    import numpy as np
    from PIL import Image
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import host, initialize

    package = _find(ref)
    if not _applies(package, KEYFRAME):
        return {"ref": ref, "renderer": KEYFRAME, "not_applicable": package.metadata.get("kind")}
    digest = content_hash(ref)
    asset, embodiment = _load(package)
    poses = _keyframe_poses(asset.ir)
    kind = package.metadata.get("kind")
    folder = render_dir(store / digest, KEYFRAME, kind)
    todo = {name: q for name, q in poses if not _committed(_keyframe_still(folder, name))}
    if not todo:
        return {"ref": ref, "renderer": KEYFRAME, "skipped": [name for name, _ in poses]}
    lighting, studio_values = studio(hdri_path(hdri))
    stack = np.stack([q for _, q in poses])
    pose, intrinsics, lift, distance = framing(_points(asset.ir, stack))
    started = time.time()
    world = make_world(_scene(asset, embodiment, pose, intrinsics, lift, KEYFRAME_RENDERER, lighting),
                       physics=physics or RENDERERS[KEYFRAME].physics, seed=0)
    try:
        initialize(world)
        frames = {}
        for name, q in todo.items():
            if q.size:
                world.write_state({"asset": {"joint_pos": world.backend.asarray(q[None], device=world.device)}})
            data = world.render_pipeline.render(["preview"])["preview"]
            frames[name] = np.ascontiguousarray(host(data["rgb"])[0][..., :3]).astype(np.uint8)
        metadata = world.render_pipeline.output_metadata("preview", "rgb")
        meta_lighting = {"selection": metadata.get("lighting"),
                         "fallbacks": [f for f in metadata.get("fallbacks", []) if "lighting." in json.dumps(f, default=str)]}
        device = world.device
    finally:
        world.close()
    for name, frame in frames.items():
        _refuse_blank([frame], {"still"}, f"{KEYFRAME} {name}", device)
    written = []
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        scratch = Path(scratch)
        for name, frame in frames.items():
            image, provenance = scratch / "still.webp", scratch / "still.json"
            Image.fromarray(frame).save(image, quality=90, method=6)
            record = {"ref": ref, "content_hash": digest, "renderer": KEYFRAME, "drawn_by": KEYFRAME_RENDERER,
                      "render_epoch": render_epoch(KEYFRAME, kind), "keyframe": name, **_importer(asset),
                      "default": name == asset.ir.default_keyframe, "order": [n for n, _ in poses],
                      "positions": {k: float(v) for k, v in asset.ir.keyframes[name].items()},
                      "physics": physics or RENDERERS[KEYFRAME].physics, "resolution": RESOLUTION,
                      "camera": {"pose": [*pose.position, *pose.quat], "distance": distance}, "studio": studio_values,
                      "lighting": meta_lighting, "seconds": round(time.time() - started, 1),
                      "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "versions": _versions(KEYFRAME)}
            provenance.write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
            if _commit(image, provenance, _keyframe_still(folder, name)):
                written.append(name)
    return {"ref": ref, "renderer": KEYFRAME, "written": written, "keyframes": [n for n, _ in poses]}


# ------------------------------------------------------------------ frame sheet (G13)
SHEET_CELL = (480, 360)   # 2 x 2 cells: front, side, top views and a legend; 960 x 720 like the 4:3 card stage
SHEET_VIEWS = (("Front (+X)", (1, 0, 0), (0, 1, 0), (0, 0, 1)), ("Side (+Y)", (0, 1, 0), (-1, 0, 0), (0, 0, 1)),
               ("Top (+Z)", (0, 0, 1), (1, 0, 0), (0, 1, 0)))
SHEET_COLORS = {"x": (255, 87, 87), "y": (87, 255, 101), "z": (100, 175, 255), "up": (255, 216, 77),
                "front": (255, 159, 67), "approach": (224, 86, 253), "open": (34, 211, 238), "mount": (255, 255, 255), "landmark": (255, 255, 255),
                "pad": (248, 165, 194), "text": (230, 233, 238), "muted": (150, 158, 170), "grid": (188, 197, 211, 60)}
SHEET_LIGHT = {"x": (151, 31, 41), "y": (10, 104, 52), "z": (17, 75, 151), "up": (112, 76, 0),
               "front": (149, 64, 0), "approach": (112, 36, 141), "open": (0, 95, 108), "mount": (33, 38, 45),
               "landmark": (33, 38, 45), "pad": (139, 40, 87), "text": (28, 33, 41),
               "muted": (67, 77, 92), "grid": (53, 68, 86, 60)}
SHEET_PALETTES = {"black": (SHEET_COLORS, (0, 0, 0), (21, 24, 28)),
                  "white": (SHEET_LIGHT, (255, 255, 255), (241, 244, 248))}
# MuJoCo GL's fixed lighting puts white FR3/Panda surfaces near .36
# after averaging shaded sides and darker joints. Keep this threshold in
# display-luma units; it is not a material-reflectance measurement.
SHEET_LUMA_THRESHOLD, SHEET_LUMA_DEADBAND = .33, .02
SIGNED = {f"{sign}{name}": tuple(float(sign == "+") * 2 - 1 if i == k else 0. for i in range(3))
          for k, name in enumerate("xyz") for sign in "+-"}


def _frame_names(value):
    """The string references in a declaration (singular or an ordered list)."""
    if isinstance(value, str):
        return [value] if value else []
    return [name for name in value if isinstance(name, str) and name] if isinstance(value, (list, tuple)) else []


_LANDMARK_FIELDS = {"tip": ("tips", "thumb"), "pad": ("pads",), "tcp": ("tcp",)}
_LANDMARK_WORDS = {"tip": {"tip", "fingertip"}, "pad": {"pad"}, "tcp": {"tcp"}}


def _site_words(name):
    return set(re.split(r"[^a-z0-9]+", name.lower()))


def _landmark_names(declaration, sites):
    wanted = {role: {} for role in _LANDMARK_FIELDS}
    # Canonical sites and interface frames are authored positions. Match semantic components, not body names.
    for name in sorted(sites):
        for role, aliases in _LANDMARK_WORDS.items():
            if _site_words(name) & aliases:
                wanted[role][name] = None
    for role, fields in _LANDMARK_FIELDS.items():
        for field in fields:
            wanted[role].update(dict.fromkeys(_frame_names(declaration.get(field))))
    return wanted


def _resolve_landmarks(wanted, frames, poses, *, absence=True):
    points, missing = {}, []
    for role, names in wanted.items():
        if not names and absence:
            missing.append({"tip": "fingertip points", "pad": "pad centres", "tcp": "TCP"}[role])
        for name in names:
            if name in frames:
                points[name] = (frames[name][:3, 3], "pad" if role == "pad" else "landmark", name)
            elif name in poses and role != "tcp":
                # E.g. a G13 pad declaration may be a link, not a pad-centre site. Show its authored datum honestly.
                points[name] = (poses[name].position, "pad" if role == "pad" else "landmark", f"{name} (link)")
                missing.append(f"{name} {'pad centre' if role == 'pad' else 'tip site'}")
            else:
                missing.append(f"{name} ({role})")
    return list(points.values()), missing


def _eef_landmarks(declaration, frames, poses):
    """Use authored site/IF positions and explicit link references, never centroids or guessed finger links."""
    return _resolve_landmarks(_landmark_names(declaration, frames), frames, poses)


def _part_frame_declaration(part):
    """Read the declaration from the exact resolved tree that supplied this part, if any."""
    from unienv_sim.assets.manifest import read_local_package

    if part.manifest is None or part.manifest.path is None:
        return {}
    folder = part.manifest.path.parent
    if not any((folder / name).is_file() for name in ("package.toml", "package.json")):
        return {}
    _, metadata = read_local_package(folder)
    return metadata.get("frame") or {}


def _part_sites(part):
    return {*(f.name for f in part.ir.frames), *(part.interface.frames if part.interface else ())}


def _assembled_landmarks(asset, declaration, frames, poses):
    """Map mounted EEF declarations into the effective graft, then apply assembly-level declarations."""
    import numpy as np
    from unienv_sim_collection.embodiments import _parts

    if asset.composition is None:
        return [], ["mounted EEF"]
    own_sites = {*(f.name for f in asset.composition.frames), *(asset.interface.frames if asset.interface else ())}
    own_sites = {name for name in own_sites if not _site_words(name) & {"flange", "mount", "attach", "attachment"}}
    own = _landmark_names(declaration, own_sites)
    overrides = {role for role, field in (("tip", "tips"), ("pad", "pads"), ("tcp", "tcp")) if field in declaration}
    for role in overrides:
        own[role] = dict.fromkeys(_frame_names(declaration[{"tip": "tips", "pad": "pads", "tcp": "tcp"}[role]]))
    if "tip" in overrides:
        own["tip"].update(dict.fromkeys(_frame_names(declaration.get("thumb"))))
    points, missing = _resolve_landmarks(own, frames, poses, absence=False)
    named = {name for role in own.values() for name in role}
    for name in sorted(own_sites - named):
        # An overridden semantic site is no longer a second, generic point.
        if not any(_site_words(name) & words for words in _LANDMARK_WORDS.values()):
            if name in frames:
                points.append((frames[name][:3, 3], "landmark", name))
            else:
                missing.append(name)
    tcp_points = [position for position, _, label in points if label in own["tcp"]]
    effectors = [(part, path, prefix) for part, path, prefix in _parts(asset)
                 if path and part.interface is not None and part.interface.role == "eef"]
    if not effectors:
        missing.append("mounted EEF")
    for part, path, prefix in effectors:
        declared = _part_frame_declaration(part)
        wanted = _landmark_names(declared, _part_sites(part))
        if "thumb" in declaration:
            for name in list(wanted["tip"]):
                if "thumb" in _site_words(name) or name in _frame_names(declared.get("thumb")):
                    del wanted["tip"][name]
        inherited = {}
        for role, names in wanted.items():
            if role in overrides:
                continue
            mapped = dict.fromkeys(prefix + name for name in names if prefix + name not in named)
            if mapped or not own[role]:
                inherited[role] = mapped
        drawn, absent = _resolve_landmarks(inherited, frames, poses)
        for position, color, label in drawn:
            # When the recipe re-exports the same TCP, prefer the recipe's label, not two dots at the same position.
            if label in inherited.get("tcp", ()) and any(np.allclose(position, other, rtol=0., atol=1e-8) for other in tcp_points):
                continue
            points.append((position, color, label))
        missing.extend(f"{'/'.join(path)}: {name}" if len(effectors) > 1 else name for name in absent)
    return points, missing


def _arm_attachment_names(asset, declaration):
    """Explicit arm interface frames and named attachment sites authored in the source IR."""
    names = dict.fromkeys(asset.interface.frames if asset.interface else ())
    names.update(dict.fromkeys(f.name for f in asset.ir.frames if
                               set(re.split(r"[^a-z0-9]+", f.name.lower())) & {"flange", "mount", "attach", "attachment"}))
    names.update(dict.fromkeys(_frame_names(declaration.get("mount_face"))))
    return names


def _frame_marks(asset, package, *, optical_aliases=()):
    """G13 findings for a package and the marks to draw, in root coordinates at the home pose:
    declared (else measured) up/front and the origin, declared arm attachment frames, and EEF mount,
    approach/open and contact landmarks."""
    import numpy as np
    from unienv_sim_assets.publish import frame as g13

    meta = package.metadata
    declaration = meta.get("frame") or {}
    kind = meta.get("kind", "")
    findings = g13.inspect(asset, kind, declaration or None, package_id=meta["id"], infer_hand_links=True,
                           metadata=meta.get("metadata"))
    checks, inferred = findings.get("checks", {}), findings.get("inferred", {})
    marks, points, undeclared = [], [np.zeros(3)], []

    def arrow(origin, direction, key, label, scale=.3):
        marks.append({"type": "arrow", "origin": list(map(float, origin)), "dir": list(map(float, direction)),
                      "color": key, "label": label, "scale": scale})

    def point(position, key, label):
        marks.append({"type": "point", "at": list(map(float, position)), "color": key, "label": label})
        points.append(np.asarray(position, float))

    poses, frames = {}, {}
    transforms_ready = checks.get("transforms", {}).get("status") == "passed"
    if kind in ("eef", "arm", "assembled") and transforms_ready:
        poses = g13._home(asset.ir)
        frames = g13._frames(asset.ir, asset, poses)

    if kind == "eef":
        mount = frames.get("mount")
        if mount is not None:
            rotation, origin = mount[:3, :3], mount[:3, 3]
            point(origin, "mount", "mount")
            for key in ("approach", "open"):
                if declaration.get(key) in SIGNED:
                    arrow(origin, rotation @ np.array(SIGNED[declaration[key]]), key, f"{key} {declaration[key]}")
                else:
                    undeclared.append(key)
        else:
            undeclared.append("mount frame")
        tips, missing = _eef_landmarks(declaration, frames, poses)
        for position, color, label in tips:
            point(position, color, label)
        undeclared.extend(missing)
    else:
        for key in ("up", "front"):
            if declaration.get(key) in SIGNED:
                arrow((0, 0, 0), SIGNED[declaration[key]], key, f"{key} {declaration[key]}")
            elif key in inferred:
                arrow((0, 0, 0), inferred[key]["vector"], key, f"{key} ≈{inferred[key]['nearest_axis']}")
        marks.append({"type": "origin", "label": f"origin · {declaration['origin']}" if "origin" in declaration else "origin"})
        covered = [m["dir"] for m in marks if m["type"] == "arrow"]
        for k, name in enumerate("xyz"):  # root axes, short, under everything else, unless up/front covers one
            axis = SIGNED["+" + name]
            if not any(float(np.dot(axis, d)) > .999 for d in covered):
                marks.insert(0, {"type": "arrow", "origin": [0., 0., 0.], "dir": list(axis), "color": name,
                                 "label": "+" + name.upper(), "scale": .08})
    if kind == "assembled":
        if transforms_ready:
            tips, missing = _assembled_landmarks(asset, declaration, frames, poses)
            for position, color, label in tips:
                if label not in optical_aliases:
                    point(position, color, label)
            undeclared.extend(missing)
        else:
            undeclared.append("EEF and assembly landmarks (transforms unavailable)")
    if kind == "arm":
        names = _arm_attachment_names(asset, declaration)
        if not names:
            undeclared.append("mounting sites")
        places = []
        for name in names:
            if (frame := frames.get(name)) is None:
                undeclared.append(f"{name} (mounting site)")
                continue
            origin = frame[:3, 3]
            group = next((group for group in places if np.allclose(origin, group[0][1][:3, 3], rtol=0., atol=1e-8)), None)
            if group is None:
                group = []
                places.append(group)
            same = next((labels for labels, other in group if np.allclose(frame, other, rtol=0., atol=1e-8)), None)
            if same is None:
                group.append(([name], frame))
            else:
                same.append(name)
        for group in places:
            for rank, (names, frame) in enumerate(group):
                origin = frame[:3, 3]
                scale = .065 + rank * .05 / max(1, len(group) - 1)
                for i, axis in enumerate("xyz"):
                    arrow(origin, frame[:3, i], axis, "", scale=scale)
                label = " / ".join(names)
                if len(group) == 2:
                    label += " (short)" if rank == 0 else " (long)"
                elif len(group) > 2:
                    label += f" ({rank + 1})"
                point(origin, "mount", label)
    bounds = findings.get("bounds_m") or []
    statuses = [f"{key} {row['status'].replace('_', ' ')}" for key, row in checks.items()
                if key != "transforms" and isinstance(row, dict) and row.get("status") not in (None, "not_applicable")]
    shown = {k: v for k, v in declaration.items() if k in ("up", "front", "origin", "approach", "open", "side", "palm", "thumb", "pads")}
    legend = {"title": f"{meta['id']} @ {meta['version']}", "kind": kind,
              "declared": ", ".join(f"{k}={v}" for k, v in shown.items()) if shown else "no [frame] declared yet",
              "measured": ", ".join(f"{k}≈{v['nearest_axis']}" for k, v in inferred.items()) or "insufficient evidence",
              "checks": statuses, "outcome": findings.get("outcome", ""),
              "undeclared": ", ".join(undeclared), "pose": g13._home_name(asset.ir)}
    return findings, marks, [*bounds, *[list(map(float, p)) for p in points]], legend


def _sheet_appearance(views, previous="black"):
    """Measure mean displayed luminance over segmented subject pixels only."""
    import numpy as np

    total, count = 0., 0
    for rgb, subject in views:
        values = rgb[subject] / 255.
        total += float((values @ np.array([.2126, .7152, .0722])).sum())
        count += len(values)
    mean = total / count if count else None
    background = previous if previous in SHEET_PALETTES else "black"
    if mean is not None:
        if mean < SHEET_LUMA_THRESHOLD - SHEET_LUMA_DEADBAND:
            background = "white"
        elif mean > SHEET_LUMA_THRESHOLD + SHEET_LUMA_DEADBAND:
            background = "black"
    return {"background": background, "mean_subject_luminance": None if mean is None else round(mean, 6),
            "subject_pixels": count, "threshold": SHEET_LUMA_THRESHOLD, "deadband": SHEET_LUMA_DEADBAND,
            "deadband_background": previous, "policy": "masked-rec709-display-luma-v1"}


def _draw_sheet(model_path, home, marks, bounds, legend, target, *, previous_background="black", pose_joints=None,
                optics=(), legacy_optical=None):
    """Front, side and top orthographic MuJoCo views of the home pose with the marks drawn over them."""
    import math
    from xml.etree import ElementTree as ET

    import mujoco
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    from _camera_frame_overlay import inset, inset_view, overview

    width, height = SHEET_CELL
    doc = ET.parse(model_path)
    world = doc.find("worldbody")
    bounds = np.array([[0., 0., 0.], *bounds])
    center = (bounds.min(0) + bounds.max(0)) / 2
    span = max(float(np.ptp(bounds, axis=0).max()) * 1.35, .03)   # vertical extent of a view
    tips = [np.array(m["origin"]) + np.array(m["dir"]) * span * m["scale"] for m in marks if m["type"] == "arrow"]
    if tips:  # frame the arrow tips too, then scale once more
        bounds = np.vstack([bounds, tips])
        center = (bounds.min(0) + bounds.max(0)) / 2
        span = max(float(np.ptp(bounds, axis=0).max()) * 1.2, .03)
    wide = span * width / height
    unit = 10. ** math.floor(math.log10(span / 4))
    step = next(f * unit for f in (1, 2, 5, 10) if f * unit >= span / 10)
    for i, (_, normal, right, up) in enumerate(SHEET_VIEWS):
        position = center + np.array(normal) * span * 3
        ET.SubElement(world, "camera", name=f"_sheet_{i}", pos=" ".join(map(str, position)),
                      xyaxes=" ".join(map(str, (*right, *up))), projection="orthographic", fovy=str(span))
    optical_view = inset_view(optics[0]) if len(optics) == 1 else None
    if optical_view is not None:
        focus, normal, right, up, depth, _ = optical_view
        position = focus + normal * span * 3
        ET.SubElement(world, "camera", name="_sheet_optical", pos=" ".join(map(str, position)),
                      xyaxes=" ".join(map(str, (*right, *up))), projection="orthographic", fovy=str(depth))
    geoms = world.findall(".//geom")
    if geoms and all(g.get("group") == "3" for g in geoms):  # collision-only: show the colliders
        for geom in geoms:
            geom.set("rgba", ".65 .75 .85 1")
    preview = Path(model_path).with_name("frame-sheet.xml")
    doc.write(preview)
    model = mujoco.MjModel.from_xml_path(str(preview))
    data = mujoco.MjData(model)
    key = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, home) if home else -1
    if key >= 0:
        mujoco.mj_resetDataKeyframe(model, data, key)
    elif pose_joints:
        for name, value in pose_joints.items():
            jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
            if jid >= 0 and model.jnt_type[jid] in (mujoco.mjtJoint.mjJNT_HINGE, mujoco.mjtJoint.mjJNT_SLIDE):
                data.qpos[model.jnt_qposadr[jid]] = value
    mujoco.mj_forward(model, data)
    option = mujoco.MjvOption()
    option.sitegroup[:] = 0
    option.geomgroup[3] = int(bool(geoms) and all(g.get("group") == "3" for g in geoms))
    fonts = Path("/usr/share/fonts/truetype/dejavu")

    def font(size, bold=False):
        try:
            return ImageFont.truetype(str(fonts / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)
        except OSError:
            return ImageFont.load_default(size=size)

    small, label_font, title_font = font(12), font(13, True), font(16, True)
    mounting_or_eef = legend["kind"] in ("arm", "eef", "assembled")
    named_points = [m for m in marks if m["type"] == "point" and m.get("color") in ("landmark", "pad")]
    numbered = {id(mark): i for i, mark in enumerate(named_points, 1)} if len(named_points) >= 7 else {}
    label_offsets = ([0, *(offset for i in range(1, 9) for offset in (14 * i, -14 * i))]
                     if mounting_or_eef else range(0, 112, 14))
    with mujoco.Renderer(model, width=width, height=height) as renderer:
        def capture(camera):
            renderer.update_scene(data, camera=camera, scene_option=option)
            rgb = renderer.render()
            renderer.enable_segmentation_rendering()
            seg = renderer.render()
            renderer.disable_segmentation_rendering()
            return rgb, (seg[..., 0] >= 0) & (seg[..., 1] == int(mujoco.mjtObj.mjOBJ_GEOM))

        views = [capture(f"_sheet_{i}") for i in range(len(SHEET_VIEWS))]
        optical_images = capture("_sheet_optical") if optical_view is not None else None
        appearance = _sheet_appearance(views, previous_background)
        palette, background, legend_bg = SHEET_PALETTES[appearance["background"]]
        sheet = Image.new("RGB", (2 * width, 2 * height), legend_bg)
        for i, ((name, normal, right, up), (rgb, subject)) in enumerate(zip(SHEET_VIEWS, views, strict=True)):
            panel = Image.fromarray(np.where(subject[..., None], rgb, np.asarray(background, dtype=np.uint8))).convert("RGBA")
            layer = Image.new("RGBA", panel.size)
            draw = ImageDraw.Draw(layer)
            labels = Image.new("RGBA", panel.size) if mounting_or_eef else layer
            label_draw = ImageDraw.Draw(labels)
            right, up = np.array(right, float), np.array(up, float)
            dx, dy = float(center @ right), float(center @ up)

            def pixel(p, right=right, up=up, dx=dx, dy=dy):
                p = np.asarray(p, float)
                return (width * (.5 + (p @ right - dx) / wide), height * (.5 - (p @ up - dy) / span))

            for j in range(math.ceil((dx - wide / 2) / step), math.floor((dx + wide / 2) / step) + 1):
                x = pixel(right * j * step + up * dy)[0]
                draw.line((x, 0, x, height), fill=palette["grid"])
            for j in range(math.ceil((dy - span / 2) / step), math.floor((dy + span / 2) / step) + 1):
                y = pixel(up * j * step + right * dx)[1]
                draw.line((0, y, width, y), fill=palette["grid"])
            placed = []

            def text(at, label, fill, size, anchor="la", source=None):
                """Find a clear position for a label; link displaced point labels back to their point."""
                if not label:
                    return
                x, y = at
                for dy_label in label_offsets:
                    y = at[1] + dy_label
                    box = draw.textbbox((x, y), label, font=size, anchor=anchor)
                    if box[0] < 4 or box[2] > width - 4:  # keep labels inside the panel
                        x += 4 - box[0] if box[0] < 4 else width - 4 - box[2]
                        box = draw.textbbox((x, y), label, font=size, anchor=anchor)
                    if mounting_or_eef and (box[1] < 24 or box[3] > height - 23):
                        continue
                    if not any(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in placed):
                        break
                else:
                    if mounting_or_eef:
                        y = min(max(at[1], 24), height - 36)
                        box = draw.textbbox((x, y), label, font=size, anchor=anchor)
                    else:
                        y += 14  # preserve the other kinds' existing placement
                placed.append(box)
                if mounting_or_eef and source is not None:
                    sx, sy = source
                    target = min(max(sx, box[0]), box[2]), min(max(sy, box[1]), box[3])
                    if (distance := math.dist(source, target)) > 12:
                        dx, dy = target[0] - sx, target[1] - sy
                        draw.line((sx + 5 * dx / distance, sy + 5 * dy / distance, *target), fill=(*fill, 155), width=1)
                label_draw.text((x, y), label, fill=fill, font=size, anchor=anchor, stroke_width=2, stroke_fill=legend_bg)

            for mark in marks:
                color = palette[mark["color"]] if "color" in mark else palette["landmark"]
                if mark["type"] == "arrow":
                    start = np.array(mark["origin"])
                    end = start + np.array(mark["dir"]) * span * mark["scale"]
                    a, b = pixel(start), pixel(end)
                    length = math.dist(a, b)
                    thick = 2 if mark["scale"] <= .12 else 4
                    if length < 6:   # along the view axis: a dot toward the viewer, a cross away
                        toward = float(np.dot(mark["dir"], normal)) > 0
                        r = 5 if thick > 2 else 4
                        draw.ellipse((a[0] - r, a[1] - r, a[0] + r, a[1] + r), outline=color, width=2)
                        if toward:
                            draw.ellipse((a[0] - 1.5, a[1] - 1.5, a[0] + 1.5, a[1] + 1.5), fill=color)
                        else:
                            draw.line((a[0] - r * .7, a[1] - r * .7, a[0] + r * .7, a[1] + r * .7), fill=color, width=2)
                            draw.line((a[0] - r * .7, a[1] + r * .7, a[0] + r * .7, a[1] - r * .7), fill=color, width=2)
                        if mark["label"]:
                            text((a[0] + 8, a[1] + 3), mark["label"] + (" ⊙" if toward else " ⊗"), color, small)
                        continue
                    draw.line((*a, *b), fill=color, width=thick)
                    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
                    head = 6 + 2 * thick
                    draw.polygon([b, (b[0] - head * ux + head * .5 * uy, b[1] - head * uy - head * .5 * ux),
                                  (b[0] - head * ux - head * .5 * uy, b[1] - head * uy + head * .5 * ux)], fill=color)
                    text((b[0] + 6 * ux + 2, b[1] + 6 * uy - 7), mark["label"], color, small if thick == 2 else label_font)
                elif mark["type"] == "point":
                    a = pixel(mark["at"])
                    r = 5 if mark["label"] else 3
                    draw.ellipse((a[0] - r, a[1] - r, a[0] + r, a[1] + r), outline=legend_bg, width=1, fill=color)
                    number = numbered.get(id(mark))
                    text((a[0] + 8, a[1] - 7), str(number) if number else mark["label"],
                         color, small if number else label_font, source=a)
                elif mark["type"] == "label":
                    a = pixel(mark["at"])
                    text((a[0] - 8, a[1] + 6), mark["label"], palette["text"], small, anchor="ra")
                else:  # the root origin
                    a = pixel((0, 0, 0))
                    draw.ellipse((a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6), outline=color, width=2)
                    text((a[0] - 8, a[1] + 8), mark["label"], color, small, anchor="ra")
            if optics:
                overview(draw, pixel, normal, optics, label_font, appearance["background"] == "black", span)
            draw.text((10, 8), name, fill=palette["text"], font=label_font, stroke_width=2, stroke_fill=legend_bg)
            draw.text((10, height - 22), f"grid {step:g} m", fill=palette["muted"], font=small)
            panel = Image.alpha_composite(panel, layer)
            if mounting_or_eef:
                panel = Image.alpha_composite(panel, labels)
            sheet.paste(panel.convert("RGB"), ((i % 2) * width, (i // 2) * height))
    draw = ImageDraw.Draw(sheet)
    x, y = width + 20, height + 18

    def line(text, fill, size=small, gap=18):
        nonlocal y
        words, row = text.split(" "), ""
        for word in words:
            candidate = f"{row} {word}".strip()
            if draw.textlength(candidate, font=size) > width - 40 and row:
                draw.text((x, y), row, fill=fill, font=size)
                y, row = y + gap, word
            else:
                row = candidate
        draw.text((x, y), row, fill=fill, font=size)
        y += gap

    title = legend["title"]
    line(title if draw.textlength(title, font=title_font) <= width - 40 else title.replace("/", "/ "),
         palette["text"], title_font, 22)
    y += 4
    line(f"Kind: {legend['kind'] or 'unknown'}", palette["muted"])
    line(f"Declared: {legend['declared']}", palette["text"])
    line(f"Measured: {legend['measured']}", palette["text"])
    if legend.get("undeclared"):
        line(f"Missing points or declarations: {legend['undeclared']}", palette["text"])
    if legend["checks"]:
        line("G13 checks: " + ", ".join(legend["checks"]), palette["muted"])
    y += 8
    landmark_label = "declared landmark / TCP" if legend["kind"] == "assembled" else "fingertip / TCP"
    for key, text in (("up", "up"), ("front", "front"), ("mount", "mount point"), ("approach", "approach"), ("open", "open"),
                      ("landmark", landmark_label), ("pad", "pad landmark")):
        if any(m.get("color") == key for m in marks):
            draw.rectangle((x, y + 3, x + 18, y + 9), fill=palette[key])
            draw.text((x + 26, y), text, fill=palette["text"], font=small)
            y += 18
    if numbered:
        y += 2
        rows_per_col = min(math.ceil(len(named_points) / 2), max(3, (2 * height - 66 - y) // 13))
        columns = math.ceil(len(named_points) / rows_per_col)
        key_font = font(10)
        column_width = (width - 40) / columns
        for col_start in range(0, len(named_points), rows_per_col):
            x_col = x + col_start // rows_per_col * column_width
            for row, mark in enumerate(named_points[col_start:col_start + rows_per_col]):
                draw.text((x_col, y + row * 13), f"{numbered[id(mark)]}. {mark['label']}",
                          fill=palette[mark["color"]], font=key_font)
        y += rows_per_col * 13
    y = max(y, 2 * height - 62)
    if legend["kind"] == "eef":
        footer = ("Home pose. Approach/open are in the mount frame. A (link) label marks a declared link origin, "
                  "not a measured tip or pad centre. ⊙ toward the viewer, ⊗ away.")
    elif legend["kind"] == "arm":
        footer = ("Home pose. Small triads show local mounting axes: x red, y green, z blue. "
                  "Short/long distinguishes frames at the same point. ≈ marks a measured root axis. "
                  "⊙ toward the viewer, ⊗ away.")
    elif legend["kind"] == "assembled":
        pose = f"{legend['pose']} pose" if legend.get("pose") else "Default pose"
        footer = (f"{pose}. Points mark authored EEF and assembly landmarks. (link) means a link origin, not a tip or "
                  "pad centre. Axes: x red, y green, z blue (root); ⊙ toward the viewer, ⊗ away.")
    else:
        footer = ("Home pose. Axes: x red, y green, z blue (root frame; the mount frame for an end effector). "
                  "≈ marks a measured axis where none is declared. ⊙ toward the viewer, ⊗ away.")
    line(footer, palette["muted"], font(11), 15)
    if optical_images is not None:
        combined = Image.new("RGB", sheet.size, legend_bg)
        small_w, small_h = sheet.width // 3, sheet.height // 3
        for i in range(len(SHEET_VIEWS)):
            left, top = (i % 2) * width, (i // 2) * height
            view = sheet.crop((left, top, left + width, top + height))
            combined.paste(view.resize((small_w, small_h), Image.Resampling.LANCZOS), (i * small_w, 0))
        combined.paste(sheet.crop((width, height, 2 * width, 2 * height)), (width, small_h))
        row = optics[0]
        inset(combined, *optical_images, (0, small_h, width, height), row, optical_view,
              (palette, background, legend_bg), label_font, title_font, appearance["background"] == "black")
        footer_draw = ImageDraw.Draw(combined)
        captions = [f"L / R: declared optical centres  ·  Nominal stereo baseline: {1000 * row['baseline_m']:g} mm",
                    "Arrows: optical +Z viewing direction  ·  +X right, +Y down  ·  M / diamond: mechanical mount"]
        if len(row["lenses"]["L"]["sensors"]) > 1:
            captions.append(f"L is shared by {' and '.join(row['lenses']['L']['sensors'])}; no separate optical centre is declared.")
        captions.append("Nominal model poses, not a measured stereo or hand-eye calibration.")
        if legacy_optical:
            captions.append(f"{legacy_optical}: legacy virtual view; not a physical lens and not drawn here.")
        for i, caption in enumerate(captions):
            footer_draw.text((14, small_h + height + 12 + i * 20), caption, fill=palette["text"], font=label_font)
        sheet = combined
    sheet.save(target)
    return appearance


def render_frame(ref: str, store: Path) -> dict:
    """The Frame class: one still per content hash (the declaration is in package.json, so in the key)."""
    import numpy as np
    from PIL import Image

    package = _find(ref)
    if not _applies(package, FRAME):
        return {"ref": ref, "renderer": FRAME, "not_applicable": package.metadata.get("kind")}
    digest = content_hash(ref)
    kind = package.metadata.get("kind")
    asset, _ = _load(package)
    transformed = _transformed_asset(asset, FRAME)
    epoch = render_epoch(FRAME, kind, render_key=digest, transformed=transformed)
    files = outputs(render_dir(store / digest, FRAME, kind, epoch=epoch), animated=False)
    if not _needs_current_render(files["still"], digest, FRAME, epoch):
        return {"ref": ref, "renderer": FRAME, "skipped": ["still"]}
    from unienv_sim_assets.publish import frame as g13

    from _camera_frame_overlay import declared_optics

    subset_proof = _subset_producer(asset, digest, FRAME)
    started = time.time()
    optics, legacy_optical = declared_optics(asset, package.metadata)
    if digest in OPTICAL_FRAME_KEYS and not optics:
        raise ValueError(f"{ref}: expected declared stereo optical frames for the scoped epoch")
    findings, marks, bounds, legend = _frame_marks(asset, package,
        optical_aliases=("wrist_camera", legacy_optical) if optics else ())
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        scratch = Path(scratch)
        # A Frame sheet need not realize PID actuators. A physics export
        # preserves legacy colliders and keys, but the render role intentionally
        # omits drives for PID assets; set the original home key explicitly.
        home = g13._home_name(asset.ir)
        render_only = any(a.kind == "pid" for a in asset.ir.actuators)
        model = asset.export("mjcf", scratch / "model", role="render" if render_only else None).path
        # The prior Frame epoch is fixed-black: retain it in the deadband.
        appearance = _draw_sheet(model, home, marks, bounds, legend, scratch / "sheet.png", optics=optics,
                                 legacy_optical=legacy_optical,
                                 pose_joints=asset.ir.keyframes.get(home, {}) if render_only else None)
        sheet = Image.open(scratch / "sheet.png")
        _refuse_blank([np.asarray(sheet)], {"still"}, FRAME, f"MuJoCo {os.environ.get('MUJOCO_GL', 'default')}")
        sheet.save(scratch / "still.webp", quality=92, method=6)
        note = "" if (package.metadata.get("frame") or {}) else "no [frame] declared yet: measured axes only"
        if kind in ("arm", "eef", "assembled") and not package.metadata.get("frame"):
            note = "no [frame] declared yet; authored sites shown where available"
        if optics:
            note = (note + " " if note else "") + "Declared nominal camera optics; not measured calibration."
        record = {"ref": ref, "content_hash": digest, "renderer": FRAME,
                  "render_epoch": epoch, **_importer(asset), **subset_proof, **(_TEXTURE_PROOF if transformed else {}),
                  "frame": package.metadata.get("frame"), "findings": findings, "note": note, **appearance,
                  "seconds": round(time.time() - started, 1),
                  "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "versions": _versions(FRAME)}
        if kind in ("arm", "eef", "assembled"):
            record.update(marks=marks, missing=legend["undeclared"])
        if optics:
            record["nominal_optics"] = optics
            if legacy_optical:
                record["legacy_virtual_frame_not_drawn"] = legacy_optical
        (scratch / "still.json").write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
        written = ["still"] if _commit(scratch / "still.webp", scratch / "still.json", files["still"]) else []
    return {"ref": ref, "renderer": FRAME, "written": written, "outcome": findings.get("outcome")}


def _applies(package, renderer) -> bool:
    """Keyframes are for robot cards; other routes split geometry and image packages."""
    if "alias" in package.metadata:
        return False  # An alias reuses the target stills and never produces its own motion.
    kind = package.metadata.get("kind")
    if kind == "layout":
        return renderer in _card_routes(kind).values()
    if renderer == KEYFRAME:
        return kind in KEYFRAME_KINDS
    return (renderer == PREVIEW) == (kind in MEDIA_KINDS)


# ------------------------------------------------------------------ package images (HDRIs, textures)
def _media_source(package) -> Path:
    """The package's one canonical image: its ``[sources] "*"`` file."""
    manifest = json.loads((package.path / "manifest.json").read_text(encoding="utf-8"))
    name = (manifest.get("sources") or {}).get("*")
    path = (package.path / name).resolve() if isinstance(name, str) and name else None
    if path is None or not path.is_file() or not path.is_relative_to(package.path.resolve()):
        raise SystemExit(f"{package.ref}: a {package.metadata.get('kind')} package needs its image as [sources] \"*\"")
    return path


def _panorama(path):
    """An HDRI as an sRGB lat-long thumbnail: box-filtered in linear light, exposed so its log-average luminance
    maps to PREVIEW_KEY, then ACES-tonemapped (Narkowicz's fit). The image is shown as stored, unrotated."""
    import numpy as np
    from PIL import Image
    from unienv_sim.world.light_texture import LUMA, linear_texture, linear_to_srgb

    rgb = np.asarray(linear_texture(path, "latlong"), dtype=np.float32)
    small = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(rgb[..., c])).resize(PANORAMA, Image.BOX))
                      for c in range(3)], axis=-1)
    log_average = float(np.exp(np.mean(np.log(1e-4 + small @ np.asarray(LUMA, dtype=np.float32)))))
    ev = float(np.clip(np.log2(PREVIEW_KEY / log_average), -16., 16.))
    x = small * 2. ** ev
    mapped = np.clip(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0., 1.)
    image = Image.fromarray(np.round(linear_to_srgb(mapped) * 255.).astype(np.uint8))
    return image, {"source_size": [rgb.shape[1], rgb.shape[0]], "layout": "latlong",
                   "exposure": {"ev": round(ev, 3), "method": f"log-average luminance to {PREVIEW_KEY}",
                                "tonemap": "ACES (Narkowicz fit)"}}


def _swatch(path):
    """A texture's image, its longer side scaled to SWATCH (Lanczos down, nearest-neighbour up)."""
    from PIL import Image

    with Image.open(path) as source:
        size, mode = source.size, source.mode
        rgb = source.convert("RGB")
    scale = SWATCH / max(size)
    target = (max(1, round(size[0] * scale)), max(1, round(size[1] * scale)))
    return (rgb.resize(target, Image.LANCZOS if scale < 1 else Image.NEAREST),
            {"source_size": list(size), "source_mode": mode})


def render_media(ref: str, store: Path) -> dict:
    """The PREVIEW route: one still per content hash, from the package's own image (no simulator)."""
    package = _find(ref)
    if not _applies(package, PREVIEW):
        return {"ref": ref, "renderer": PREVIEW, "not_applicable": package.metadata.get("kind")}
    digest = content_hash(ref)
    files = outputs(render_dir(store / digest, PREVIEW), animated=False)
    if _committed(files["still"]):
        return {"ref": ref, "renderer": PREVIEW, "skipped": ["still"]}
    started, kind = time.time(), package.metadata["kind"]
    source = _media_source(package)
    image, info = _panorama(source) if kind == "hdri" else _swatch(source)
    rotation = (package.metadata.get("metadata") or {}).get("rotation_deg")
    rotation = float(rotation) if isinstance(rotation, (int, float)) and not isinstance(rotation, bool) else None
    width, height = info["source_size"]
    if kind == "hdri":
        note = (f"{width} × {height} lat-long HDRI, shown unrotated at {info['exposure']['ev']:+.1f} EV with an ACES "
                "tonemap" + (f"; rotation_deg {rotation:g} about +Z" if rotation is not None else ""))
    else:
        note = f"{width} × {height} swatch"
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        scratch = Path(scratch)
        image.save(scratch / "still.webp", quality=90, method=6)
        record = {"ref": ref, "content_hash": digest, "renderer": PREVIEW, "render_epoch": RENDERERS[PREVIEW].render_epoch,
                  "kind": kind, "source": source.name, **info, "rotation_deg": rotation, "note": note,
                  "size": list(image.size), "seconds": round(time.time() - started, 1),
                  "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "versions": _versions(PREVIEW)}
        (scratch / "still.json").write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
        written = ["still"] if _commit(scratch / "still.webp", scratch / "still.json", files["still"]) else []
    return {"ref": ref, "renderer": PREVIEW, "written": written}


# ------------------------------------------------------------------ docs export
DOCS = Path(__file__).resolve().parents[1] / "docs" / "asset-library"
SNAPSHOT, MEDIA = "packages.json", "renders"
#: Public dataset for card media; NC renders go here too, labelled with their package's licences.
MAX_FILES_PER_COMMIT = 5000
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
package version is published; from then on its files never change, though a rendering class it lacks may still be
added. The docs pin a commit, so a page keeps the media it was built with.
"""
README_TABLE = "| Package | Version | Licences | Tier | Attribution |\n|---|---|---|---|---|\n"
README_HEAD = ("# Licences of the renders\n\nEach render is licensed like the package it shows; NC marks packages "
               "licensed for non-commercial use only.\n\n" + README_TABLE)
README_TESTS = "\n## Test assets\n\n"
REPOS = {"public": "UniEnvOrg/unienv-sim-assets", "nc": "UniEnvOrg/unienv-sim-assets-nc"}
PLAIN = {"light.angle": "hard key shadow", "dome.texture": "HDRI reduced to ambient and a key",
         "dome.visibility": "HDRI visible as the background", "background.color": "background colour dropped"}
APPROXIMATE = {"approximated", "baked", "dropped", "refused"}  # "mapped" (EV100 exposure) matches exactly
#: Bakes the core reports that change no pixel: RTX's dome orientation is a lossless texel reindex.
EXACT_BAKES = {"output.isaac.dome_latlong_orientation"}
#: An absolute local path (POSIX, home-relative or Windows drive); such text never reaches the docs.
LOCAL_PATH = re.compile(r"(?<![\w.:/])(?:/[\w.~+-]+){2,}|(?<![\w/])~/|\b[A-Za-z]:\\|\bfile:", re.IGNORECASE)
PARITY_FIELDS = ("status", "variant", "rung", "cause", "tracking")
#: Per class folder on the renders dataset: what its media show (render key, renderer, epoch, note).
RECORD = "render.json"


def class_key(renderer: Renderer) -> str:
    return re.sub(r"[^a-z0-9]+", "-", renderer.tab.lower()).strip("-")


def _card_routes(kind) -> dict:
    """{class key: route} a card of this kind shows: the geometry renders, or for MEDIA_KINDS the package image."""
    if kind == "layout":
        return {class_key(r): route for route, r in VIEWER.items() if route != FRAME}
    return {PREVIEW_CLASS: PREVIEW} if kind in MEDIA_KINDS else {class_key(r): route for route, r in VIEWER.items()}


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


def _original_source_url(attribution):
    """Safe external HTTPS fallback from the authored original provenance field."""
    url = attribution.get("original")
    if not isinstance(url, str) or not url.startswith("https://") or re.search(r"[\s\x00-\x1f\x7f\\?#]", url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if (parts.username is None and parts.password is None and parts.port in (None, 443)
                and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}", host)
                and host.rsplit(".", 1)[-1] not in {"localhost", "local", "internal", "lan", "test", "example", "invalid"}
                and _source_url(url) == url):
            return url
    except ValueError:
        pass
    return None


def _card_source(attribution, kind, pid, *, public_original=False):
    link = attribution.get("url") or (attribution.get("source") if kind in MEDIA_KINDS else None)
    if link:
        url = _source_url(link)
        if url is None:
            _say(f"source URL of {pid} is not a plain http(s) URL; left out")
    else:
        url = _original_source_url(attribution) if public_original else None
    if url is None:
        return None
    rev = str(attribution.get("rev") or "")
    return {"url": url, "rev": rev[:8] if re.fullmatch(r"[0-9a-fA-F]{7,64}", rev) else ""}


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
    data = json.loads(record.read_text(encoding="utf-8"))
    lighting = data.get("lighting") or {}
    visual = "Visual-only still: no physics or PID drive realized." if data.get("render_mode") == "visual-only" else ""
    parts = []
    if "baked" not in lighting and (lighting.get("selection") or {}).get("option") not in (None, "studio"):
        parts.append("uniform sky in place of the HDRI environment")
    for item in lighting.get("fallbacks") or []:
        if item.get("category") in APPROXIMATE and item.get("rule_id") not in EXACT_BAKES:
            if "baked" in lighting and item.get("rule_id") == "lighting.rect.spot":
                parts.append("area lights approximated by spotlights")
            else:
                parts.append(PLAIN.get(item.get("feature"), "other lighting features approximated"))
    approximation = "approx. lighting: " + "; ".join(dict.fromkeys(parts)) if parts else ""
    return " ".join(filter(None, (visual, approximation)))


def _published(roots, *, owners=None, selection=None):
    """{(id, version): (Package, sidecar)} for latest unyanked stable versions and their retained prerelease dependencies."""
    from _asset_catalogue import default_version, source_repos
    from _catalogue_source import DirectorySource, HubSource
    from unienv_sim_assets.ref import AssetRef, Version, parse_ref

    def read(base, tier, pid, version, digest):
        if not _canonical(pid, version):
            raise SystemExit(f"export-docs: {base} lists a non-canonical package {pid!r}@{version!r}")
        folder = base.folder(pid, version)
        sidecar = base.sidecar(pid, version)
        if sidecar.get("id") != pid or sidecar.get("version") != version:
            raise SystemExit(f"export-docs: {base} lists {pid!r}@{version!r} with sidecar id "
                             f"{sidecar.get('id')!r}@{sidecar.get('version')!r}; ids must be canonical and match")
        if sidecar.get("tier") != tier:
            raise SystemExit(f"export-docs: {pid}: sidecar tier disagrees with its mirror index")
        if sidecar["digest"] != digest:
            if strict:
                raise ValueError(f"{pid}@{version}: sidecar digest differs from the index")
            _say(f"{pid}@{version}: sidecar digest differs from the index; skipped")
            return None
        metadata = {**_archived_metadata(base, sidecar), "licenses": sidecar["file_licenses"],
                    **{key: sidecar[key] for key in ("id", "version", "kind", "attribution", "parity")}}
        ref = str(AssetRef(pid, version, REPOS[sidecar["tier"]], digest))
        return Package(ref, folder, metadata), sidecar

    roots = list(roots)
    strict = selection is not None or any(isinstance(r, HubSource) for r in roots)
    found, mirrors = {}, {}
    pins = {}
    for root in roots:
        base = root if isinstance(root, HubSource) else DirectorySource(root)
        index = base.index
        tier = index.get("tier")
        if tier not in REPOS or index.get("schema") != 1 or not isinstance(index.get("packages"), dict):
            raise SystemExit("export-docs: expected a schema 1 published mirror with a known tier")
        mirrors.setdefault(REPOS[tier], []).append((base, tier, index["packages"]))
    mirror_owners = ((pid, repo) for repo, entries in mirrors.items() for _, _, index in entries for pid in index)
    try:
        source_repos(chain((owners or {}).items(), mirror_owners))
    except ValueError as exc:
        raise SystemExit(f"export-docs: {exc}") from exc
    for repo, roots in mirrors.items():
        for _, _, index in roots:
            for pid, versions in index.items():
                for version, row in versions.items():
                    key = (repo, pid, version)
                    if pins.setdefault(key, row["digest"]) != row["digest"]:
                        raise SystemExit(f"export-docs: {pid}: conflicting digest across same-tier mirrors")
    for roots in mirrors.values():
        for base, tier, index in roots:
            wanted = {}
            for pid, versions in sorted(index.items()):
                if selection is not None and pid not in selection:
                    continue
                version = default_version(v for v, row in versions.items() if row.get("yanked") is None)
                if version is None:
                    continue
                digest = versions[version]["digest"]
                if selection is None or selection[pid] == (version, digest):
                    wanted[pid, version] = digest
            if isinstance(base, HubSource):
                base.prefetch(wanted)
            for (pid, version), digest in wanted.items():
                if item := read(base, tier, pid, version, digest):
                    found.setdefault((pid, version), item)
    if selection is not None:
        for pid, (version, _) in selection.items():
            if (pid, version) not in found:
                raise ValueError(f"No matching published pin for {pid}@{version}")
    # A prerelease is not a card, but a stable assembly may still name it as an
    # exact dependency. Keep that published metadata for closure/attribution.
    queue = list(found.values())
    for _, sidecar in queue:
        for ref in sidecar.get("parts", {}).values():
            pin = parse_ref(ref)
            key = _key(ref)
            repo = pin.repo if not pin.repo or "/" in pin.repo else f"UniEnvOrg/{pin.repo}"
            if strict:
                if (not pin.digest or not key[1] or not repo or pins.get((repo, *key)) != pin.digest
                        or (sidecar["tier"] == "public" and repo != REPOS["public"])):
                    raise ValueError(f"Missing or mismatched published part: {ref}")
            elif (not pin.digest or not key[1]
                  or (not Version.parse(key[1]).prerelease and "alias" not in sidecar.get("manifest", {}))):
                continue
            if key in found:
                continue
            for base, tier, index in mirrors.get(repo, ()):
                row = index.get(key[0], {}).get(key[1], {})
                if row.get("digest") != pin.digest:
                    continue
                if isinstance(base, DirectorySource) and not (base.folder(*key) / "sidecar.json").is_file():
                    continue
                if item := read(base, tier, *key, pin.digest):
                    found[key] = item
                    queue.append(item)
                    break
            if strict and key not in found:
                raise ValueError(f"Missing published part: {ref}")
    return found


def _archived_metadata(base, sidecar):
    """The package's own package.json (name, description, annotations), read from its archive."""
    return base.metadata(sidecar)


def _canonical(pid, version) -> bool:
    """A package id and version usable as a path as they are: '/'-separated non-empty id segments, none '.' or
    '..', no backslash, and a version that is one such segment."""
    segments = [*str(pid).split("/"), str(version)]
    return (isinstance(pid, str) and isinstance(version, str) and "/" not in version
            and all(seg not in ("", ".", "..") and "\\" not in seg for seg in segments))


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
    if "alias" in package.metadata:
        from unienv_sim_assets.ref import parse_ref

        target, = parts
        if ("alias" in target[0].metadata or sidecar["parts"].keys() != {"alias"}
                or parse_ref(sidecar["parts"]["alias"]).digest != "sha256:" + _own_digest(*target)):
            raise ValueError("Alias requires its exact non-alias render target")
        return _render_key(*target, packages)
    return combine(sidecar["digest"].removeprefix("sha256:"), (_render_key(*part, packages) for part in parts))


@dataclass(frozen=True)
class _PublishedRecipe:
    repo: str
    tier: str
    release: str
    digest: str  # hex, like frozen render keys


def _hub_published(api, *, inventory=None, recipes=None, sources=None) -> dict:
    """Frozen render digests and, if requested, the exact source release governing each recipe.

    Verify repo-disjoint IDs before collapsing this tiered inventory. Only a 404 (no such repo
    or no index) publishes nothing; any other failure to read an index stops the export.
    """
    from huggingface_hub.utils import (
        EntryNotFoundError,
        GatedRepoError,
        RepositoryNotFoundError,
    )

    from _asset_catalogue import source_repos

    collected, pinned = [], {}
    for tier, repo in REPOS.items():
        try:
            options = {}
            if sources is not None:
                from _catalogue_source import HubSource

                revision = api.repo_info(repo, repo_type="dataset").sha
                if not re.fullmatch("[0-9a-f]{40}", revision or ""):
                    raise ValueError(f"No exact head for {repo}")
                options["revision"] = revision
            path = api.hf_hub_download(repo, "index.json", repo_type="dataset", **options)
            index = json.loads(Path(path).read_bytes())
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if (isinstance(exc, (RepositoryNotFoundError, EntryNotFoundError)) and not isinstance(exc, GatedRepoError)
                    and status == 404):
                continue
            raise SystemExit(f"export-docs: cannot read the {repo} index ({type(exc).__name__}, {status}); "
                             "stopping") from exc
        packages = index.get("packages") if isinstance(index, dict) else None
        invalid = (f"export-docs: the {repo} index is not a schema 1 {tier} index of packages with digests, "
                   "release revisions and canonical ids; stopping")
        if (not isinstance(index, dict) or index.get("schema") != 1 or index.get("tier") != tier
                or not isinstance(packages, dict) or any(not isinstance(versions, dict) for versions in packages.values())):
            raise SystemExit(invalid)
        if sources is not None:
            sources[repo] = HubSource(api, repo, revision, index)
        rows = [((pid, version), row) for pid, versions in packages.items() for version, row in versions.items()]
        for (pid, ver), row in rows:
            if (not _canonical(pid, ver) or not isinstance(row, dict)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(row.get("digest")))
                    or not _release_revision(row.get("release"))):
                raise SystemExit(invalid)
            digest = row["digest"]
            collected.append((pid, ver, tier, row.get("yanked"), digest))
            pinned[(pid, ver)] = _PublishedRecipe(repo, tier, row["release"], digest.removeprefix("sha256:"))
    try:
        source_repos((pid, REPOS[tier]) for pid, _, tier, _, _ in collected)
    except ValueError as exc:
        raise SystemExit(f"export-docs: {exc}") from exc
    if inventory is not None:
        inventory.extend(collected)
    if recipes is not None:
        recipes.update(pinned)
    return {key: pin.digest for key, pin in pinned.items()}


def _release_revision(value):
    # Stock publication writes release tags. Also allow an immutable Git SHA;
    # never a floating ref such as main or an unspecified/default revision.
    return isinstance(value, str) and re.fullmatch(r"(?:release/[0-9]{4}-[0-9]{2}-[0-9]{2}\.[1-9][0-9]*|[0-9a-f]{40})", value)


def _own_digest(package, sidecar) -> str:
    """The package's own digest (hex): the sidecar's when published, else the resolver's for the staged tree."""
    if sidecar is not None:
        return sidecar["digest"].removeprefix("sha256:")
    from unienv_sim_assets import resolve

    return resolve(package.ref, offline=True).digest.removeprefix("sha256:")


def _frame_note(record: Path) -> str:
    try:
        return str(json.loads(record.read_text(encoding="utf-8")).get("note") or "")
    except (OSError, ValueError):
        return ""


def _frame_appearance(record):
    keys = ("background", "mean_subject_luminance", "subject_pixels", "threshold", "deadband",
            "deadband_background", "policy")
    if record.get("background") not in ("black", "white") or record.get("policy") != "masked-rec709-display-luma-v1":
        return {}
    return {k: record[k] for k in keys if k in record}


def _parity_rows(parity) -> dict:
    """The backend rows of a parity mapping: rows with at least one shown field (not, e.g., an empty triage)."""
    return {backend: row for backend, row in (parity if isinstance(parity, dict) else {}).items()
            if isinstance(row, dict) and any(row.get(f) not in (None, "") for f in PARITY_FIELDS)}


@lru_cache(maxsize=None)
def _inspection_ledger(backend):
    from unienv_sim._coverage_ledger import entries

    return entries(backend, root=DOCS.parents[1])


# The legacy gate accepted these exact scoped readback gaps. Do not promote a generic coverage diagnosis.
_LEGACY_INSPECTIONS = {
    ("collision_geometry", "PhysX tensor view does not expose cooked hulls", "asset_parity.cooked_collision_readback"),
    ("collision_filter", "PhysX tensor view does not expose per-pair cooked filter state", "asset_parity.cooked_collision_readback"),
    ("actuator_response.impedance", "No public readback of same-pose live constraint impedance", "asset_parity.live_constraint_rows"),
    ("equality_parameters", "Checked part references do not pin the loaded USD closure for the transient oracle",
     "asset_parity.referenced_equality_oracle"),
}
_LEGACY_OVPHYSX_POSES = ("kinematics", "backend does not expose loaded link poses", None)


def _parity_inspection(row, backend, pid) -> dict:
    """Project inspection-only evidence into card notes without changing the original status or cause."""
    from unienv_sim._coverage_ledger import observation_key

    legacy = row.get("status") == "incomplete" and row.get("cause") == "coverage"
    current = row.get("status") in ("pass", "passed") and isinstance(row.get("inspection_notes"), list)
    if not (legacy or current):
        return {}
    ledger = _inspection_ledger(backend)
    evidence = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    items = evidence.get("items") if legacy else row["inspection_notes"]
    if not isinstance(items, list):
        return {}
    # The older normalizer set `admissible` for these observations only after native build and other checks
    # passed. The counters were not retained by every published envelope, but its full blocking items were.
    checks = row.get("checks", evidence.get("checks"))
    measured = checks is None or (isinstance(checks, dict) and all(isinstance(counts, dict) for counts in checks.values())
                                  and type(built := checks.get("native_build", {}).get("passed")) is int and built > 0
                                  and not any(counts.get("failed") or counts.get("approximated") for counts in checks.values()))
    attested = (legacy and row.get("admissible") is True and row.get("rung") == "loaded" and measured
                and not evidence.get("reason") and not row.get("give_up") and not row.get("tracking"))
    notes, signatures = [], set()
    for item in items:
        if not isinstance(item, dict):
            attested = False
            continue
        if legacy and (item.get("status") == "passed" or
                       item.get("status") == "skipped" and item.get("cause") == "not_applicable"):
            continue
        check, detail = item.get("check"), item.get("detail")
        if not all(isinstance(value, str) and value.strip() and _public(value, "inspection note", pid)
                   for value in (check, detail)):
            attested = False
            continue
        if current:
            key = item.get("ledger_key")
            entry = ledger.get(key, {}) if isinstance(key, str) else {}
            key = key if check in entry.get("coverage_checks", ()) else None
        else:
            native = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
            scoped = {**{k: native[k] for k in ("coverage", "limitation") if k in native}, **item}
            key = observation_key(scoped, backend, ledger, legacy=True)
            signature = (check, detail, key)
            signatures.add(signature)
            old_poses = backend == "ovphysx" and signature == _LEGACY_OVPHYSX_POSES and item.get("ledger_key") is None
            attested &= (item.get("status") == "unavailable" and
                         (item.get("cause") == "coverage" and old_poses or signature in _LEGACY_INSPECTIONS))
        # A null key is intentional: some older evidence named a check but had no ledger reference.
        note = {"check": check, "detail": detail, "ledger_key": key}
        if note not in notes:
            notes.append(note)
    if _LEGACY_OVPHYSX_POSES in signatures:
        attested &= {signature for signature in _LEGACY_INSPECTIONS
                     if signature[2] == "asset_parity.cooked_collision_readback"} <= signatures
    return {"inspection_notes" if current or attested else "coverage_gaps": notes} if notes else {}


def _parity_references(row, pid) -> list[dict]:
    """The named triage of a parity row: each attributed item's upstream reference (or adapter-refusal tracker)
    with its check and subject (``evidence.item_triage``), else the row's legacy ``evidence.reference``."""
    evidence = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}

    def text(value, what):
        return isinstance(value, str) and bool(value.strip()) and _public(value, what, pid)

    found = []
    for item in evidence.get("item_triage") if isinstance(evidence.get("item_triage"), list) else ():
        reference = item.get("reference") or item.get("tracking") if isinstance(item, dict) else None
        if text(reference, "parity reference"):
            entry = {"reference": reference, **{key: item[key] for key in ("check", "subject")
                                                if text(item.get(key), f"parity triage {key}")}}
            if entry not in found:
                found.append(entry)
    if not found and text(evidence.get("reference"), "parity reference"):
        found.append({"reference": evidence["reference"]})
    return found


def _parity_give_up(row, pid) -> dict:
    """Why a ``gave_up`` row stopped: its ``give_up.reason`` detail and reference (screened like the other fields)."""
    give_up = row.get("give_up") if isinstance(row.get("give_up"), dict) else {}
    reason = give_up.get("reason") if isinstance(give_up.get("reason"), dict) else {}
    return {key: reason[key] for key in ("detail", "reference")
            if isinstance(reason.get(key), str) and reason[key].strip() and _public(reason[key], f"give-up {key}", pid)}


def _staged(stages, meta, own) -> dict:
    """The release-stage sidecar of exactly this staged tree (same id, version and digest), else {}."""
    return (stages or {}).get((meta["id"], meta["version"], f"sha256:{own}"), {}) if own else {}


def _stage_sidecars(roots) -> dict:
    """{(id, version, digest): sidecar} for release stage dirs (``<stage>/<id>/<version>/sidecar.json``). Release
    staging moves a package's parity rows from package.json into its sidecar, so a staged tree shows them from here."""
    found = {}
    for root in filter(None, roots):
        for path in sorted(Path(root).expanduser().rglob("sidecar.json")):
            sidecar = json.loads(path.read_text(encoding="utf-8"))
            found.setdefault((sidecar.get("id"), sidecar.get("version"), sidecar.get("digest")), sidecar)
    return found


def _catalog_group(metadata):
    """The authored catalogue marker is independent of the package's physical kind or id."""
    extra = metadata.get("metadata")
    catalog = extra.get("catalog") if isinstance(extra, dict) else None
    return "test" if isinstance(catalog, dict) and catalog.get("group") == "test" else None


def _ovphysx_still(roots, kind, digest):
    from unienv_sim_assets.publish.ovrtx import _check_still

    if digest and digest not in NATIVE_VISUAL_CORRECTIONS:
        epoch, proof = _store_epoch(roots, OVPHYSX_STILL, kind, digest)
        for root, ready in roots:
            still = render_dir(root, OVPHYSX_STILL, kind, epoch=epoch) / "still.webp"
            if ready(still):
                try:
                    _check_still(still, still.with_suffix(".json"), digest, expected_route=OVPHYSX_STILL)
                except (OSError, ValueError, TypeError, AttributeError):
                    continue
                return still, proof
    return None


def _store_epoch(roots, route, kind, digest, *, animated=False):
    """The exporter has the render key, not the producer's IR. Trust only a matching receipt."""
    epoch_fn = _simulated_epoch if animated else render_epoch
    legacy = epoch_fn(route, kind, render_key=digest)
    if not animated and route in TRANSMISSION_STILLS and kind != "layout":
        proof, label = TRANSMISSION_STILLS[route], "OVRTX transmission"
    elif route in TEXTURE_TRANSFORM_EPOCH_STEP and kind != "layout":
        proof = {"render_epoch": epoch_fn(route, kind, render_key=digest, transformed=True), **_TEXTURE_PROOF}
        label = "transformed USD"
    else:
        return legacy, {}
    current = proof["render_epoch"]
    for root, ready in roots:
        still = render_dir(root, route, kind, epoch=current) / "still.webp"
        if ready(still):
            if not _ready_render(still, ready, digest, route, current, kind):
                raise ValueError(f"{digest}/{route}: invalid {label} receipt at epoch {current}")
            return current, proof
    return legacy, {}


def _card(package, sidecar, packages, store, files, stages=None, *, public_preview=True):
    """One package's snapshot entry; adds the media it shows to ``files`` (docs path -> source)."""
    meta, pid = package.metadata, package.metadata["id"]
    published = sidecar is not None
    part_pins = _part_refs(package, sidecar)
    parts = [packages.get(_key(ref), (None,))[0] for ref in part_pins]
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
        own = _own_digest(package, sidecar)
    except (OSError, ValueError, KeyError) as exc:  # a broken package still gets a card, without renders
        _say(f"cannot hash {pid}: {type(exc).__name__}")
        digest = own = None
    alias = meta.get("alias")
    media_package, media_sidecar = (package, sidecar)
    if alias:
        media_package, media_sidecar = packages.get(_key(part_pins[0]), (None, None))
    # Only read target media after verifying the exact dependency above.
    roots = ([*([(media_package.path / "renders", Path.is_file)] if media_sidecar and digest and media_package.path else []),
              *([(store / digest, _committed)] if store and digest else [])] if public_preview else [])
    media = {}
    is_layout = meta.get("kind") == "layout"
    for key, route in _card_routes(meta.get("kind")).items():
        renderer = RENDERERS[route]
        static, realized = _store_epoch(roots, route, meta.get("kind"), digest)
        found = [(outputs(render_dir(root, route, meta.get("kind"), epoch=static), animated=not is_layout), ready)
                 for root, ready in roots]
        if not is_layout and route == render_realization.ROUTE:
            aligned = []
            for root, ready in roots:
                local = outputs(render_dir(root, route, meta.get("kind"), epoch=render_realization.STILL_EPOCH), animated=False)
                if not ready(local["still"]):
                    continue
                try:
                    hashes = ((media_sidecar or {}).get("manifest") or {}).get("hashes")
                    _aligned_still(local["still"], digest, hashes=hashes)
                except (OSError, ValueError, TypeError, OverflowError):
                    continue
                aligned.append((local, ready))
                break
            if aligned or digest in NATIVE_VISUAL_CORRECTIONS:
                found = aligned  # Do not mistake a legacy/portable still or clip for the correction.
                if found:
                    realized = {"render_epoch": render_realization.STILL_EPOCH, "render_realization": render_realization.IDENTITY}
        if (not realized.get("render_realization") and not (route == render_realization.ROUTE and digest in NATIVE_VISUAL_CORRECTIONS)
                and route not in (FRAME, PREVIEW)):
            for root, ready in roots:
                if hit_v2 := _simulated_media(root, route, meta.get("kind"), digest, ready):
                    files_v2, motion_info = hit_v2
                    if realized and not _transformed_record(motion_info, route):
                        continue  # never pair a corrected still with an uncorrected clip
                    realized = motion_info
                    found.insert(0, (files_v2, ready))
                    break
        if route == render_realization.ROUTE and NESTED_VISUAL_CORRECTIONS.get(digest) == OVPHYSX_STILL:
            found = []  # A competing Newton still cannot stand in for this OvPhysX correction.
        epoch = realized.get("render_epoch", render_epoch(route, meta.get("kind"), render_key=digest))
        hit, ready = next(((f, ready) for f, ready in found
                           if _ready_render(f["still"], ready, digest, route, epoch, meta.get("kind"))),
                          (None, None))
        if hit is None and not is_layout and route == render_realization.ROUTE:
            if fallback := _ovphysx_still(roots, meta.get("kind"), digest):
                still, proof = fallback
                hit = {"still": still}
                route, renderer = OVPHYSX_STILL, RENDERERS[OVPHYSX_STILL]
                realized = {"renderer": route, **proof}
        if hit is None:
            continue
        folder = Path(MEDIA, *pid.split("/"), meta["version"], key)
        receipt = hit["still"].with_suffix(".json")
        note = "" if is_layout else renderer.note
        entry = {"still": (folder / "still.webp").as_posix(), "motion": None, "render_key": digest,
                 "note": note or (_frame_note(receipt) if route in (FRAME, PREVIEW) else _lighting_note(receipt)), **realized}
        if realized.get("motion_version") != SIMULATED_MOTION_VERSION:
            entry = {**nested_still(digest, route), **entry}
        if receipt.is_file():
            raw = json.loads(receipt.read_bytes())
            entry.update(_provenance(raw))
            if route == FRAME:
                entry.update(_frame_appearance(raw))
        files[entry["still"]] = hit["still"]
        if not alias and "motion" in hit and _ready_render(hit["motion"], ready, digest, route, epoch):
            entry["motion"] = (folder / "motion.webm").as_posix()
            files[entry["motion"]] = hit["motion"]
        media[key] = entry
    _keyframe_media(roots, pid, meta, digest, media, files)
    annotations = _annotations(meta)
    title = _title(meta)
    short = [a for a in annotations if len(a) <= 48 and a.lower() != title.lower()]
    source = _card_source(meta.get("attribution") or {}, meta.get("kind"), pid,
                          public_original=published and tier == "public" and not nc)
    parity = {backend: {**{f: str(row[f]) for f in PARITY_FIELDS
                           if row.get(f) not in (None, "") and _public(str(row[f]), f"parity {f}", pid)},
                        **_parity_inspection(row, backend, pid),
                        **({"references": references} if (references := _parity_references(row, pid)) else {}),
                        **({"give_up": give_up} if (give_up := _parity_give_up(row, pid)) else {})}
              for backend, row in (_parity_rows(meta.get("parity"))
                                   or _parity_rows(_staged(stages, meta, own).get("parity"))).items()}
    return {
        "id": pid, "version": meta["version"], "kind": meta.get("kind", ""), "title": title,
        "subtitle": next((a for a in reversed(short) if title.lower() in a.lower()), short[-1] if short else ""),
        "annotations": annotations, "tier": tier, "nc": nc, "licenses": sorted(labels), "license_rows": rows,
        "license_complete": bool(license_labels(meta.get("licenses"))) and all(
            p is not None and license_labels(p.metadata.get("licenses")) for p in parts),
        "source": source, "attribution": _attribution(meta), "parity": parity, "published": published,
        "snippet": {"repo": REPOS[tier], "ref": f"{pid}@{_caret(meta['version'])}",
                    "local": None if published else f"local://{pid}@{meta['version']}"},
        "media": media, "render_key": digest, "digest": own,
        **({"group": group} if (group := _catalog_group(meta)) else {}),
        **({"alias_of": part_pins[0], "scale": alias.get("scale", 1.)} if alias else {}),
        **({"mass": alias["mass"]} if alias and "mass" in alias else {}),
        **({"variant_of": variant} if (variant := meta.get("metadata", {}).get("variant_of")) else {}),
        **({"layout_parts": part_pins} if meta.get("kind") == "layout" else {}),
    }


def _keyframe_media(roots, pid, meta, digest, media, files):
    """Find committed stills per pose, with the package's own media taking precedence per pose."""
    kind = meta.get("kind")
    if kind not in KEYFRAME_KINDS:
        return
    for root, ready in roots:
        base = render_dir(root, KEYFRAME, kind)
        for still in sorted(base.glob("*/still.webp")):
            if not ready(still):
                continue
            provenance = still.with_suffix(".json")
            try:
                record = json.loads(provenance.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(record, dict) or record.get("content_hash") != digest:
                continue
            name, order = record.get("keyframe"), record.get("order")
            if not isinstance(name, str) or _keyframe_token(name) != still.parent.name:
                continue
            key = KEYFRAME_CLASS + still.parent.name
            if key in media:
                continue
            folder = Path(MEDIA, *pid.split("/"), meta["version"], key)
            entry = {"still": (folder / "still.webp").as_posix(), "motion": None, "render_key": digest,
                     "note": _lighting_note(provenance), "keyframe": name, **_provenance(record),
                     "keyframe_index": order.index(name) if isinstance(order, list) and name in order else None}
            files[entry["still"]] = still
            media[key] = entry


def _keyframe_fields(entry, key) -> dict:
    """Validated pose metadata from a render record, including its display order."""
    name, index = entry.get("keyframe"), entry.get("keyframe_index")
    if not isinstance(name, str) or key != KEYFRAME_CLASS + _keyframe_token(name):
        return {}
    return {"keyframe": name, "keyframe_index": index if type(index) is int and index >= 0 else None}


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
             for item in api.list_repo_tree(repo, repo_type="dataset", recursive=True, expand=False, revision=head)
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
    """Render catalogue: preserve old version rows and keep marked test assets in a separate table."""
    rows, tests = {}, {}
    if head is not None:
        try:
            text = Path(api.hf_hub_download(repo, "renders/README", repo_type="dataset", revision=head)).read_text(encoding="utf-8")
            main, _, test_section = text.partition(README_TESTS)
            for old, table in ((main, rows), (test_section, tests)):
                table.update((tuple(line.split("|")[1:3]), line) for line in old.splitlines() if line.startswith("| `"))
        except Exception:  # noqa: BLE001 -- a missing or unreadable README is rebuilt from this export
            rows, tests = {}, {}
    for card in cards:
        if card["media"]:
            tier = "NC" if card["tier"] == "nc" or card["nc"] else "public"
            line = (f"| `{card['id']}` | {card['version']} | {', '.join(card['licenses']) or 'none recorded'} | {tier} "
                    f"| {card['attribution']} |")
            key = tuple(line.split("|")[1:3])
            table, other = (tests, rows) if card.get("group") == "test" else (rows, tests)
            other.pop(key, None)
            table[key] = line
    text = README_HEAD + "\n".join(rows[key] for key in sorted(rows)) + "\n"
    if tests:
        text += README_TESTS + README_TABLE + "\n".join(tests[key] for key in sorted(tests)) + "\n"
    return text


def _identity(render_key, route, kind=None, *, transformed=False, simulated=False) -> dict:
    """What makes two renders of one class interchangeable: the exact package digest (and, for an
    assembled package, its parts' digests), the renderer epoch, the showcase motion and the lighting environment."""
    correction = {} if simulated else nested_still(render_key, route)
    return {"render_key": render_key, "renderer": route, "render_epoch": render_epoch(
                route, kind, render_key=render_key, transformed=transformed),
            **(_TEXTURE_PROOF if transformed else {}), **_subset_proof(render_key, route),
            **({"motion_version": MOTION_VERSION} if route != KEYFRAME else {}), "env": _render_environment(kind),
            **correction, **({"motion": False} if correction or route == OVPHYSX_STILL or kind == "layout" else {})}


def _remote_identity(record, render_key, route, kind, entry):
    """A settled simulated clip wins over a still-only/legacy store view."""
    transformed = _transformed_record(record, route) or _transformed_record(entry, route)
    simulated = (route not in (FRAME, PREVIEW, KEYFRAME, OVPHYSX_STILL)
                 and (record.get("motion_version") == SIMULATED_MOTION_VERSION
                      or (entry and entry.get("motion_version") == SIMULATED_MOTION_VERSION)))
    result = _identity(render_key, route, kind, transformed=transformed, simulated=simulated)
    if kind == "layout":
        return result
    if not simulated and route in TRANSMISSION_STILLS and any(
            "ovrtx_transmission" in (row or {}) for row in (record, entry)):
        result.update(TRANSMISSION_STILLS[route], motion=False)
    if route in RERENDER_EPOCHS and record.get("rerender") and not simulated:
        result.update(render_epoch=RERENDER_EPOCHS[route], motion=False)
    if route == render_realization.ROUTE and (render_key in NATIVE_VISUAL_CORRECTIONS
            or (entry and entry.get("render_realization") == render_realization.IDENTITY)
            or (record.get("render_epoch") == render_realization.STILL_EPOCH
                and record.get("render_realization") == render_realization.IDENTITY)):
        result.update(render_epoch=render_realization.STILL_EPOCH, render_realization=render_realization.IDENTITY, motion=False)
        return result
    if simulated:
        result.update(motion_version=SIMULATED_MOTION_VERSION,
                      render_epoch=_simulated_epoch(route, kind, render_key=render_key, transformed=transformed))
    return result


def _simulated_media(root, route, kind, digest, ready):
    if kind == "layout":
        return None
    epoch, proof = _store_epoch([(root, ready)], route, kind, digest, animated=True)
    local = outputs(render_dir(root, route, kind, epoch=epoch), animated=True,
                    motion_version=SIMULATED_MOTION_VERSION)
    if not all(_ready_render(path, ready, digest, route, epoch) for path in local.values()):
        return None
    still, clip = [json.loads(local[name].with_suffix(".json").read_bytes()) for name in ("still", "motion")]
    identity = ("content_hash", "renderer", "render_epoch", "motion_version", "showcase")
    if (tuple(clip.get(k) for k in identity[:-1]) != (digest, route, epoch, SIMULATED_MOTION_VERSION)
            or not isinstance(clip.get("showcase"), dict)
            or any(still.get(k) != clip[k] for k in identity)):
        raise ValueError(f"Incorrect simulated motion provenance for {digest}/{route}")
    return local, {**proof, **_provenance(still), **{k: clip[k] for k in identity[2:]}}


def _record(entry, route, kind=None) -> dict:
    identity = _identity(entry["render_key"], route, kind, transformed=_transformed_record(entry, route),
                         simulated=entry.get("motion_version") == SIMULATED_MOTION_VERSION)
    if route in TRANSMISSION_STILLS and "ovrtx_transmission" in entry and entry["motion"] is None:
        identity.update(TRANSMISSION_STILLS[route])
    if route == render_realization.ROUTE and entry.get("render_realization") == render_realization.IDENTITY:
        identity.update(render_epoch=render_realization.STILL_EPOCH, render_realization=render_realization.IDENTITY)
    if entry.get("motion_version") == SIMULATED_MOTION_VERSION and route not in (FRAME, PREVIEW, KEYFRAME, OVPHYSX_STILL):
        identity.update(render_epoch=entry["render_epoch"], motion_version=SIMULATED_MOTION_VERSION)
    if route in RERENDER_EPOCHS and entry.get("rerender") and entry["motion"] is None:
        identity["render_epoch"] = RERENDER_EPOCHS[route]
        identity["rerender"] = entry["rerender"]
    return {**identity, "motion": entry["motion"] is not None, "note": entry["note"], **_provenance(entry),
            **({"showcase": entry["showcase"]} if "showcase" in entry else {}),
            **(_frame_appearance(entry) if route == FRAME else {}),
            **({k: entry[k] for k in ("keyframe", "keyframe_index")} if route == KEYFRAME else {})}


def _record_bytes(entry, route, kind=None) -> bytes:
    return (json.dumps(_record(entry, route, kind), indent=1, sort_keys=True) + "\n").encode()


#: One-time corrections to published render folders, each approved individually; not a rule. Each entry names one
#: class folder of one published version, the render key it wrongly shows and the published one that replaces it.
CORRECTIONS = {
    (pid, version, key): (old, new, reason)
    for pid, version, old, new, reason in (
        ("objects/gso/2_of_jenga_classic_game", "0.1.0",
         "4cc221ee5b48920aa01debd132b6d47bfd7e6d67e5f612c2040969443b707c2c",
         "d92709a44c5f88127c1c71600fc082fc000fb31638839f4043045acac4391b5e",
         "media were rendered from a pre-publish staging that doesn't match the published digest (approved 2026-12-08)"),
        ("robots/parts/eefs/wuji2_left", "0.1.0",
         "f15f73d435eca01a7b1206f0feceb0e88a507b5c8945dae65d9aeb264eb857f0",
         "5baecb59ab7528c1514f94452790c3a957185e3a6c5d17c2deb476e0be077e53",
         ("media were rendered from a pre-publish staging (Kit SDF overlay) that doesn't match the published digest "
          "(approved 2026-12-09)")),
        ("robots/parts/eefs/wuji2_right", "0.1.0",
         "7a03e1e15b2f9f9ab8c658f2b77a2124dc0265fa3cfe055c2a330f017e5c0d7a",
         "02a3993b2516a34fbb771a68f6860055b57846d021e8df2f5493f2633cc71e33",
         ("media were rendered from a pre-publish staging (Kit SDF overlay) that doesn't match the published digest "
          "(approved 2026-12-09)")),
    )
    for key in ("frame", "raster-no-pbr", "raster-pbr", "ray-traced-pbr")
}
# These approvals exclude Filament. Its historic bytes stay frozen and unlinked.
CORRECTIONS.update({
    (pid, "0.1.0", klass): (old, digest, reason)
    for pid, old, digest, reason in (
        ("objects/abo/b00x4sccfg",
         "d5132adf9bbb00108c48436072aac26fd6c4c8fe25ace86e2afccbb56e230a98",
         "d339e3b06682a99088e953fe82f42bff56bb9ea75c7952ba62be758b0ed0ca5f",
         "Pre-release ABO renders did not match the first published NC digest (approved 2026-12-09)."),
        ("robots/assembled/marvin_dual",
         "731b45b7694a055246c0cdcdb5e3169c7454acd74f2ae7cc9418541f4584cfd5",
         "d482b20a6921a0001936e76d26a260c76276a163542718bc5b4ca9b0cf7b5a64",
         "Pre-release Marvin recipe did not match the first published NC recipe (approved 2026-12-09)."),
        ("robots/parts/arms/marvin_left",
         "d27fc4eb09ecede6e6f5f76c2121a59965ab9023ba251c9475ddd894b2235e37",
         "ae6f4ccd373952455b2bd3d3a1cb9988b41055578d9293bf02466109f3f5c8f0",
         "Pre-release Marvin render did not match the first published NC digest (approved 2026-12-09)."),
        ("robots/parts/arms/marvin_right",
         "e69e1e263bf17b6c51b11c2123ce66815e07a70a88498353879165204a19e002",
         "74a6ad85c438242715aa5fe03f566c5f507dd49eb67893820b5509eff8c37084",
         "Pre-release Marvin render did not match the first published NC digest (approved 2026-12-09)."),
    )
    for klass in ("frame", "raster-no-pbr", "ray-traced-pbr")
})
CORRECTIONS.update({
    ("objects/gso/ace_coffee_mug_kristen_16_oz_cup", "0.1.0", klass): (
        "97c736ea34b17192e3968beba9a33057893c1833926017f3fe0c3eba1e4c77b9",
        "f34ff968462a24bd1bc10df6b94c7d2f107d31b0671b50002305e4923d019cd6",
        f"Pre-release {name} still is not from the first published GSO digest (approved 2026-12-10).",
    )
    for klass, name in (("ray-traced-pbr", "OVRTX"), ("raster-no-pbr", "MuJoCo GL"), ("frame", "Frame"),
                        ("raster-pbr", "MuJoCo Filament"))
})


def _corrected(record, entry, card, key, published) -> bool:
    """A recorded one-time correction: this exact folder, from exactly the recorded wrong render key, to the
    published digest's own render (whose render key, for an assembled package, also covers its pinned parts)."""
    old, want, _ = CORRECTIONS.get((card["id"], card["version"], key), (None, None, None))
    return bool(old and record and entry and record.get("render_key") == old and card["digest"] == published
                and want == published and entry["render_key"] == card["render_key"])


def _epoch_bump(record, entry, route, card, published) -> bool:
    """The one exception to a published version's frozen folders: a pipeline fix re-rendered it at a higher
    renderer epoch, recorded in render.json, from the very package digest that was published."""
    return bool(record and entry and card["digest"] == published and entry["render_key"] == card["render_key"]
                and record.get("renderer") == route and record.get("render_key") == entry["render_key"]
                and type(record.get("render_epoch")) is int and record["render_epoch"] >= 1  # not a JSON bool
                and _record(entry, route, card.get("kind"))["render_epoch"] > record["render_epoch"])


def _frozen_at(frozen) -> dict:
    """{normalised renders/<id>/<version>: published digest} for the Hub's published versions."""
    return {posixpath.normpath(f"{MEDIA}/{pid}/{version}"): digest for (pid, version), digest in frozen.items()}


def _off_recipe(cards, frozen, held, recipe_key) -> list:
    """Cards of published versions, not held, whose render key is not the published recipe's: a leaf's key is its
    published digest; an assembly's combines the part digests the Hub recipe pins (``recipe_key``), so parts staged
    here under the same id@version with another digest make it differ, and so does a recipe that cannot be read."""
    off = []
    for card in cards:
        published = frozen.get((card["id"], card["version"]))
        if card["id"] in held or published is None or card["render_key"] == card["digest"] == published:
            continue
        if (want := recipe_key(card["id"], card["version"])) != card["render_key"]:
            off.append(f"{card['id']}@{card['version']}: {card['render_key']} (published recipe: {want})")
    return off


def _published_mismatch(frozen, cards, folders, new, record_at, hub_key, *, keys=None) -> list:
    """Every existing class folder of every published version (held, unlisted and older versions too) whose
    render.json is missing, not an object, or shows a render key other than the published recipe's, unless this
    export rewrites it. A leaf card showing the published digest needs no recipe (its key is that digest); any
    other version's key comes from ``hub_key(id, version)``, the published recipe with its pinned part digests
    (None when it cannot be worked out, which is reported too). Optional keys restrict the audit to a delta."""
    leaves = {(card["id"], card["version"]) for card in cards
              if card["digest"] and card["render_key"] == card["digest"] == frozen.get((card["id"], card["version"]))}
    found = []
    by_base = {}
    for folder in folders:
        if f"{folder}/{RECORD}" not in new:
            by_base.setdefault(posixpath.dirname(folder), []).append(folder)
    for pid, version in sorted(frozen.keys() if keys is None else frozen.keys() & set(keys)):
        base = posixpath.normpath(f"{MEDIA}/{pid}/{version}")
        for folder in sorted(by_base.get(base, ())):
            want = frozen[(pid, version)] if (pid, version) in leaves else hub_key(pid, version)
            record = record_at(folder)
            shows = record.get("render_key") if isinstance(record, dict) else None
            if want is None or shows != want:
                found.append({"folder": folder, "shows": shows, "published": want})
    return found


def _hub_render_key(api, pid, version, recipes, cache, sources=None):
    """Compute the exact indexed recipe's key; return None if any pin cannot be verified."""
    from unienv_sim_assets.ref import Version, parse_ref

    pin = recipes.get((pid, version))
    if pin is None or not _release_revision(pin.release):
        return None
    key = (pin.repo, pin.release, pid, version, pin.digest)
    if key in cache:
        return cache[key]
    cache[key] = None  # Prevent cycles and cache failed lookups within this export.
    try:
        name = f"packages/{pid}/{version}/sidecar.json"
        if sources is None:
            path = api.hf_hub_download(pin.repo, name, repo_type="dataset", revision=pin.release)
            sidecar = json.loads(Path(path).read_bytes())
        else:
            # Still prove the indexed release's recipe, but read bytes only at the pinned source head.
            item, = api.get_paths_info(pin.repo, [name], repo_type="dataset", revision=pin.release)
            source = sources[pin.repo]
            sidecar = source.sidecar(pid, version)
            if item.path != name or source.blob_id(pid, version) != item.blob_id:
                return None
    except Exception:  # noqa: BLE001 - an inaccessible indexed sidecar is not an alternate-tier lookup
        return None
    if not isinstance(sidecar, dict) or (sidecar.get("id"), sidecar.get("version"), sidecar.get("tier"),
                                        sidecar.get("digest")) != (pid, version, pin.tier, f"sha256:{pin.digest}"):
        return None
    parts = sidecar.get("parts")
    if not isinstance(parts, dict):
        return None
    children = []
    for ref in parts.values():
        try:
            part = parse_ref(ref)
            if not part.repo or not part.spec or not part.digest:
                return None
            part_version = str(Version.parse(part.spec.removeprefix("=")))  # exact only, not a range
        except ValueError:
            return None
        repo = part.repo if "/" in part.repo else f"UniEnvOrg/{part.repo}"
        child = recipes.get((part.id, part_version))
        if (child is None or child.repo != repo or part.digest != f"sha256:{child.digest}"
                or (pin.tier == "public" and child.tier != "public")):
            return None
        child_key = _hub_render_key(api, part.id, part_version, recipes, cache, sources)
        if child_key is None:
            return None
        children.append(child_key)
    if "alias" in sidecar.get("manifest", {}):
        if parts.keys() != {"alias"} or sidecar["manifest"]["alias"].get("of") != parts["alias"]:
            return None
        cache[key] = children[0]
    else:
        cache[key] = combine(pin.digest, children)
    return cache[key]


# Hub paths-info accepts 1,000 form parameters: get_paths_info sends expand plus up to 999 paths.
_PATHS_PER_REQUEST = 999


def _check_metadata(repo, revision, writes):
    from huggingface_hub import HfApi, RepoFile

    api = HfApi(token=False)
    paths = sorted(writes)
    for start in range(0, len(paths), _PATHS_PER_REQUEST):
        batch = paths[start:start + _PATHS_PER_REQUEST]
        missing = set(batch)
        for item in api.get_paths_info(repo, batch, repo_type="dataset", revision=revision):
            if not isinstance(item, RepoFile) or item.path not in missing:
                raise SystemExit(f"export-docs: unexpected metadata entry for {item.path} at {revision}")
            missing.remove(item.path)
            data = writes[item.path]
            if item.lfs is not None:
                matches = item.lfs.size == len(data) and item.lfs.sha256 == sha256(data).hexdigest()
            else:
                matches = item.blob_id == _blob_sha(data)
            if item.size != len(data) or not matches:
                raise SystemExit(f"export-docs: metadata readback failed for {item.path} at {revision}")
        if missing:
            raise SystemExit(f"export-docs: metadata readback missing {min(missing)} at {revision}")


def _readback(api, repo, revision, writes, remote, mode):
    paths = writes.keys()
    if mode == "metadata":
        _check_metadata(repo, revision, writes)
        # Exercise anonymous serving as well as Git/LFS identity. Seed by the immutable commit.
        required = {p for p in writes if p in remote or p.startswith("catalog/") or p == "renders/README"}
        others = sorted(paths - required)
        sample = random.Random(revision).sample(others, min(64, len(others)))
        _say(f"byte readback: {len(required)} required, {len(sample)} sampled; seed={revision}")
        paths = sorted(required) + sample
    for path in paths:
        readback = api.hf_hub_download(repo, path, repo_type="dataset", revision=revision, token=False)
        if Path(readback).read_bytes() != writes[path]:
            raise SystemExit(f"export-docs: byte readback failed for {path} at {revision}")


def _media_batches(writes, limit):
    """Keep each class's media and record together, with the version table last."""
    if type(limit) is not int or limit < 1:
        raise ValueError("max_files_per_commit must be a positive integer")
    batches = []
    paths = sorted(writes, key=lambda p: (p in ("README.md", "renders/README"), posixpath.dirname(p), p))
    for folder, group in groupby(paths, posixpath.dirname):
        files = {p: writes[p] for p in group}
        if len(files) > limit:
            raise ValueError(f"max_files_per_commit too small for {folder}: need {len(files)}")
        if not batches or len(batches[-1]) + len(files) > limit:
            batches.append({})
        batches[-1].update(files)
    return batches


def _listed_stills(rerender, previous, frozen, recipe_key, record_at, store, remote):
    """Only advance both pre-existing static raster classes. Never fill a deferral or detach a clip."""
    current = {c["id"]: c for c in previous}
    writes, updates = {}, {}
    for pid, (version, digest) in rerender.pins.items():
        card = current.get(pid)
        if (not card or (card["version"], card["digest"]) != (version, digest)
                or frozen.get((pid, version)) != digest or recipe_key(pid, version) != card["render_key"]
                or card.get("correction_pending") or card.get("no_public_preview") or card["kind"] == "layout"):
            raise SystemExit(f"export-docs: invalid rerender pin {pid}@{version}")
        key, kind = card["render_key"], card["kind"]
        for route, epoch in RERENDER_EPOCHS.items():
            klass = class_key(RENDERERS[route])
            folder = f"{MEDIA}/{pid}/{version}/{klass}"
            still = f"{folder}/still.webp"
            old = card["media"].get(klass)
            record = record_at(folder)
            target = render_dir(store / key, route, kind, epoch=epoch) / "still.webp"
            if (not old or old.get("motion") or still not in remote or f"{folder}/motion.webm" in remote
                    or not record or record.get("motion") is not False or _card_routes(kind).get(klass) != route
                    or not _committed(target)):
                raise SystemExit(f"export-docs: expected existing static class and new rerender: {folder}")
            proof = json.loads(target.with_suffix(".json").read_bytes())
            expected = {"content_hash": key, "renderer": route, "render_epoch": epoch, "frames": 1,
                        "motion_version": MOTION_VERSION, "rerender": rerender.marker}
            if (any(proof.get(k) != v for k, v in expected.items()) or not all(
                    isinstance(proof.get(k), str) and proof[k] for k in ("importer", "importer_version"))
                    or _key(proof["ref"]) != (pid, version) or not _matches_subset_proof(proof, key, route)):
                raise SystemExit(f"export-docs: wrong rerender provenance: {folder}")
            entry = {"still": still, "motion": None, "render_key": key, "render_epoch": epoch,
                     "note": RENDERERS[route].note, "rerender": rerender.marker, **_provenance(proof),
                     **(_TEXTURE_PROOF if _transformed_record(proof, route) else {})}
            if not _epoch_bump(record, entry, route, card, digest):
                raise SystemExit(f"export-docs: frozen rerender folder: {folder}")
            data = target.read_bytes()
            if not _same(remote[still], data):
                writes[still] = data
            writes[f"{folder}/{RECORD}"] = _record_bytes(entry, route, kind)
            updates[folder] = (card, klass, entry)
    for card, klass, entry in updates.values():
        card["media"][klass] = entry
    return writes, list(updates)


def _pace_hub(export):
    @wraps(export)
    def run(store, published_roots=(), *args, **kwargs):
        if "hub" not in published_roots:
            return export(store, published_roots, *args, **kwargs)
        from _catalogue_source import meter
        from huggingface_hub import get_session

        before = meter.git_requests
        hooks = get_session().event_hooks["request"]
        hooks.append(meter.request)
        try:
            result = export(store, published_roots, *args, **kwargs)
            result["git_http_requests"] = meter.git_requests - before
            return result
        finally:
            hooks.remove(meter.request)
    return run


@_pace_hub
def export_docs(store: Path | None, published_roots=(), docs: Path = DOCS, repo: str = RENDERS_REPO,
                dry_run: bool = False, exclude=(), hold=(), stage_roots=(), *, live=False,
                catalogue_seed=None, filament_pending=(), refresh_previous_frame=False, historic_frame_cards=(),
                refresh_motion=(), historic_motion_cards=(), refresh_gl_stills=False, historic_gl_cards=(),
                refresh_filament_stills=False, adopt_filament_stills=False, support_only=(), preview_pending=None,
                audit_all_render_records=False, rerender=None, published_pins=None,
                max_files_per_commit: int = MAX_FILES_PER_COMMIT, readback: str = "metadata") -> dict:
    """Upload the displayed media of each package's latest stable version in bounded commits,
    then write the card snapshot with URLs pinned to the last media commit.

    Per class folder: identical bytes are reused; media whose ``render.json`` shows this exact
    render key are kept even when this store has none or rendered other bytes; anything else is
    uploaded, replacing the folder. A package version published on the Hub is add-only: a class folder
    it does not have yet is uploaded (the card's digest is its published one), and any change to an
    existing folder stops the export."""
    import _asset_catalogue as catalogue
    from huggingface_hub import CommitOperationAdd, HfApi
    from unienv_sim_assets.ref import Version

    if readback not in ("metadata", "full"):
        raise ValueError("readback must be metadata or full")
    if adopt_filament_stills and not refresh_filament_stills:
        raise SystemExit("export-docs: --adopt-filament-stills requires --refresh-filament-stills")
    from _catalogue_source import git_blobs, read_pins

    hub = "hub" in published_roots
    if hub and (list(published_roots) != ["hub"] or not store or any(stage_roots)):
        raise SystemExit("export-docs: --published hub requires --store, without mirrors or stages")
    selection = read_pins(published_pins) if published_pins is not None else None
    if selection and (not live or not published_roots or not store or any(stage_roots) or support_only or hold
                      or exclude or catalogue_seed or rerender or refresh_gl_stills or refresh_filament_stills
                      or refresh_previous_frame or refresh_motion or preview_pending is not None):
        raise SystemExit("export-docs: use --published-pins with --published and --store alone")
    api = HfApi()
    head, remote = _remote(api, repo)
    inventory, recipes = [], {}
    sources = {} if hub else None
    frozen = _hub_published(api, inventory=inventory, recipes=recipes, **({"sources": sources} if hub else {}))
    owners = catalogue.source_repos((pid, REPOS[tier]) for pid, _, tier, _, _ in inventory)
    if selection:
        for pid, (version, digest) in selection.items():
            if frozen.get((pid, version)) != digest.removeprefix("sha256:"):
                raise SystemExit(f"export-docs: pin not on Hub: {pid}@{version}")
    packages = _published(list(sources.values()) if hub else published_roots, owners=owners, selection=selection)
    for package in (() if hub or selection else discover()):
        packages.setdefault(_key(package.ref), (package, None))
    if rerender and (not live or not store or packages or refresh_filament_stills or refresh_gl_stills
                     or refresh_previous_frame or refresh_motion or historic_gl_cards or historic_frame_cards
                     or historic_motion_cards or preview_pending is not None or catalogue_seed or support_only
                     or filament_pending or hold or exclude):
        raise SystemExit("export-docs: rerender separately using only the live catalogue and a store")
    if refresh_filament_stills and (not live or not store or packages or refresh_gl_stills or historic_gl_cards
                                   or refresh_previous_frame or refresh_motion or preview_pending is not None
                                   or catalogue_seed or support_only or filament_pending):
        raise SystemExit("export-docs: refresh Filament separately using only the live catalogue and a store")
    restricted, versions = set(), {}

    def check_source(card):
        if card["id"] in owners:
            try:
                catalogue.check_card_source(card, owners[card["id"]])
            except ValueError as exc:
                raise SystemExit(f"export-docs: {exc}") from exc

    if live:
        restricted.update(pid for pid, _, tier, _, _ in inventory if tier == "nc")
        for pid, version, tier, yanked, digest in inventory:
            if yanked is None:
                versions.setdefault(pid, []).append({"version": version, "repo": REPOS[tier], "digest": digest})
    previous = None
    preview_keys = set()
    if preview_pending is not None:
        if not live or refresh_previous_frame or refresh_gl_stills or refresh_motion:
            raise SystemExit("export-docs: preview pending requires a separate live catalogue export")
        try:
            preview_keys = set(catalogue.preview_approval(preview_pending))
        except (ValueError, TypeError) as exc:
            raise SystemExit(f"export-docs: invalid preview pending approval: {exc}") from exc
    supporting = set()
    if support_only:
        if not live:
            raise SystemExit("export-docs: --support-only requires a live catalogue")
        if refresh_previous_frame or refresh_motion or (refresh_gl_stills and historic_gl_cards):
            raise SystemExit("export-docs: use --support-only on a separate export from media refreshes")
        previous = catalogue.load_previous(api, repo, head, remote)
        already_live = {(c["id"], c["version"]): c["digest"] for c in previous
                        if c.get("published") and not c.get("correction_pending")}
        pinned_parts = {ref for package, sidecar in packages.values() if sidecar
                        for ref in _part_refs(package, sidecar)}
        for ref in support_only:
            key = _key(ref)
            entry = packages.get(key)
            if (not entry or not entry[1] or ref != entry[0].ref or ref not in pinned_parts
                    or not already_live.get(key) or _own_digest(*entry) != already_live[key]
                    or frozen.get(key) != already_live[key]):
                raise SystemExit(f"export-docs: not an exact published dependency with a live card: {ref}")
            # With static GL, a closure-only ref must be explicitly held outside refresh.
            if refresh_gl_stills and key[0] not in hold:
                raise SystemExit("export-docs: GL requires explicit hold on each support-only ID")
            supporting.add(key)
    defaults = {pid: catalogue.default_version(row["version"] for row in rows) for pid, rows in versions.items()}
    latest = {}
    for (pid, version), entry in packages.items():  # the latest stable version; published wins a tie
        if selection and (pid not in selection or version != selection[pid][0]):
            continue  # automatic closure only
        if (pid, version) in supporting or any(fnmatch(pid, pattern) for pattern in exclude):
            continue
        ver = Version.parse(version)
        if ver.prerelease or (live and version != defaults.get(pid)):
            continue
        rank = (ver.precedence, version, entry[1] is not None)
        if pid not in latest or rank > latest[pid][0]:
            latest[pid] = (rank, entry)
    if selection and latest.keys() != selection.keys():
        raise ValueError(f"Not current stable pins: {sorted(selection.keys() - latest.keys())}")
    files = {}
    stages = _stage_sidecars(stage_roots)
    cards = []
    for _, (package, sidecar) in sorted(latest.values(), key=lambda item: item[1][0].metadata["id"]):
        note = (catalogue.gated_preview_note({**sidecar, "published": True,
                                             "digest": sidecar.get("digest", "").removeprefix("sha256:")})
                if live and sidecar else None)
        card = _card(package, sidecar, packages, None if note else store, files, stages,
                     **({"public_preview": False} if note else {}))
        check_source(card)
        if live:
            if note:
                card["no_public_preview"] = note
            card.update(catalogue.compatibility(package.metadata))
            if card.get("nc") or card.get("tier") == "nc":
                restricted.add(card["id"])
        cards.append(card)
    catalogue.link_designs(cards)
    for card in cards:  # held: listed, but no media uploaded or shown yet
        if any(fnmatch(card["id"], pattern) for pattern in hold):
            prefix = f"{MEDIA}/{card['id']}/"
            files = {path: source for path, source in files.items() if not path.startswith(prefix)}
            card["media"] = {}
            if live:
                card["correction_pending"] = True
                if frozen.get((card["id"], card["version"])) == card["digest"]:
                    card["published"] = True
    if bad := [f"{card['id']!r}@{card['version']!r}" for card in cards if not _canonical(card["id"], card["version"])]:
        raise SystemExit("export-docs: these packages have non-canonical ids or versions; stopping:\n  " + "\n  ".join(bad))
    records = {}
    held = {card["id"] for card in cards if any(fnmatch(card["id"], pattern) for pattern in hold)}
    if stale := [f"{card['id']}@{card['version']}" for card in cards if card["id"] not in held
                 and (card["id"], card["version"]) in frozen and card["digest"] != frozen[(card["id"], card["version"])]]:
        # a published version's frozen folders show only its published digest; never this other package
        raise SystemExit("export-docs: these package versions are published on the Hub with another digest, so their "
                         "frozen render folders cannot show this card's package (export from the published "
                         "package):\n  " + "\n  ".join(stale))
    hub_keys = {}
    recipe_key = lambda pid, version: _hub_render_key(api, pid, version, recipes, hub_keys, sources)
    if off := _off_recipe(cards, frozen, held, recipe_key):
        # its parts as staged here are not the ones the published recipe pins: no folder of it may be written
        raise SystemExit("export-docs: these published versions' cards resolve parts other than the ones their "
                         "published recipe pins, so their render key is not the published one (stage the pinned "
                         "parts, or hold them):\n  " + "\n  ".join(off))
    for card in cards:  # the Hub index, not only a local A4 copy, says which versions are published
        if card["digest"] and frozen.get((card["id"], card["version"])) == card["digest"]:
            card["published"] = True
            card["snippet"]["local"] = None

    if hub and selection and repo == RENDERS_REPO:
        # As for sidecars, fetch only ordinary Git JSON blobs by their pinned IDs.
        bases = {f"{MEDIA}/{c['id']}/{c['version']}" for c in cards}
        paths = {path: oid for path, (lfs, oid) in remote.items()
                 if not lfs and path.endswith(f"/{RECORD}") and path.rsplit("/", 2)[0] in bases}
        blobs = dict(git_blobs(api.endpoint, repo, paths.values(), head))
        for path, oid in paths.items():
            record = json.loads(blobs[oid])
            records[path] = record if isinstance(record, dict) else None

    def record_at(folder):  # the uploaded render.json of a class folder, or None
        path = f"{folder}/{RECORD}"
        if path in remote and path not in records:
            try:
                records[path] = json.loads(Path(api.hf_hub_download(repo, path, repo_type="dataset", revision=head))
                                           .read_text(encoding="utf-8"))
            except (OSError, ValueError):
                records[path] = None
            if not isinstance(records[path], dict):  # an array or scalar shows no render key
                records[path] = None
        return records.get(path)

    folders = {path.rsplit("/", 1)[0] for path in remote}  # class folders that already hold a file
    frozen_at = _frozen_at(frozen)
    new, reused, kept, replaced, conflicts, corrected = {}, 0, [], [], [], []
    pose_folders = {}
    for folder in folders:
        base, key = posixpath.split(folder)
        if key.startswith(KEYFRAME_CLASS) and f"{folder}/still.webp" in remote:
            pose_folders.setdefault(base, set()).add(key)
    for card in (card for card in cards if card["id"] not in held and not card.get("no_public_preview")):
        kind = card.get("kind")
        base = posixpath.normpath(f"{MEDIA}/{card['id']}/{card['version']}")
        routes = _card_routes(kind)
        if kind in KEYFRAME_KINDS:
            pose_keys = pose_folders.get(base, set()) | {key for key in card["media"] if key.startswith(KEYFRAME_CLASS)}
            routes.update(dict.fromkeys(sorted(pose_keys), KEYFRAME))
        for key, route in routes.items():
            folder = f"{base}/{key}"
            entry = card["media"].get(key)
            route = (entry or {}).get("renderer", route)
            if key == "ray-traced-pbr" and (card["id"], card["version"], card["digest"]) in preview_keys:
                from unienv_sim_assets.publish.ovrtx import _check_still

                source = files.get((entry or {}).get("still"))
                try:
                    if not source or not _committed(source):
                        raise ValueError("current stock OVRTX still required")
                    receipt = source.with_suffix(".json")
                    _check_still(source, receipt, card["render_key"], expected_route=route)
                    proof = json.loads(receipt.read_bytes())
                    current = _record(entry, route, kind)["render_epoch"]
                    if (proof.get("render_epoch") != current or proof.get("frames") != 1 or entry.get("motion")):
                        raise ValueError("expected current-epoch single-frame OVRTX evidence")
                except (OSError, ValueError, TypeError) as exc:
                    raise SystemExit(f"export-docs: invalid preview pending OVRTX for {card['id']}: {exc}") from exc
            ours = {path: files[path].read_bytes() for media in ("still", "motion")
                    if (path := (entry or {}).get(media)) in files}
            state = {path: "new" if path not in remote else "same" if _same(remote[path], data) else "differs"
                     for path, data in ours.items()}
            record = record_at(folder)
            remote_route = route
            if (kind != "layout" and key == "ray-traced-pbr" and record
                    and record.get("renderer") in (render_realization.ROUTE, OVPHYSX_STILL)):
                remote_route = record["renderer"]
            matches = (record and card["render_key"]
                       and (remote_route != OVPHYSX_STILL or f"{folder}/still.webp" in remote)
                       and record == {**record, **_remote_identity(record, card["render_key"], remote_route, kind,
                                                                   entry if route == remote_route else None)}
                       and (route != KEYFRAME or _keyframe_fields(record, key)))
            writes = {}
            if (entry and all(value == "same" for value in state.values()) and not
                    (matches and (route != remote_route or record.get("rerender") or _provenance(entry) != _provenance(record)))):
                reused += len(state)
                if record != _record(entry, route, kind):
                    writes[f"{folder}/{RECORD}"] = _record_bytes(entry, route, kind)
            elif matches:
                # The uploaded media show this exact digest. Keep them even if drawn by the other OVRTX route.
                route = remote_route
                card["media"][key] = {"still": f"{folder}/still.webp",
                                      "motion": f"{folder}/motion.webm" if route != KEYFRAME and record.get("motion") else None,
                                      **{k: record.get(k) for k in ("render_key", "note")}, **_provenance(record),
                                      **({k: record[k] for k in ("render_epoch", "rerender")} if record.get("rerender") else {}),
                                      **({"renderer": route} if route == OVPHYSX_STILL else {}),
                                      **(nested_still(card["render_key"], route)
                                         if record.get("motion_version") == MOTION_VERSION else {}),
                                      **(TRANSMISSION_STILLS[route] if route in TRANSMISSION_STILLS
                                         and "ovrtx_transmission" in record else {}),
                                      **({"render_epoch": record["render_epoch"], **_TEXTURE_PROOF}
                                         if _transformed_record(record, route) else {}),
                                      **(_frame_appearance(record) if route == FRAME else {}),
                                      **({k: record[k] for k in ("render_epoch", "render_realization")}
                                         if route == render_realization.ROUTE and record.get("render_realization") == render_realization.IDENTITY else {}),
                                      **({k: record[k] for k in ("motion_version", "render_epoch", "showcase") if k in record}
                                         if record.get("motion_version") == SIMULATED_MOTION_VERSION else {}),
                                      **(_keyframe_fields(record, key) if route == KEYFRAME else {})}
                kept.append(folder)
            elif entry:
                if any(value == "differs" for value in state.values()) or record is not None:
                    replaced.append(folder)
                writes = {path: ours[path] for path, value in state.items() if value != "same"}
                writes[f"{folder}/{RECORD}"] = _record_bytes(entry, route, card.get("kind"))
            published = frozen_at.get(posixpath.dirname(folder))
            if writes and published is not None and folder in folders:
                if _corrected(record, entry, card, key, published):
                    corrected.append({"folder": folder, "from": record["render_key"], "to": entry["render_key"],
                                      "reason": CORRECTIONS[(card["id"], card["version"], key)][2]})
                elif not _epoch_bump(record, entry, route, card, published):
                    conflicts.append(folder)  # an existing folder of a published version: nothing, render.json included, changes
                    continue
            new.update(writes)
    if rerender:
        previous = catalogue.load_previous(api, repo, head, remote)
        new, replaced = _listed_stills(rerender, previous, frozen, recipe_key, record_at, store, remote)
    if live and store and not refresh_filament_stills and not rerender and not selection:
        # An explicitly approved historical correction still needs to land
        # even when a newer published version is the catalogue card. Derive
        # the current render key from the pinned Hub recipe, never a staged ref.
        selected = {(c["id"], c["version"]) for c in cards}
        for (pid, version, klass), (old, digest, reason) in CORRECTIONS.items():
            if ((pid, version) in selected or (pid, version) in supporting or frozen.get((pid, version)) != digest
                    or pid in held or any(fnmatch(pid, pattern) for pattern in exclude)):
                continue
            folder = f"{MEDIA}/{pid}/{version}/{klass}"
            record = record_at(folder)
            if not record or record.get("render_key") != old:
                continue
            want = recipe_key(pid, version)
            if not want:
                continue
            kind = "assembled" if pid.startswith("robots/assembled/") else "eef" if "/eefs/" in pid else "object"
            route = _card_routes(kind).get(klass)
            if route is None:
                continue
            outputs_at = outputs(render_dir(store / want, route, kind), animated=True)
            still = outputs_at["still"]
            if not _committed(still):
                continue
            provenance = json.loads(still.with_suffix(".json").read_bytes())
            if (provenance.get("content_hash"), provenance.get("renderer"), provenance.get("render_epoch")) != (
                    want, route, render_epoch(route, kind, render_key=want)) or not _matches_subset_proof(provenance, want, route):
                raise SystemExit(f"export-docs: wrong historical correction provenance for {pid}@{version}/{klass}")
            motion = outputs_at["motion"]
            has_motion = _committed(motion)
            note = (RENDERERS[route].note or (_frame_note(still.with_suffix(".json")) if route == FRAME else
                                             _lighting_note(still.with_suffix(".json"))))
            entry = {"render_key": want, "motion": f"{folder}/motion.webm" if has_motion else None, "note": note,
                     **_provenance(provenance), **(_frame_appearance(provenance) if route == FRAME else {})}
            new[f"{folder}/still.webp"] = still.read_bytes()
            if has_motion:
                proof = json.loads(motion.with_suffix(".json").read_bytes())
                if proof.get("content_hash") != want or not _matches_subset_proof(proof, want, route):
                    raise SystemExit(f"export-docs: wrong historical motion provenance for {pid}@{version}/{klass}")
                new[entry["motion"]] = motion.read_bytes()
            new[f"{folder}/{RECORD}"] = _record_bytes(entry, route, kind)
            replaced.append(folder)
            corrected.append({"folder": folder, "from": old, "to": want, "reason": reason})
    if conflicts:
        raise SystemExit("export-docs: these package versions are published on the Hub, so their existing render "
                         "folders are frozen, and this export would change them (bump the package version):\n  "
                         + "\n  ".join(conflicts))
    if live and refresh_previous_frame:
        if previous is None:
            previous = catalogue.load_previous(api, repo, head, remote)
        latest_cards = {c["id"]: c for c in cards}
        for card in [*previous, *historic_frame_cards]:
            check_source(card)
            # Only Frame is refreshed here. The previously catalogued or
            # explicitly inventoried version must still match its pinned recipe.
            pid, version, kind = (card[k] for k in ("id", "version", "kind"))
            if (not store or not card.get("media", {}).get("frame") or card.get("correction_pending")
                    or pid in held or any(fnmatch(pid, p) for p in exclude)):
                continue
            if not card.get("render_key") or (pid, version) not in frozen:
                continue
            digest = card["render_key"]
            if not (store / digest).is_dir():
                continue  # nothing to refresh; skip the remote recipe lookup (the still check below would skip it too)
            if recipe_key(pid, version) != digest:
                continue
            path = f"{MEDIA}/{pid}/{version}/frame"
            epoch, edits = _store_epoch([(store / digest, _committed)], FRAME, kind, digest)
            target = render_dir(store / digest, FRAME, kind, epoch=epoch) / "still.webp"
            if not _committed(target):
                continue
            raw = json.loads(target.with_suffix(".json").read_bytes())
            if (raw.get("content_hash"), raw.get("renderer"), raw.get("render_epoch")) != (
                    digest, FRAME, epoch) or not _matches_subset_proof(raw, digest, FRAME):
                raise SystemExit(f"export-docs: wrong Frame provenance for {pid}@{version}")
            entry = {"render_key": card["render_key"], "motion": None, "note": _frame_note(target.with_suffix(".json")),
                     **_frame_appearance(raw), **_provenance(raw), **edits}
            if _epoch_bump(record_at(path), entry, FRAME, card, frozen[(pid, version)]):
                new[f"{path}/still.webp"] = target.read_bytes()
                new[f"{path}/{RECORD}"] = _record_bytes(entry, FRAME, kind)
                if path not in replaced:
                    replaced.append(path)
                if pid not in latest_cards or latest_cards[pid]["version"] == version:
                    card["media"]["frame"] = {**entry, "still": f"{path}/still.webp"}
    adopted = set()
    if live and store and (refresh_gl_stills or refresh_filament_stills):
        if previous is None:
            previous = catalogue.load_previous(api, repo, head, remote)
        route = "mujoco.filament" if refresh_filament_stills else "mujoco.gl"
        klass = class_key(RENDERERS[route])
        # After an interrupted fill, the media commit may have landed without the catalogue.
        # Include nested files: even a folder containing only a subdirectory is not empty.
        stranded = {}
        if adopt_filament_stills:
            for path in remote:
                prefix, sep, _ = path.partition(f"/{klass}/")
                if sep:
                    stranded.setdefault(f"{prefix}/{klass}", set()).add(path)
        motion_bases = {p.rsplit("/", 2)[0] for p in remote if p.endswith(".webm")}
        latest_cards = {c["id"]: c for c in [*previous, *cards]}
        for card in [*latest_cards.values(), *historic_gl_cards]:
            check_source(card)
            pid, version, kind = (card[k] for k in ("id", "version", "kind"))
            base = f"{MEDIA}/{pid}/{version}"
            media = card.get("media", {})
            # Only an explicit catalogue deferral can create an absent class.
            folder = f"{base}/{klass}"
            pending = refresh_filament_stills and card.get("filament_pending") and klass not in media
            adopting = pending and folder in stranded
            fill = pending and (folder not in folders or adopting)
            if base in motion_bases and refresh_filament_stills and not adopting:
                continue
            if refresh_filament_stills and (any(m.get("motion") for m in media.values()) or card.get("no_public_preview")
                                             or _card_routes(kind).get(klass) != route):
                continue
            if ((pid, version) in supporting or not (media.get(klass) or fill) or card.get("correction_pending")
                    or any(fnmatch(pid, p) for p in (*hold, *exclude))):
                continue
            digest = card.get("render_key")
            if not digest:
                continue
            epoch, edits = _store_epoch([(store / digest, _committed)], route, kind, digest)
            target = render_dir(store / digest, route, kind, epoch=epoch) / "still.webp"
            if not _committed(target):
                continue
            if adopting and stranded[folder] != {f"{folder}/still.webp", f"{folder}/{RECORD}"}:
                raise SystemExit(f"export-docs: cannot adopt Filament folder with unexpected file set: {folder}")
            if adopting and base in motion_bases:
                continue  # also protect motion in a different class
            record = None if fill else record_at(folder)
            if record and record.get("rerender"):
                continue  # an explicitly advanced static class wins over the default store
            if (not fill and (not record or record.get("motion"))) or f"{folder}/{RECORD}" in new:
                continue  # animated classes must use --refresh-motion; never unlink or overwrite the video here
            proof = json.loads(target.with_suffix(".json").read_bytes())
            published = frozen.get((pid, version))
            if (not published or published != card["digest"] or recipe_key(pid, version) != digest
                    or (proof.get("content_hash"), proof.get("renderer"), proof.get("render_epoch"),
                        proof.get("motion_version")) != (digest, route, epoch, MOTION_VERSION)
                    or (refresh_filament_stills and proof.get("frames") != 1)
                    or (kind == "layout" and not _layout_proof(proof))
                    or not _matches_subset_proof(proof, digest, route)):
                raise SystemExit(f"export-docs: wrong {RENDERERS[route].label} still provenance for {pid}@{version}")
            note = _lighting_note(target.with_suffix(".json")) if kind == "layout" else RENDERERS[route].note
            entry = {"still": f"{folder}/still.webp", "render_key": digest, "motion": None, "note": note,
                     **_provenance(proof), **edits}
            if adopting:
                for path, data in ((entry["still"], target.read_bytes()),
                                   (f"{folder}/{RECORD}", _record_bytes(entry, route, kind))):
                    digest256 = remote[path][0]  # LFS oid; Git blobs need a pinned byte read
                    if not digest256:
                        source = api.hf_hub_download(repo, path, repo_type="dataset", revision=head)
                        digest256 = sha256(Path(source).read_bytes()).hexdigest()
                    if digest256 != sha256(data).hexdigest():
                        raise SystemExit(f"export-docs: cannot adopt Filament folder: SHA-256 mismatch for {path}")
                adopted.add(folder)
            elif fill or _epoch_bump(record, entry, route, card, published):
                data = target.read_bytes()
                if entry["still"] not in remote or not _same(remote[entry["still"]], data):
                    new[entry["still"]] = data
                new[f"{folder}/{RECORD}"] = _record_bytes(entry, route, kind)
                if not fill:
                    replaced.append(folder)
            elif any(record.get(k) != v for k, v in _identity(digest, route, kind, transformed=bool(edits)).items()):
                raise SystemExit(f"export-docs: frozen {RENDERERS[route].label} still folder: {folder}")
            elif refresh_filament_stills:
                continue  # already current: keep its immutable URL, even if the card omits the epoch
            if (latest_cards.get(pid) is card and (adopting or f"{folder}/{RECORD}" in new
                    or card["media"][klass].get("render_epoch") != epoch)):
                card["media"][klass] = {**entry, "render_epoch": epoch}
    if live and store and refresh_motion:
        if previous is None:
            previous = catalogue.load_previous(api, repo, head, remote)
        latest_cards = {c["id"]: c for c in [*previous, *cards]}
        for card in [*latest_cards.values(), *historic_motion_cards]:
            check_source(card)
            pid, version, kind = (card[k] for k in ("id", "version", "kind"))
            if (any(fnmatch(pid, p) for p in (*hold, *exclude)) or card.get("correction_pending")
                    or catalogue.gated_preview_note(card)):
                continue
            for route in refresh_motion:
                klass = class_key(RENDERERS[route])
                if _card_routes(kind).get(klass) != route:
                    continue
                folder = f"{MEDIA}/{pid}/{version}/{klass}"
                digest = card["render_key"]
                if not digest:
                    continue
                motion = _simulated_media(store / digest, route, kind, digest, _committed)
                if motion is None:
                    continue
                local, proof = motion
                published = frozen.get((pid, version))
                if published is None or card["digest"] != published or recipe_key(pid, version) != digest:
                    raise SystemExit(f"export-docs: wrong simulated motion recipe for {pid}@{version}")
                entry = {"render_key": digest, "still": f"{folder}/still.webp", "motion": f"{folder}/motion.webm",
                         "note": RENDERERS[route].note or _lighting_note(local["still"].with_suffix(".json")), **proof}
                old = record_at(folder)
                if f"{folder}/{RECORD}" not in new:
                    settled = (old and old.get("motion") and isinstance(old.get("showcase"), dict)
                               and all(entry[k] in remote for k in local)
                               and old == {**old, **_remote_identity(old, digest, route, kind, entry)})
                    if settled:
                        # Repair a stale catalogue after an interrupted export,
                        # without changing either class bytes or exact pins already in use.
                        existing = card.get("media", {}).get(klass, {})
                        if existing.get("motion_version") == SIMULATED_MOTION_VERSION and existing.get("motion"):
                            continue
                        entry.update({k: old[k] for k in ("render_epoch", "motion_version", "showcase", "note")})
                    else:
                        if folder in folders and not _epoch_bump(old, entry, route, card, published):
                            raise SystemExit(f"export-docs: frozen simulated motion folder: {folder}")
                        for role, source in local.items():
                            path, data = entry[role], source.read_bytes()
                            if path not in remote or not _same(remote[path], data):
                                new[path] = data
                        new[f"{folder}/{RECORD}"] = _record_bytes(entry, route, kind)
                        if folder in folders and folder not in replaced:
                            replaced.append(folder)
                if latest_cards.get(pid) is card:
                    card["media"][klass] = entry
    # Carry-forward uses the pinned catalogue, not a re-audit of unrelated render
    # records. Include historical or refresh paths only when this export changes
    # them. Source-version checks, availability and frozen-folder guards still run.
    scoped = live and not audit_all_render_records
    bases = {posixpath.dirname(path.rsplit("/", 1)[0]) for path in new if path.startswith(f"{MEDIA}/")}
    bases.update(posixpath.dirname(folder) for folder in adopted)
    audit_keys = ({(c["id"], c["version"]) for c in cards}
                  | {key for key in frozen if posixpath.normpath(f"{MEDIA}/{key[0]}/{key[1]}") in bases}) if scoped else None
    mismatched = _published_mismatch(frozen, cards, folders, new, record_at, recipe_key, keys=audit_keys)
    if mismatched:
        _say("published versions with render folders of another digest (each needs an approved CORRECTIONS entry):\n  "
             + "\n  ".join(f"{m['folder']}: {m['shows']}" for m in mismatched))
    if live:
        # Fail closed even if a historical refresh or correction supplied a store for a gated preview.
        private_prefixes = tuple(f"{MEDIA}/{pid}/{version}/" for pid, version, digest in catalogue.GATED_PREVIEW_NOTES
                                 if frozen.get((pid, version)) == digest)
        if any(path.startswith(private_prefixes) for path in new.keys() | adopted):
            raise SystemExit("export-docs: refusing public media writes for a no-public-preview release")
    for path, text in (("README.md", CARD), ("renders/README", _readme(api, repo, head, cards))):
        if path not in remote or not _same(remote[path], text.encode()):
            new[path] = text.encode()
    summary = {"repo": repo, "parent": head, "packages": len(cards), "media": len(files), "reused": reused,
               "kept": kept, "replaced": replaced, "corrected": corrected,
               "published_mismatch": mismatched, "upload": sorted(new), "upload_mb": round(sum(map(len, new.values())) / 2**20, 2)}
    if adopt_filament_stills:
        summary["adopted"] = sorted(adopted)
    if live:
        summary["render_record_audit"] = "changed" if scoped else "all"
    classes = [{"key": class_key(r), "label": r.tab, "renderer": r.label, "route": route, "render_epoch": r.render_epoch}
               for route, r in VIEWER.items()]
    if live:
        try:
            if previous is None:
                previous = catalogue.load_previous(api, repo, head, remote)
            # An ID omitted deliberately for a pending correction remains
            # omitted on delta exports until that card is explicitly supplied.
            ignored = set()
            if catalogue.INDEX in remote:
                prior_index = api.hf_hub_download(repo, catalogue.INDEX, repo_type="dataset", revision=head)
                ignored.update(json.loads(Path(prior_index).read_bytes()).get("excluded", ()))
                ignored.difference_update(c["id"] for c in cards if c["id"] not in held)
            if catalogue_seed is not None:
                if catalogue.INDEX in remote:
                    raise ValueError("A catalogue seed is only allowed for the first migration")
                seed = json.loads(Path(catalogue_seed).read_bytes())
                previous = seed["packages"]
                deferrals = seed.get("media_deferrals")
            else:
                deferrals = None
            pending = set(filament_pending) | catalogue._deferral_keys(deferrals)
            pending.update(c["render_key"] for c in previous if c.get("filament_pending"))
            deferrals = {"filament": {"reason": catalogue.FILAMENT_REASON, "until": catalogue.FILAMENT_UNTIL,
                                      "render_keys": sorted(pending)}}
            excluded_ids = ignored | {pid for pid in versions if any(fnmatch(pid, p) for p in exclude)}
            catalogue_cards = catalogue.prepare(cards, previous, versions, restricted_ids=restricted,
                **({"selection": selection.keys()} if selection else {}),
                deferrals=deferrals, repo=repo, available=remote.keys() | new.keys(), excluded=excluded_ids,
                **({"preview_pending": preview_pending} if preview_pending is not None else {}))
            if rerender and {c["id"]: c for c in catalogue_cards} != {c["id"]: c for c in previous}:
                raise ValueError("Listed refresh would change other card data")
            plan_commit = "0" * 40 if new or head is None else head
            document_options = {"excluded": excluded_ids, "previous": previous, "changed_media": new}
            if selection:
                old = {c["id"]: c for c in previous}
                stale = [{"id": pid, "version": old[pid]["version"], "latest": defaults[pid]}
                         for pid in sorted(old.keys() - selection.keys()) if old[pid]["version"] != defaults[pid]]
                summary.update({"stale-unselected": stale, "stale-unselected-count": len(stale),
                                "added": sorted(selection.keys() - old.keys())})
                # Even the index's version picker for untouched cards stays at the previous snapshot.
                if catalogue.INDEX in remote:
                    for entry in json.loads(Path(prior_index).read_bytes())["assets"]:
                        if entry["id"] not in selection:
                            versions[entry["id"]] = entry["versions"]
            planned = catalogue.documents(catalogue_cards, versions, classes, repo, plan_commit, **document_options)
            if selection:
                summary["changed"] = sorted(c["id"] for path, data in planned.items() if path != catalogue.INDEX
                                            for c in json.loads(data)["cards"] if c["id"] in old and c != old[c["id"]])
                if unexpected := set(summary["changed"]) - selection.keys():
                    raise ValueError(f"Changed unselected cards: {sorted(unexpected)}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SystemExit(f"export-docs: refusing live catalogue: {exc}") from exc
        changed = {path: data for path, data in planned.items() if path not in remote or not _same(remote[path], data)}
        summary.update(catalogue_cards=len(catalogue_cards), catalogue_upload=sorted(changed),
                       catalogue_bytes=sum(map(len, changed.values())),
                       filament_pending=sum(bool(c.get("filament_pending")) for c in catalogue_cards),
                       scan_artifacts={f"{c['id']}@{c['version']}": c["scan_artifact"]["detail"]
                                       for c in catalogue_cards if c.get("scan_artifact")},
                       collision_limitations={f"{c['id']}@{c['version']}": c["collision_limitation"]["detail"]
                                              for c in catalogue_cards if c.get("collision_limitation")},
                       card_copy={f"{c['id']}@{c['version']}": {k: c[k] for k in ("title", "subtitle")}
                                  for c in catalogue_cards if (c["id"], c["version"]) in catalogue.CARD_COPY})
    batches = _media_batches(new, max_files_per_commit)
    summary["media_commit_files"] = [len(batch) for batch in batches]
    if sources is not None:
        summary["source_heads"] = {name: source.revision for name, source in sources.items()}
        for source in sources.values():
            source.check_head()
    if dry_run:
        return summary
    if head is None:
        api.create_repo(repo, repo_type="dataset", private=False, exist_ok=True)
        head, _ = _remote(api, repo)

    def commit_files(parent, writes, message):
        for source in (sources or {}).values():
            source.check_head()
        # parent_commit also guards the race between checking HEAD and writing.
        if api.repo_info(repo, repo_type="dataset").sha != parent:
            raise SystemExit(f"export-docs: unexpected HEAD before {message}; expected {parent}")
        result = api.create_commit(repo, [CommitOperationAdd(path, data) for path, data in sorted(writes.items())],
                                   commit_message=message, repo_type="dataset", parent_commit=parent)
        if live:
            _readback(api, repo, result.oid, writes, remote, readback)
        if api.repo_info(repo, repo_type="dataset").sha != result.oid:
            raise SystemExit(f"export-docs: unexpected HEAD after {message}; expected {result.oid}")
        return result.oid

    sha = head
    message = (f"Refresh listed raster stills for {len(rerender.pins)} packages" if rerender
               else "Refresh MuJoCo Filament catalogue stills" if refresh_filament_stills
               else f"Asset renders for {len(cards)} packages")
    for number, batch in enumerate(batches, 1):
        suffix = f" ({number}/{len(batches)})" if len(batches) > 1 else ""
        sha = commit_files(sha, batch, message + suffix)
    if live:
        planned = catalogue.documents(catalogue_cards, versions, classes, repo, sha, **document_options)
        changed = {path: data for path, data in planned.items() if path not in remote or not _same(remote[path], data)}
        catalogue_sha = sha
        if changed:
            catalogue_sha = commit_files(sha, changed, f"Asset catalogue ({len(catalogue_cards)} cards)")
        return {**summary, "commit": sha, "catalogue_commit": catalogue_sha, "catalogue_upload": sorted(changed)}
    pin = lambda path: f"https://huggingface.co/datasets/{repo}/resolve/{sha}/{path}"
    for card in cards:
        poses = [entry for entry in card["media"].values() if "keyframe" in entry]
        if poses:
            card["keyframes"] = [e["keyframe"] for e in sorted(
                poses, key=lambda e: (e["keyframe_index"] is None, e["keyframe_index"], e["keyframe"]))]
        for entry in card["media"].values():
            entry["still"] = pin(entry["still"])
            entry["motion"] = pin(entry["motion"]) if entry["motion"] else None
    classes = [{"key": class_key(r), "label": r.tab, "renderer": r.label, "route": route, "render_epoch": r.render_epoch}
               for route, r in VIEWER.items()]
    snapshot = {"schema": 1, "renders": {"repo": repo, "commit": sha}, "classes": classes, "packages": cards}
    (docs / SNAPSHOT).write_text(json.dumps(snapshot, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**summary, "commit": sha}


# --------------------------------------------------------- parent release stills
PARENT_STILL_ROUTES = ("mujoco.gl", "mujoco.filament", "isaaclab-newton.ovrtx")
METADATA_ONLY_FIELDS = ("version", "metadata.language_annotations", "metadata.language_provenance",
                        "metadata.noun", "metadata.noun_aliases", "metadata.part_nouns", "metadata.variant_of",
                        "attribution.text")


def _unchanged_payload(package, pin):
    """Compare the actual trees, not just the possibly stale metadata in a local lock."""
    from unienv_sim_assets.spec import package_digest
    from unienv_sim_assets.store import read_json

    root = package.path
    files = {path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest()
             for path in root.rglob("*") if path.is_file()}
    if package_digest(files) != pin.digest:
        raise ValueError(f"{pin}: staged package does not match handoff digest")
    manifest = read_json(root / "manifest.json")
    files.pop("manifest.json")
    if manifest["hashes"].pop("package.json") != files.pop("package.json") or manifest["hashes"] != files:
        raise ValueError(f"{pin}: wrong file hashes in manifest")
    meta = read_json(root / "package.json")
    if ((meta["id"], meta["version"]) != (pin.id, pin.spec) or meta["kind"] not in ("object", "fixture")
            or part_refs(package)):
        raise ValueError(f"{pin}: expected exact geometry leaf")
    for field in METADATA_ONLY_FIELDS:
        group, _, name = field.rpartition(".")
        (meta.get(group, {}) if group else meta).pop(name, None)
    # Distinguish e.g. false and 0, which compare equal as Python objects.
    return json.dumps([meta, manifest, files], sort_keys=True, allow_nan=False)


def _native_layers(root, source):
    """A native USD can carry shading beyond the portable IR. Keep it in the proof."""
    if Path(source).suffix.lower() not in ('.usd', '.usda', '.usdc'):
        return None
    # A dry proof can open the first stage, freezing the schema registry.
    # Flatten includes schema-defined variability (e.g. PhysX uniform fields).
    prepare_usd_import()
    from pxr import Usd, UsdGeom, UsdPhysics, UsdUtils
    from unienv_sim.assets.ir import file_hash

    # Only erase invisible collision meshes and authored mass values. Flatten
    # before removing anything, so inherited visual opinions cannot escape.
    # Flatten's generated prototype paths depend on load order. Expand instances
    # in the temporary session layer and keep their original paths in the hash.
    original = Usd.Stage.Open(str(root / source))
    instances = []
    with Usd.EditContext(original, original.GetSessionLayer()):
        while batch := [p for p in original.Traverse() if p.IsInstance()]:
            for prim in batch:
                instances.append(str(prim.GetPath()))
                prim.SetInstanceable(False)
    layer = original.Flatten(addSourceFileComment=False)
    stage = Usd.Stage.Open(layer)
    for prim in list(stage.Traverse()):
        if (prim.HasAPI(UsdPhysics.CollisionAPI) and prim.IsA(UsdGeom.Mesh) and not prim.GetChildren()
                and UsdGeom.Imageable(prim).ComputeVisibility() == UsdGeom.Tokens.invisible):
            stage.RemovePrim(prim.GetPath())
        elif prim.HasAPI(UsdPhysics.MassAPI):
            for name in UsdPhysics.MassAPI.GetSchemaAttributeNames():
                prim.GetAttribute(name).Clear()
    UsdUtils.ModifyAssetPaths(layer, lambda path: path.removeprefix(str(root.resolve()) + '/'))
    files = {str(p.relative_to(root)): file_hash(p) for p in root.rglob('*')
             if p.is_file() and p.suffix.lower() not in ('.usd', '.usda', '.usdc')
             and p.name not in ('package.json', 'manifest.json')}
    return sha256(layer.ExportToString().encode()).hexdigest(), sorted(instances), files


def _static_inputs(package, asset, key, route):
    """Use the actual static recipe, including collision-sourced framing on visually empty links."""
    from dataclasses import replace

    from unienv_sim.assets._kinematics import rotation
    from unienv_sim.assets._resources import replace_ir
    from unienv_sim_assets import bump, store
    from unienv_sim_assets.publish import ovrtx

    ir = asset.ir
    manifest = store.read_json(package.path / "manifest.json")
    source = manifest["sources"].get("*")
    if (len(manifest["sources"]) != 1 or not isinstance(source, str) or ir.deformable_rest
            or key in NATIVE_VISUAL_CORRECTIONS or key in NESTED_VISUAL_CORRECTIONS
            or render_realization.expected(asset) is not None):
        raise ValueError(f"{package.ref}: expected an ordinary single-source OVRTX still")
    if route == render_realization.ROUTE:
        from _visual_ovrtx import contact_pair_refusal, pid_refusal

        if pid_refusal(asset) or contact_pair_refusal(asset, key):
            raise ValueError(f"{package.ref}: detached visual requires a fresh render")

    # Keep all joints, transforms, scales, keyframes and even non-drawing links.
    # _content includes the bytes of indirect resources (e.g. OBJ -> MTL -> image).
    links = tuple(replace(link, inertial=None) for link in ir.links)
    mass = bump._content(replace_ir(ir, links=links), physics=True)
    drawn = tuple(replace(link, collisions=()) if link.visuals else link for link in links)
    visible = bump._content(replace_ir(ir, links=drawn), physics=True)
    home, _ = _motion_keys(ir, package, None)
    points = _points(ir, home[None])
    standing = _standing_rotation(package)
    applied = standing if route == OVPHYSX_STILL else None
    if applied is not None:
        points = points @ rotation(applied).T
    pose, intrinsics, lift, distance = framing(points, points)
    recipe = {"camera": {"pose": [*pose.position, *pose.quat], "distance": distance},
              "resolution": RESOLUTION, "studio": _still_studio(hdri_path()),
              "preview_pose": None if applied is None else {"position": [0., 0., lift], "quat_wxyz": applied,
                  "rotation_source": "package.json:metadata.legacy_standing_quaternion_wxyz"}}
    identity = _identity(key, route, package.metadata["kind"])
    del identity["render_key"]
    inputs = [package.metadata["kind"], standing, source, visible, home.tolist(), lift, identity,
              _native_layers(package.path, source),
              points.min(0).tolist(), points.max(0).tolist(), sha256(points.tobytes()).hexdigest(),
              [intrinsics.fx, intrinsics.fy, intrinsics.cx, intrinsics.cy], recipe]
    return mass, ovrtx.input_hash(inputs), recipe


@lru_cache(maxsize=1)
def _still_studio(hdri):
    return studio(hdri)[1]


def _parent_proof(ref, row, routes):
    from unienv_sim_assets.ref import Version, parse_ref

    prepare_usd_import()
    parent, new = (parse_ref(row[key]) for key in ("parent", "published"))
    if (not all(p.repo == REPOS["public"] and p.digest and p.spec for p in (parent, new))
            or parent.id != new.id or Version.parse(parent.spec).precedence >= Version.parse(new.spec).precedence
            or row["render_key"] != parent.digest[7:] or ref != f"local://{new.id}@{new.spec}"):
        raise ValueError(f"{ref}: expected matching exact handoff pins")
    old = _find(f"local://{parent.id}@{parent.spec}")
    current = _find(ref)
    descriptive = _unchanged_payload(old, parent) == _unchanged_payload(current, new)
    if not descriptive and not set(routes) <= {render_realization.ROUTE, OVPHYSX_STILL}:
        raise ValueError(f"{ref}: not a metadata-only change; select one OVRTX still route")
    before, after = (_load(p)[0] for p in (old, current))
    ir_hash = before.ir.content_hash()
    if descriptive and ir_hash != after.ir.content_hash():
        raise ValueError(f"{ref}: IR differs from parent")
    return parent, new, ir_hash, current.metadata["kind"], after, None if descriptive else (old, before, current)


def _git_parent(git_dir, revision, folder):
    """Read the same immutable record and LFS proof as the Hub, without expanding LFS."""
    from unienv_sim_assets.store import parse_json

    def cat(*args):
        try:
            return subprocess.check_output(
                ["git", "--no-replace-objects", "--git-dir", str(git_dir), "cat-file", *args],
                env={**os.environ, "GIT_NO_LAZY_FETCH": "1"}, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"Missing parent render object {args[-1]}") from exc

    if cat("-t", revision).strip() != b"commit":
        raise ValueError("Parent renders require a pinned commit")
    record = parse_json(cat("blob", f"{revision}:{folder}/{RECORD}"))
    pointer = cat("blob", f"{revision}:{folder}/still.webp")
    match = re.fullmatch(rb"version https://git-lfs.github.com/spec/v1\noid sha256:([a-f0-9]{64})\n"
                         rb"size ([1-9][0-9]*)\n", pointer)
    if not match:
        raise ValueError(f"{folder}: invalid still LFS pointer")
    return record, match[1].decode(), int(match[2])


def _check_parent_recipe(record, recipe):
    """A published card attests to the epoch and pinned studio, not to producer versions."""
    from unienv_sim_assets.publish.ovrtx import input_hash

    lighting = record.get("lighting") or {}
    if (record.get("note") or record.get("rerender") or record.get("render_mode", "loaded") != "loaded"
            or record.get("render_api", "ovrtx") != "ovrtx" or record.get("frames", 1) != 1
            or record.get("physics_realized", True) is not True or "loaded_route_refusal" in record
            or "render_realization" in record or "isaac_nested_visuals" in record
            or lighting.get("fallbacks") or (lighting.get("selection") or {}).get("option", "studio") != "studio"
            or any(input_hash(record[k]) != input_hash(v) for k, v in recipe.items() if k in record)):
        raise ValueError("Parent OVRTX still not drawn with this static recipe")


def _parent_media(root, pin, route, identity, revision, expected, parent_git=None, *, recipe=None):
    """Prefer committed local bytes, but bind even those to the pinned LFS object for live parents."""
    from unienv_sim_assets.store import read_json

    key = identity["render_key"]
    media = render_dir(root / key, route, epoch=identity["render_epoch"]) / "still.webp"
    record = None
    if _committed(media):
        record = read_json(media.with_suffix(".json"))
        check = {**identity, "content_hash": key, "frames": 1}
        check.pop("motion", None)
        del check["render_key"], check["env"]  # these are encoded in the local store path
        if (any(record.get(k) != v for k, v in check.items()) or record.get("motion")
                or record.get("render_key", key) != key or record.get("env", identity["env"]) != identity["env"]
                or record.get("studio", {}).get("hdri", {}).get("sha256", HDRI["sha256"]) != HDRI["sha256"]):
            raise ValueError(f"{pin}/{route}: wrong local parent receipt")
        if recipe is not None:
            _check_parent_recipe(record, recipe)
    size = None
    if revision or parent_git is not None:
        from huggingface_hub import HfApi

        if not re.fullmatch("[0-9a-f]{40}", revision or ""):
            raise ValueError("Parent renders require a pinned commit")
        tab = render_realization.ROUTE if route == OVPHYSX_STILL else route
        folder = f"{MEDIA}/{pin.id}/{pin.spec}/{class_key(RENDERERS[tab])}"
        args = {"repo_type": "dataset", "revision": revision}
        still = f"{folder}/still.webp"
        if parent_git is not None:
            remote, digest, size = _git_parent(parent_git, revision, folder)
        else:
            api = HfApi()
            remote = read_json(Path(api.hf_hub_download(RENDERS_REPO, f"{folder}/{RECORD}", **args)))
            item, = api.get_paths_info(RENDERS_REPO, [still], **args)
            if item.path != still or not item.lfs:
                raise ValueError(f"{pin}/{route}: missing or conflicting LFS proof")
            digest, size = item.lfs.sha256, item.size if recipe is not None else None
        if remote.get("motion") is not False or any(remote.get(k) != v for k, v in identity.items()):
            raise ValueError(f"{pin}/{route}: wrong published parent receipt")
        if recipe is not None:
            _check_parent_recipe(remote, recipe)
            if (remote.get("physics", RENDERERS[route].physics) != RENDERERS[route].physics
                    or remote.get("content_hash", key) != key or not size):
                raise ValueError(f"{pin}/{route}: incomplete or conflicting parent proof")
        if expected and digest != expected:
            raise ValueError(f"{pin}/{route}: missing or conflicting LFS proof")
        expected = digest
        if record is None:
            # A Git snapshot can bind a local image without a store receipt:
            # the pinned record and LFS pointer are the evidence in this case.
            if parent_git is None or not media.is_file():
                media = Path(HfApi().hf_hub_download(RENDERS_REPO, still, **args))
            record = remote.copy()
            if recipe is not None:
                # Cards project the parent's reuse evidence without its local receipt
                # checksum. The commit and LFS pointer pin this immediate parent.
                record.pop("reused_from", None)
                # Restore the fields proved by this route and the decoded still,
                # never claim a producer version or loaded-physics witness.
                record.update(content_hash=key, physics=RENDERERS[route].physics, frames=1,
                              resolution=recipe["resolution"])
    if record is None:
        raise ValueError(f"{pin}/{route}: no committed parent still")
    if recipe is not None:
        record.setdefault("versions", "not recorded on the published card")
    data = media.read_bytes()
    digest = sha256(data).hexdigest()
    if size is not None and len(data) != size:
        raise ValueError(f"{pin}/{route}: wrong still size")
    if not data or (expected is not None and digest != expected):
        raise ValueError(f"{pin}/{route}: wrong still SHA-256")
    return data, record, digest


def reuse_stills_from_parent(ref, row, store, *, parent_store=None, revision=None, parent_git=None,
                             routes=PARENT_STILL_ROUTES):
    """Copy only verified static route pairs. Frame is versioned and always drawn afresh."""
    if not routes or not set(routes) <= {*PARENT_STILL_ROUTES, OVPHYSX_STILL}:
        raise ValueError("Only GL, Filament and OVRTX stills can be reused")
    from unienv_sim_assets.publish import ovrtx

    parent, new, ir_hash, kind, asset, changed = _parent_proof(ref, row, routes)
    if any(route in TRANSMISSION_STILLS for route in routes) and transmissive(asset):
        raise ValueError(f"{ref}: OVRTX transmission requires a fresh still")
    key, previous = new.digest[7:], parent.digest[7:]
    pending = []
    with tempfile.TemporaryDirectory(dir=store) as scratch:
        for route in routes:
            transformed = _transformed_asset(asset, route)
            identity = _identity(previous, route, kind, transformed=transformed)
            if identity != _identity(key, route, kind, transformed=transformed) | {"render_key": previous}:
                raise ValueError(f"{ref}/{route}: different render recipe")
            recipe = None
            if changed:
                old, before, current = changed
                a, inputs, recipe = _static_inputs(old, before, previous, route)
                b, new_inputs, _ = _static_inputs(current, asset, key, route)
                if inputs != new_inputs:
                    raise ValueError(f"{ref}: static render inputs differ from parent")
            data, record, digest = _parent_media(parent_store or store, parent, route, identity, revision,
                                                 row.get("still_sha256", {}).get(route), parent_git, recipe=recipe)
            epoch = identity["render_epoch"]
            final = render_dir(store / key, route, kind, epoch=epoch) / "still.webp"
            image = Path(scratch) / f"{route}.webp"
            image.write_bytes(data)
            proof = {"render_key": previous, "ref": str(parent), "ir_content_hash": ir_hash, "still_sha256": digest}
            receipt = image.with_suffix(".json")
            if changed:
                receipt.write_text(json.dumps(record))
                ovrtx._check_still(image, receipt, previous, expected_route=route, source_required=True)
                proof.update(proof="mass-only" if a == b else "collider-and-mass-only", inputs_sha256=inputs)
                if revision:
                    proof["revision"] = revision
            record.pop("reuse_sha256", None)
            if "render_key" in record:  # published render.json names the key differently from a store receipt
                record["render_key"] = key
            record.update(content_hash=key, ref=ref, reused_from=proof)
            if changed:
                record["reuse_sha256"] = ovrtx.input_hash(record)
            receipt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            if changed or route == OVPHYSX_STILL:
                ovrtx._check_still(image, receipt, key, expected_route=route)
            if not _ready_render(image, _committed, key, route, epoch, kind):
                raise ValueError(f"{ref}/{route}: reused parent receipt not exportable")
            pending.append((image, receipt, final))
        # No output until all requested routes have passed verification.
        for image, receipt, final in pending:
            if not _commit(image, receipt, final) and (final.read_bytes() != image.read_bytes()
                    or final.with_suffix(".json").read_bytes() != receipt.read_bytes()):
                raise ValueError(f"{ref}: conflicting committed still {final}")
    return {"ref": ref, "parent": str(parent), "routes": routes, "ir_content_hash": ir_hash}


def _rss_mb() -> dict:
    """This process's resident memory now and at its peak, in MB (None where the platform does not report it)."""
    try:
        import resource  # POSIX only
    except ImportError:
        return {"rss_mb": None, "peak_rss_mb": None}
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 2**10)  # B / KiB
    try:
        now = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    except (OSError, ValueError, IndexError):
        now = None
    return {"rss_mb": None if now is None else round(now), "peak_rss_mb": round(peak)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--renderer", choices=sorted(RENDERERS))
    parser.add_argument("--store", help=f"render store root (default: ${STORE_ENV})")
    parser.add_argument("--still-only", action="store_true", help="render the A8 still, without a motion clip")
    parser.add_argument("--physics", help="override the world that hosts the camera")
    parser.add_argument("--ffmpeg", help="ffmpeg with libvpx-vp9 (default: from PATH)")
    parser.add_argument("--hdri", help=f"local copy of the pinned HDRI (default: ${HDRI_ENV})")
    parser.add_argument("--reuse-stills-from-parent", type=Path, metavar="HANDOFF_JSON",
                        help="verify parent/published pins from reuse.json, reuse static GL, Filament and OVRTX for "
                             "--ref local://id@new (both versions staged); physics-only changes need an explicit "
                             "OVRTX route and the pinned studio HDRI; render g13.frame separately")
    parser.add_argument("--parent-store", type=Path, help="committed parent stills (defaults to --store)")
    parser.add_argument("--parent-renders-revision", help="pinned renders commit; omit only for local-only parents")
    parser.add_argument("--parent-renders-git", type=Path,
                        help="bare renders repo containing --parent-renders-revision and its LFS pointers")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--ref", action="append",
                      help="exact local ref of a staged package (repeatable: rendered in order in this process, "
                           "a fresh world each)")
    what.add_argument("--all", action="store_true",
                      help="every staged package with missing outputs, in one renderer process")
    what.add_argument("--plan", action="store_true", help="list missing outputs and exit")
    parser.add_argument("--one-process-per-card", action="store_true",
                        help="with --all: render each package in its own subprocess (also the fallback after a "
                             "failed batch)")
    what.add_argument("--export-docs", action="store_true",
                      help=f"upload card media and the live catalogue to {RENDERS_REPO}")
    parser.add_argument("--catalogue-seed", type=Path, help="first migration only: read the previous validated snapshot")
    parser.add_argument("--preview-pending", type=Path,
                        help="reviewed exact new public refs and missing preview classes; requires stock OVRTX stills")
    parser.add_argument("--filament-pending", action="append", default=[], metavar="RENDER_KEY",
                        help="approve a missing Filament still for this exact key until verified GPU1 pinning exists")
    parser.add_argument("--refresh-previous-frame", action="store_true",
                        help="export exact higher-epoch Frame sheets for versions in the live catalogue")
    parser.add_argument("--historic-frame-cards", type=Path,
                        help="with --refresh-previous-frame: additional historic cards to verify against released closures")
    parser.add_argument("--rerender-list", type=Path,
                        help="TSV id/version/digest pins: produce listed GL or Filament --still-only --ref renders, "
                             "or replace both listed static classes in a standalone --export-docs; requires --reason")
    parser.add_argument("--reason", help="public reason for --rerender-list, recorded with the list SHA-256")
    parser.add_argument("--refresh-filament-stills", action="store_true",
                        help="standalone live refresh of exact static Filament stills and explicit deferrals")
    parser.add_argument("--adopt-filament-stills", action="store_true",
                        help="with --refresh-filament-stills: adopt exact pending still folders left by an interrupted fill")
    parser.add_argument("--refresh-gl-stills", action="store_true",
                        help="export exact higher-epoch MuJoCo GL stills without an existing motion clip")
    parser.add_argument("--historic-gl-cards", type=Path,
                        help="with --refresh-gl-stills: additional exact historical versions to check")
    parser.add_argument("--refresh-motion", action="append", default=[], choices=("mujoco.gl", "isaaclab-newton.ovrtx"),
                        help="export higher-epoch simulated motion for exact released renders of this route")
    parser.add_argument("--historic-motion-cards", type=Path,
                        help="with --refresh-motion: additional exact historical versions to check")
    parser.add_argument("--readback", choices=("metadata", "full"), default="metadata",
                        help="with --export-docs: verify all hashes and selected bytes (default), or all bytes")
    parser.add_argument("--max-files-per-commit", type=int, default=MAX_FILES_PER_COMMIT,
                        help="with --export-docs: maximum files per media commit (default %(default)s)")
    parser.add_argument("--dry-run", action="store_true", help="with --export-docs: list the upload, write nothing")
    parser.add_argument("--audit-all-render-records", action="store_true",
                        help="with --export-docs: audit every published render record, not only the current delta")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                        help="with --export-docs: leave packages whose id matches out (repeatable)")
    parser.add_argument("--hold", action="append", default=[], metavar="GLOB",
                        help="with --export-docs: list matching packages without media for now (repeatable)")
    parser.add_argument("--support-only", action="append", default=[], metavar="PINNED_REF",
                        help="with --export-docs: use an exact already-catalogued dependency for closure only; "
                             "with --refresh-gl-stills also --hold its exact ID (no historic refresh)")
    parser.add_argument("--published", help="hub or dir://PATH mirrors (os.pathsep-separated; default: $UNIENV_SIM_ASSETS_PUBLISHED)")
    parser.add_argument("--published-pins", type=Path, help="refresh only these exact CSV pins (id, version, digest)")
    parser.add_argument("--stages", help="release stage dirs whose sidecars give staged trees their parity rows "
                                         "(os.pathsep-separated; default: $UNIENV_SIM_ASSETS_STAGES)")
    args = parser.parse_args(argv)
    rerender_options = {}
    if args.rerender_list:
        if not args.export_docs and not (args.ref and args.still_only and args.renderer in RERENDER_EPOCHS
                                         and not args.reuse_stills_from_parent and not args.plan):
            parser.error("--rerender-list requires --export-docs or explicit GL/Filament --ref with --still-only")
        try:
            rerender_options["rerender"] = RerenderList.read(args.rerender_list, args.reason)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.reason is not None:
        parser.error("--reason requires --rerender-list")
    if args.adopt_filament_stills and not (args.export_docs and args.refresh_filament_stills):
        parser.error("--adopt-filament-stills requires --export-docs and --refresh-filament-stills")
    if (not args.reuse_stills_from_parent and args.renderer == OVPHYSX_STILL
            and (not args.still_only or args.physics not in (None, "ovphysx"))):
        parser.error(f"{OVPHYSX_STILL} requires --still-only and OvPhysX physics")
    if args.renderer in NO_TORCH_JIT:  # before anything imports torch; also inherited by the per-card processes
        os.environ.setdefault("PYTORCH_JIT", "0")
    store = store_root(args.store)
    if args.reuse_stills_from_parent:
        from unienv_sim_assets.ref import parse_ref
        from unienv_sim_assets.store import read_json

        if not args.ref or not store or args.dry_run or args.physics or args.hdri:
            parser.error("parent reuse requires --ref and a render store; no export or rendering overrides")
        if args.parent_renders_git and not args.parent_renders_revision:
            parser.error("--parent-renders-git needs --parent-renders-revision")
        rows = read_json(args.reuse_stills_from_parent)
        store.mkdir(parents=True, exist_ok=True)
        for ref in args.ref:
            result = reuse_stills_from_parent(ref, rows[parse_ref(ref).id], store, parent_store=args.parent_store,
                                              revision=args.parent_renders_revision, parent_git=args.parent_renders_git,
                                              routes=(args.renderer,) if args.renderer else PARENT_STILL_ROUTES)
            print(json.dumps(result), flush=True)
        return 0
    if args.parent_store or args.parent_renders_revision or args.parent_renders_git:
        parser.error("parent options require --reuse-stills-from-parent")
    if args.published_pins and not args.export_docs:
        parser.error("--published-pins requires --export-docs")
    if args.export_docs:
        value = args.published or os.environ.get("UNIENV_SIM_ASSETS_PUBLISHED", "")
        roots = [p for p in re.split(rf"{re.escape(os.pathsep)}(?!//)", value) if p]  # keeps dir://
        stage_roots = (args.stages or os.environ.get("UNIENV_SIM_ASSETS_STAGES", "")).split(os.pathsep)
        print(json.dumps(export_docs(store, roots, dry_run=args.dry_run, exclude=args.exclude, hold=args.hold,
                                     stage_roots=stage_roots, live=True, catalogue_seed=args.catalogue_seed,
                                     **({"published_pins": args.published_pins} if args.published_pins else {}),
                                     max_files_per_commit=args.max_files_per_commit, readback=args.readback,
                                     filament_pending=args.filament_pending, support_only=args.support_only,
                                     **({"audit_all_render_records": True} if args.audit_all_render_records else {}),
                                     **({"preview_pending": json.loads(args.preview_pending.read_bytes())}
                                        if args.preview_pending else {}),
                                     refresh_previous_frame=args.refresh_previous_frame,
                                     historic_frame_cards=(json.loads(args.historic_frame_cards.read_bytes())
                                                           if args.historic_frame_cards else ()),
                                     refresh_gl_stills=args.refresh_gl_stills,
                                     refresh_filament_stills=args.refresh_filament_stills, **rerender_options,
                                     adopt_filament_stills=args.adopt_filament_stills,
                                     historic_gl_cards=(json.loads(args.historic_gl_cards.read_bytes())
                                                         if args.historic_gl_cards else ()),
                                     refresh_motion=args.refresh_motion,
                                     historic_motion_cards=(json.loads(args.historic_motion_cards.read_bytes())
                                                            if args.historic_motion_cards else ())), indent=1), flush=True)
        return 0
    if args.renderer is None:
        parser.error("--renderer is required to render or plan")
    if store is None:
        parser.error(f"set --store or ${STORE_ENV}")
    store.mkdir(parents=True, exist_ok=True)
    if args.plan:
        for ref, missing in plan(args.renderer, store, still_only=args.still_only, physics=args.physics):
            print(f"{ref:60s} {', '.join(missing) or 'complete'}")
        return 0
    if args.ref:
        for ref in args.ref:  # a failure stops the batch; --all then renders what is left one card per process
            result = render_one(ref, args.renderer, store, args.ffmpeg, args.physics, args.hdri,
                                **rerender_options, **({'still_only': True} if args.still_only else {}))
            gc.collect()
            print(json.dumps({**result, **_rss_mb()}), flush=True)  # growth across a batch shows card by card
        return 0

    def run(refs):
        cmd = [sys.executable, __file__, "--renderer", args.renderer, "--store", str(store),
               *[arg for ref in refs for arg in ("--ref", ref)],
               *(["--ffmpeg", args.ffmpeg] if args.ffmpeg else []), *(["--physics", args.physics] if args.physics else []),
               *(["--hdri", args.hdri] if args.hdri else []), *(["--still-only"] if args.still_only else [])]
        rc = subprocess.run(cmd, check=False).returncode
        print(f"{' '.join(refs)} {args.renderer} exit={rc}", flush=True)
        return rc

    todo = [ref for ref, missing in plan(args.renderer, store, still_only=args.still_only, physics=args.physics) if missing]
    if todo and not args.one_process_per_card and run(todo) == 0:
        return 0
    status = 0
    for ref in [ref for ref, missing in plan(args.renderer, store, still_only=args.still_only, physics=args.physics) if missing and ref in todo]:
        status = run([ref]) or status
    return status


if __name__ == "__main__":
    sys.exit(main())
