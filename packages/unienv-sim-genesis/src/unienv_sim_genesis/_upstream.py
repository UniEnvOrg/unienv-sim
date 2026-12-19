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

from unienv_sim.plugins.upstream import satisfies

from .spec import BACKEND


def _collision_sources(morph, patch, link_name, cols, assets):
    if len(assets) == 1:
        return assets * len(cols)
    from xml.etree import ElementTree as ET

    by_name = {geom.name: geom for geom in assets}
    names = [info['mesh'].metadata.get('name') for info in cols]
    # Repeated collision names on sibling links (e.g. multiple drawers)
    # can be returned as empty strings rather than missing metadata. Use
    # link-local URDF order only for a one-to-one, consistent mapping.
    if any(not name for name in names) and len(assets) == len(cols):
        source_name = patch.alias if patch.alias and link_name == patch.root else link_name
        link = next((node for node in ET.parse(morph.file).findall('link') if node.get('name') == source_name), None)
        if link is not None:
            declared = [collision.get('name') for collision in link.findall('collision')]
            if len(declared) == len(names) and all(not n or n == d for n, d in zip(names, declared)):
                names = declared
    if len(names) != len(cols) or set(names) != by_name.keys():
        raise ValueError(f'Genesis {patch.name}/{link_name}: cannot map collision sources '
                         f'{names!r} to {list(by_name)!r}')
    return [by_name[name] for name in names]


# UPSTREAM(adapter.rigid_description)
def _resolve_description(scene, morph, patch, compensation):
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
                    # Prefer names from the unified parser. Genesis 1.5's
                    # legacy URDF fallback emits collisions in XML order,
                    # without names. A 1:1 count is required: never apply a
                    # per-source setting by index to split collision meshes.
                    ordered = _collision_sources(morph, patch, link_name, cols, from_assets)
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
    spec = gs.entities.Rigid(morph=morph, name=patch.name, vis=gs.options.EntityVisOptions(),
                             material=gs.materials.Rigid(gravity_compensation=compensation))
    return Description.resolve(spec, gs.surfaces.Default(), rigid, rigid.enable_mujoco_compatibility)


def _add_equalities(desc, ir, name, joints, special, scale):
    import genesis as gs
    import numpy as np
    from genesis.engine.entities.rigid_entity.description import RigidEqualityDescription
    from genesis.utils import geom as gu

    from ._native.couplings import tendon_couplings

    def solver_params(constraint):
        params = constraint.solver_parameters
        if params is None:
            return gu.default_solver_params()
        if min(params.solref) <= 0.:
            from unienv_sim.errors import unsupported
            from ._asset_parity import PHYSICS_ADAPTER_RULES

            raise unsupported(PHYSICS_ADAPTER_RULES, "physics.genesis.coupling.unsupported", f"entity/{name}",
                              "Genesis equality tuning only supports positive time-constant and damping-ratio solref",
                              consumer="genesis:physics", role="physics")
        return np.asarray((*params.solref, *params.solimp))

    for equality_name, c in tendon_couplings(ir, name):
        follower, leader = joints[c.follower], joints.get(c.leader)
        if c.follower in special or c.leader in special:
            raise ValueError("Genesis only supports scalar joint couplings")
        sf = scale if follower.type == "prismatic" else 1.0
        sl = scale if leader is not None and leader.type == "prismatic" else 1.0
        data = np.zeros(11)
        data[:2] = (sf * c.offset, sf / sl * c.multiplier)
        desc.equalities.append(RigidEqualityDescription(name=equality_name, type=gs.EQUALITY_TYPE.JOINT,
            objs_name=(c.follower, c.leader), data=data, sol_params=solver_params(c)))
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
                                                        data=data, sol_params=solver_params(c)))


def add_rigid_description(scene, morph, patch, ir, excluded, compensation):
    from ._glb import restore_glb_materials

    desc = _resolve_description(scene, morph, patch, compensation)
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
    _add_equalities(desc, ir, patch.name, patch.joints, patch.special, morph.scale)
    if morph.visualization:
        restore_glb_materials(desc)
    return _add_description(scene, desc)


