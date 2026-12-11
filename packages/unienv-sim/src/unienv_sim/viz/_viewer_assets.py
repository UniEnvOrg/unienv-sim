"""The viewer consumes GLB visuals and rest topology, not backend-native objects."""

from pathlib import Path

import numpy as np

from ..assets.export_cache import export_cached
from ..assets._kinematics import inverse, matrix
from ..assets.convert import get_exporter
from ..assets.exporters._mesh import Y_TO_Z, glb_bytes
from ..state.kinematics import link_pose_map


def viewer_glb(handle):
    # The viewer applies each canonical link pose independently. Export a
    # visual transfer artifact, not a new simulator asset with missing joints.
    return export_cached(handle.ir, get_exporter("gltf"), "render", False,
                         **getattr(handle, "export_quality", {})).path


def link_glbs(handle, path=None):
    """Split the cached asset GLB into one link-local Z-up payload per visual link.

    Viser's GLB node does not add an axis correction. Keep the local coordinates
    in the canonical Z-up frame so its handle is exactly the L0 body transform.
    """
    import trimesh

    ir = handle.ir
    if not any(link.visuals for link in ir.links):
        return {}
    scene = trimesh.load_scene(viewer_glb(handle) if path is None else path, process=False)
    unpose = {name: matrix(inverse(pose)) @ Y_TO_Z for name, pose in link_pose_map(ir).items()}
    by_name = sorted(unpose, key=len, reverse=True)
    by_link = {}
    for node in scene.graph.nodes_geometry:
        transform, geom = scene.graph[node]
        link = next((name for name in by_name if node.startswith(name + "/")), None)
        if link is None:
            raise ValueError(f"Cannot associate GLB visual node {node!r} with a link of {ir.name!r}")
        if link not in by_link:
            by_link[link] = trimesh.Scene()
        by_link[link].add_geometry(scene.geometry[geom], node_name=node, geom_name=geom,
                                   transform=unpose[link] @ transform)
    return {i: glb_bytes(by_link[link.name]) for i, link in enumerate(ir.links) if link.name in by_link}


def gaussian_splats(file):
    """Convert the standard 3DGS PLY fields into viser's parameterization (DC color)."""
    from trimesh.exchange.ply import load_ply

    path = Path(file)
    if path.suffix.lower() != ".ply":
        raise ValueError(f"Viser Gaussian splats require a 3DGS PLY, got {file!r}")
    with path.open("rb") as stream:
        record = load_ply(stream, skip_materials=True)["metadata"]["_ply_raw"]["vertex"]["data"]

    def columns(names):
        return np.column_stack([record[name].reshape(-1) for name in names])

    xyz = columns("xyz")
    scale = np.exp(columns(f"scale_{i}" for i in range(3)))
    quat = columns(f"rot_{i}" for i in range(4))
    quat /= np.maximum(np.linalg.norm(quat, axis=1, keepdims=True), 1e-12)
    w, x, y, z = quat.T
    rot = np.array([[1 - 2 * (y*y + z*z), 2 * (x*y - w*z), 2 * (x*z + w*y)],
                    [2 * (x*y + w*z), 1 - 2 * (x*x + z*z), 2 * (y*z - w*x)],
                    [2 * (x*z - w*y), 2 * (y*z + w*x), 1 - 2 * (x*x + y*y)]]).transpose(2, 0, 1)
    cov_factor = rot * scale[:, None, :]
    cov = cov_factor @ cov_factor.transpose(0, 2, 1)
    rgb = np.clip(0.5 + 0.28209479 * columns(f"f_dc_{i}" for i in range(3)), 0, 1)
    opacity = 1 / (1 + np.exp(-np.clip(record["opacity"].reshape(-1, 1), -80, 80)))
    return xyz, cov, rgb, opacity
