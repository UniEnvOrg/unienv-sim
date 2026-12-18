"""Construct the exact Isaac Lab config classes used by the adapter."""
import logging
from dataclasses import fields

from unienv_sim.assets._mujoco_friction import friction_hold_options
from unienv_sim.plugins import get_backend
from unienv_sim.world.native_options import check_versions, publish, schema_fields, validate

from . import _lab_api as lab


# Units are native force per unit tendon-length error; the solver may exceed
# the bounds under load. A portable tendon does not specify this penalty gain.
PHYSX_LIMIT_STIFFNESS = 5e5
PHYSX_LIMIT_OPTION = "fixed_tendon_limit_stiffness"
PHYSX_CONTACT_FLOOR = "convex_contact_offset_floor"
NEWTON_PIPELINE = "newton_contact_pipeline"
NEWTON_CAPACITY = "newton_contact_capacity"
OVPHYSX_HOST_MATERIALS = "runtime_materials_on_cpu"


def adapter_keys(name):
    keys = ("timestep", "env_spacing")
    if name == "isaaclab-newton":
        keys += (NEWTON_PIPELINE, NEWTON_CAPACITY)
    if name in {"isaaclab", "ovphysx"}:
        keys += (PHYSX_CONTACT_FLOOR, PHYSX_LIMIT_OPTION)
    return (*keys, OVPHYSX_HOST_MATERIALS) if name == "ovphysx" else keys


def convex_contact_floor(options, backend):
    default = .002 if backend == "isaaclab" else 0.
    return validate(options.get(PHYSX_CONTACT_FLOOR, default), {"type": "number", "minimum": 0}, PHYSX_CONTACT_FLOOR)


def publish_contact_coverage(world, results):
    """Record per-entity outcomes, counting each batched rigid view once."""
    from unienv_sim.world.native_options import effective_native_options

    applied = [name for name, reason in results.items() if reason is None]
    skipped = {name: reason for name, reason in results.items() if reason is not None}
    physics = effective_native_options(world)["physics"]
    publish(world, "physics", {**physics, "convex_contact_offset_coverage": {
        "applied_count": len(applied), "applied": applied, "skipped": skipped}})


def _configure(cls, values, name, group):
    allowed = {field.name for field in fields(cls)}
    if missing := values.keys() - allowed:
        raise ValueError(f'{name}: {group}: installed simulator has no fields {sorted(missing)}')
    _, groups = schema_fields(get_backend(name), "physics")
    for k, value in values.items():
        validate(value, groups[group][k], f'{name}: {group}.{k}')
    if group == "physx":
        for kind in ("position", "velocity"):
            low, high = (f'{bound}_{kind}_iteration_count' for bound in ("min", "max"))
            defaults = cls()
            if values.get(low, getattr(defaults, low)) > values.get(high, getattr(defaults, high)):
                raise ValueError(f'{name}: {group}.{low} cannot exceed {high}')
    try:
        return cls(**values)
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{name}: {group}: {exc}') from exc


def newton_contact_options(options):
    """Translate adapter keys without silently overriding native solver settings."""
    if NEWTON_PIPELINE not in options and NEWTON_CAPACITY not in options:
        return options
    solver = dict(options.get("solver", {}))
    if NEWTON_PIPELINE in options:
        pipeline = validate(options[NEWTON_PIPELINE], {"enum": ["mujoco", "newton"]}, NEWTON_PIPELINE)
        native = pipeline == "mujoco"
        if solver.setdefault("use_mujoco_contacts", native) != native:
            raise ValueError(f"{NEWTON_PIPELINE} conflicts with solver.use_mujoco_contacts")
        if not native and solver.get("nconmax") is not None:
            validate(solver["nconmax"], {"type": "integer", "minimum": 1}, "solver.nconmax")
    if NEWTON_CAPACITY in options:
        capacity = validate(options[NEWTON_CAPACITY], {"type": "integer", "minimum": 1}, NEWTON_CAPACITY)
        if solver.setdefault("nconmax", capacity) != capacity:
            raise ValueError(f"{NEWTON_CAPACITY} conflicts with solver.nconmax")
    return {**options, "solver": solver}