# UPSTREAM(asset_parity.approximate_implicitfast_friction)
# UPSTREAM(asset_parity.noslip_friction)
def audit_friction_controls(world, ir):
    """Same-pose public solver ablations, keyed to immutable Menagerie IR."""
    if ir.name not in ('robot_soccer_kit', 'talos', 'talos motor scene', 'talos position scene'):
        return None
    rigid = world.native.options.rigid
    if version('genesis-world') != '1.5.1' or rigid.integrator.name != 'approximate_implicitfast' or rigid.noslip_iterations:
        return None
    identity = ir.content_hash()
    ledger = 'docs/backends/upstream/genesis.yaml:asset_parity.'
    if identity == '6d2fa88ba305df866a9f11660b0f2bfcb032ddb8d9a02a00735789b190f8367c':
        return {
            'case': 'soccer', 'integrator': rigid.integrator.name,
            'actuators': {f'wheel{i}_speed': [.03199877, .029872568] for i in (1, 2, 3)},
            'dt_s': .002, 'command_delta': .05, 'reference_position': [0.] * 63 + [-.005],
            'control': {'integrator': 'implicitfast'},
            'frictionless_rad_s': .033194888, 'frictionless_canonical_rad_s': .0331945,
            'ledger': ledger + 'approximate_implicitfast_friction',
        }
    if identity in {'0377dff2cd7e82c77a6132872956c8e09a611be5f93a8a1dcfe73654cdf31340',
                    '3c7a08804ddc4d55a7adb784aa1ae711876d44a8d3e43ebc5f5231459e2bcf02'}:
        drives = {'arm_left_2_joint_torque': [.00850619, .00330787],
                  'arm_right_2_joint_torque': [.00864273, .00328765]}
        delta = 2.5
    elif identity in {'9de5b5da8bb82788be826e45dcd3da7671ce74fa4952b1519e72a66858ca0312',
                      '8ddc27e511a795b216bc128a4ff83577d18413e84434bcc3256ebfbfe7b7a477'}:
        drives = {'arm_left_3_joint_position': [.02272514, .01137712],
                  'arm_right_3_joint_position': [.02365734, .01166605]}
        delta = .02
    else:
        return None
    return {
        'case': 'talos', 'integrator': rigid.integrator.name, 'actuators': drives,
        'dt_s': .002, 'command_delta': delta,
        'reference_position_sha256': '31606f01612e756787d12136f2f98622b04fe409599166eb4afefb2b21003839',
        'control': {'noslip_iterations': 16}, 'ledger': ledger + 'noslip_friction',
    }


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


# UPSTREAM(asset_parity.collision_pair_readback)
def eligible_geom_pairs(solver):
    """Read built collision eligibility, never infer it from observed contacts."""
    import numpy as np

    collider = solver.collider
    modern = satisfies(version("genesis-world"), ">=1.6")
    pairs = getattr(collider, "_valid_geom_pairs" if modern else "_valid_collision_pairs", None)
    if pairs is None:
        return None
    # Both tables enumerate the strict upper triangle in solver-global geom
    # indices, after filtering (including masks, adjacency and exclusions).
    n = solver.n_geoms
    if (pairs.ndim != 2 or pairs.shape[1] != 2 or not np.issubdtype(pairs.dtype, np.integer)
            or np.any(pairs < 0) or np.any(pairs >= n) or np.any(pairs[:, 0] >= pairs[:, 1])):
        raise RuntimeError("Genesis: invalid eligible collision geom indices")
    if modern:
        # 1.6 also exposes a public symmetric inverse table: -1 means filtered.
        index = collider.geom_pair_idx
        i, j = pairs.T
        ids = np.arange(len(pairs))
        if (index.shape != (n, n) or np.count_nonzero(index >= 0) != 2 * len(pairs)
                or not np.array_equal(index[i, j], ids) or not np.array_equal(index[j, i], ids)):
            raise RuntimeError("Genesis: collision filters disagree with the eligible geom pairs")
    return {tuple(row) for row in pairs.tolist()}


# UPSTREAM(adapter.canonical_deformable_entities)
def _cloth_rest_fields():
    if satisfies(version("genesis-world"), ">=1.6"):
        return "edges_len0", "inner_edges_len0", "pos0"
    return "edges_len_rest", "inner_edges_len_rest", "pos_rest"


