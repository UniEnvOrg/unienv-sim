"""Compatibility boundary for existing non-public Genesis ecosystem APIs.

Keep imports here lazy: graphics selection runs before Genesis imports OpenGL,
and backend discovery must not load Genesis, Nyx, Madrona or Quadrants.
UPSTREAM entries are indexed in docs/backends/upstream/genesis.yaml.
"""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import fields
from functools import lru_cache
from importlib.metadata import version
import logging
from pathlib import Path
from types import MethodType


# UPSTREAM(adapter.rigid_description)
def _resolve_description(scene, morph, patch):
    import genesis as gs
    import numpy as np
    from genesis.engine.entities.rigid_entity.description import RigidEntityDescription
    from unienv_sim.assets.ir import Plane

    from ._native.contact import apply_contact, plane_info

    class Description(RigidEntityDescription):
        def _parse_scene(self, morph, resolution):
            links, infos, geoms, _ = super()._parse_scene(morph, resolution)
            for i, (link, group) in enumerate(zip(links, infos)):
                if link["name"] == patch.alias:
                    link["name"] = patch.root
                link_name = link["name"]
                if link_name in patch.settings:
                    cols = [g for g in geoms[i] if g["contype"] or g["conaffinity"]]
                    from_assets = patch.settings[link_name]
                    if len(from_assets) == 1 and isinstance(from_assets[0].geometry, Plane):
                        # Keep the authored visual (including textures) from the
                        # URDF parser, replacing only its meshed plane collider.
                        cols = [plane_info(from_assets[0], morph.scale)]
                        geoms[i] = [g for g in geoms[i] if not (g["contype"] or g["conaffinity"])] + cols
                    # Genesis's unified parser retains the compiled source
                    # name on each collision mesh. A legacy parse can split
                    # one source into several pieces but carries no such name;
                    # safely broadcast only on a single-source link.
                    if len(from_assets) == 1:
                        ordered = from_assets * len(cols)
                    else:
                        by_name = {g.name: g for g in from_assets}
                        names = [info["mesh"].metadata.get("name") for info in cols]
                        if set(names) != by_name.keys():
                            raise ValueError(f"Genesis {patch.name}/{link_name}: cannot map named collision sources "
                                             f"{names!r} to {list(by_name)!r}")
                        ordered = [by_name[n] for n in names]
                    if not cols:
                        raise ValueError(f"Genesis {patch.name}/{link_name}: cannot map contact settings to native collisions")
                    for info, geom in zip(cols, ordered, strict=True):
                        if isinstance(geom.geometry, Plane) and info["type"] != gs.GEOM_TYPE.PLANE:
                            analytic = plane_info(geom, morph.scale)
                            info.clear()
                            info.update(analytic)
                        if (link_name, geom.name) in patch.hulls:
                            info.update(convexify=True, decimate=False, decompose_error_threshold=float("inf"))
                        target = f"{link_name}/{geom.name}"
                        info["mesh"].metadata["unienv_collision"] = target
                        apply_contact(info, geom.contact, f"{patch.name}/{target}", patch.substep_dt)
                if link_name in patch.replacements:
                    infos[i] = group = patch.replacements[link_name]
                if patch.replacements:
                    link["invweight"] = np.full(2, -1.0)
                for info in group:
                    if patch.replacements:
                        info["dofs_invweight"] = np.full(info["n_dofs"], -1.0)
                    joint = patch.joints.get(info["name"])
                    if joint is not None and joint.name not in patch.special:
                        if joint.limits is None and info["n_dofs"] == 1:
                            # URDF requires finite prismatic stops; the core
                            # writer uses ±1e10 for missing stops. Restore the
                            # canonical absence of a stop to the native joint.
                            info["dofs_limit"] = np.array([[-np.inf, np.inf]])
                        for field, val in (("armature", joint.armature), ("damping", joint.damping),
                                           ("frictionloss", joint.friction)):
                            info[f"dofs_{field}"] = np.full(info["n_dofs"], val)
            return links, infos, geoms, []

        def _resolve_geoms(self, morph, geoms, is_robot):
            # An independently sampled coefficient must not share a solver
            # geom even if today's authored values happen to match. Keep each
            # sampled source in its own cooking group; all its subpieces may
            # still coalesce. Ordinary links keep native cooking unchanged.
            groups = defaultdict(list)
            for info in geoms:
                key = None
                if "mesh" in info:
                    key = info["mesh"].metadata.get("unienv_collision")
                    if key is not None and key not in patch.sampled_friction:
                        # Do not let the native allclose comparator fuse
                        # distinct authored coefficients with one another.
                        params = tuple(info["sol_params"]) if "sol_params" in info else None
                        key = (info.get("friction"), info.get("friction_torsional"), info.get("friction_rolling"), params)
                groups[key].append(info)
            collisions, visuals = [], []
            for group in groups.values():
                cs, vs = super()._resolve_geoms(morph, group, is_robot)
                collisions.extend(cs)
                visuals.extend(vs)
            return collisions, visuals

    rigid = scene.options.rigid
    return Description.resolve(gs.entities.Rigid(morph=morph, name=patch.name, vis=gs.options.EntityVisOptions()),
                               gs.surfaces.Default(), rigid, rigid.enable_mujoco_compatibility)


