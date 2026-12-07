"""Genesis 1.4.6 adapters for canonical meshes and stable particle slots.

Keep the version-private entity construction here. The native mesh loaders are
not suitable: PBD remeshes triangles and FEM tetrahedralizes its visual mesh.
"""
import math

import genesis as gs
import numpy as np
import torch
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from genesis.engine.entities.fem_entity import FEMEntity, FEMVisGeom
from genesis.engine.entities.pbd_entity import PBD2DEntity
from genesis.utils.misc import qd_from_torch, qd_to_torch

from unienv_sim.assets.deformables import initial_deformable_state, rest_geometry
from unienv_sim.state import fields as f
from ._native_options import option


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


def _material(spec):
    m = spec.material
    overrides = dict(m.overrides.get("genesis", {}))
    kind = spec.representation
    model = overrides.pop("solver", None)
    recon = overrides.pop("recon_backend", "levelset")
    kwargs = {"rho": m.density}
    if kind == "cloth" and model in (None, "pbd"):
        model, mat = "pbd", gs.materials.PBD.Cloth
        kwargs["rho"] *= m.thickness if m.thickness is not None else .001
        for key, value in (("stretch_compliance", m.stretch_stiffness), ("bending_compliance", m.bend_stiffness)):
            if value is not None:
                kwargs[key] = 1. / value if value else 1e8
        if m.damping:
            kwargs["air_resistance"] = m.damping
        if spec.friction is not None:
            kwargs.update(static_friction=spec.friction, kinetic_friction=spec.friction)
    elif kind == "volume" and model in (None, "fem"):
        model, mat = "fem", gs.materials.FEM.Elastic
        if spec.friction is not None:
            kwargs["friction_mu"] = spec.friction
    elif kind == "particles" and spec.particle_kind == "liquid":
        model = model or "sph"
        if model == "sph":
            mat = gs.materials.SPH.Liquid
            for key, value in (("mu", m.viscosity), ("gamma", m.surface_tension)):
                if value is not None:
                    kwargs[key] = value
        elif model in ("pbd", "mpm"):
            mat = (gs.materials.PBD if model == "pbd" else gs.materials.MPM).Liquid
            if m.viscosity is not None or m.surface_tension is not None:
                raise ValueError(f"genesis:{spec.name}: SI viscosity and surface tension need solver='sph'")
        else:
            raise ValueError(f"genesis:{spec.name}: unknown liquid solver {model!r}")
    elif kind == "particles" and model in (None, "mpm"):
        model = "mpm"
        mat = {"granular": gs.materials.MPM.Sand, "snow": gs.materials.MPM.Snow,
               "elastoplastic": gs.materials.MPM.ElastoPlastic}[spec.particle_kind]
        if spec.particle_kind == "granular" and m.friction_angle is not None:
            kwargs["friction_angle"] = math.degrees(m.friction_angle)
        if m.cohesion not in (None, 0):
            raise ValueError(f"genesis:{spec.name}: MPM sand has no cohesion parameter")
    else:
        raise ValueError(f"genesis:{spec.name}: solver {model!r} does not support {kind}")
    if model in {"fem", "mpm"}:
        kwargs["E"] = m.youngs_modulus if m.youngs_modulus is not None else (1e5 if model == "fem" else 1e4)
        if m.poisson_ratio is not None:
            kwargs["nu"] = m.poisson_ratio
    return model, mat(**(kwargs | overrides)), recon