def add_canonical_deformable(scene, spec, rest, points, model, material, surface):
    """Register the canonical mesh directly, without remeshing or tetrahedralizing."""
    import genesis as gs
    import numpy as np
    import trimesh
    from genesis.engine.entities.fem_entity import FEMEntityDescription, FEMVisGeomDescription
    from genesis.engine.entities.pbd_entity import PBDClothDescription

    # Nyx only exports mesh/primitive morphs for FEM and PBD. The placeholder
    # is at the canonical frame origin; points already include the authored pose.
    morph = gs.morphs.Box(size=(1., 1., 1.), collision=False)
    native_type = gs.entities.PBD if model == "pbd" else gs.entities.FEM
    native_spec = native_type(morph=morph, material=material, name=spec.name,
                              vis=gs.options.EntityVisOptions(debug_vis_mode="particle" if model == "pbd" else "tet"))
    verts = np.array(points, dtype=gs.np_float, order="C")
    faces = np.array(rest.faces, dtype=gs.np_int, order="C")
    mesh = gs.Mesh.from_trimesh(trimesh.Trimesh(verts, faces, process=False), surface=surface)
    if model == "pbd":
        edges = np.asarray(mesh.get_unique_edges(), dtype=gs.np_int, order="C")
        adjacency, shared = trimesh.graph.face_adjacency(mesh=mesh.trimesh, return_edges=True)
        # Bend across the shared edge: the rest length joins the two opposite vertices.
        opposite = faces[adjacency].sum(axis=-1) - shared.sum(axis=1)[:, None]
        inner = np.column_stack((shared, opposite)).astype(gs.np_int)
        edge_length, bend_length, _ = _cloth_rest_fields()
        desc = PBDClothDescription(
            native_spec, surface, init_particles=verts, origin=np.asarray(morph.pos, dtype=gs.np_float),
            vmesh=mesh, mesh=mesh, mass=mesh.area * material.rho, edges=edges,
            inner_edges=inner,
            **{
                edge_length: np.linalg.norm(verts[edges[:, 0]] - verts[edges[:, 1]], axis=1),
                bend_length: np.linalg.norm(verts[inner[:, 2]] - verts[inner[:, 3]], axis=1),
            },
        )
    else:
        # Core canonicalizes tetrahedron winding; retain every element and ID.
        desc = FEMEntityDescription(
            native_spec, surface,
            vgeoms=[FEMVisGeomDescription(vmesh=mesh, sim_verts_idx=np.arange(len(verts), dtype=gs.np_int))],
            init_positions=verts, init_positions_COM=verts.mean(axis=0),
            elems=np.array(rest.elements, dtype=gs.np_int), fixed_verts_idx=np.empty(0, dtype=gs.np_int),
        )
    return scene.sim.add_entity(desc=desc)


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
    _, _, rest_position = _cloth_rest_fields()
    field = getattr(scene.sim.pbd_solver.pbd_info.particles, rest_position)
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
    _require_nyx_layout()
    meta = getattr(camera, "_shared_metadata", None)
    renderer = getattr(meta, "renderer", None)
    if (not callable(getattr(renderer, "_update_recon_slot", None))
            or any(getattr(renderer, name, None) is None
                   for name in ("_deformable_verts_backend", "_deformable_indices_backend"))):
        raise RuntimeError("Genesis Nyx: missing reconstruction hook or buffers")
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
        factor = np.asarray(material.base_color_factor).copy()
        factor[:3] = linear_to_srgb(factor[:3])
        material.base_color_factor = factor


# UPSTREAM(render.raster.intrinsics_node)
def set_raster_intrinsics(scene, camera, intr, *, rgb_depth=False):
    import sys
    import numpy as np
    from genesis.ext.pyrender import PerspectiveCamera

    # Genesis no longer ships a calibrated pinhole projection. Keep its
    # perspective depth mapping, replacing only the pixel-to-clip transform.
    class CalibratedCamera(PerspectiveCamera):
        def get_projection_matrix(self, width, height):
            projection = super().get_projection_matrix(width, height)
            scale = 2.0 if sys.platform == "darwin" else 1.0
            cx, cy = intr.cx, intr.cy
            if rgb_depth:
                from OpenGL import GL

                # pyrender binds the target before requesting this matrix.
                # Only the 4x RGB pass resolves depth away from the centre
                # (NVIDIA EGL sample at .375, .875 in top-down pixel space).
                if GL.glGetIntegerv(GL.GL_SAMPLES) == 4:
                    cx -= .125
                    cy += .375
            projection[0, 0] = 2 * scale * intr.fx / width
            projection[1, 1] = 2 * scale * intr.fy / height
            projection[0, 2] = 1 - 2 * scale * cx / width
            projection[1, 2] = 2 * scale * cy / height - 1
            return projection

    raster = scene.visualizer.rasterizer
    context = scene.visualizer.context
    context.remove_node(raster._camera_nodes[camera.uid])
    raster._camera_nodes[camera.uid] = context.add_node(
        CalibratedCamera(np.deg2rad(camera.fov), camera.near, camera.far))


