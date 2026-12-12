"""Build and bind canonical deformables and stable particle slots."""
import math
from typing import NamedTuple

import genesis as gs
import numpy as np
import torch

from unienv_interface.backends import NumpyComputeBackend
from unienv_sim.assets.deformables import RestGeometry, rest_geometry
from unienv_sim.scene.dist import Dist
from unienv_sim.scene.spec import DeformableSpec
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import host_array
from unienv_sim.state.kinematics import rotate

from ._rod import Beam
from ._native_options import SOFT_GROUPS, option
from ._upstream import _MPM_FIELDS, add_canonical_deformable, read_mpm_stress, set_cloth_rest_tags, write_mpm_stress


def _material(spec):
    m = spec.material
    overrides = dict(m.overrides.get("genesis", {}))
    kind = spec.representation
    model = overrides.pop("solver", None)
    if "attachment_stiffness" in overrides:
        stiffness = overrides.pop("attachment_stiffness")  # consumed by the MPM attachment adapter
        if type(stiffness) not in (float, int) or not math.isfinite(stiffness) or stiffness <= 0:
            raise ValueError(f"Genesis {spec.name!r}: attachment_stiffness must be a finite positive number")
    recon = overrides.pop("recon_backend", None)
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
    elif kind in {"volume", "rod"} and model in (None, "fem"):
        model, mat = "fem", gs.materials.FEM.Elastic
        if kind == "rod":
            kwargs["model"] = "linear_corotated"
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


def _posed_points(vertices, poses):
    return poses[:, None, :3] + rotate(poses[:, None, 3:], vertices[None], NumpyComputeBackend)