class SoftScene:
    def __init__(self, world, sample, physics):
        self.bindings = {}
        self.entries = []
        configs = {key: dict(world.options.get(key, {})) for key in ("pbd", "fem", "mpm", "sph")}
        radii = {key: set() for key in configs}
        damping = {key: set() for key in configs}
        particle_positions = {"mpm": [], "sph": []}
        hash_particles = {"pbd": 0, "sph": 0}
        for spec in world.scene.deformables:
            rest = (world.rest_geometry(spec.name) if physics else
                    rest_geometry(world.visual_assets[spec.name].ir, spec.representation))
            initial = initial_deformable_state(spec, rest, sample.values[spec.name]["pose"])
            model, material, recon = _material(spec)
            self.entries.append((spec, rest, initial, model, material, recon))
            if model in hash_particles:
                points = initial[f.VERTEX_POS] if f.VERTEX_POS in initial else initial[f.PARTICLE_POS]
                hash_particles[model] += points.shape[1]
            if spec.material.radius is not None:
                radii[model].add(2 * spec.material.radius)
            damping[model].add(spec.material.damping)
            if model in particle_positions:
                active = initial[f.PARTICLE_ACTIVE]
                positions = initial[f.PARTICLE_POS][active]
                empty_rows = ~active.any(axis=1)
                particle_positions[model].append(np.concatenate((positions, sample.values[spec.name]["pose"][empty_rows, :3])))
        for key in ("pbd", "sph", "mpm"):
            if len(radii[key]) > 1 and "particle_size" not in configs[key]:
                raise ValueError(f"genesis: {key} needs one particle diameter per scene; set options['{key}']['particle_size']")
            if radii[key]:
                configs[key].setdefault("particle_size", min(radii[key]))
        configs["pbd"].setdefault("lower_bound", (-100., -100., -100.))
        for key, n in hash_particles.items():
            if n and "hash_grid_res" not in configs[key]:
                # Genesis's grid wraps into hash buckets; it is not the
                # simulation domain. Size by capacity, not world-space span.
                # Each axis has >= 8 cells (27 distinct neighboring buckets).
                # Collisions between distant hash cells are distance filtered.
                diameter = configs[key].get("particle_size", .02)
                cell = configs[key].get("hash_grid_cell_size") or diameter * (1.25 if key == "pbd" else 2.)
                cells = max(8, math.ceil((24 * n)**(1 / 3)))
                configs[key]["hash_grid_res"] = (cell * (cells - .125),) * 3
        if particle_positions["mpm"]:
            # Dense per-env MPM grid: bound it from the sampled material, not parked rigid poses.
            p = np.concatenate(particle_positions["mpm"])
            configs["mpm"].setdefault("grid_density", 24.)
            pad = 4. / configs["mpm"]["grid_density"]
            lower = p.min(0) - (.5, .35, .3) - pad
            lower[2] = min(lower[2], -.3)  # vertical room for falling material
            configs["mpm"].setdefault("lower_bound", tuple(lower))
            configs["mpm"].setdefault("upper_bound", tuple(p.max(0) + (1.5, .35, .3) + pad))
        if particle_positions["sph"]:
            # Nyx reserves GPU mesh storage based on domain area. Do not size
            # it from Genesis's +/-100 m SPH domain when rendering compact scenes.
            p = np.concatenate(particle_positions["sph"])
            pad = 4 * configs["sph"].get("particle_size", .02)
            lower = p.min(0) - (.35, .35, .3) - pad
            lower[2] = min(lower[2], -.12)
            configs["sph"].setdefault("lower_bound", tuple(lower))
            configs["sph"].setdefault("upper_bound", tuple(p.max(0) + (1.5, .35, .3) + pad))
        if len(damping["fem"]) > 1 and "damping" not in configs["fem"]:
            raise ValueError("genesis: FEM damping is solver-wide; set options['fem']['damping']")
        configs["fem"].setdefault("damping", next(iter(damping["fem"]), 0.))
        configs["fem"]["enable_vertex_constraints"] = any(s.attachments and m == "fem" for s, _, _, m, _, _ in self.entries)
        self.options = {f"{model}_options": option(typ, configs[model], model) for model, typ in
                        (("pbd", gs.options.PBDOptions), ("sph", gs.options.SPHOptions),
                         ("mpm", gs.options.MPMOptions), ("fem", gs.options.FEMOptions))}

    def add(self, scene, cameras):
        sim = scene.sim
        for spec, rest, initial, model, material, recon in self.entries:
            mesh = spec.representation != "particles"
            variants = cameras.variants if cameras else set()
            if not mesh and model == "pbd" and "nyx" in variants:
                raise ValueError(f"genesis.nyx: PBD liquid {spec.name!r} does not have a Nyx surface; use SPH/MPM or raster")
            # Raster and Nyx both have surface reconstruction for MPM/SPH.
            # Use the same path for nonspherical grains when a surface is requested.
            vis = "visual" if mesh else "recon" if variants else "particle"
            surface = gs.surfaces.Default(color=spec.color, smooth=not mesh, double_sided=spec.representation == "cloth",
                                          vis_mode=vis, recon_backend=recon)
            if not mesh:
                entity = scene.add_entity(gs.morphs.Nowhere(n_particles=spec.max_particles), material, surface, name=spec.name)
            else:
                points = initial[f.VERTEX_POS][0]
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
            self.bindings[spec.name] = SoftBinding(spec, rest, model, entity)
            if cameras:
                cameras.segmentation.bind_soft(entity, spec.name, fem=model == "fem")
        self.entries.clear()  # the build sample is not live state

    def finish(self, scene):
        # Native PBD filters neighbours using a rest-distance threshold. Give
        # disconnected cloth components distinct rest tags so even initially
        # touching layers collide. A single tag suppresses self-collision.
        if not any(b.mesh and b.model == "pbd" for b in self.bindings.values()):
            return
        field = scene.sim.pbd_solver.particles_info.pos_rest
        data = qd_to_torch(field, copy=True)
        # Separate every tag by more than any one cloth's x extent. Keep
        # original world distances within a self-colliding connected patch.
        widths = [np.ptp(b.native.init_particles[:, 0]) for b in self.bindings.values()
                  if b.mesh and b.model == "pbd"]
        stride = max(widths) + 2 * scene.sim.pbd_solver.particle_size
        origin = float(data[:, 0].max().item()) + stride
        group_offset = 0
        for b in self.bindings.values():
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


