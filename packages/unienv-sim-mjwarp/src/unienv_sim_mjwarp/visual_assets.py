"""Adapters from scene lighting and 3DGS assets to MJWarp's native buffers."""

from pathlib import Path

import numpy as np
from plyfile import PlyData
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state.kinematics import _rotate, compose_pose
from unienv_interface.backends import NumpyComputeBackend


def load_3dgs(path):
    if Path(path).suffix.lower() != ".ply":
        raise ValueError("mjwarp: Gaussian splats require a 3DGS PLY file")
    vertex = PlyData.read(path)["vertex"].data

    def columns(names):
        if any(name not in vertex.dtype.names for name in names):
            raise ValueError(f"mjwarp: {path} is missing 3DGS vertex properties {names}")
        v = np.stack([vertex[name] for name in names], axis=-1).astype(np.float32)
        if not np.isfinite(v).all():
            raise ValueError(f"mjwarp: nonfinite splat parameters in {path}")
        return v

    pos = columns(("x", "y", "z"))
    quat = columns([f"rot_{i}" for i in range(4)])
    norm = np.linalg.norm(quat, axis=1, keepdims=True)
    if not len(pos) or not np.all(np.isfinite(norm) & (norm > 0)):
        raise ValueError(f"mjwarp: empty splat asset or invalid rotations in {path}")
    scale = np.exp(columns([f"scale_{i}" for i in range(3)]))
    if not np.all(np.isfinite(scale) & (scale > 0)):
        raise ValueError(f"mjwarp: invalid Gaussian scales in {path}")
    color = np.clip(.5 + np.sqrt(1/(4*np.pi))*columns([f"f_dc_{i}" for i in range(3)]), 0, 1)
    alpha = 1/(1+np.exp(-np.clip(columns(["opacity"]), -80, 80)))
    higher = tuple(k for k in vertex.dtype.names if k.startswith("f_rest_"))
    has_sh = any(np.any(vertex[k] != 0) for k in higher)
    return (pos, quat/norm, scale, np.concatenate((color, alpha), axis=1)), has_sh


_SPLAT_RULES = ParityRules("output", (
    ParityRule("output.mjwarp.splat.dc", "splats.spherical_harmonics", "approximated", "render DC color only"),
))


def splat_groups(scene, sample, backdrop=None):
    if not scene.splats and backdrop is None:
        return {}, None, {}, []
    poses = {s.name: sample.values[s.name]["pose"].copy() for s in scene.splats}
    splats = tuple(scene.splats)
    if backdrop is not None:
        splats = (*splats, backdrop)
        pose = (*backdrop.pose.position, *backdrop.pose.quat)
        poses[backdrop.name] = np.broadcast_to(np.asarray(pose), (len(sample.env_ids), 7)).copy()
    unique, group_ids = np.unique(np.concatenate(list(poses.values()), axis=1), axis=0, return_inverse=True)
    attrs, fallbacks = [], []
    for splat in splats:
        data, has_sh = load_3dgs(splat.file)
        attrs.append(data)
        if has_sh:
            fallbacks.append(_SPLAT_RULES.decide("output.mjwarp.splat.dc", f"splat/{splat.name}",
                subject=splat.name, consumer="mjwarp.raytrace", role="render",
                detail="raytrace does not evaluate view-dependent higher-order SH coefficients").to_metadata())
    pos, quat, scale, rgba = [], [], [], []
    for env in unique:
        for pose, (p, q, sc, co) in zip(env.reshape(-1, 7), attrs):
            pos.append(pose[:3] + _rotate(pose[3:], p, NumpyComputeBackend))
            quat.append(compose_pose(pose, np.c_[np.zeros_like(p), q])[:, 3:])
            scale.append(sc)
            rgba.append(co)
    n = sum(len(a[0]) for a in attrs)
    params = {f"splat_{key}": np.concatenate(data).astype(np.float32)
              for key, data in zip(("position", "rotation", "scale", "rgba"), (pos, quat, scale, rgba))}
    params["splat_adr"] = np.arange(len(unique)+1, dtype=np.int32)*n
    return params, group_ids.astype(np.int32), poses, fallbacks
