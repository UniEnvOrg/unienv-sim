"""Process boundary for one CoACD call. Inputs and outputs are local NumPy arrays."""

import json
import sys
from importlib.metadata import version

import numpy as np


def _simplify(vertices, faces, options):
    """Replay a recorded input simplification, never simplify the visual used for scoring."""
    tool = options["input_simplifier"]
    if (
        len(faces) != options["original_faces"]
        or version(tool) != options["input_simplifier_version"]
    ):
        raise ValueError("Recorded input simplification does not match this mesh or tool version")
    if tool == "pymeshlab":
        import pymeshlab

        meshes = pymeshlab.MeshSet()
        meshes.add_mesh(pymeshlab.Mesh(vertex_matrix=vertices, face_matrix=faces))
        meshes.meshing_decimation_quadric_edge_collapse(
            targetfacenum=options["input_target_faces"],
            preservetopology=options["input_preserve_topology"],
            preservenormal=options["input_preserve_normal"],
        )
        mesh = meshes.current_mesh()
        vertices, faces = mesh.vertex_matrix(), mesh.face_matrix()
    elif tool == "fast-simplification":
        import trimesh

        mesh = trimesh.Trimesh(vertices, faces, process=False).simplify_quadric_decimation(
            face_count=options["input_target_faces"]
        )
        vertices, faces = mesh.vertices, mesh.faces
    else:
        raise ValueError(f"Unknown input simplifier {tool}")
    if len(faces) != options["input_faces"]:
        raise ValueError("Simplified face count changed")
    return vertices, faces


def main(src, dest):
    import coacd

    with np.load(src) as data:
        vertices, faces, options = (
            data["vertices"],
            data["faces"],
            json.loads(str(data["options"])),
        )
    if "input_simplifier" in options:
        vertices, faces = _simplify(vertices, faces, options)
        options = {
            k: v for k, v in options.items() if not k.startswith("input_") and k != "original_faces"
        }
    coacd.set_log_level("off")
    mesh = coacd.Mesh(
        np.ascontiguousarray(vertices, dtype=float),
        np.ascontiguousarray(faces, dtype=np.int32),
    )
    cuts = coacd.run_coacd(mesh, **options)
    np.savez(dest, *(v for v, _ in cuts))


if __name__ == "__main__":
    main(*sys.argv[1:])
