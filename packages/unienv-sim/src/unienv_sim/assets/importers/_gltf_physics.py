"""Portable single-body KHR physics and the SimReady packed-hull profile.

The packed vertices are in body coordinates, not in the collider's mesh-node
coordinates. They replace the KHR mesh hulls when present (several hulls may
represent one concave part). Keep the original glTF scene origin as the IR root.
"""
from dataclasses import replace
from math import isfinite

from ..ir import CollisionGeom, ContactParams, Inertial, TriangleMesh
from .primitives import Location, rotation, tensor_components, vec

EXT = "KHR_physics_rigid_bodies"
# Known non-physics extensions may still incur separate visual losses. An
# unknown extension cannot be assumed to leave rigid geometry or dynamics alone.
_VISUAL = frozenset({"KHR_draco_mesh_compression", "EXT_meshopt_compression", "EXT_mesh_gpu_instancing",
    "KHR_mesh_quantization", "KHR_texture_transform", "KHR_texture_basisu", "EXT_texture_webp", "MSFT_texture_dds",
    "KHR_lights_punctual", "KHR_animation_pointer", "MSFT_lod", "KHR_materials_anisotropy", "KHR_materials_clearcoat",
    "KHR_materials_diffuse_transmission", "KHR_materials_dispersion", "KHR_materials_emissive_strength",
    "KHR_materials_ior", "KHR_materials_iridescence", "KHR_materials_pbrSpecularGlossiness", "KHR_materials_sheen",
    "KHR_materials_specular", "KHR_materials_transmission", "KHR_materials_unlit", "KHR_materials_variants",
    "KHR_materials_volume", "KHR_materials_volume_scatter"})
_EXTRAS = {"mass", "density", "collisionHulls", "joints"}


def _get(doc, key, default=None):
    return doc.get(key, default) if isinstance(doc, dict) else getattr(doc, key, default)


def _extensions(doc):
    return (_get(doc, "extensions") or {}).keys()


def _extras(node):
    extras = _get(node, "extras")
    return extras if isinstance(extras, dict) else {}


def extensions(document, nodes):
    found = set(_extensions(document)) | set(_get(document, "extensionsUsed") or ()) | set(_get(document, "extensionsRequired") or ())
    for node in nodes:
        found.update(_extensions(node))
    return found


def unsupported(found):
    return found - _VISUAL - {EXT}


def authored(found, nodes):
    return EXT in found or any(_EXTRAS & _extras(node).keys() for node in nodes)


def _fields(value, allowed, label):
    if not isinstance(value, dict) or value.keys() - allowed:
        raise ValueError(f"Unsupported {label}: {sorted(value.keys() - allowed) if isinstance(value, dict) else 'not an object'}")
    return value


def _number(value, label, *, minimum=0.):
    if type(value) not in (int, float) or not isfinite(value) or value < minimum:
        raise ValueError(f"Invalid {label}: expected a finite number ≥ {minimum}")
    return float(value)


def _index(rows, index, label):
    if type(index) is not int or not 0 <= index < len(rows):
        raise ValueError(f"Invalid {label} index: {index!r}")
    return rows[index]


def _vector(values, count, label):
    import numpy as np

    if not isinstance(values, (tuple, list)) or len(values) != count:
        raise ValueError(f"Invalid {label}: expected {count} components")
    return np.array([_number(v, label, minimum=-float("inf")) for v in values])


def _rotation(values):
    import numpy as np

    q = _vector(values, 4, "quaternion")
    norm = np.linalg.norm(q)
    if abs(norm - 1.) > 1e-5:
        raise ValueError("Physics transform needs a unit quaternion")
    return rotation(q[[3, 0, 1, 2]] / norm)


def _worlds(gltf, scene):
    import numpy as np

    worlds, parents = {}, {}
    todo = [(i, None) for i in scene.nodes or ()]
    while todo:
        i, parent = todo.pop()
        node = _index(gltf.nodes, i, "node")
        if i in worlds:
            raise ValueError("Physics scene must be a tree with unique node instances")
        pose = np.eye(4)
        if node.matrix is not None:
            if any(x is not None for x in (node.translation, node.rotation, node.scale)):
                raise ValueError("Physics node specifies both matrix and TRS")
            pose = _vector(node.matrix, 16, "node matrix").reshape(4, 4).T
            if not np.allclose(pose[3], (0., 0., 0., 1.)):
                raise ValueError("Physics node has a non-affine transform")
        else:
            pose[:3, :3] = _rotation(node.rotation or (0, 0, 0, 1)) @ np.diag(_vector(node.scale or (1, 1, 1), 3, "scale"))
            pose[:3, 3] = _vector(node.translation or (0, 0, 0), 3, "translation")
        worlds[i] = pose if parent is None else worlds[parent] @ pose
        parents[i] = parent
        todo.extend((child, i) for child in node.children or ())
    return worlds, parents