class SoftBinding:
    def __init__(self, spec, rest, model, native):
        self.spec, self.rest, self.model, self.native = spec, rest, model, native
        self.mesh = spec.representation != "particles"

    def read(self, rows):
        n = self.native
        if self.model == "fem":
            state = n.get_state()
            return {f.VERTEX_POS: state.pos[rows], f.VERTEX_VEL: state.vel[rows]}
        pos, vel = n.get_particles_pos(rows), n.get_particles_vel(rows)
        if self.mesh:
            return {f.VERTEX_POS: pos, f.VERTEX_VEL: vel}
        return {f.PARTICLE_POS: pos, f.PARTICLE_VEL: vel, f.PARTICLE_ACTIVE: n.get_particles_active(rows).bool()}

    def validate_write(self, rows, fields):
        if self.model != "mpm" or not len(rows) or not fields.keys() & {f.PARTICLE_POS, f.PARTICLE_ACTIVE}:
            return
        n = self.native
        pos, active = fields.get(f.PARTICLE_POS), fields.get(f.PARTICLE_ACTIVE)
        if pos is None:
            pos = n.get_particles_pos(rows)
        if active is None:
            active = n.get_particles_active(rows).bool()
        # p2g addresses a 3³ stencil *before* the boundary kernel runs.
        # Never send an active out-of-grid slot to an unchecked native write.
        s = n.solver
        base = torch.floor(pos * s.grid_density - .5)
        valid = ((base >= base.new_tensor(s.lower_bound_cell)) &
                 (base + 2 <= base.new_tensor(s.upper_bound_cell))).all(dim=-1)
        if torch.any(active & ~valid):
            raise ValueError(f"genesis:{self.spec.name}: active MPM position outside the grid stencil; "
                             "enlarge options['mpm']['lower_bound'] / ['upper_bound'] at build")

    def write(self, rows, fields):
        n = self.native
        if self.model == "fem":
            if f.VERTEX_POS in fields:
                n.set_verts_pos(fields[f.VERTEX_POS], envs_idx=rows)
            if f.VERTEX_VEL in fields:
                n.set_verts_vel(fields[f.VERTEX_VEL], envs_idx=rows)
            return
        p, v = (f.VERTEX_POS, f.VERTEX_VEL) if self.mesh else (f.PARTICLE_POS, f.PARTICLE_VEL)
        vel = fields.get(v)
        if p in fields:
            if vel is None:
                vel = n.get_particles_vel(rows)
            n.set_particles_pos(fields[p], envs_idx=rows)
        if vel is not None:
            n.set_particles_vel(vel, envs_idx=rows)
        if not self.mesh and f.PARTICLE_ACTIVE in fields:
            n.set_particles_active(fields[f.PARTICLE_ACTIVE].to(gs.tc_int), envs_idx=rows)

    def attach(self, rows, rigids):
        for attachment in self.spec.attachments:
            if attachment.entity not in rigids:
                raise ValueError(f"genesis:{self.spec.name}: attachment must target an ordinary rigid entity")
            link = rigids[attachment.entity].native.get_link(attachment.link)
            ids = list(attachment.vertex_ids)
            if self.model == "fem":
                self.native.set_vertex_constraints(ids, link=link, envs_idx=rows)
            else:
                self.native.fix_particles_to_link(link.idx, ids, envs_idx=rows)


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


