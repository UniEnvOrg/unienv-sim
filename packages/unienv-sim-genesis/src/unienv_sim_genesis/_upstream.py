"""Compatibility boundary for existing non-public Genesis ecosystem APIs.

Keep imports here lazy: graphics selection runs before Genesis imports OpenGL,
and backend discovery must not load Genesis, Nyx, Madrona or Quadrants.
UPSTREAM entries are indexed in docs/backends/upstream/genesis.yaml.
"""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import fields
from functools import lru_cache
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
    return Description.resolve([morph], gs.materials.Rigid(), gs.surfaces.Default(vis_mode="visual"),
                               rigid, rigid.enable_mujoco_compatibility, name=patch.name)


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
    return scene._sim._add_entity(desc=description)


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
    desc = Description.resolve([morph], gs.materials.Rigid(), surface, rigid,
                               rigid.enable_mujoco_compatibility, name=name)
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

        def _add_particles_to_solver(self):
            super()._add_particles_to_solver()
            self.active = True

        def _add_vverts_to_solver(self):
            # One canonical vertex is one physical particle. No nearest-neighbour skinning.
            count = self.solver.n_vvert_supports
            ids = np.repeat(np.arange(self.n_particles, dtype=gs.np_int)[:, None], count, axis=1)
            self.solver.add_vverts(self._vvert_start, self._particle_start, self._vverts, self._particles,
                                  np.zeros((self.n_particles, count - 1, 3), dtype=gs.np_float), ids)


    class _CanonicalVolume(FEMEntity):
        def __init__(self, verts, rest, **kwargs):
            self._canonical = verts, rest
            super().__init__(**kwargs)
            del self._canonical

        def sample(self):
            verts, rest = self._canonical
            # Core canonicalizes tetrahedron winding; retain every element and ID.
            self.instantiate(verts, np.array(rest.elements, dtype=gs.np_int))
            self._vgeoms = gs.List([FEMVisGeom(self, self._vvert_start, self._vface_start,
                _mesh(verts, rest.faces, self.surface), np.arange(len(verts), dtype=gs.np_int))])


    return _CanonicalCloth, _CanonicalVolume


def add_canonical_deformable(scene, spec, rest, points, model, material, surface):
    import genesis as gs

    _CanonicalCloth, _CanonicalVolume = _canonical_entity_types()
    sim = scene.sim
    # Nyx only exports mesh/primitive morphs for FEM and PBD.
    # The placeholder mesh is never used for simulation or drawing.
    morph = gs.morphs.Box(size=(1., 1., 1.), collision=False)
    kw = dict(scene=scene, material=material, morph=morph,
              surface=surface, idx=sim.n_entities, name=spec.name)
    if model == "pbd":
        s = sim.pbd_solver
        entity = _CanonicalCloth(points, rest, solver=s, particle_size=s.particle_size,
            particle_start=s.n_particles, edge_start=s.n_edges, inner_edge_start=s.n_inner_edges,
            vvert_start=s.n_vverts, vface_start=s.n_vfaces, **kw)
    else:
        s = sim.fem_solver
        if material not in s._mats:
            s._mats.append(material)
        material.idx = s._mats.index(material)
        entity = _CanonicalVolume(points, rest, solver=s, v_start=s.n_vertices, el_start=s.n_elements,
            s_start=s.n_surfaces, vvert_start=s.n_vverts, vface_start=s.n_vfaces, **kw)
    s._entities.append(entity)
    sim._entities.append(entity)
    return entity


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
    field = scene.sim.pbd_solver.particles_info.pos_rest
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


# UPSTREAM(adapter.nonrigid_masked_reset)
def reset_masked(scene, rows):
    """Non-rigid native set_state ignores envs_idx. Merge its states before reset."""
    sim = scene.sim
    snapshot = scene.get_state()
    for i, solver in enumerate(sim.solvers):
        state, initial = snapshot.solvers_state[i], scene._init_state.solvers_state[i]
        if solver not in (sim.pbd_solver, sim.sph_solver, sim.mpm_solver, sim.fem_solver) or state is None:
            snapshot.solvers_state[i] = initial
            continue
        for key in ("pos", "vel", "C", "F", "Jp", "actu", "active", "pressure", "free"):
            value = getattr(state, key, None)
            if value is not None:
                value[rows] = getattr(initial, key)[rows]
    scene._reset(snapshot, envs_idx=rows, keep_init=True)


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
    mesh = particles_to_mesh(np.ascontiguousarray(points), slot.solver.particle_radius, entity.surface.recon_backend)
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