def _packed(gltf, info):
    import numpy as np

    _fields(info, {"bufferView", "byteOffset", "counts", "materials"}, "packed collision hulls")
    view = _index(gltf.bufferViews, info.get("bufferView"), "packed hull bufferView")
    buffer = _index(gltf.buffers, view.buffer, "packed hull buffer")
    blob = gltf.binary_blob()
    if view.buffer != 0 or buffer.uri or blob is None or view.extensions or view.byteStride is not None:
        raise ValueError("Packed collision hulls need an uncompressed, embedded GLB bufferView")
    counts, materials = info.get("counts"), info.get("materials")
    if (not isinstance(counts, list) or not counts or any(type(n) is not int or n < 4 for n in counts)
            or not isinstance(materials, list) or len(counts) != len(materials)):
        raise ValueError("Packed hull counts and materials must describe each nonempty 3D hull")
    offset = info.get("byteOffset", 0)
    start, size = (view.byteOffset or 0), sum(counts) * 12
    if (type(offset) is not int or min(start, offset) < 0 or (start + offset) % 4
            or offset + size > view.byteLength or start + offset + size > min(len(blob), buffer.byteLength)):
        raise ValueError("Packed collision hull bytes exceed their bufferView or are misaligned")
    pts = np.frombuffer(blob, dtype="<f4", count=size // 4, offset=start + offset).reshape(-1, 3)
    return zip(np.split(pts, np.cumsum(counts)[:-1]), materials)


def _hull(points):
    import numpy as np
    from scipy.spatial import ConvexHull, QhullError

    if not np.isfinite(points).all():
        raise ValueError("Nonfinite collision hull points")
    try:
        faces = ConvexHull(points)
    except QhullError as exc:
        raise ValueError("Authored collision hull is not volumetric") from exc
    # SciPy does not promise outward winding for simplices in 3D.
    triangles = faces.simplices.copy()
    xyz = points[triangles]
    backward = np.einsum("ij,ij->i", np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0]), faces.equations[:, :3]) < 0
    triangles[backward] = triangles[backward, ::-1]
    used, remapped = np.unique(triangles, return_inverse=True)
    return TriangleMesh(tuple(map(vec, points[used])), tuple(map(tuple, remapped.reshape(-1, 3).tolist())))


def _contact(materials, index):
    if index is None or type(index) is int and index == -1:
        return ContactParams()
    material = _fields(_index(materials, index, "physics material"), {"staticFriction", "dynamicFriction", "restitution"}, "physics material")
    static = _number(material["staticFriction"], "static friction") if "staticFriction" in material else None
    dynamic = _number(material["dynamicFriction"], "dynamic friction") if "dynamicFriction" in material else None
    if static != dynamic:
        raise ValueError("IR cannot represent distinct static and dynamic friction")
    restitution = _number(material["restitution"], "restitution") if "restitution" in material else None
    if restitution is not None and restitution > 1.:
        raise ValueError("Restitution cannot exceed one")
    return ContactParams(friction=static, restitution=restitution)