def _add_equalities(desc, ir, name, joints, special, scale):
    import genesis as gs
    import numpy as np
    from genesis.engine.entities.rigid_entity.description import RigidEqualityDescription
    from genesis.utils import geom as gu

    from ._native.couplings import tendon_couplings

    for equality_name, c in tendon_couplings(ir, name):
        follower, leader = joints[c.follower], joints.get(c.leader)
        if c.follower in special or c.leader in special:
            raise ValueError("Genesis only supports scalar joint couplings")
        sf = scale if follower.type == "prismatic" else 1.0
        sl = scale if leader is not None and leader.type == "prismatic" else 1.0
        data = np.zeros(11)
        data[:2] = (sf * c.offset, sf / sl * c.multiplier)
        desc.equalities.append(RigidEqualityDescription(name=equality_name, type=gs.EQUALITY_TYPE.JOINT,
            objs_name=(c.follower, c.leader), data=data, sol_params=gu.default_solver_params()))
    for c in ir.loop_closures:
        data = np.zeros(11)
        if c.kind == "point":
            data[:6] = np.asarray((*c.anchor_a.position, *c.anchor_b.position)) * scale
            kind = gs.EQUALITY_TYPE.CONNECT
        else:
            data[:6] = np.asarray((*c.anchor_b.position, *c.anchor_a.position)) * scale
            # The coincident anchors require q_b = q_a * anchor_a * inv(anchor_b).
            data[6:10] = gu.transform_quat_by_quat(gu.inv_quat(np.array(c.anchor_b.quat)), np.array(c.anchor_a.quat))
            data[10] = 1.0
            kind = gs.EQUALITY_TYPE.WELD
        desc.equalities.append(RigidEqualityDescription(name=c.name, type=kind, objs_name=(c.link_a, c.link_b),
                                                        data=data, sol_params=gu.default_solver_params()))


def add_rigid_description(scene, morph, patch, ir, excluded):
    from ._glb import restore_glb_materials

    desc = _resolve_description(scene, morph, patch)
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
    _add_equalities(desc, ir, patch.name, patch.joints, patch.special, morph.scale)
    if morph.visualization:
        restore_glb_materials(desc)
    return _add_description(scene, desc)


def _add_description(scene, desc):
    from genesis.engine.entities.rigid_entity.description import RigidEntityDescription

    description = RigidEntityDescription(**{field.name: getattr(desc, field.name) for field in fields(desc)})
    return scene.sim.add_entity(desc=description)


# UPSTREAM(adapter.analytic_plane)
def add_plane_description(scene, morph, surface, name, root, scale, collider, surface_geom, material, extent):
    import genesis as gs
    import numpy as np
    from genesis.engine.entities.rigid_entity.description import RigidEntityDescription
    from genesis.utils.mesh import create_plane

    from ._native.contact import apply_contact

    class Description(RigidEntityDescription):
        def _resolve_link(self, l_info, j_infos, g_infos, morph, resolution):
            # Keep the canonical link frame; the plane may be offset from it.
            l_info["name"] = root
            for info in g_infos:
                geom = collider if "mesh" in info else surface_geom
                info.update(pos=np.asarray(geom.origin.position) * scale, quat=np.asarray(geom.origin.quat))
                if geom is collider:
                    info["mesh"].metadata["unienv_collision"] = f"{root}/{geom.name}"
                    apply_contact(info, geom.contact, f"{name}/{root}/{geom.name}", scene.options.sim.dt / scene.options.sim.substeps)
                if geom is surface_geom:
                    mesh, _ = create_plane(plane_size=extent(geom), color_or_texture=(
                        material.base_color if material is not None else (.7, .7, .7, 1.)))
                    info["vmesh"] = gs.Mesh.from_trimesh(mesh, surface=surface)
            super()._resolve_link(l_info, j_infos, g_infos, morph, resolution)

    rigid = scene.options.rigid
    desc = Description.resolve(gs.entities.Rigid(morph=morph, name=name, vis=gs.options.EntityVisOptions()),
                               surface, rigid, rigid.enable_mujoco_compatibility)
    return _add_description(scene, desc)


# UPSTREAM(assets.urdf.glb_materials)
def install_glb_material(mesh, source, material, uv, path):
    from copy import copy
    import trimesh

    # Native textured renderers consume the surface; the GL rasterizer
    # consumes the embedded trimesh material, including its ORM maps.
    mesh._surface = source.surface
    if uv is not None:
        if len(uv) != len(mesh.verts):
            raise ValueError(f"Cannot match Genesis GLB texture coordinates to parsed vertices: {path}")
        mesh._uvs = uv.copy()
        uv = uv.copy()
        uv[:, 1] = 1.0 - uv[:, 1]
    mesh.trimesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=copy(material))


