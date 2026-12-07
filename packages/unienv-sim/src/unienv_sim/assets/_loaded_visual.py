"""Independent opaque IR silhouette oracle, in the documented OpenCV convention."""
from types import SimpleNamespace

import numpy as np

from ..scene.spec import CameraSpec, Intrinsics, Pose
from ..state import fields as f
from ..state.kinematics import body_poses_from_joints
from ._loaded_model import array
from .exporters._mesh import geometry
from .importers.primitives import rotation
from .ir import Plane


# Thin articulated silhouettes at 96px were dominated by one-pixel edge
# sampling. Keep the same FoV and threshold but double the image resolution.
_SIZE = 192
_FOCAL = _SIZE * 66 / 96
_CENTER = _SIZE / 2


def camera(outputs):
    # Runtime pose is selected using canonical bounds after initialization.
    return CameraSpec('audit', (_SIZE, _SIZE), Intrinsics(_FOCAL, _FOCAL, _CENTER, _CENTER),
                      pose=Pose((0, 0, -3)), outputs=outputs, runtime_control=True)


class SilhouetteUnsupported(ValueError):
    """The input is outside the independent opaque raster oracle's domain."""


def silhouette(ir, state):
    from PIL import Image, ImageDraw

    if any(isinstance(v.geometry, Plane) and not all(v.geometry.size) for link in ir.links for v in link.visuals):
        raise SilhouetteUnsupported('reference silhouette needs finite visual shapes')
    if any(v.material is not None and v.material.alpha_mode != 'opaque' for link in ir.links for v in link.visuals):
        raise SilhouetteUnsupported('reference silhouette does not model alpha masking or blending')
    out = SimpleNamespace(ir=ir, memo={}, fail=lambda code, message, **_: ValueError(f'{code}: {message}'))
    q = state.get(f.JOINT_POS, np.empty((1, 0)))
    poses = body_poses_from_joints(ir, state[f.ROOT_POSE], q)[0]
    meshes = []
    for link, body in zip(ir.links, poses):
        for g in link.visuals:
            r = rotation(body[3:])
            rm, p = r @ rotation(g.origin.quat), body[:3] + r @ g.origin.position
            for m in geometry(out, g.geometry):
                embedded = getattr(m.visual, 'material', None) if g.material is None else None
                if getattr(embedded, 'alphaMode', 'OPAQUE') not in (None, 'OPAQUE'):
                    raise SilhouetteUnsupported('reference silhouette does not model an embedded alpha material')
                meshes.append((np.asarray(m.vertices) @ rm.T + p, np.asarray(m.faces)))
    if not meshes:
        return Pose((0, 0, -3)), np.zeros((_SIZE, _SIZE), dtype=bool)
    if sum(len(faces) for _, faces in meshes) > 1_000_000:
        raise SilhouetteUnsupported('reference silhouette is limited to one million triangles')
    # Camera at a diagonal to the asset, with world Z approximately up.
    forward = np.array((2., 2., -1.5)); forward /= np.linalg.norm(forward)
    right = np.cross(forward, (0, 0, 1)); right /= np.linalg.norm(right)
    axes = np.column_stack((right, np.cross(forward, right), forward))
    from scipy.spatial.transform import Rotation

    quat = Rotation.from_matrix(axes).as_quat()[[3, 0, 1, 2]]
    view = [(vertices @ axes, faces) for vertices, faces in meshes]
    lo = np.min([vertices.min(axis=0) for vertices, _ in view], axis=0)
    hi = np.max([vertices.max(axis=0) for vertices, _ in view], axis=0)
    center = (lo + hi) / 2
    camera_xyz = np.array((center[0], center[1], lo[2] - max(.05, np.max(hi[:2]-lo[:2]))))
    # Supersample the binary raster; don't include a one-pixel outward bias
    # from integer-rounded polygon coordinates in the native comparison.
    scale = 4
    image = Image.new('L', (_SIZE * scale, _SIZE * scale))
    draw = ImageDraw.Draw(image)
    for vertices, faces in view:
        v = vertices - camera_xyz
        pixels = (_FOCAL * v[:, :2] / v[:, 2, None] + _CENTER) * scale
        for tri in pixels[faces].reshape(-1, 6):
            draw.polygon(list(tri), fill=255)
    mask = np.asarray(image.resize((_SIZE, _SIZE), Image.Resampling.BOX)) >= 128
    return Pose(tuple(axes @ camera_xyz), tuple(quat)), mask


def collect(a, world, state):
    pose, reference = silhouette(a.ir, state)
    world.render_pipeline.set_camera_pose('audit', (*pose.position, *pose.quat))
    frame = world.render_pipeline.render(['audit'])['audit']
    ids = array(frame['seg_entity'])[0].reshape(reference.shape)
    mask = ids > 0
    union = np.count_nonzero(mask | reference)
    error = float(np.count_nonzero(mask ^ reference) / union) if union else 0.
    a.compare('visual.silhouette', a.ir.name, 0., error, atol=a.tol.silhouette_error,
              detail='1 - intersection over union; independent opaque IR triangle projection at authored state')
    rgb = array(frame['rgb'])[0]
    a.evidence['visual'] = {'resolution': [_SIZE, _SIZE], 'silhouette_iou': 1. - error,
                            'foreground_pixels': int(mask.sum()), 'reference_pixels': int(reference.sum()),
                            'mean_rgb': rgb[mask].mean(0).tolist() if mask.any() else None}
    # A color threshold needs calibrated illumination and tone mapping; preserve
    # observations grouped by native visual ID without claiming color parity.
    if 'seg_visual' in frame:
        labels = array(frame['seg_visual'])[0].reshape(reference.shape)
        a.evidence['visual']['mean_rgb_by_visual_id'] = {str(i): rgb[labels == i].mean(0).tolist()
                                                        for i in np.unique(labels) if i > 0}