def rigid_contact_options(options, assets, *, dense_defaults=True):
    """Size the opt-in Newton pipeline per clone; retain existing MJWarp defaults."""
    solver = options.get("solver", {})
    native = solver.get("use_mujoco_contacts", True)
    auto_size = NEWTON_CAPACITY in options or (NEWTON_PIPELINE in options and not native)
    if not auto_size and (not native or not dense_defaults or len(assets) < 2):
        return options
    count = sum(len(link.collisions) for asset in assets.values() for link in asset.ir.links)
    if auto_size:
        # Newton produces candidates, not just force-bearing points. The room
        # sweep peaked at 1.63 per collider; two is headroom, not a bound.
        capacity = solver.get("nconmax")
        if capacity is None:
            capacity = max(1, (2 * count + 255) // 256) * 256
        # Four rows per pyramidal condim-3 contact plus Lab's default for
        # joints/limits. Preserve an explicit solver row budget.
        return {**options, "solver": {"njmax": 4 * capacity + 300, **solver, "nconmax": capacity}}
    if count < 128:
        return options
    # Single-point convex contacts can tip resting props. Multiple points
    # need more than the default 300 constraint rows in dense scenes. Avoid
    # changing the contact model behind an explicit memory budget.
    defaults = {"nconmax": 256, "njmax": 1024, "enable_multiccd": True}
    if solver.keys() & defaults.keys():
        return options
    return {**options, "solver": {**defaults, **solver}}


def configure(*, uses_kit, options=None, kit_pair_hint=None, ovphysx=False):
    if ovphysx:
        from isaaclab_ov.physics import OvPhysxCfg

        return _configure(OvPhysxCfg, (options or {}).get("ovphysx", {}), "ovphysx", "ovphysx")
    if uses_kit:
        from isaaclab_physx.physics import PhysxCfg

        from ._kit_capacity import PAIR_CAPACITY

        values = (options or {}).get("physx", {})
        cfg = PhysxCfg() if options is None else _configure(PhysxCfg, values, "isaaclab", "physx")
        if kit_pair_hint is not None and PAIR_CAPACITY not in values:
            cfg.gpu_found_lost_pairs_capacity = max(cfg.gpu_found_lost_pairs_capacity, kit_pair_hint)
        return cfg
    from isaaclab_newton.physics import MJWarpSolverCfg, NewtonCfg

    values = {"integrator": "implicitfast", **(options or {}).get("solver", {})}
    solver = MJWarpSolverCfg(**values) if options is None else _configure(MJWarpSolverCfg, values, "isaaclab-newton", "solver")
    return NewtonCfg(solver_cfg=solver)


def validate_newton_sensors(options, native_plan):
    if not options.get("solver", {}).get("disable_sensors"):
        return
    for element, _, role, _, _ in native_plan:
        if (role == "physics" and element.recordable and element.kind == "sensor"
                and element.data.get("type") in {"imu", "joint_wrench"}):
            raise ValueError(f"isaaclab-newton: solver.disable_sensors conflicts with native "
                             f"{element.data['type']} element {element.name!r}")


def _newton_report(world, solver, num_substeps):
    step = world.world_timestep / num_substeps
    if solver.enable_multiccd and step > .0025 and not world._warned_multiccd_step:
        logging.getLogger(__name__).warning(
            "isaaclab-newton: multiCCD is enabled at a %g ms solver step. We observed transient penetration up to "
            "about 6 mm in a 200-pose park-slot study at 5 ms. Use a solver step of "
            "2.5 ms or less (timestep / num_substeps).", 1000 * step)
        world._warned_multiccd_step = True
    assets = ((key, entry.ir) for key, entry in world._entries.items())
    explicit = world.options.get("solver", {}).get("nconmax") is not None
    source = "upstream" if solver.nconmax is None else "static"
    return {**friction_hold_options(assets), **lab.contact_limitations(),
            NEWTON_PIPELINE: "mujoco" if solver.use_mujoco_contacts else "newton",
            "newton_mjcf_limit_count": world._limit_count,
            NEWTON_CAPACITY: solver.nconmax,
            "newton_contact_capacity_source": "explicit" if explicit else source,
            "newton_contact_s0_peak": None,
            "newton_collision_s0_peak": None,
            "newton_constraint_s0_peak": None,
            "newton_contact_probe_seconds": 0.,
            "newton_contact_rebuilt": False,
            "newton_contact_rebuild_seconds": 0.,
            "newton_contact_first_step_peak": None,
            "newton_collision_first_step_peak": None,
            "newton_constraint_first_step_peak": None}


def bind_newton_capacity(world):
    """Record actual per-world allocation, including upstream sizing and minimums."""
    from unienv_sim.world.native_options import effective_native_options
    from ._identity import mjwarp_solver

    solver = mjwarp_solver(world, required=False)
    if solver is None:
        return None
    data = solver.mjw_data
    physics = effective_native_options(world)["physics"]
    publish(world, "physics", {**physics, NEWTON_CAPACITY: data.naconmax // data.nworld})
    return data


def first_step_peaks(data):
    """Read the last substep once. MJWarp's contact pool is shared across rows."""
    import torch
    import warp as wp

    count, total = torch.cat((wp.to_torch(data.nacon), wp.to_torch(data.ncollision))).tolist()
    # Only the batch-wide candidate count is exposed. Use MJWarp's ceil
    # conversion to the per-world capacity knob for the shared pool.
    collisions = (total + data.nworld - 1) // data.nworld
    constraints = wp.to_torch(data.nefc).max()
    if not count:
        return 0, collisions, int(constraints.item())
    # The native counter can exceed the buffer on overflow; slice only
    # the stored prefix and never count stale IDs from earlier substeps.
    rows = wp.to_torch(data.contact.worldid)[:count]
    contacts = torch.bincount(rows, minlength=data.nworld).max()
    contacts, constraints = torch.stack((contacts, constraints)).tolist()
    return contacts, collisions, constraints


def publish_newton_peaks(world, data):
    from unienv_sim.world.native_options import effective_native_options

    contacts, collisions, constraints = first_step_peaks(data)
    physics = effective_native_options(world)["physics"]
    publish(world, "physics", {**physics, "newton_contact_first_step_peak": contacts,
                               "newton_collision_first_step_peak": collisions,
                               "newton_constraint_first_step_peak": constraints})
    advice = []
    factor = 4 if physics["newton_contact_capacity_source"] == "explicit" else 2
    for knob, peak, capacity in ((NEWTON_CAPACITY, max(contacts, collisions), physics[NEWTON_CAPACITY]),
                                 ("solver.njmax", constraints, data.njmax)):
        if factor * peak > capacity:
            suggested = 1 << (4 * peak - 1).bit_length()
            advice.append(f"{knob}: {peak}/{capacity} used; consider {knob}={suggested}")
    if advice:
        logging.getLogger(__name__).warning("isaaclab-newton: first step used over %d%% of capacity: %s",
                                            100 // factor, "; ".join(advice))


def observe(world, cfg, *, kit_clone_resources=None):
    name = world.backend_name
    check_versions(get_backend(name))
    group = world.physics_options_group
    if world.uses_newton and world.scene.deformables:
        entries = getattr(cfg.solver_cfg, "entries", ())
        vbd = entries[1].solver_cfg if entries else cfg.solver_cfg
        settings = {"solver_family": "mjwarp+vbd_proxy" if entries else "vbd", "num_substeps": cfg.num_substeps,
                    "soft_contact_friction": cfg.soft_contact_cfg.soft_contact_mu,
                    "vbd": {"iterations": vbd.iterations,
                            "particle_enable_self_contact": vbd.particle_enable_self_contact}}
        if entries:
            _, groups = schema_fields(get_backend(name), "physics")
            rigid = entries[0].solver_cfg
            settings["solver"] = {k: getattr(rigid, k) for k in groups[group] if hasattr(rigid, k)}
            settings.update(_newton_report(world, rigid, cfg.num_substeps))
            if cfg.solver_cfg.proxies:
                settings["proxy"] = {"mode": cfg.solver_cfg.proxies[0].mode,
                                     "feedback": cfg.solver_cfg.proxies[0].proxy_relaxation}
        if "rod" in {d.representation for d in world.scene.deformables}:
            settings["cable_default_shape_friction"] = cfg.default_shape_cfg.mu
        publish(world, "physics", settings)
        return
    target = cfg.solver_cfg if world.uses_newton else cfg
    _, groups = schema_fields(get_backend(name), "physics")
    effective = {group: {k: getattr(target, k) for k in groups[group] if hasattr(target, k)}}
    if world.uses_newton:
        effective.update(_newton_report(world, target, cfg.num_substeps))
    else:
        effective["fixed_tendon_limit_stiffness"] = world._tendon_limit_stiffness
        effective[PHYSX_CONTACT_FLOOR] = world._convex_contact_floor
    if world.uses_ovphysx:
        effective[OVPHYSX_HOST_MATERIALS] = world._runtime_materials_on_cpu
    if kit_clone_resources is not None:
        effective["deformable_clone_resources"] = kit_clone_resources
    publish(world, "physics", effective)


def describe_native_options(name, describe_fields):
    """Introspect the installed runtime only when generating a schema snapshot."""
    if name == "isaaclab":
        from isaaclab_physx.physics import PhysxCfg as cls
        group, version_names = "physx", ["isaaclab", "isaacsim"]
    elif name == "ovphysx":
        from isaaclab_ov.physics import OvPhysxCfg as cls
        group, version_names = "ovphysx", ["isaaclab", "ovphysx"]
    else:
        from isaaclab_newton.physics import MJWarpSolverCfg as cls
        group, version_names = "solver", ["isaaclab", "newton"]
    fields = {}
    for key, row in describe_fields(cls, "Isaac Lab"):
        if key in {"class_type", "device", "solver_type"} and not (group == "physx" and key == "solver_type"):
            row["reserved"] = "Backend owns the simulator implementation and device."
        if group == "physx":
            if key == "solver_type":
                row["aliases"] = {"pgs": 0, "tgs": 1}
            if key == "enable_ccd":
                row["unsupported"] = "Isaac Lab disables PhysX CCD on CUDA; this plugin is GPU only."
            if key.endswith("_iteration_count"):
                row.update(minimum=0 if "velocity" in key else 1, maximum=255)
            if key == "gpu_found_lost_pairs_capacity":
                row["description"] += " For batched deformables, UniEnv derives a scene-dependent value unless explicitly supplied."
            if key.startswith("gpu_"):
                row["minimum"] = 1
        if group == "solver":
            if key == "integrator":
                row.update(enum=["euler", "rk4", "implicitfast"], default="implicitfast")
            if key == "solver":
                row["enum"] = ["cg", "newton"]
            if key == "cone":
                row["enum"] = ["pyramidal", "elliptic"]
            if key in {"njmax", "iterations", "ls_iterations", "ccd_iterations"}:
                row["minimum"] = 0
            if key == "update_data_interval":
                row.update(enum=[1], description="UniEnv requires per-step synchronization so indexed state writes "
                           "are visible to MuJoCo Warp on the next step.")
            if key == "disable_sensors":
                row["description"] = ("Whether to disable MuJoCo Warp internal sensor computation. "
                                      "Must be false for native IMU and joint wrench sensors, which require "
                                      "solver-computed acceleration and interaction wrench, respectively.")
            if key == "impratio":
                row["exclusiveMinimum"] = 0
            if key == "ls_parallel":
                row["unsupported"] = "Isaac Lab deprecates this field and ignores True."
            if key in {"use_mujoco_cpu", "default_actuator_gear", "actuator_gears", "save_to_mjcf"}:
                row["reserved"] = "Managed simulator device, actuator transmission or filesystem output."
        fields[key] = row
    sections = {"physics": {group: fields}}
    if name in {"isaaclab-newton", "ovphysx"}:
        sections["render"] = {"ovrtx": {"async_rendering": {
            "default": False, "type": "boolean", "needs_rebuild": True,
            "description": "Return the preceding capture (one frame of latency). Requires the legacy OVRTX scene path, not OVStage.",
        }}}
    return version_names, sections