# UPSTREAM(adapter.canonical_deformable_entities)
@lru_cache(maxsize=1)
def _canonical_entity_types():
    import genesis as gs
    import numpy as np
    import torch
    import trimesh
    from genesis.engine.entities.fem_entity import FEMEntity, FEMVisGeom
    from genesis.engine.entities.pbd_entity import PBD2DEntity

    def _mesh(verts, faces, surface):
        return gs.Mesh.from_trimesh(trimesh.Trimesh(verts, faces, process=False), surface=surface)


    class _CanonicalCloth(PBD2DEntity):
        def __init__(self, verts, rest, **kwargs):
            self._canonical = verts, rest
            super().__init__(**kwargs)
            del self._canonical

        def sample(self):
            verts, rest = self._canonical
            self._particles = self._vverts = np.array(verts, dtype=gs.np_float, order="C")
            self._vfaces = np.array(rest.faces, dtype=gs.np_int, order="C")
            self._mesh = self._vmesh = _mesh(self._vverts, self._vfaces, self.surface)
            self._init_particles_offset = torch.tensor(self._particles, dtype=gs.tc_float, device=gs.device)
            self._edges = np.array(self._mesh.get_unique_edges(), dtype=gs.np_int, order="C")
            adjacency, inner = trimesh.graph.face_adjacency(mesh=self._mesh.trimesh, return_edges=True)
            opp = self._vfaces[adjacency].sum(axis=-1) - inner.sum(axis=1)[:, None]
            self._inner_edges = np.column_stack((inner, opp)).astype(gs.np_int)
            self._edges_len_rest = np.linalg.norm(np.diff(self._particles[self._edges], axis=1)[:, 0], axis=-1)
            self._inner_edges_len_rest = np.linalg.norm(self._particles[opp[:, 0]] - self._particles[opp[:, 1]], axis=-1)
            self._mass = self._vmesh.area * self.material.rho
            self._n_particles = len(self._particles)
            self._particle_mass = self._mass / self._n_particles

    class _CanonicalVolume(FEMEntity):
        def __init__(self, verts, rest, **kwargs):
            self._canonical = verts, rest
            super().__init__(**kwargs)
            del self._canonical

        def sample(self):
            verts, rest = self._canonical
            # Core canonicalizes tetrahedron winding; retain every element and ID.
            self.instantiate(verts, np.array(rest.elements, dtype=gs.np_int))
            self._vgeoms = gs.List([FEMVisGeom(self, _mesh(verts, rest.faces, self.surface), np.arange(len(verts), dtype=gs.np_int))])


    return _CanonicalCloth, _CanonicalVolume


def add_canonical_deformable(scene, spec, rest, points, model, material, surface):
    import genesis as gs

    # In 1.5.0 both solver add_entity implementations ignore desc and
    # instantiate their own class (remeshing); there is no insertion hook.
    sim = scene.sim
    is_pbd = model == "pbd"
    solver = sim.pbd_solver if is_pbd else sim.fem_solver
    fields = (("n_particles", "n_edges", "n_inner_edges") if is_pbd else
              ("n_vertices", "n_elements", "n_surfaces"))
    counters = {name: getattr(solver, f"_{name}", None) for name in fields}
    if (version("genesis-world") != "1.5.0" or not all(type(v) is int for v in counters.values())
            or getattr(solver, "_entities", None) is not solver.entities
            or getattr(sim, "_entities", None) is not sim.entities):
        raise RuntimeError("Genesis canonical mesh registration requires the verified 1.5.0 FEM/PBD layout")
    _CanonicalCloth, _CanonicalVolume = _canonical_entity_types()
    # Nyx only exports mesh/primitive morphs for FEM and PBD.
    # The placeholder mesh is never used for simulation or drawing.
    morph = gs.morphs.Box(size=(1., 1., 1.), collision=False)
    native_type = gs.entities.PBD if model == "pbd" else gs.entities.FEM
    native_spec = native_type(morph=morph, material=material, name=spec.name,
                              vis=gs.options.EntityVisOptions(debug_vis_mode="particle" if model == "pbd" else "tet"))
    kw = dict(scene=scene, spec=native_spec, surface=surface, idx=sim.n_entities)
    if is_pbd:
        entity = _CanonicalCloth(points, rest, solver=solver, particle_size=solver.particle_size,
            particle_start=solver.n_particles, edge_start=solver.n_edges, inner_edge_start=solver.n_inner_edges, **kw)
    else:
        entity = _CanonicalVolume(points, rest, solver=solver, v_start=solver.n_vertices, el_start=solver.n_elements,
            s_start=solver.n_surfaces, **kw)
    for name, count in counters.items():
        setattr(solver, f"_{name}", count + getattr(entity, name))
    solver.entities.append(entity)
    sim.entities.append(entity)
    return entity


# UPSTREAM(adapter.mpm_stress_packet)
_MPM_FIELDS = ("C", "F", "Jp", "actu")


def mpm_stress_arrays(state):
    # SolverCheckpoint keeps the exact names from the installed solver. The
    # MPM particle arrays are particle-major, with the row axis second.
    return {key: state.arrays[f"mpm_state.particles.{key}"] for key in _MPM_FIELDS}


def read_mpm_stress(solver, rows):
    import torch

    return {k: torch.as_tensor(v).transpose(0, 1)[rows]
            for k, v in mpm_stress_arrays(solver.get_state()).items()}


def write_mpm_stress(solver, rows, values):
    import torch

    state = solver.get_state()
    for name, array in mpm_stress_arrays(state).items():
        torch.as_tensor(array).transpose(0, 1)[rows] = values[name]
    solver.set_state(state, envs_idx=rows)


