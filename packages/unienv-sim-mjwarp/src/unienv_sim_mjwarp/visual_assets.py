"""Adapters from scene lighting and 3DGS assets to MJWarp's native buffers."""

from pathlib import Path

import numpy as np
from PIL import Image
from plyfile import PlyData
from unienv_sim.state.kinematics import _rotate, compose_pose
from unienv_interface.backends import NumpyComputeBackend


def skybox(path, intensity, rotation):
    """Sample an equirectangular RGB image into the six MuJoCo cubemap faces."""
    with Image.open(path) as source:
        image = np.asarray(source.convert("RGB"), dtype=np.float32)
    h, w = image.shape[:2]
    if w != 2*h or h < 2:
        raise ValueError("mjwarp: environment map must be a 2:1 equirectangular RGB image")
    size = min(1024, max(1, w // 4))
    uv = (np.arange(size)+.5)*2/size - 1
    s, t = np.meshgrid(uv, uv)
    one = np.ones_like(s)
    faces = []
    for x, z, minus_y in ((one, -t, -s), (-one, -t, s), (s, one, t), (s, -one, -t),
                          (s, -t, one), (-s, -t, -one)):
        yaw = np.arctan2(-minus_y, x) - rotation
        pitch = np.arctan2(z, np.hypot(x, minus_y))
        u, v = (yaw/(2*np.pi)+.5)*w-.5, (.5-pitch/np.pi)*h-.5
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = (u-i)[..., None], (v-j)[..., None]
        j0, j1 = j.clip(0, h-1), (j+1).clip(0, h-1)
        row0 = image[j0, i % w]*(1-a) + image[j0, (i+1) % w]*a
        row1 = image[j1, i % w]*(1-a) + image[j1, (i+1) % w]*a
        faces.append(np.rint(np.clip((row0*(1-b)+row1*b)*intensity, 0, 255)).astype(np.uint8))
    return np.concatenate(faces)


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
    return pos, quat/norm, scale, np.concatenate((color, alpha), axis=1)


def splat_groups(scene, sample):
    if not scene.splats:
        return {}, None, {}
    poses = {s.name: sample.values[s.name]["pose"].copy() for s in scene.splats}
    unique, group_ids = np.unique(np.concatenate(list(poses.values()), axis=1), axis=0, return_inverse=True)
    attrs = [load_3dgs(s.file) for s in scene.splats]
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
    return params, group_ids.astype(np.int32), poses
