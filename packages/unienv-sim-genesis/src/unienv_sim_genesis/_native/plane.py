"""Use analytic collision for standalone, untextured floors."""
from dataclasses import fields

import genesis as gs
import numpy as np

from genesis.engine.entities.rigid_entity.description import RigidEntityDescription
from unienv_sim.assets.ir import Plane

from .contact import apply_contact


def add_plane(scene, name, physics, visual, pose, scale, fixed, batched):
    """Use native infinite collision for a standalone floor, not a URDF mesh proxy."""
    from genesis.utils.mesh import create_plane

    ir = physics if physics is not None else visual
    if (ir is None or len(ir.links) != 1 or ir.joints or ir.loop_closures or ir.tendons or
            visual is not None and len(visual.links) != 1):
        return None
    collisions = physics.links[0].collisions if physics is not None else ()
    visuals = visual.links[0].visuals if visual is not None else ()
    if (len(collisions) > 1 or len(visuals) > 1 or not (collisions or visuals) or
            any(not isinstance(g.geometry, Plane) for g in (*collisions, *visuals))):
        return None
    collider = collisions[0] if collisions else None
    surface_geom = visuals[0] if visuals else None
    material = surface_geom.material if surface_geom is not None else None
    if material is not None and any(getattr(material, f.name) for f in fields(material) if f.name.endswith("_texture")):
        # Keep the existing texture path for custom, textured planes.
        return None
    if not fixed:
        raise ValueError(f"Genesis plane {name!r} must be fixed")

    def extent(geom):
        # The mesh extent is only for visualization; collision is analytic.
        return tuple(x * scale if x else 1000. for x in geom.geometry.size)

    morph = gs.morphs.Plane(pos=tuple(pose[:3]), quat=tuple(pose[3:]),
                            plane_size=extent(collider if collider is not None else surface_geom),
                            collision=collider is not None, visualization=surface_geom is not None,
                            batch_fixed_verts=batched)
    surface = gs.surfaces.Default(vis_mode="visual", **({"roughness": material.roughness,
        "metallic": material.metallic} if material is not None else {}))

    class Description(RigidEntityDescription):
        def _resolve_link(self, l_info, j_infos, g_infos, morph, resolution):
            # Keep the canonical link frame; the plane may be offset from it.
            l_info["name"] = ir.root
            for info in g_infos:
                geom = collider if "mesh" in info else surface_geom
                info.update(pos=np.asarray(geom.origin.position) * scale, quat=np.asarray(geom.origin.quat))
                if geom is collider:
                    info["mesh"].metadata["unienv_collision"] = f"{ir.root}/{geom.name}"
                    apply_contact(info, geom.contact, f"{name}/{ir.root}/{geom.name}", scene.options.sim.dt / scene.options.sim.substeps)
                if geom is surface_geom:
                    mesh, _ = create_plane(plane_size=extent(geom), color_or_texture=(
                        material.base_color if material is not None else (.7, .7, .7, 1.)))
                    info["vmesh"] = gs.Mesh.from_trimesh(mesh, surface=surface)
            super()._resolve_link(l_info, j_infos, g_infos, morph, resolution)

    rigid = scene.options.rigid
    desc = Description.resolve([morph], gs.materials.Rigid(), surface, rigid,
                               rigid.enable_mujoco_compatibility, name=name)
    desc = RigidEntityDescription(**{field.name: getattr(desc, field.name) for field in fields(desc)})
    return scene._sim._add_entity(desc=desc)


