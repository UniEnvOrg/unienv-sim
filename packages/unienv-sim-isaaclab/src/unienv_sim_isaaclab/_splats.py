"""Render-only Gaussian fields in the native Newton Warp renderer."""
from hashlib import file_digest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, Vt

from unienv_sim.assets.cache_store import cache_home, entry_lock, lock, mark_used, start_expiry

from ._usd import set_pose


def _read_ply(path):
    try:
        import open3d as o3d
    except ImportError as exc:
        from unienv_sim.errors import unsupported
        from unienv_sim.world.build_report import OUTPUT_RULES

        raise unsupported(OUTPUT_RULES, "output.splats.unsupported", "renderer/isaaclab-newton.warp",
                          "Gaussian PLY unavailable: install unienv-sim-isaaclab[splats] for Open3D",
                          role="render", consumer="isaaclab-newton.warp") from exc
    from newton import Gaussian

    # Open3D 0.20 presents grouped 3DGS attributes; Newton 1.9.0's loader
    # only recognizes scalar columns and otherwise silently defaults to white
    # unit Gaussians. Older Open3D builds may still expose separate columns.
    attrs = {key: value.numpy() for key, value in o3d.t.io.read_point_cloud(str(path)).point.items()}

    def get(group, count):
        if group in attrs:
            return attrs[group]
        keys = [f"{group}_{i}" for i in range(count)]
        if all(key in attrs for key in keys):
            return np.column_stack([attrs[key].reshape(-1) for key in keys])
        raise ValueError(f"Newton Warp splat missing {group} data: {path}")

    pos = attrs.get("positions")
    if pos is None or not len(pos) or "opacity" not in attrs:
        raise ValueError(f"Newton Warp splat needs positions and opacities: {path}")
    rotation, scale, dc = get("rot", 4), get("scale", 3), get("f_dc", 3)
    norm = np.linalg.norm(rotation, axis=-1, keepdims=True)
    # Open3D's grouped 3DGS reader already converts logarithmic axes to metres.
    if "scale" not in attrs:
        scale = np.exp(scale.astype(np.float64)).astype(np.float32)
    opacity = attrs["opacity"].reshape(-1)
    if not all(np.isfinite(a).all() for a in (pos, norm, scale, dc, opacity)) or (norm <= 0.).any() or (scale <= 0.).any():
        raise ValueError(f"Newton Warp splat has invalid vertex data: {path}")
    rest = attrs.get("f_rest")
    if rest is None:
        keys = sorted((key for key in attrs if key.startswith("f_rest_") and key[7:].isdigit()),
                      key=lambda key: int(key[7:]))
        if keys:
            rest = np.column_stack([attrs[key].reshape(-1) for key in keys])
    if rest is not None and np.any(rest != 0.):
        raise ValueError(f"Newton Warp splat only renders degree-zero spherical harmonics: {path}")
    return Gaussian(pos, rotations=rotation[:, [1, 2, 3, 0]] / norm, scales=scale,
                    opacities=1. / (1. + np.exp(-np.clip(opacity, -80., 80.))), sh_coeffs=dc, sh_degree=0)


def _export_ply(source_path):
    # Content-address the Vulkan-independent PLY -> binary USD conversion;
    # row placement stays in the instance stage and never affects this key.
    with source_path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    cache = cache_home()
    start_expiry(cache)
    directory = cache / "exports" / digest / "isaac-newton-gaussian-usd-v1"
    path = directory / "field.usdc"
    with lock(entry_lock(directory)):
        if not path.is_file():
            source = _read_ply(source_path)
            with TemporaryDirectory(dir=directory.parent, prefix=".gaussian-") as temp:
                staging = Path(temp)
                stage = Usd.Stage.CreateNew(str(staging / path.name))
                UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
                UsdGeom.SetStageMetersPerUnit(stage, 1.)
                prim = stage.DefinePrim("/Field", "ParticleField3DGaussianSplat")
                stage.SetDefaultPrim(prim)
                arrays = (("positions", Vt.Vec3fArray, source.positions),
                          ("orientations", Vt.QuatfArray, source.rotations),
                          ("scales", Vt.Vec3fArray, source.scales),
                          ("opacities", Vt.FloatArray, source.opacities),
                          ("radiance:sphericalHarmonicsCoefficients", Vt.Vec3fArray, source.sh_coeffs))
                for name, factory, data in arrays:
                    prim.GetAttribute(name).Set(factory.FromNumpy(np.ascontiguousarray(data)))
                prim.GetAttribute("radiance:sphericalHarmonicsDegree").Set(0)
                stage.GetRootLayer().Save()
                directory.mkdir(exist_ok=True)
                (staging / path.name).replace(path)
                (directory / ".export.json").write_text(json.dumps({"path": path.name, "files": [path.name],
                                                                     "loss": [], "diagnostics": []}))
        mark_used(directory)
    return path


def _gaussian(prim, path):
    if path.suffix.lower() == ".ply":
        prim.GetReferences().AddReference(str(_export_ply(path)), Sdf.Path("/Field"))
        return
    src = Usd.Stage.Open(str(path))
    if not src or not src.GetDefaultPrim():
        raise ValueError(f"Newton Warp splat needs a default prim: {path}")
    root = src.GetDefaultPrim()
    if UsdGeom.GetStageMetersPerUnit(src) != 1 or UsdGeom.GetStageUpAxis(src) != UsdGeom.Tokens.z:
        raise ValueError(f"Newton Warp splat USD must be Z-up and in metres: {path}")
    if root.GetTypeName() != "ParticleField3DGaussianSplat":
        raise ValueError(f"Newton Warp splat USD needs a ParticleField3DGaussianSplat default prim: {path}")
    degree = root.GetAttribute("radiance:sphericalHarmonicsDegree")
    coeff = root.GetAttribute("radiance:sphericalHarmonicsCoefficients")
    pos = root.GetAttribute("positions")
    if (degree.HasValue() and degree.Get() != 0) or (coeff.HasValue() and pos.HasValue()
                                                     and len(coeff.Get()) != len(pos.Get())):
        raise ValueError(f"Newton Warp splat only renders degree-zero spherical harmonics: {path}")
    prim.GetReferences().AddReference(str(path), root.GetPath())


def author(stage, base, spec, pose):
    from isaaclab.sim.utils.semantics import add_labels

    path = Path(spec.file).expanduser().resolve()
    if path.suffix.lower() not in {".ply", ".usd", ".usda", ".usdc"} or not path.is_file():
        raise ValueError(f"Newton Warp expected a 3DGS PLY or Gaussian field USD for {spec.name!r}: {path}")
    root = UsdGeom.Xform.Define(stage, base).GetPrim()
    set_pose(root, pose)
    # Keep the field render-only while supplying a native transform per clone.
    # A kinematic holder also handles scenes with no other native bodies.
    UsdPhysics.RigidBodyAPI.Apply(root).CreateKinematicEnabledAttr(True)
    inertia = UsdPhysics.MassAPI.Apply(root)
    inertia.CreateMassAttr(1.)
    inertia.CreateDiagonalInertiaAttr(Gf.Vec3f(1., 1., 1.))
    prim = stage.DefinePrim(root.GetPath().AppendChild("Field"), "ParticleField3DGaussianSplat")
    _gaussian(prim, path)
    add_labels(prim, ["gaussian"], "unienv_splat")