_MPM_FIELDS = ("C", "F", "Jp", "actu")


def read_mpm_native(scene, rows):
    solver = scene.sim.mpm_solver
    state = solver.get_state(0)
    return {key: getattr(state, key)[rows] for key in _MPM_FIELDS}


def stage_mpm_native(scene, rows, payload):
    solver = scene.sim.mpm_solver
    if not solver.is_active or set(payload) != set(_MPM_FIELDS):
        raise ValueError("genesis: MPM _native state does not match the built solver")
    n = solver.n_particles
    values = {}
    for key in _MPM_FIELDS:
        value = torch.as_tensor(payload[key], device=gs.device, dtype=gs.tc_float)
        tail = (3, 3) if key in ("C", "F") else ()
        if value.shape != (len(rows), n, *tail) or not torch.isfinite(value).all():
            raise ValueError(f"genesis: invalid packed MPM _native.{key}")
        values[key] = value

    def write():
        if len(rows):
            state = solver.get_state(0)
            for key, value in values.items():
                getattr(state, key)[rows] = value
            solver.set_state(0, state, rows)

    return write


def update_nyx_recon(renderer, slot, env_index):
    """Reconstruct only changed, requested rows; batch the particle readback."""
    from genesis.utils.particle import particles_to_mesh

    entity = slot.entity
    cache, staged, wanted = renderer._unienv_recon
    if wanted is not None and env_index not in wanted:
        return
    if entity.uid not in staged:
        # Fetch all rows in two calls, not separate getter/mask/copy launches
        # for each environment. Filter inactive fixed-capacity slots on CPU.
        staged[entity.uid] = (entity.get_particles_pos().cpu().numpy(),
                              entity.get_particles_active().cpu().numpy())
    pos, active = staged[entity.uid]
    points = np.ascontiguousarray(pos[env_index].reshape(-1, 3)[active[env_index].reshape(-1).astype(bool)])
    key = (entity.uid, env_index)
    last = cache.get(key)
    if last is not None and np.array_equal(last, points):
        return
    cache[key] = points
    mesh = particles_to_mesh(points, slot.solver.particle_radius, entity.surface.recon_backend)
    count = min(len(mesh.vertices), slot.max_vertices)
    faces = np.asarray(mesh.faces)
    if len(mesh.vertices) > count or len(faces) > slot.max_triangles:
        if entity.uid not in renderer._unienv_recon_warned:
            renderer._unienv_recon_warned.add(entity.uid)
            gs.logger.warning(f"genesis.nyx: clipped reconstructed mesh for {entity.name!r}: native capacity exceeded")
    faces = faces[(faces < count).all(axis=1)][:slot.max_triangles]
    verts = renderer._deformable_verts_backend[env_index, slot.vert_start:slot.vert_start + count]
    verts.copy_(torch.as_tensor(mesh.vertices[:count], dtype=verts.dtype, device=verts.device))
    indices = renderer._deformable_indices_backend[env_index, slot.tri_start * 3:(slot.tri_start + slot.max_triangles) * 3]
    n = faces.size
    indices[:n].copy_(torch.as_tensor(faces.reshape(-1) + slot.vert_start, dtype=indices.dtype, device=indices.device))
    indices[n:].fill_(slot.vert_start)