# UPSTREAM(adapter.cloth_rest_tags)
def set_cloth_rest_tags(scene, bindings):
    import genesis as gs
    import numpy as np
    import torch
    from genesis.utils.misc import qd_from_torch, qd_to_torch
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    # Native PBD filters neighbours using a rest-distance threshold. Give
    # disconnected cloth components distinct rest tags so even initially
    # touching layers collide. A single tag suppresses self-collision.
    if not any(b.mesh and b.model == "pbd" for b in bindings.values()):
        return
    field = scene.sim.pbd_solver.pbd_info.particles.pos_rest
    data = qd_to_torch(field, copy=True)
    # Separate every tag by more than any one cloth's x extent. Keep
    # original world distances within a self-colliding connected patch.
    widths = [np.ptp(b.native.init_particles[:, 0]) for b in bindings.values()
              if b.mesh and b.model == "pbd"]
    stride = max(widths) + 2 * scene.sim.pbd_solver.particle_size
    origin = float(data[:, 0].max().item()) + stride
    group_offset = 0
    for b in bindings.values():
        if not b.mesh or b.model != "pbd":
            continue
        n = b.native
        chunk = data[n.particle_start:n.particle_end]
        if b.spec.self_collision:
            edge = n.edges.T
            size = len(chunk)
            graph = coo_matrix((np.ones(edge.shape[1]), tuple(edge)), shape=(size, size)).tocsr()
            count, membership = connected_components(graph, directed=False)
            chunk[:, 0] += (origin - chunk[:, 0].min() +
                            torch.as_tensor(membership + group_offset, device=gs.device) * stride)
            group_offset += count
        else:
            chunk[:] = chunk.new_tensor((origin + stride * group_offset, 0., 0.))
            group_offset += 1
    qd_from_torch(field, data)


# UPSTREAM(render.nyx.recon_slot)
def install_nyx_recon(camera):
    renderer = camera._shared_metadata.renderer
    renderer._unienv_recon_warned = set()
    renderer._update_recon_slot = MethodType(update_nyx_recon, renderer)


def update_nyx_recon(renderer, slot, env_index):
    """gs-nyx-plugin's stock reconstruction also reads inactive emitter slots."""
    import genesis as gs
    import numpy as np
    import torch
    from genesis.utils.particle import particles_to_mesh

    entity = slot.entity
    active = entity.get_particles_active(env_index).bool().reshape(-1)
    points = entity.get_particles_pos(env_index).reshape(-1, 3)[active].cpu().numpy()
    mesh = particles_to_mesh(np.ascontiguousarray(points, dtype=np.float32),
                             slot.solver.particle_radius, slot.solver.options.vis.recon_backend)
    count = min(len(mesh.vertices), slot.max_vertices)
    faces = np.asarray(mesh.faces)
    if (len(mesh.vertices) > count or len(faces) > slot.max_triangles) and slot.entity.uid not in renderer._unienv_recon_warned:
        renderer._unienv_recon_warned.add(slot.entity.uid)
        gs.logger.warning(f"genesis.nyx: clipped reconstructed mesh for {entity.name!r}: native capacity exceeded")
    faces = faces[(faces < count).all(axis=1)][:slot.max_triangles]
    verts = renderer._deformable_verts_backend[env_index, slot.vert_start:slot.vert_start + count]
    verts.copy_(torch.as_tensor(mesh.vertices[:count], dtype=verts.dtype, device=verts.device))
    indices = renderer._deformable_indices_backend[env_index, slot.tri_start * 3:(slot.tri_start + slot.max_triangles) * 3]
    n = faces.size
    indices[:n].copy_(torch.as_tensor(faces.reshape(-1) + slot.vert_start, dtype=indices.dtype, device=indices.device))
    indices[n:].fill_(slot.vert_start)


# UPSTREAM(render.raster.context_metadata)
def raster_metadata(scene, api):
    from unienv_sim.world.gl import gl_driver_metadata

    raster = scene.visualizer.rasterizer._renderer
    restore = raster.save_current_context()
    raster.make_current()
    try:
        return gl_driver_metadata(api)
    finally:
        raster.make_uncurrent()
        if restore is not None:
            restore()


# UPSTREAM(render.raster.material_fixups)
def fix_raster_materials(scene):
    import numpy as np
    from unienv_sim.world.light_texture import linear_to_srgb

    # Genesis's shader decodes both base color factors and texture
    # texels as sRGB; factors supplied by URDF/glTF are already linear.
    materials = {p.material for mesh in scene.visualizer.context._scene.meshes for p in mesh.primitives}
    for material in materials:
        factor = getattr(material, "baseColorFactor", None)
        if factor is not None:
            factor = np.asarray(factor).copy()
            factor[:3] = linear_to_srgb(factor[:3])
            material.baseColorFactor = factor
    # The offscreen JIT reads this spelling only when an
    # occlusion map is bound. Install the alias on our scene materials,
    # not on Genesis's shared class or its global renderer state.
    for node in scene.visualizer.context._scene.mesh_nodes:
        for primitive in node.mesh.primitives:
            material = primitive.material
            if material.occlusionTexture is not None and not hasattr(material, "occlusiontexture"):
                material.occlusiontexture = material.occlusionTexture


# UPSTREAM(render.raster.intrinsics_node)
def set_raster_intrinsics(scene, camera, intr):
    # Keep native pose and clipping planes; replace only the projection.
    from genesis.ext.pyrender import IntrinsicsCamera

    raster = scene.visualizer.rasterizer
    context = scene.visualizer.context
    context.remove_node(raster._camera_nodes[camera.uid])
    raster._camera_nodes[camera.uid] = context.add_node(
        IntrinsicsCamera(intr.fx, intr.fy, intr.cx, intr.cy, camera.near, camera.far))