def read(f, gltf, scene):
    import numpy as np
    from ..exporters._mesh import Y_TO_Z
    from ..repair import inertia_from_collisions
    from ..validate import _tensor_problem

    worlds, parents = _worlds(gltf, scene)
    root = _fields((gltf.extensions or {}).get(EXT, {}), {"physicsMaterials", "physicsJoints"}, EXT)
    materials = root.get("physicsMaterials", [])
    if not isinstance(materials, list):
        raise ValueError("Physics materials must be an array")
    if root.get("physicsJoints", []) != []:
        raise ValueError("Articulated glTF physics joints are not supported")
    bodies, mesh_nodes, colliders = {}, set(), {}
    for i in worlds:
        node = gltf.nodes[i]
        ext = _fields((node.extensions or {}).get(EXT, {}), {"motion", "collider"}, f"node {i} physics")
        extras = _extras(node)
        if "joints" in extras and extras["joints"] != []:
            raise ValueError("Articulated glTF extras joints are not supported")
        if "motion" in ext or extras.keys() & (_EXTRAS - {"joints"}):
            bodies[i] = (ext.get("motion", {}), extras)
        if node.mesh is not None:
            mesh_nodes.add(i)
        if "collider" in ext:
            collider = _fields(ext["collider"], {"geometry", "physicsMaterial"}, "collider")
            geometry = _fields(collider.get("geometry"), {"node", "convexHull"}, "collider geometry")
            ref = geometry.get("node")
            if type(ref) is not int or ref not in worlds or gltf.nodes[ref].mesh is None or geometry.get("convexHull") is not True:
                raise ValueError("Expected a convex hull referencing a mesh node in the selected scene")
            colliders[i] = (ref, collider.get("physicsMaterial"))
    if len(bodies) != 1:
        raise ValueError("Expected a single dynamic body in the selected glTF scene")
    body, (motion, extras) = next(iter(bodies.items()))
    _fields(motion, {"mass", "centerOfMass", "inertiaDiagonal", "inertiaOrientation", "isKinematic"}, "body motion")
    if motion.get("isKinematic", False) is not False:
        raise ValueError("Kinematic glTF bodies are not supported")
    mass = _number(motion.get("mass", extras.get("mass")), "body mass in kilograms")
    if mass <= 0 or ("mass" in extras and not np.isclose(mass, _number(extras["mass"], "extras mass"), rtol=1e-6, atol=0.)):
        raise ValueError("Body needs a positive mass consistent with its extras")
    if "density" in extras:
        _number(extras["density"], "extras density")  # Redundant when explicit mass is supplied.
    bound = {body}
    for i in worlds:
        parent = i
        while parent is not None and parent != body:
            parent = parents[parent]
        if parent == body:
            bound.add(i)
    if not (mesh_nodes | set(colliders)) <= bound or any(ref not in bound for ref, _ in colliders.values()):
        raise ValueError("Physics scene contains geometry outside its dynamic body")
    pose = Y_TO_Z @ worlds[body]
    rot, pos = pose[:3, :3], pose[:3, 3]
    if not np.allclose(rot.T @ rot, np.eye(3), atol=1e-6) or np.linalg.det(rot) <= 0:
        raise ValueError("Dynamic body transform must be rigid and right-handed")
    loc = Location(f"glTF/nodes[{body}]")
    source = f.source(loc)
    def collision(i, shape, mat):
        return CollisionGeom(f"collision_{i}", shape, contact=_contact(materials, mat), mesh_approximation="convex_hull", source=source)
    if "collisionHulls" in extras:
        # Validate the declared materials even where packed hulls override them.
        for _, mat in colliders.values():
            _contact(materials, mat)
        collisions = tuple(collision(i, _hull(points @ rot.T + pos), mat)
                           for i, (points, mat) in enumerate(_packed(gltf, extras["collisionHulls"])))
    elif len(colliders) == 1 and mesh_nodes == set(colliders) == {next(iter(colliders.values()))[0]}:
        # Only this case makes the whole scene exactly the referenced collider.
        # Materialize its hull so any integrated inertia uses the same shape.
        import trimesh

        try:
            scene_mesh = trimesh.load_scene(f.path, process=False).to_mesh()
        except (ValueError, OSError, TypeError, IndexError, KeyError) as exc:
            raise ValueError(f"Could not read the referenced collider mesh: {exc}") from exc
        collisions = (collision(0, _hull(scene_mesh.vertices @ Y_TO_Z[:3, :3].T), next(iter(colliders.values()))[1]),)
    else:
        raise ValueError("Expected packed hulls or a convex collider of the single selected scene mesh")
    com = vec(rot @ _vector(motion["centerOfMass"], 3, "centre of mass") + pos) if "centerOfMass" in motion else None
    if "inertiaDiagonal" in motion:
        diag = _vector(motion["inertiaDiagonal"], 3, "inertia diagonal")
        axes = rot @ _rotation(motion.get("inertiaOrientation", (0, 0, 0, 1)))
        if com is None:
            com = inertia_from_collisions(collisions, f.path.parent, mass=mass)[0].com
        inertia = Inertial(mass, com, tensor_components(axes @ np.diag(diag) @ axes.T))
        if problem := _tensor_problem(inertia):
            raise ValueError(f"Nonphysical glTF rigid-body inertia: {problem}")
    else:
        if "inertiaOrientation" in motion:
            raise ValueError("Inertia orientation specified without a diagonal")
        inertia, _ = inertia_from_collisions(collisions, f.path.parent, mass=mass)
        if com is not None:
            # Match the SimReady profile: COM replaces the hull COM without shifting the tensor.
            inertia = replace(inertia, com=com)
        f.add("info", "GLTF_HULL_INERTIA", "integrated inertia from authored hulls at the specified mass", loc, None)
    return inertia, collisions