def _particle_bounds(vertices, poses):
    """Exact build-time extrema without a full (env, capacity, 3) host mirror."""
    if not len(vertices):
        return poses[:, :3].min(0), poses[:, :3].max(0)
    dtype = np.result_type(vertices.dtype, poses.dtype)
    lo, hi = np.full(3, np.inf, dtype=dtype), np.full(3, -np.inf, dtype=dtype)
    shared_orientation = np.all(poses[:, 3:] == poses[:1, 3:])
    # Bound the scratch for the quaternion rotation even with large batches.
    # Also chunk vertices so a large single emitter does not exceed that budget.
    for start in range(0, len(vertices), 32768):
        points = vertices[start:start + 32768]
        if shared_orientation:
            rotated = rotate(poses[:1, 3:], points, NumpyComputeBackend)
            np.minimum(lo, rotated.min(0), out=lo)
            np.maximum(hi, rotated.max(0), out=hi)
            continue
        row_block = max(1, 32768 // len(points))
        for row in range(0, len(poses), row_block):
            posed = _posed_points(points, poses[row:row + row_block])
            np.minimum(lo, posed.min((0, 1)), out=lo)
            np.maximum(hi, posed.max((0, 1)), out=hi)
    if shared_orientation:
        lo = poses[:, :3].min(0) + lo
        hi = poses[:, :3].max(0) + hi
    return lo, hi


class Entry(NamedTuple):
    spec: DeformableSpec
    rest: RestGeometry
    points: np.ndarray | None
    model: str
    material: object
    recon: str | None


def default_hash_grid(model, n, config):
    """Bound the hash bucket table, not the physical integration domain."""
    native = gs.options.PBDOptions if model == "pbd" else gs.options.SPHOptions
    diameter = config.get("particle_size", native.model_fields["particle_size"].default)
    # Mirror native hash cell sizing when the user did not set the cell size.
    cell = config.get("hash_grid_cell_size") or diameter * (1.25 if model == "pbd" else 2.)
    legacy = math.ceil(.32 / cell)
    # Target spare buckets for collisions at crowded stencils (24 per
    # particle), with at least eight per axis when the legacy cap permits.
    cells = min(legacy, max(8, math.ceil((24 * n)**(1 / 3))))
    # Genesis ceils width / cell. Stay just below the integer so roundoff
    # cannot add a bucket; keep the original width unchanged at the cap.
    width = .32 if cells == legacy else cell * (cells - .125)
    return (width,) * 3


def _set_domain_bounds(model, bounds, config):
    if model == "mpm":
        # Dense per-env MPM grid: bound it from the sampled material, not parked rigid poses.
        minima, maxima = zip(*bounds)
        config.setdefault("grid_density", 24.)
        # Leave four grid cells beyond the physical margins for the MPM stencil.
        pad = 4. / config["grid_density"]
        # Give falling and moving material room, with extra travel in +x.
        lower = np.min(minima, axis=0) - (.5, .35, .3) - pad
        lower[2] = min(lower[2], -.3)  # vertical room for falling material
        config.setdefault("lower_bound", tuple(lower))
        config.setdefault("upper_bound", tuple(np.max(maxima, axis=0) + (1.5, .35, .3) + pad))
    else:
        # Nyx reserves GPU mesh storage based on domain area. Do not size
        # it from Genesis's +/-100 m SPH domain when rendering compact scenes.
        minima, maxima = zip(*bounds)
        pad = 4 * config.get("particle_size", gs.options.SPHOptions.model_fields["particle_size"].default)
        lower = np.min(minima, axis=0) - (.35, .35, .3) - pad
        lower[2] = min(lower[2], -.12)  # retain clearance below the nominal floor
        config.setdefault("lower_bound", tuple(lower))
        config.setdefault("upper_bound", tuple(np.max(maxima, axis=0) + (1.5, .35, .3) + pad))


class SoftScene:
    def __init__(self, world, sample, physics):
        self.bindings = {}
        self.batch_size = world.batch_size
        self.entries = []
        configs = {key: dict(world.options.get(key, {})) for key in SOFT_GROUPS}
        radii = {key: set() for key in configs}
        damping = {key: set() for key in configs}
        particle_bounds = {"mpm": [], "sph": []}
        empty_mpm_bounds = []
        self._reset_mpm = {}
        hash_particles = {"pbd": 0, "sph": 0}
        for spec in world.scene.deformables:
            rest = (world.rest_geometry(spec.name) if physics else
                    rest_geometry(world.visual_assets[spec.name].ir, spec.representation))
            poses = sample.values[spec.name]["pose"]
            mesh = spec.representation != "particles"
            model, material, recon = _material(spec)
            refusal = None
            if physics and spec.attachments and model == "sph":
                refusal = "Genesis 1.5 SPH has no particle attachment API; select PBD or MPM"
            if (physics and model == "fem" and spec.representation == "volume" and spec.self_collision
                    and world.options.get("sap_self_contact")):
                on_surface = np.zeros(len(rest.vertices), dtype=bool)
                on_surface[rest.faces] = True
                if on_surface[rest.elements].all(axis=1).any():
                    refusal = ("Genesis SAP volume self_collision needs an interior vertex in every tetrahedron "
                               "for its hydroelastic pressure field")
            if refusal:
                from unienv_sim.world.build_report import DEFORMABLE_RULES
                from unienv_sim.errors import unsupported

                raise unsupported(DEFORMABLE_RULES, "deformable.unsupported", f"deformable/{spec.name}", refusal,
                                  subject=spec.name, consumer="genesis:physics", role="physics")
            first = _posed_points(rest.vertices, poses[:1])[0] if mesh else None
            self.entries.append(Entry(spec, rest, first, model, material, recon))
            if model in hash_particles:
                hash_particles[model] += len(rest.vertices) if mesh else spec.max_particles
            if spec.material.contact_thickness is not None:
                radii[model].add(spec.material.contact_thickness)
            elif spec.material.radius is not None:
                radii[model].add(2 * spec.material.radius)
            damping[model].add(spec.material.damping)
            if model in particle_bounds:
                n = spec.initial_particles if spec.initial_particles is not None else len(rest.vertices)
                bounds = _particle_bounds(rest.vertices[:n], poses)
                if n or model == "sph":
                    particle_bounds[model].append(bounds)
                else:
                    # Empty emitters locate the default grid only when there
                    # are no active particles. They are not stencil inputs.
                    empty_mpm_bounds.append(bounds)
                if n and physics and model == "mpm" and spec.resample_on == "reset" and isinstance(spec.pose, Dist):
                    self._reset_mpm[spec.name] = rest.vertices[:n]
        for entry in self.entries:
            size = entry.spec.material.contact_thickness
            if size is not None and (len(radii["pbd"]) > 1 or configs["pbd"].get("particle_size", size) != size):
                from unienv_sim.world.build_report import DEFORMABLE_RULES
                from unienv_sim.errors import unsupported

                raise unsupported(DEFORMABLE_RULES, "deformable.material.unsupported", f"deformable/{entry.spec.name}",
                                  "Genesis PBD requires one particle_size matching cloth contact_thickness",
                                  subject=entry.spec.name, consumer="genesis:physics", role="physics")
        for key in ("pbd", "sph", "mpm"):
            if len(radii[key]) > 1 and "particle_size" not in configs[key]:
                raise ValueError(f"genesis: {key} needs one particle diameter per scene; set options['{key}']['particle_size']")
            if radii[key]:
                configs[key].setdefault("particle_size", min(radii[key]))
        configs["pbd"].setdefault("lower_bound", (-100., -100., -100.))
        for model in ("mpm", "sph", "pbd"):
            particles = [e for e in self.entries if e.model == model and e.spec.representation == "particles"]
            vis = dict(configs[model].get("vis", {}))
            requested = {e.recon for e in particles if e.recon is not None}
            if "recon_backend" in vis:
                requested.add(vis["recon_backend"])
            if len(requested) > 1:
                raise ValueError(f"Genesis {model}: particle reconstruction is solver-wide; use one recon_backend")
            if particles:
                vis["recon_backend"] = next(iter(requested), "levelset")
            if model == "pbd":
                # 1.5's scoped render context always skins cloth. Every
                # canonical vertex is already a physical particle, so do not
                # ask its solver-wide neighbour search for more than exist.
                sizes = [len(e.rest.vertices) for e in self.entries if e.model == model and e.spec.representation == "cloth"]
                if sizes:
                    vis["n_support_neighbors"] = min(min(sizes), vis.get("n_support_neighbors", 12))
            if vis:
                configs[model]["vis"] = vis
        for key, n in hash_particles.items():
            if n and "hash_grid_res" not in configs[key]:
                configs[key]["hash_grid_res"] = default_hash_grid(key, n, configs[key])
        for key, bounds in particle_bounds.items():
            if key == "mpm" and not bounds:
                bounds = empty_mpm_bounds
            if bounds:
                _set_domain_bounds(key, bounds, configs[key])
        if len(damping["fem"]) > 1 and "damping" not in configs["fem"]:
            raise ValueError("genesis: FEM damping is solver-wide; set options['fem']['damping']")
        configs["fem"].setdefault("damping", next(iter(damping["fem"]), 0.))
        if any(entry.spec.representation == "rod" for entry in self.entries):
            configs["fem"].setdefault("use_implicit_solver", True)
        constraints = sum(len(a.vertex_ids) * (4 if e.spec.representation == "rod" else 1)
                          for e in self.entries if e.model == "fem" for a in e.spec.attachments)
        configs["fem"]["max_vertex_constraints"] = max(constraints, configs["fem"].get("max_vertex_constraints", 64))
        self.options = {f"{model}_options": option(getattr(gs.options, SOFT_GROUPS[model]), configs[model], model)
                        for model in ("pbd", "sph", "mpm", "fem")}
        mpm = self.options["mpm_options"]
        self._grid_density = mpm.grid_density
        self._grid_cells = np.rint(self._grid_density * np.asarray((mpm.lower_bound, mpm.upper_bound)))
        if physics:
            for lo, hi in particle_bounds["mpm"]:
                self._check_mpm((lo, hi))

    def _check_mpm(self, points):
        # Upstream indexes the full 3x3x3 stencil before enforcing its boundary.
        base = np.floor(np.asarray(points, dtype=np.float32) * self._grid_density - .5)
        lower, upper = self._grid_cells
        if not ((base >= lower) & (base + 2 <= upper)).all():
            raise ValueError("genesis: active MPM position outside the grid stencil; "
                             "enlarge options['mpm']['lower_bound'] / ['upper_bound'] at build")

    def validate_reset_sample(self, sample):
        for name, vertices in self._reset_mpm.items():
            if name in sample.values:
                self._check_mpm(_particle_bounds(vertices, sample.values[name]["pose"]))

    def validate_host_write(self, name, fields, nrows):
        binding = self.bindings.get(name)
        if binding is None or binding.model != "mpm":
            return
        pos = host_array(fields.get(f.PARTICLE_POS))
        active = host_array(fields.get(f.PARTICLE_ACTIVE))
        shape = (nrows, binding.spec.max_particles)
        if pos is not None and active is not None and pos.shape == (*shape, 3) and active.shape == shape:
            self._check_mpm(pos[active.astype(bool, copy=False)])

    def add(self, scene, cameras, folder):
        for entry in self.entries:
            spec, model = entry.spec, entry.model
            mesh = spec.representation != "particles"
            variants = cameras.variants if cameras else set()
            if not mesh and model == "pbd" and "nyx" in variants:
                raise ValueError(f"genesis.nyx: PBD liquid {spec.name!r} does not have a Nyx surface; use SPH/MPM or raster")
            smooth = cameras.deformable_shading == "smooth" if "raster" in variants else not mesh
            surface = gs.surfaces.Default(color=spec.color, smooth=smooth,
                                          double_sided=spec.representation == "cloth")
            beam = None
            if spec.representation == "rod":
                beam = Beam(spec, entry.rest, folder, entry.material, surface, scene, _posed_points)
                entity = beam.native
            elif not mesh:
                entity = scene.add_entity(gs.morphs.Nowhere(n_particles=spec.max_particles), entry.material, surface, name=spec.name)
            else:
                entity = add_canonical_deformable(scene, spec, entry.rest, entry.points, model, entry.material, surface)
            self.bindings[spec.name] = SoftBinding(spec, entry.rest, model, entity, beam, self.batch_size)
            if cameras:
                cameras.segmentation.bind_soft(entity, spec.name, fem=model == "fem")
        self.entries.clear()  # the build sample is not live state

    def finish(self, scene):
        set_cloth_rest_tags(scene, self.bindings)


class SoftBinding:
    def __init__(self, spec, rest, model, native, beam, batch_size):
        self.spec, self.rest, self.model, self.native = spec, rest, model, native
        self.beam = beam
        self.batch_size = batch_size
        self.mesh = spec.representation != "particles"

    def read(self, rows):
        n = self.native
        if self.model == "fem":
            pos, vel = n.get_verts_pos(envs_idx=rows), n.get_verts_vel(envs_idx=rows)
            if self.beam:
                pos, vel = self.beam.centreline(pos), self.beam.centreline(vel)
            return {f.VERTEX_POS: pos, f.VERTEX_VEL: vel}
        pos, vel = n.get_particles_pos(rows), n.get_particles_vel(rows)
        if self.mesh:
            return {f.VERTEX_POS: pos, f.VERTEX_VEL: vel}
        return {f.PARTICLE_POS: pos, f.PARTICLE_VEL: vel, f.PARTICLE_ACTIVE: n.get_particles_active(rows).bool()}

    def write(self, rows, fields):
        n = self.native
        if self.model == "fem":
            if self.beam:
                fields = {key: fn(get(envs_idx=rows), fields[key]) for key, get, fn in
                          ((f.VERTEX_POS, n.get_verts_pos, self.beam.lift),
                           (f.VERTEX_VEL, n.get_verts_vel, self.beam.lift_velocity)) if key in fields}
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
                if self.beam:
                    ids = self.beam.ids[ids].reshape(-1)
                self.native.set_vertex_constraints(ids, link=link, envs_idx=rows)
            elif self.model == "mpm":
                mask = torch.zeros((self.batch_size, self.spec.max_particles),
                                   device=gs.device, dtype=torch.bool)
                mask[rows[:, None], ids] = True
                stiffness = self.spec.material.overrides.get("genesis", {}).get("attachment_stiffness", 1000.)
                if not math.isfinite(stiffness) or stiffness <= 0:
                    raise ValueError("Genesis MPM attachment_stiffness must be positive and finite (N/m)")
                self.native.set_particle_constraints(mask, int(link.idx), stiffness)
            else:
                self.native.fix_particles_to_link(link.idx, ids, envs_idx=rows)


def read_mpm_native(scene, rows):
    return read_mpm_stress(scene.sim.mpm_solver, rows)


def stage_mpm_native(scene, rows, payload):
    solver = scene.sim.mpm_solver
    if not solver.is_active or set(payload) != set(_MPM_FIELDS):
        raise ValueError("genesis: MPM _native state does not match the built solver")
    n = solver.n_particles
    values = {}
    for key in _MPM_FIELDS:
        value = torch.as_tensor(payload[key], device=gs.device, dtype=gs.tc_float)
        tail = (3, 3) if key in ("C", "F") else ()
        if value.shape != (len(rows), n, *tail):
            raise ValueError(f"genesis: invalid packed MPM _native.{key}")
        values[key] = value

    def write():
        if len(rows):
            write_mpm_stress(solver, rows, values)

    return write