# UPSTREAM(render.raster.live_lighting)
def set_raster_lights(scene, opts, shadow):
    context = scene.visualizer.context
    graph = context._scene
    for node in tuple(graph.light_nodes):
        graph.remove_node(node)
    for light in opts.lights:
        context.add_light(light)
    context.shadow = shadow
    graph.ambient_light = opts.ambient_light
    graph.bg_color = opts.background_color
    graph.bump_revision()


# UPSTREAM(render.nyx.light_units)
def _nyx_light_converter(converter):
    from gs_nyx import nyx_py_sdk as nps

    def convert(self, settings):
        light = converter(self, settings)
        if settings["type"] in ("point", "spot"):
            # Use explicit on-axis candela. The SDK's Lumen conversion is not
            # a reliable normalization for the cone profile in this release.
            light.unit = nps.ELightUnit.Candela
            light.intensity = settings["axis_cd"]
        return light
    return convert


def set_nyx_light_units(camera):
    camera._convert_light_dict_to_asset = MethodType(_nyx_light_converter(type(camera)._convert_light_dict_to_asset), camera)


# UPSTREAM(render.nyx.gpu_backends)
def nyx_render_device(camera):
    try:
        return camera._shared_metadata.renderer.device
    except AttributeError as exc:
        raise RuntimeError("Genesis Nyx could not identify the shared renderer device (requires gs-nyx-plugin 0.1.12)") from exc


# UPSTREAM(render.nyx.live_lighting)
def bind_nyx_lighting(camera, scene):
    """Check the bridge and bind lighting/editor hooks once, during build."""
    import genesis as gs
    from gs_nyx import nyx_py_renderer as npr
    from unienv_sim.world.graphics import GraphicsUnavailable

    meta = camera._shared_metadata
    exporter, renderer = meta.scene_exporter, meta.renderer
    # The plugin does not expose the SDK handle. Its documented build() and
    # pick_pixel() protocol does describe the exporter's entity/UUID pairs.
    try:
        sdk, pairs = renderer._renderer, exporter._entity_uuid_pairs
    except AttributeError as exc:
        raise GraphicsUnavailable("Genesis Nyx: plugin does not expose its SDK bridge or instance references") from exc
    if not isinstance(sdk, npr.NyxRenderer):
        raise GraphicsUnavailable("Genesis Nyx: unexpected SDK renderer type")

    asset = exporter.scene_asset
    sensors = tuple(meta.sensors)
    # Public update_camera_pose() invalidates the cache but also detaches the rig.
    if not sensors or any(not isinstance(getattr(sensor, "_stale", None), bool) for sensor in sensors):
        raise GraphicsUnavailable("Genesis Nyx: missing camera cache invalidation flag")

    def invalidate():
        for sensor in sensors:
            sensor._stale = True

    def description():
        rigid = scene.rigid_solver
        uuids = {id(entity): uid for entity, uid in pairs}
        refs = []
        for geom in rigid.vgeoms:
            morph = geom.entity.morph
            name = (geom.link.name if isinstance(morph, gs.morphs.URDF) else
                    f"{geom.link.name}_{geom.link.vgeoms.index(geom)}" if isinstance(morph, gs.morphs.MJCF) else "")
            refs.append((geom.entity, name))
        mpm = scene.mpm_solver.entities
        fluids = (gs.materials.MPM.Liquid, gs.materials.MPM.Sand, gs.materials.MPM.Snow)

        def mode(entity):
            return entity.surface.vis_mode or ("recon" if isinstance(entity.material, fluids) else "visual")

        for group in (scene.fem_solver.entities, scene.pbd_solver.entities,
                      (e for e in mpm if mode(e) == "visual"), (e for e in mpm if mode(e) == "recon"),
                      (e for e in scene.sph_solver.entities if e.surface.vis_mode in (None, "recon"))):
            refs.extend((e, "") for e in group)
        result = npr.BridgeSceneDesc()
        result.numEnvs = max(scene.n_envs, 1)
        result.reference_resize(len(refs))
        for i, (entity, name) in enumerate(refs):
            if id(entity) not in uuids:
                raise GraphicsUnavailable(f"Genesis Nyx: no SDK instance reference for {entity.name!r}")
            ref = npr.SceneReference()
            ref.targetUUID, ref.nodeName = uuids[id(entity)], name
            result.set_reference(i, ref)
        return result

    # Replacement does not re-import plugin-owned dynamic texture buffers.
    rigid = scene.rigid_solver
    textures = rigid.render_context.dynamic_textures if rigid.vgeoms else None
    desc = None if textures is not None and any(textures.get(v.vmesh) for v in rigid.vgeoms) else description()

    def apply(settings, envs, *, replace_scene):
        if replace_scene and desc is None:
            raise GraphicsUnavailable("Genesis Nyx: runtime dome/slot changes with dynamic textures require "
                                      "a public plugin API to rebind the imported buffers")
        invalidate()
        lights = [camera._convert_light_dict_to_asset(light) for light in settings]
        asset.light_resize(len(lights))
        for i, light in enumerate(lights):
            asset.set_light(i, light)
        if replace_scene:
            asset.env_map_resize(len(envs))
            for i, env in enumerate(envs):
                asset.set_env_map(i, env)
            done = sdk.replace_scene(asset, desc)
        else:
            done = sdk.sync_lights(asset)
        if not done:
            raise RuntimeError("Genesis Nyx: SDK could not apply the lighting")

    return invalidate, apply


