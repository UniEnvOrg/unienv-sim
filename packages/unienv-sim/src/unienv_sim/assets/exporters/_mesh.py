"""Mesh conversion in IR coordinates (glTF files are Y-up, IR is Z-up)."""
from __future__ import annotations

from dataclasses import replace
import math

import numpy as np

from ...scene.spec import Pose
from .._kinematics import inverse, matrix
from .._resources import resolve
from ..ir import Box, Capsule, Cylinder, Mesh, Plane, Sphere

Y_TO_Z = matrix(Pose(quat=(math.sqrt(.5), math.sqrt(.5), 0, 0)))


def geometry(out, shape):
    """List of trimesh primitives in the geom frame, retaining per-primitive materials."""
    import trimesh as t

    if isinstance(shape, Mesh):
        source = resolve(out.ir, shape.path)
        reference = getattr(shape, "reference", Pose())
        key = ("mesh", source, tuple(shape.scale), reference)
        if key not in out.memo:
            try:
                scene = t.load_scene(source, process=False)
                transform = np.diag((*shape.scale, 1)) @ matrix(inverse(reference))
                if source.suffix.lower() in (".glb", ".gltf"):
                    transform = transform @ Y_TO_Z
                meshes = []
                for node in scene.graph.nodes_geometry:
                    placement, name = scene.graph[node]
                    mesh = scene.geometry[name].copy()
                    if isinstance(mesh, t.Trimesh) and len(mesh.faces):
                        if isinstance(mesh.visual, t.visual.texture.TextureVisuals) and isinstance(
                            mesh.visual.material, t.visual.material.MultiMaterial
                        ) and mesh.visual.face_materials is not None:
                            materials = mesh.visual.material.materials
                            for i, mat in enumerate(materials):
                                selected = np.flatnonzero(mesh.visual.face_materials == i)
                                if selected.size:
                                    sub = mesh.submesh([selected], append=True, repair=False)
                                    sub.visual.material = mat.copy()
                                    meshes.append(sub.apply_transform(transform @ placement))
                        else:
                            meshes.append(mesh.apply_transform(transform @ placement))
                if not meshes:
                    raise ValueError("mesh contains no triangles")
                out.memo[key] = meshes
            except Exception as exc:
                raise out.fail("MESH_CONVERSION", f"{source}: {exc}", element=shape.path) from exc
        return [mesh.copy() for mesh in out.memo[key]]
    if isinstance(shape, Box):
        mesh = t.creation.box(shape.size)
    elif isinstance(shape, Sphere):
        mesh = t.creation.icosphere(subdivisions=2, radius=shape.radius)
    elif type(shape).__name__ == "Ellipsoid":  # Added by the import worker.
        mesh = t.creation.icosphere(subdivisions=2).apply_scale(shape.radii)
    elif isinstance(shape, Cylinder):
        mesh = t.creation.cylinder(radius=shape.radius, height=shape.length, sections=32)
    elif isinstance(shape, Capsule):
        mesh = t.creation.capsule(radius=shape.radius, height=shape.length, count=(16, 32))
    elif isinstance(shape, Plane):
        x, y = [s if s > 0 else 100. for s in shape.size]
        if not all(shape.size):
            out.loss("infinite_plane", str(shape), "infinite axes limited to 100 m", "approximated")
        mesh = t.Trimesh(vertices=[[-x/2, -y/2, 0], [x/2, -y/2, 0], [x/2, y/2, 0], [-x/2, y/2, 0]],
                         faces=[[0, 1, 2], [0, 2, 3]], process=False)
    else:
        raise out.fail("UNSUPPORTED_GEOMETRY", repr(shape))
    return [mesh]


def image(out, ref):
    from PIL import Image

    try:
        with Image.open(resolve(out.ir, ref)) as img:
            return img.copy()
    except (OSError, ValueError) as exc:
        raise out.fail("TEXTURE_READ", str(exc), element=ref) from exc


def uv_for(mesh):
    uv = getattr(mesh.visual, "uv", None)
    if uv is None:
        # Planar UVs on the two widest axes; explicitly authored UVs are never changed.
        axes = np.argsort(np.ptp(mesh.vertices, axis=0))[-2:]
        vertices = mesh.vertices[:, axes]
        uv = (vertices - vertices.min(axis=0)) / np.maximum(np.ptp(vertices, axis=0), 1e-12)
    return uv


def visuals(out, geom):
    import trimesh as t

    meshes = geometry(out, geom.geometry)
    if out.proxy:
        mesh = t.util.concatenate(meshes)
        try:
            hull = mesh.convex_hull
            if len(hull.faces) > 48:
                hull = t.creation.box(bounds=mesh.bounds)
        except (ValueError, t.exceptions.GeometryError):
            hull = mesh
        except Exception as exc:
            from scipy.spatial import QhullError

            if not isinstance(exc, QhullError):
                raise
            # Planar proxies stay planar and need no hull.
            hull = mesh
        hull.visual = t.visual.ColorVisuals()
        return [hull]
    if (pbr := geom.material) is not None:
        mat = t.visual.material.PBRMaterial(
            name=pbr.name or geom.name, baseColorFactor=pbr.base_color,
            metallicFactor=pbr.metallic, roughnessFactor=pbr.roughness, emissiveFactor=pbr.emissive,
            baseColorTexture=image(out, pbr.base_color_texture) if pbr.base_color_texture else None,
            metallicRoughnessTexture=image(out, pbr.metallic_roughness_texture) if pbr.metallic_roughness_texture else None,
            normalTexture=image(out, pbr.normal_texture) if pbr.normal_texture else None,
            occlusionTexture=image(out, pbr.occlusion_texture) if pbr.occlusion_texture else None,
            emissiveTexture=image(out, pbr.emissive_texture) if pbr.emissive_texture else None,
            alphaMode=pbr.alpha_mode.upper(), alphaCutoff=pbr.alpha_cutoff,
        )
        for mesh in meshes:
            mesh.visual = t.visual.TextureVisuals(uv=uv_for(mesh), material=mat)
    return meshes


def material(mesh):
    mat = getattr(mesh.visual, "material", None)
    if mat is not None:
        return mat if hasattr(mat, "baseColorFactor") else mat.to_pbr()
    return None


def material_color(mat):
    return tuple(np.asarray(mat.baseColorFactor, dtype=float) / 255) if mat.baseColorFactor is not None else (1.,)*4


def glb_bytes(scene):
    import trimesh

    # trimesh rejects a completely empty scene; a camera-less, empty glTF scene is valid.
    if not scene.geometry:
        import json
        import struct

        body = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{}]}, separators=(",", ":")).encode()
        body += b" " * (-len(body) % 4)
        return struct.pack("<4sIIII", b"glTF", 2, 20 + len(body), len(body), 0x4E4F534A) + body
    return trimesh.exchange.gltf.export_glb(scene)


def visual_glb(out, geom):
    import trimesh as t

    shape = geom.geometry
    if isinstance(shape, Mesh) and geom.material is None and not out.proxy:
        source = resolve(out.ir, shape.path)
        if (source.suffix.lower() == ".glb" and tuple(shape.scale) == (1, 1, 1)
                and getattr(shape, "reference", Pose()) == Pose()):
            from .._resources import dependencies

            if not list(dependencies(source)):
                return source.read_bytes()
    scene = t.Scene()
    for mesh in visuals(out, geom):
        scene.add_geometry(mesh, transform=Y_TO_Z.T)
    return glb_bytes(scene)
