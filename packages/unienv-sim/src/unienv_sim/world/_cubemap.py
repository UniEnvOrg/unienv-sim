"""Pinhole face views and the device-local cubemap image pass."""
from dataclasses import replace
from math import ceil, sqrt

import numpy as np
from unienv_interface.backends import get_backend_from_tensor

from ..cameras.lens import rays
from ..scene.spec import Distortion, Intrinsics
from ..state.kinematics import compose_pose, rotate
from .light_texture import srgb_to_linear
from .segmentation import SEG_OUTPUTS

# Face -> optical camera, +X,+Y,+Z,-X,-Y,-Z. Keep the signed permutations
# exact (including ties at cube vertices) and derive them from the same wxyz
# quaternions we compose with the sampled local camera pose.
_S = sqrt(.5)
_ROTATION = np.array([(_S, 0, _S, 0), (_S, -_S, 0, 0), (1, 0, 0, 0),
                      (_S, 0, -_S, 0), (_S, _S, 0, 0), (0, 0, 1, 0)])
_AXES = np.rint(rotate(_ROTATION[:, None], np.eye(3), np)).astype(np.float32)
_GUARD = 2


def face_name(camera, face):
    # '/' is forbidden in authored scene keys.
    return f'{camera}/face_{face}'


def _edge(camera):
    k = camera.intrinsics
    return ceil(2 * max(k.fx, k.fy) * camera.oversample) + 2 * _GUARD


def render_cameras(cameras, faces):
    """Materialize only reachable views. Never feed these specs to the sampler."""
    for camera in cameras:
        if camera.name not in faces:
            yield camera
            continue
        edge = _edge(camera)
        f = edge / 2 - _GUARD
        center = (edge - 1) / 2
        for face in faces[camera.name]:
            # A range-near hit at a cube vertex is only near/sqrt(3) in face Z.
            yield replace(camera, name=face_name(camera.name, face), resolution=(edge, edge),
                          intrinsics=Intrinsics(f, f, center, center), near=camera.near / sqrt(3),
                          distortion=Distortion(), oversample=1.)


def render_sample(sample, faces):
    """Expand an already sampled pose (build, reset, reload or runtime edit)."""
    if not faces:
        return sample
    values = dict(sample.values)
    for camera, indices in faces.items():
        if camera in values:
            for face in indices:
                offset = np.r_[np.zeros(3), _ROTATION[face]]
                values[face_name(camera, face)] = {**values[camera], 'pose': compose_pose(values[camera]['pose'], offset)}
    return replace(sample, values=values)


class Cubemap:
    """One shared logical-ray → guarded-face texel table per calibration."""

    def __init__(self, camera):
        dirs, valid = rays(camera.resolution, camera.intrinsics, camera.distortion)
        self.edge = edge = _edge(camera)
        f = edge / 2 - _GUARD
        center = (edge - 1) / 2
        face = np.argmax(np.abs(dirs), axis=-1)
        z = np.take_along_axis(dirs, face[..., None], axis=-1)[..., 0]
        face += 3 * (z < 0)
        self.faces = tuple(map(int, np.unique(face[valid])))
        self._devices = {}
        if not self.faces:
            return
        # Out-of-lens pixels will be masked after all derived passes. Give
        # them safe indices even if their dominant face was culled entirely.
        base = np.zeros(valid.shape, np.int64)
        uv = np.zeros((*valid.shape, 2), np.float32)
        for index, side in enumerate(self.faces):
            take = (face == side) & valid
            base[take] = index * edge * edge
            uv[take] = (dirs[take] @ _AXES[side, :2].T) / np.abs(z[take, None])
        uv = center + f * uv
        frac = uv - np.floor(uv)
        u, v = np.floor(uv).astype(np.int64).transpose(2, 0, 1)
        x, y = np.floor(uv + .5).astype(np.int64).transpose(2, 0, 1)
        # Use the direction of the actual nearest pinhole texel, not the
        # continuous fisheye sample, when converting the face Z into range.
        inv_z = np.sqrt(1 + ((x-center)**2 + (y-center)**2) / f**2).astype(np.float32)
        self._lut = (base + v*edge + u, frac[..., :1], frac[..., 1:], base + y*edge + x, inv_z,
                     dirs[..., 2], srgb_to_linear(np.arange(256, dtype=np.float32) / 255), _AXES)

    def remap(self, camera, images):
        """Gather a batch of face frames into logical passes before derivation."""
        first = next(iter(images[0].values()))
        xp = get_backend_from_tensor(first)
        device = getattr(first, 'device', None)
        key = xp, device
        if key not in self._devices:
            self._devices[key] = tuple(xp.asarray(a, device=device) for a in self._lut)
        base, dx, dy, nearest, inv_z, ray_z, linear, axes = self._devices[key]

        def atlas(output):
            views = []
            for face, frame in zip(self.faces, images):
                image = frame[output]
                if output == 'normals':
                    image = image @ axes[face]
                views.append(xp.reshape(image, (len(image), -1, *image.shape[3:])))
            return xp.concat(views, axis=1)

        result = {}
        if 'depth' in images[0]:
            r = atlas('depth')[:, nearest] * inv_z
            hit = (r >= camera.near) & (r < camera.far)
            result['range'] = xp.where(hit, r, float('inf'))
            # mask_lens sets rear hits to NaN; rear misses remain +inf.
            z = xp.where(hit, r, 0.) * ray_z
            result['depth'] = xp.where(hit, z, float('inf'))
        for output in images[0]:
            if output == 'depth':
                continue
            image = atlas(output)
            if output in ('rgb', 'rgb_debug'):
                def sample(index):
                    return linear[xp.astype(image[:, index], xp.default_index_dtype)]

                def row(index):
                    return (1 - dx) * sample(index) + dx * sample(index + 1)

                color = (1 - dy) * row(base) + dy * row(base + self.edge)
                srgb = xp.where(color <= .0031308, color * 12.92, 1.055 * color ** (1/2.4) - .055)
                result[output] = xp.astype(xp.round(255 * srgb), xp.uint8)
            elif output in SEG_OUTPUTS:
                result[output] = xp.where(hit, image[:, nearest], 0)
            elif output == 'normals':
                result[output] = xp.where(hit[..., None], image[:, nearest], float('nan'))
        return result