# UPSTREAM(render.nyx.per_env_pose)
def set_nyx_pose(camera, transforms):
    camera._apply_camera_transform(transforms)


# UPSTREAM(lighting.madrona_runtime_rebuild)
def bind_batch_geometry_reset(renderer):
    # Destroy resets the renderer but leaves the one-shot geometry retriever
    # built. Use a fresh retriever rather than mutating its build flag or cache.
    from genesis.vis.batch_renderer import GenesisGeomRetriever

    old = getattr(renderer, "_geom_retriever", None)
    if not isinstance(old, GenesisGeomRetriever):
        raise RuntimeError("Genesis Madrona: missing geometry retriever; cannot rebuild runtime lighting")
    solver, level = old.rigid_solver, old.seg_level

    def reset():
        renderer._geom_retriever = GenesisGeomRetriever(solver, level)

    return reset


# UPSTREAM(render.batch.segmentation_palette)
def batch_palette(visualizer):
    retriever = visualizer.batch_renderer._geom_retriever
    keys = [geom.seg_keys[2] for geom in retriever.geometries]
    return retriever, keys


def new_batch_palette():
    from genesis.vis.rasterizer_context import SegmentationColorMap

    return SegmentationColorMap(to_torch=True)


@contextmanager
def use_batch_palette(binding):
    if binding is None:
        yield
    else:
        retriever, indices = binding
        original, retriever.geom_idxc = retriever.geom_idxc, indices
        try:
            yield
        finally:
            retriever.geom_idxc = original


# UPSTREAM(adapter.native_initialization)
def is_initialized(gs):
    return gs._initialized


def _route(logger):
    # Remove only Genesis's own console handler. Leave application handlers alone.
    logger.removeHandler(logger.handler)
    logging.getLogger("genesis").propagate = True