# UPSTREAM(render.raster.live_lighting)
def set_raster_lights(scene, opts, shadow):
    from genesis.ext.pyrender.utils import format_color_vector

    context = scene.visualizer.context
    graph = context._scene
    for node in tuple(graph.light_nodes):
        graph.remove_node(node)
    for light in opts.lights:
        context.add_light(light)
    context.shadow = shadow
    # Match pyrender.Scene construction: updates no longer coerce RGB to RGBA.
    graph.ambient_light = format_color_vector(opts.ambient_light, 3)
    graph.bg_color = format_color_vector(opts.background_color, 4)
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


@lru_cache(maxsize=1)
def _require_nyx_layout():
    engine = version("genesis-world")
    plugin = version("gs-nyx-plugin")
    sdk = version("gs-nyx")
    # The plugin's engine constraint is narrower than the physics adapter's.
    if (not ((plugin == "0.1.12" and satisfies(engine, ">=1.5.1,<1.6"))
             or (plugin == "0.1.13" and satisfies(engine, ">=1.6,<1.7")))
            or sdk != BACKEND.verified_with["gs-nyx"]):
        raise RuntimeError(f"Genesis Nyx: require gs-nyx-plugin 0.1.12 for Genesis >=1.5.1,<1.6 or 0.1.13 "
                           f"for 1.6.x, and gs-nyx 0.1.12; no plugin for Genesis 1.7. "
                           f"Installed Genesis {engine}, plugin {plugin}, SDK {sdk}")


def require_madrona_layout():
    engine = version("genesis-world")
    madrona = version("gs-madrona")
    if (not satisfies(engine, BACKEND.verified_with["genesis-world"])
            or madrona != BACKEND.verified_with["gs-madrona"]):
        raise RuntimeError(f"Genesis Madrona: require genesis-world{BACKEND.verified_with['genesis-world']} and "
                           f"gs-madrona 0.0.10; installed Genesis {engine}, gs-madrona {madrona}")


def set_nyx_light_units(camera):
    _require_nyx_layout()
    convert = getattr(type(camera), "_convert_light_dict_to_asset", None)
    if not callable(convert):
        raise RuntimeError("Genesis Nyx: missing native light conversion hook")
    camera._convert_light_dict_to_asset = MethodType(_nyx_light_converter(convert), camera)


# UPSTREAM(render.nyx.gpu_backends)
def nyx_render_device(camera):
    _require_nyx_layout()
    try:
        return camera._shared_metadata.renderer.device
    except AttributeError as exc:
        raise RuntimeError("Genesis Nyx could not identify the shared renderer device") from exc


# UPSTREAM(render.nyx.live_lighting)
def bind_nyx_dome_replacement(camera, scene):
    """Bind the private bridge on first use of the public SDK scene replacement."""
    import genesis as gs
    from gs_nyx import nyx_py_renderer as npr
    from unienv_sim.world.graphics import GraphicsUnavailable

    _require_nyx_layout()
    # Replacement cannot re-import the plugin-owned dynamic texture buffers.
    rigid = scene.rigid_solver
    textures = rigid.render_context.dynamic_textures if rigid.vgeoms else None
    if textures is not None and any(textures.get(v.vmesh) for v in rigid.vgeoms):
        raise GraphicsUnavailable("Genesis Nyx: runtime dome replacement with dynamic textures requires "
                                  "a public plugin API to rebind the imported buffers")
    # The plugin documents the entity/UUID pairs for build and picking, but
    # does not expose its SDK handle for replace_scene.
    try:
        meta = camera._shared_metadata
        exporter = meta.scene_exporter
        sdk, pairs, asset = meta.renderer._renderer, exporter._entity_uuid_pairs, exporter.scene_asset
    except AttributeError as exc:
        raise GraphicsUnavailable("Genesis Nyx: plugin does not expose its SDK bridge or instance references") from exc
    if not isinstance(sdk, npr.NyxRenderer):
        raise GraphicsUnavailable("Genesis Nyx: unexpected SDK renderer type")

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

    desc = description()

    def replace_dome(envs):
        asset.env_map_resize(len(envs))
        for i, env in enumerate(envs):
            asset.set_env_map(i, env)
        if not sdk.replace_scene(asset, desc):
            raise RuntimeError("Genesis Nyx: SDK could not replace the scene with the updated dome")

    return replace_dome


