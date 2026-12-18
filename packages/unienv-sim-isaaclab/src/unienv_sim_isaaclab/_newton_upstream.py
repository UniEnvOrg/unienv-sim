"""Isaac Lab/Newton solver extension points for checkpoints and loaded G7."""
from importlib.metadata import version

import warp as wp


def _graft_usd(handle, retained):
    """Inspect the stage retained from spawn, not a new export of the requested recipe."""
    from hashlib import sha256
    from pathlib import Path

    from pxr import Sdf, Tf
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import SourceChanged
    from unienv_sim.assets.ir import file_hash

    if retained is None:
        raise ProbeUnavailable('Newton graft has no retained USD stage')
    (source, stage, _), root_pin = retained
    root, session = stage.GetRootLayer(), stage.GetSessionLayer()
    if root.identifier != source or not session.empty:
        raise ProbeUnavailable('Newton graft needs an unmodified USD source and empty session')
    exports = handle.composition.parts if root.anonymous else {'': handle}
    paths = {}
    for name, part in exports.items():
        selection = part.provenance
        if not selection or not selection.resolved_path:
            raise ProbeUnavailable('Newton graft USD export has no source path')
        paths[name] = str(selection.resolved_path.resolve())
    layers = set(stage.GetUsedLayers()) - {session}
    if root.anonymous:
        if not root_pin:
            raise ProbeUnavailable('Newton graft has no checked anonymous layer pin')
        if sha256(root.ExportToString().encode()).hexdigest() != root_pin:
            raise SourceChanged('Newton graft anonymous USD opinions changed after realization')
        layers.discard(root)
    if {layer.realPath for layer in layers} != set(paths.values()):
        raise ProbeUnavailable('Newton graft uses additional or different USD layers')
    digests = {}
    for layer in layers:
        path = layer.realPath
        try:
            digests[path] = file_hash(Path(path))
            disk = Sdf.Layer.OpenAsAnonymous(path)  # bypass the USD layer registry
        except (FileNotFoundError, Tf.ErrorException) as exc:
            raise SourceChanged('loaded Newton graft USD layer missing or unreadable') from exc
        if layer.dirty or not disk or disk.ExportToString() != layer.ExportToString():
            raise SourceChanged('loaded Newton graft USD layer differs from disk')
    return {'files': {name: digests[path] for name, path in paths.items()},
            'anonymous_root_sha256': root_pin}


def loaded_soft_equalities(world, entity):
    """Read the actual SolverMuJoCo options and equality rows for isolated G7."""
    from dataclasses import fields

    import mujoco as mj
    from newton.solvers import SolverMuJoCo
    from unienv_sim.assets._loaded_model import array, realization_evidence
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import (
        SourceChanged,
        _FIELDS,
        _signature,
        allows_signature_fallback,
        checked_referenced_usd,
        needs_graft_proof,
    )

    sim = world.native
    # _solver is part of NewtonManager's subclass contract (see below).
    solver = getattr(sim.physics_manager, '_solver', None)
    family = type(solver).__name__
    if not isinstance(solver, SolverMuJoCo):
        return {'solver': family}
    if sim.cfg.physics.num_substeps != 1 or world.batch_size != 1 or solver.use_mujoco_cpu:
        raise ProbeUnavailable('Newton native reference needs one SolverMuJoCo Warp substep in one environment')
    host, model, data = solver.mj_model, solver.mjw_model, solver.mjw_data
    native = {}
    for key in _FIELDS:
        value = array(getattr(model, key))
        native[key] = value[0] if value.ndim > getattr(host, key).ndim else value
    native['eq_active'] = array(data.eq_active)[0]
    bind = world._rigids[entity]
    index = bind.index
    names = {int(mj.mjtObj.mjOBJ_BODY): {bind.native.body_names[i]: name
                                       for i, name in zip(index.native_body_ids, index.body_names)},
             int(mj.mjtObj.mjOBJ_JOINT): {bind.native.joint_names[i]: name
                                        for i, name in zip(index.native_joint_ids, index.joint_names)}}
    equalities = _signature(host, native, mj)
    for row in equalities.values():
        kind = int(mj.mjtObj.mjOBJ_JOINT) if row['eq_type'] == int(mj.mjtEq.mjEQ_JOINT) else row['eq_objtype']
        for i, obj in enumerate(row['objects']):
            if obj is None:
                continue
            matches = [canonical for label, canonical in names.get(kind, {}).items() if obj.endswith('_' + label)]
            if len(matches) != 1:
                raise ProbeUnavailable(f'cannot map Newton equality object unambiguously: {obj}')
            row['objects'][i] = matches[0]
    # Newton's compiled MuJoCo template does not expose some used options;
    # read the corresponding Warp Option fields from the actual solver.
    options = {}
    for field in fields(model.opt):
        key = field.name
        value = getattr(model.opt, key)
        options[key] = array(value)[0].tolist() if hasattr(value, 'numpy') else array(value).tolist()
    handle = world.physics_assets[entity]
    realization = realization_evidence(handle)
    packet = {'solver': family, 'mujoco_version': mj.__version__, 'scene_options': options,
              'fixed': bind.fixed, 'scale': world.built_asset_scales.get(entity, 1.), 'equalities': equalities,
              'realization': realization, 'checked_referenced_usd': checked_referenced_usd(handle, realization)}
    if not sim.get_physics_step_count():
        # SolverMuJoCo.step fills mjw_model.opt.timestep from this public
        # manager clock only on integration, after the equality probe starts.
        packet['initial_solver_dt'] = sim.physics_manager.get_solver_dt()
    if handle.composition and not handle.supplied and needs_graft_proof(handle._asset):
        try:
            packet['graft_usd'] = _graft_usd(handle, world._composed_usd.get(id(handle)))
        except SourceChanged:
            raise
        except ProbeUnavailable:
            if not packet['checked_referenced_usd'] or not allows_signature_fallback(handle._asset):
                raise
    return packet


def checkpoint_solver_arrays(manager, rows):
    """Persistent MJWarp arrays for the verified rigid, per-step sync path."""
    if tuple(version(package) for package in ("isaaclab", "newton", "mujoco-warp")) not in (
        ("3.0.0", "1.6.1", "3.12.0"), ("3.1.0", "1.9.0", "4.1.0"),
    ):
        return {}
    from newton.solvers import SolverMuJoCo

    # NewtonManager documents _solver as its subclass contract in _build_solver
    # and initialize_solver. SolverMuJoCo exposes mjw_data; do not traverse its
    # private collision pipeline or try to pack shared ragged contact storage.
    solver = getattr(manager, "_solver", None)
    if (not isinstance(solver, SolverMuJoCo) or solver.use_mujoco_cpu
            or solver.enable_sleeping or solver.update_data_interval != 1):
        return {}
    data = solver.mjw_data
    if data is None or data.nworld != rows:
        return {}
    result = {}
    # qpos/qvel are overwritten from Newton State each substep. ctrl and
    # applied forces are refreshed from State and Control by SolverMuJoCo.
    for name in ("qacc_warmstart", "time", "act", "history", "eq_active", "mocap_pos", "mocap_quat", "userdata"):
        array = getattr(data, name, None)
        if array is not None and array.size:
            if array.shape[0] != rows:
                return {}
            result[name] = wp.to_torch(array)
    return result if "qacc_warmstart" in result else {}