def initialize_native(gs, recover_cache, **options):
    if is_initialized(gs):
        _route(gs.logger)
        return
    recover_cache()
    original = gs.Logger

    class PythonLogger(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            _route(self)

        def raw(self, message):
            # Terminal cursor/progress output is not a log record.
            pass

    # Genesis constructs its logger inside init(), before emitting its first records.
    gs.Logger = PythonLogger
    try:
        gs.init(theme="raw", **options)
    finally:
        gs.Logger = original


# UPSTREAM(render.raster.gl_probe)
RASTER_GL_PROBE = """
import logging, os, sys
import genesis as gs
from OpenGL import GL

# Probe the same context as the rasterizer without initializing physics.
# The platform helpers report errors through gs.logger, which init normally creates.
if gs.logger is None:
    gs.logger = logging.getLogger('genesis.graphics')
if os.environ['PYOPENGL_PLATFORM'] == 'egl':
    from genesis.ext.pyrender.platforms.egl import EGLPlatform
    context = EGLPlatform(int(sys.argv[1]) if sys.argv[1] else None)
else:
    from genesis.ext.pyrender.platforms.osmesa import OSMesaPlatform
    context = OSMesaPlatform()
context.init_context()
try:
    context.make_current()
    print(GL.glGetString(GL.GL_RENDERER).decode())
finally:
    context.delete_context()
"""


# UPSTREAM(sensor.raycast_pattern)
def raycast_pattern(directions):
    from genesis.options.sensors.raycaster import RaycastPattern

    class Pattern(RaycastPattern):
        def _get_return_shape(self):
            return (len(directions),)

        def compute_ray_dirs(self):
            self._ray_dirs[:] = self._ray_dirs.new_tensor(directions)

    return Pattern()


# UPSTREAM(kernel_cache.lock)
QD_LOCK_PATH = Path("kernel_compilation_manager") / "qdcache.lock"


def quadrants_cache_dir():
    # Ask Quadrants so we respect platform defaults and XDG_CACHE_HOME. Do not
    # initialize its runtime or import this module during backend discovery.
    from quadrants._lib import core

    return Path(core.CompileConfig().offline_cache_file_path)


# UPSTREAM(render.batch.arch_cache)
def import_madrona_adapter():
    # Import the adapter first: gs-madrona 0.0.10 unconditionally sets
    # MADRONA_ROOT_CACHE_DIR at import. The two *_KERNEL_CACHE overrides also
    # do not work because MWCudaExecutor sets them from the root at build.
    from gs_madrona import renderer_gs  # noqa: F401


# UPSTREAM(physics.actuator_response.constraint_impedance)
def audit_constraint_rows(world, bind):
    try:
        return _constraint_rows(world, bind)
    except (AttributeError, ImportError, KeyError, IndexError, TypeError, ValueError):
        return None  # Unknown native schema cannot certify the approximation.


def _constraint_rows(world, bind):
    """Genesis 1.4.6 at a contact-free, zero-velocity scalar configuration."""
    import genesis as gs
    import numpy as np
    from unienv_sim.assets._loaded_model import array

    native = bind.native
    names = bind.index.joint_names
    if (gs.__version__ != '1.4.6' or not 0 < len(names) <= 256 or len(names) != native.n_dofs
            or any(len(bind.joint_dofs[name]) != 1 for name in names)):
        return None  # No oracle for floating or non-scalar native coordinates.
    dofs = [bind.joint_dofs[name][0] for name in names]
    bound = array(native.get_dofs_frictionloss(dofs)).reshape(-1)
    rows = np.flatnonzero(bound > gs.EPS)
    if not len(rows) and not native.n_equalities:
        return None
    invweight = array(native.get_dofs_invweight(dofs)).reshape(-1)
    # Upstream add_frictionloss_constraints uses imp_aref at displacement
    # zero, so imp = dmin. The resistance is derived from native input
    # parameters, not fitted to a measured velocity or constraint force.
    impedance = np.asarray([array(native.get_joint(names[i]).get_sol_params()).reshape(-1, 7)[0, 2]
                            for i in rows])
    if not np.isfinite(impedance).all() or np.any((impedance <= 0.) | (impedance >= 1.)):
        return None
    jac = list(np.eye(len(names))[rows])
    resistance = list(np.maximum(invweight[rows] * (1. - impedance) / impedance, gs.EPS))
    bounds = bound[rows].tolist()
    if native.n_equalities:
        index = {jid: i for i, jid in enumerate(bind.index.native_joint_ids)}
        q = (array(native.get_qpos()).reshape(-1) - array(native.init_qpos).reshape(-1))[array(bind.qs)]
        for eq in native.equalities:
            if (eq.type != gs.EQUALITY_TYPE.JOINT or eq.eq_obj1id not in index
                    or (eq.eq_obj2id >= 0 and eq.eq_obj2id not in index)):
                return None
            offset, scale, *higher = eq.eq_data[:5]
            if any(higher):
                return None
            follower, leader = index[eq.eq_obj1id], index.get(eq.eq_obj2id)
            if abs(q[follower] - offset - (scale * q[leader] if leader is not None else 0.)) > 1e-6:
                return None  # Nonzero equality preload is not in the oracle.
            row = np.eye(len(names))[follower]
            weight = invweight[follower]
            if leader is not None:
                row[leader] -= scale
                weight += invweight[leader]
            dmin = float(array(eq.get_sol_params()).reshape(-1, 7)[0, 2])
            if not 0. < dmin < 1.:
                return None
            jac.append(row)
            resistance.append(max(weight * (1. - dmin) / dmin, gs.EPS))
            bounds.append(None)
    return {'jacobian': np.asarray(jac).tolist(), 'resistance': [float(v) for v in resistance],
            'friction_bounds': bounds,
            'implicit_constraint_mass': world.native.rigid_solver.rigid_config.integrator == gs.integrator.approximate_implicitfast}


# UPSTREAM(adapter.batch_checkpoint): SceneCheckpoint protocol, never deserialize
# a user-supplied Python object. Only solver arrays travel in the portable tree.
def batch_checkpoint(scene):
    return scene.__getstate__()


def checkpoint_arrays(saved):
    return _sim_checkpoint_arrays(saved.sim)


def _sim_checkpoint_arrays(saved):
    import torch

    steps = torch.as_tensor(saved.steps)
    modified = torch.as_tensor(tuple(saved.solvers_is_modified.values()), dtype=torch.bool, device=steps.device)
    return {"steps": steps, "modified": modified,
            "solvers": {name: {key: torch.as_tensor(a) for key, a in solver.arrays.items()}
                        for name, solver in saved.solvers.items()}}


# UPSTREAM(adapter.batch_checkpoint.boundary)
def checkpoint_capture(scene, layout, *, device):
    """Fused STATE + current INFO and DERIVED, in the full scene schema."""
    import genesis as gs
    import torch
    from genesis.utils.data import ArrayItem, ScalarItem, copy_data
    from genesis.utils.misc import data_to_array

    sim = scene.sim
    systems = {type(system).__name__: system for system in (*sim.active_solvers, sim.coupler)}
    if not layout["solvers"].keys() <= systems.keys():
        raise RuntimeError("Genesis checkpoint systems changed; cannot prepare fused capture")
    if not gs.use_zerocopy.is_supported:
        # Use the same array copy as Scene.__getstate__ but do not repeat its
        # scene export eligibility check or read descriptive metadata.
        return lambda: _sim_checkpoint_arrays(sim.__getstate__())
    plans = {}
    for name, expected in layout["solvers"].items():
        system = systems[name]
        boundary = system.save_checkpoint(boundary_only=True).arrays
        items = {item.name: item for item in system.data if isinstance(item, (ArrayItem, ScalarItem))}
        if not boundary.keys() <= expected.keys() <= items.keys():
            raise RuntimeError(f"Genesis checkpoint schema changed for {name}")
        copied, viewed = [], {}
        for key in expected:
            if key in boundary:
                continue
            item = items[key]
            if isinstance(item, ArrayItem):
                try:
                    view = data_to_array(item.array, to_torch=True, copy=False)
                except (ValueError, TypeError, RuntimeError):
                    pass  # No zero-copy view, e.g. an unused struct field.
                else:
                    if view is not None and view.shape == expected[key].shape and view.dtype == expected[key].dtype:
                        viewed[key] = view
                        continue
            copied.append(item)
        plans[name] = system, tuple(expected), viewed, copied

    def capture():
        solvers = {}
        for name, (system, keys, viewed, copied) in plans.items():
            arrays = system.save_checkpoint(boundary_only=True).arrays
            if viewed:
                if device.type == "mps":
                    import quadrants as qd

                    qd.sync()
                views = tuple(viewed.values())
                outputs = tuple(torch.empty_like(view) for view in views)
                torch._foreach_copy_(outputs, views)
                if device.type == "mps":
                    torch.mps.synchronize()
                arrays.update(zip(viewed, outputs, strict=True))
            arrays.update(copy_data(copied, to_torch=True))
            solvers[name] = {key: torch.as_tensor(arrays[key]) for key in keys}
        steps = sim.steps.clone()
        modified = torch.as_tensor([s.changelog.is_modified() for s in sim.active_solvers],
                                   dtype=torch.bool, device=steps.device)
        return {"steps": steps, "modified": modified, "solvers": solvers}

    return capture


# UPSTREAM(adapter.batch_checkpoint.indices)
def checkpoint_index_limits(scene, arrays):
    """Storage bounds for index and count fields in the native rigid record."""
    s = scene.rigid_solver
    def get_size(key):
        value = arrays.get(key)
        return value.shape[0] if value is not None and value.ndim else 0

    links, dofs, joints, qs = s.n_links, s.n_dofs, s.n_joints, s.n_qs
    geoms, entities = s.n_geoms, len(s.entities)
    verts, faces, edges = s.n_verts, s.n_faces, s.n_edges
    contacts = get_size("collider_state.contact_data.geom_a")
    constraints = get_size("constraint_state.active")
    equalities = get_size("dyn_info.equalities.eq_obj1id")
    pairs = get_size("collider_state.contact_cache.normal") or geoms * (geoms - 1) // 2
    vgeoms = getattr(s, "n_vgeoms", 0)
    # Endpoints may equal the length; -1 denotes an absent range/index.
    limits = {"rigid_info.n_awake_dofs": (0, dofs),
              "dyn_info.links.parent_idx": (-1, links - 1), "dyn_info.links.root_idx": (0, links - 1),
              "dyn_info.links.entity_idx": (0, entities - 1), "dyn_info.geoms.link_idx": (0, links - 1),
              "dyn_info.geoms.verts_state_start": (-1, max(s.n_free_verts, s.n_fixed_verts)),
              "dyn_info.geoms.edge_num": (0, edges), "dyn_info.entities.n_dofs": (0, dofs),
              "dyn_info.links.n_dofs": (0, dofs), "collider_state.sort_buffer.i_l": (0, links - 1),
              "collider_state.contact_sort_idx": (-1, max(contacts - 1, 0)),
              "collider_state.n_contacts": (0, contacts), "collider_state.n_contacts_hibernated": (0, contacts),
              "constraint_state.qd_n_equalities": (0, equalities),
              "constraint_state.island.hibernated_next_link": (-1, max(links - 1, 0)),
              "dyn_info.equalities.eq_type": (0, 3), "dyn_state.dofs.ctrl_mode": (0, 2)}
    for group, capacities in (("entities", {"dof": dofs, "link": links, "geom": geoms}),
                          ("links", {"q": qs, "dof": dofs, "joint": joints, "geom": geoms, "vgeom": vgeoms}),
                          ("joints", {"q": qs, "dof": dofs}),
                          ("geoms", {"vert": verts, "face": faces, "edge": edges})):
        for field, capacity in capacities.items():
            for suffix in ("start", "end"):
                limits[f"dyn_info.{group}.{field}_{suffix}"] = (-1, capacity)
    for key in ("geom_a", "geom_b", "link_a", "link_b", "pair_idx"):
        capacity = geoms if key.startswith("geom") else links if key.startswith("link") else pairs
        limits[f"collider_state.contact_data.{key}"] = (-1, max(capacity - 1, 0))
    for suffix in ("", "_equality", "_frictionloss", "_cone"):
        limits[f"constraint_state.n_constraints{suffix}"] = (0, constraints)
    return limits


def checkpoint_template(saved):
    from dataclasses import replace

    # Keep this world's native digest/layout; never accept a description or
    # serialized Python object from a packet. Arrays arrive via the checked codec.
    solvers = {name: replace(solver, arrays={}) for name, solver in saved.sim.solvers.items()}
    return replace(saved, sim=replace(saved.sim, solvers=solvers, steps=None))


def restore_batch_checkpoint(scene, packet, template):
    from dataclasses import replace

    solvers = {name: replace(solver, arrays=packet["solvers"][name]) for name, solver in template.sim.solvers.items()}
    modified = dict(zip(template.sim.solvers_is_modified, packet["modified"].tolist(), strict=True))
    scene.__setstate__(replace(template, sim=replace(template.sim, solvers=solvers, steps=packet["steps"],
                                                    solvers_is_modified=modified)))


# UPSTREAM(adapter.rod_beam_rest_positions)
def fem_beam_mesh(entity):
    import numpy as np
    import torch

    value = getattr(entity, "init_positions", None)
    if not isinstance(value, torch.Tensor) or value.shape != (entity.n_vertices, 3):
        raise RuntimeError("Genesis FEM rest-vertex accessor changed; cannot map rod centreline")
    points = value.detach().cpu().numpy()
    elements = np.asarray(getattr(entity, "elems", None))
    if (not np.isfinite(points).all() or elements.shape != (entity.n_elements, 4)
            or elements.dtype.kind not in "ui" or elements.min() < 0 or elements.max() >= len(points)):
        raise RuntimeError("Genesis FEM rest mesh changed; cannot map or validate the rod sweep")
    return points, elements