# UPSTREAM(render.nyx.per_env_pose)
def bind_nyx_pose(camera):
    _require_nyx_layout()
    apply = getattr(camera, "_apply_camera_transform", None)
    if not callable(apply):
        raise RuntimeError("Genesis Nyx: missing per-environment camera transform hook")
    return apply


# UPSTREAM(lighting.madrona_runtime_rebuild)
def bind_batch_geometry_reset(renderer):
    # Destroy resets the renderer but leaves the one-shot geometry retriever
    # built. Use a fresh retriever rather than mutating its build flag or cache.
    from genesis.vis.batch_renderer import GenesisGeomRetriever

    old = getattr(renderer, "_geom_retriever", None)
    require_madrona_layout()
    if not isinstance(old, GenesisGeomRetriever):
        raise RuntimeError("Genesis Madrona: missing geometry retriever or unverified layout; cannot rebuild runtime lighting")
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


def _route(logger, before=None):
    from genesis.logging.logger import GenesisFormatter

    for handler in list(logger.handlers):
        if before is None:
            owned = isinstance(handler.formatter, GenesisFormatter)
        else:
            owned = handler not in before
        if owned:
            logger.removeHandler(handler)
    logger.propagate = True


def initialize_native(gs, recover_cache, **options):
    logger = logging.getLogger("genesis")
    if is_initialized(gs):
        _route(logger)
        return
    recover_cache()
    before = list(logger.handlers)
    try:
        gs.init(theme="raw", **options)
    finally:
        _route(logger, before)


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


# UPSTREAM(adapter.batch_checkpoint): SceneCheckpoint protocol, never deserialize
# a user-supplied Python object. Only solver arrays travel in the portable tree.
def batch_checkpoint(scene):
    return scene.__getstate__()


def checkpoint_arrays(saved):
    return _sim_checkpoint_arrays(saved.sim)


def _sim_checkpoint_arrays(saved):
    import torch

    steps = torch.as_tensor(saved.steps)
    modified = torch.as_tensor(tuple(saved.solvers_is_modified.values()), dtype=torch.bool, device="cpu")
    input_stale = torch.as_tensor(tuple(saved.solvers_is_input_stale.values()), dtype=torch.bool, device="cpu")
    return {"steps": steps, "modified": modified, "input_stale": input_stale,
            "solvers": {name: {key: torch.as_tensor(a) for key, a in solver.arrays.items()}
                        for name, solver in saved.solvers.items()}}


# UPSTREAM(adapter.batch_checkpoint.boundary)
def checkpoint_capture(scene, layout, *, device):
    """Fused STATE + current INFO and DERIVED, in the full scene schema."""
    import genesis as gs
    import torch
    from genesis.engine.state_change import StateChange
    from genesis.utils.data import ArrayItem, ScalarItem, copy_data
    from genesis.utils.misc import data_to_array

    sim = scene.sim
    # Since 1.7 the public owner map also covers sensor arrays. They are
    # required on restore, even for a sensor with no noise or history.
    if satisfies(version("genesis-world"), ">=1.7"):
        systems = sim.checkpoint_systems
    else:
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
                                   dtype=torch.bool, device="cpu")
        input_stale = torch.as_tensor([s.changelog.is_stale(StateChange.INPUT) for s in sim.active_solvers],
                                      dtype=torch.bool, device="cpu")
        return {"steps": steps, "modified": modified, "input_stale": input_stale, "solvers": solvers}

    return capture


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
    input_stale = dict(zip(template.sim.solvers_is_input_stale, packet["input_stale"].tolist(), strict=True))
    sim = replace(template.sim, solvers=solvers, steps=packet["steps"],
                  solvers_is_modified=modified, solvers_is_input_stale=input_stale)
    scene.__setstate__(replace(template, sim=sim))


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