# UPSTREAM(render.raster.jit_env_active)
def patch_raster_env_active(scene):
    import numpy as np

    # 1.4.6 sizes env_active by the largest instanced primitive.
    # An all-soft scene has one uninstanced primitive per env and
    # would index a one-column array at env 1. Repair per scene.
    jit = scene.visualizer.context.jit
    original = jit.set_primitive

    def set_primitive(jit, *args):
        original(*args)
        width = len(jit.envs_offset) - jit.env_active.shape[1]
        if width > 0:
            jit.env_active = np.pad(jit.env_active, ((0, 0), (0, width)), constant_values=True)

    jit.set_primitive = MethodType(set_primitive, jit)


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
    # Genesis 1.4.6's offscreen JIT reads this spelling only when an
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
        raise RuntimeError("Genesis Nyx could not identify the shared renderer device (requires gs-nyx-plugin 0.1.10)") from exc


# UPSTREAM(render.nyx.live_lighting)
def reload_nyx_lighting(camera, settings, envs):
    import torch

    # gs-nyx 0.1.9 has no setter for a live light or environment asset.
    # Reuse the exporter and geometry, and reload only the renderer's scene.
    meta = camera._shared_metadata
    exporter, renderer = meta.scene_exporter, meta.renderer
    lights = [camera._convert_light_dict_to_asset(light) for light in settings]
    asset = exporter._scene_asset
    asset.light_resize(len(lights))
    asset.env_map_resize(len(envs))
    exporter._lights, exporter._env_maps = lights, envs
    exporter._build_lights()
    exporter._build_env_maps()
    path = renderer._scene_file_path
    exporter.export_to_file(path)
    # Wait for readers of the imported Vulkan images before freeing them.
    # PyTorch uses torch.cuda on ROCm too; synchronize Nyx's device, not the
    # physics device, since the renderer can pick a different GPU.
    torch.cuda.synchronize(nyx_render_device(camera))
    meta.image_cache.clear()
    renderer._release_interop_buffers()
    renderer.unload_scene()
    renderer._renderer.load_scene_from_file(path)
    renderer._allocate_scene_buffers(exporter._entity_uuid_pairs)
    for sensor in meta.sensors:
        meta.image_cache[sensor._idx] = renderer.camera_image(sensor._camera_idx)
    meta.last_render_timestep = -1


# UPSTREAM(render.nyx.per_env_pose)
def set_nyx_pose(camera, transforms):
    camera._apply_camera_transform(transforms)


# UPSTREAM(render.batch.segmentation_palette)
def batch_palette(visualizer):
    retriever = visualizer.batch_renderer._geom_retriever
    keys = [retriever.get_seg_key(vgeom) for vgeom in retriever.rigid_solver.vgeoms]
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
class _CheckpointLogFilter(logging.Filter):
    def filter(self, record):
        return not record.getMessage().endswith("is exported without it, so a scene loaded from the file holds none.")


def batch_checkpoint(scene, *, quiet):
    import genesis as gs

    only_this_export = _CheckpointLogFilter()
    if quiet:
        gs.logger.addFilter(only_this_export)
    try:
        return scene.__getstate__()
    finally:
        if quiet:
            gs.logger.removeFilter(only_this_export)


def checkpoint_layout(saved):
    from dataclasses import replace

    import torch

    def shape(a):
        tensor = torch.as_tensor(a)
        return tensor.shape, tensor.dtype, tensor.device

    solvers = {name: replace(solver, arrays={key: shape(a) for key, a in solver.arrays.items()})
               for name, solver in saved.sim.solvers.items()}
    return replace(saved, sim=replace(saved.sim, solvers=solvers, steps=shape(saved.sim.steps)))


def checkpoint_packet(saved, ticket):
    import torch

    return {
        "model": ticket.clone(),
        "steps": torch.as_tensor(saved.sim.steps),
        "solvers": {name: {key: torch.as_tensor(a) for key, a in solver.arrays.items()}
                    for name, solver in saved.sim.solvers.items()},
    }


def restore_batch_checkpoint(scene, packet, ticket, template):
    from dataclasses import replace

    import torch

    def match(value, template):
        shape, dtype, device = template
        value = torch.as_tensor(value, device=device)
        if value.shape != shape or value.dtype != dtype:
            raise ValueError("genesis: incompatible checkpoint array shape or dtype")
        return value

    if (set(packet) != {"model", "steps", "solvers"}
            or not torch.equal(match(packet["model"], (ticket.shape, ticket.dtype, ticket.device)), ticket)):
        raise ValueError("genesis: checkpoint belongs to a different compiled model")
    if packet["solvers"].keys() != template.sim.solvers.keys():
        raise ValueError("genesis: checkpoint solver set does not match compiled model")
    solvers = {}
    for name, solver in template.sim.solvers.items():
        arrays = packet["solvers"][name]
        if arrays.keys() != solver.arrays.keys():
            raise ValueError(f"genesis: invalid checkpoint array names for {name}")
        solvers[name] = replace(solver, arrays={key: match(arrays[key], a)
                                               for key, a in solver.arrays.items()})
    scene.__setstate__(replace(template, sim=replace(template.sim, solvers=solvers,
                steps=match(packet["steps"], template.sim.steps))))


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
