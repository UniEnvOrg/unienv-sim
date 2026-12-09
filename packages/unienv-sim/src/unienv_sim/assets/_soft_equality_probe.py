"""Independent, native MJCF reference for the one-step equality probe."""

from copy import copy
from dataclasses import replace

import numpy as np

from ._probe_configurations import ProbeUnavailable, active_pairs
from ._resources import native_source_hashes, resource_files
from .overrides import AssetOverrides
from ..state.fields import ROOT_POSE

MODE = 'canonical_mjcf_soft_equality'
_FIELDS = ('eq_type', 'eq_obj1id', 'eq_obj2id', 'eq_objtype', 'eq_active0', 'eq_data', 'eq_solref', 'eq_solimp')


def _declares_tuning(asset):
    if asset.composition is not None:
        return any(_declares_tuning(part) for part in asset.composition.parts.values())
    if asset.ir.provenance is None or asset.ir.provenance.source_format != 'mjcf':
        return False
    if any(c.solver_parameters is not None for c in (*asset.ir.loop_closures, *asset.ir.couplings)):
        return True
    # The IR elides the native defaults, even when explicitly spelled. Match
    # only the actual imported constraints to their XML declarations/classes.
    if asset._canonical_path is None:
        return False
    from .importers.primitives import read_xml

    declared, parents, nodes = set(), {}, {}
    def tuned(row):
        return bool(row.attrib.keys() & {'solref', 'solimp'})

    for path in resource_files(asset._canonical_path).values():
        if path.suffix.lower() not in {'.xml', '.mjcf'}:
            continue
        root, locations = read_xml(path)
        for group in root.iter('equality'):
            for row in group:
                nodes[str(path), locations[row].line, locations[row].column] = row
        for default in root.iter('default'):
            name = default.get('class', 'main')
            if any(tuned(row) for row in default.findall('equality')):
                declared.add(name)
            parents.update((child.get('class'), name) for child in default.findall('default') if child.get('class'))
    for constraint in (*asset.ir.loop_closures, *asset.ir.couplings):
        loc = constraint.source
        row = nodes.get((loc.file, loc.line, loc.column)) if loc else None
        if row is None:
            continue
        name = row.get('class', 'main')
        if tuned(row) or 'main' in declared:
            return True
        while name is not None:
            if name in declared:
                return True
            name = parents.get(name)
    return False


def _pin(asset, realized, prefix, inputs):
    """Strip noncanonical sources. Compare to the actual selected input tree first."""
    from .asset import Asset

    if asset.overrides != AssetOverrides():
        raise ProbeUnavailable('soft equality reference does not apply asset overrides')
    if (recipe := asset.composition) is not None:
        if realized.composition is None or realized.composition.realization != 'verbatim':
            raise ProbeUnavailable('loaded composition does not use the canonical native part tree')
        children = {name: _pin(part, realized.composition.parts[name], (*prefix, name), inputs)
                    for name, part in recipe.parts.items()}
        return Asset.compose(replace(recipe, sources={}, parts=children), name=asset.name)
    path = asset._canonical_path
    if path is None or asset.ir.provenance is None or asset.ir.provenance.source_format != 'mjcf':
        raise ProbeUnavailable('canonical component has no native MJCF file')
    if realized.input_path != path or not realized.native or realized.body_map or realized.joint_map:
        raise ProbeUnavailable('loaded MJCF source or aliases differ from the pinned canonical source')
    files = native_source_hashes(path)
    if files[path.name] != asset.ir.provenance.source_hash:
        raise ProbeUnavailable('canonical MJCF bytes changed after import')
    inputs.append({'part': list(prefix), 'files': files})
    # Clone the checked canonical leaf, preserving manifest frames and recipes.
    # This handle cannot pick another backend alternative or need an IR export.
    leaf = copy(asset)
    leaf._canonical, leaf._canonical_option = '*', None
    leaf._sources = {'*': path}
    leaf._imports = {'*': asset._alternative_imports[path]}
    leaf._strict_sources, leaf._reports, leaf._alternative_checks = {}, {}, {}
    return leaf


def _guard_verbatim(handle):
    if (composition := handle.composition) is not None:
        if composition.realization != 'verbatim':
            raise ProbeUnavailable('canonical recipe cannot attach its pinned native MJCF parts')
        for part in composition.parts.values():
            _guard_verbatim(part)
    elif (handle.file('mjcf') != handle._asset._canonical_path or not handle.native):
        raise ProbeUnavailable('canonical reference is not a native MJCF file')


def _signature(model, fields, mj):
    # A scene wrapper/part prefix is identical in the two isolated builds.
    return {(mj.mj_id2name(model, mj.mjtObj.mjOBJ_EQUALITY, i) or f'#{i}'):
            {field: values[i].tolist() for field, values in fields.items()} for i in range(model.neq)}


def _validate_native(model, adapter, entity, mj):
    """Check compiled constraint identity and tuning, including terms one step may not excite."""
    got = adapter.native_binding(entity).model
    native = {field: getattr(got, field) for field in _FIELDS}
    expected = {field: getattr(model, field) for field in _FIELDS}
    if adapter.backend_name == 'mjwarp':
        runtime, _ = adapter.native
        for field in _FIELDS:
            value = getattr(runtime, field).numpy()
            native[field] = value[0] if value.ndim > native[field].ndim else value
    a, b = _signature(model, expected, mj), _signature(got, native, mj)
    changed = sorted(name for name in a.keys() | b.keys() if name not in a or name not in b or any(
        not np.allclose(a[name][field], b[name][field], rtol=1e-6 if field.startswith(('eq_sol', 'eq_data')) else 0., atol=0.)
        for field in _FIELDS))
    return a, b, changed


class SoftEqualityReference:
    def __init__(self, asset, world, adapter, entity, root):
        import mujoco as mj
        from unienv_sim_mujoco.model import Part, attach_physics
        from unienv_sim_mujoco.options import apply_physics_options, new_spec, physics_options
        from unienv_sim_mujoco.spec import BACKEND

        self.mj = mj
        inputs = []
        pinned = _pin(asset, world.physics_assets[entity], (), inputs)
        handle = pinned.handle('mujoco', 'physics')
        _guard_verbatim(handle)
        # Only compare equivalent MuJoCo scene settings, not the loaded model's
        # snapshot. The probe builds one isolated fixed robot at a 2 ms step.
        scene = adapter.scene
        options = adapter.options
        dt, substeps, parsed = physics_options(scene, options, BACKEND)
        if not np.isclose(dt, .002) or substeps != 1 or not np.isclose(adapter.world_timestep, dt):
            raise ProbeUnavailable('soft equality reference requires the same single 2 ms step')
        parent = new_spec()
        apply_physics_options(parent.option, scene, dt, parsed, options.get('option', {}), 'mujoco')
        loaded_opt = adapter.native_binding(entity).model.opt
        comparable = ('timestep', 'integrator', 'gravity', 'solver', 'iterations', 'ls_iterations', 'cone',
                      'jacobian', 'impratio', 'disableflags', 'enableflags', 'noslip_iterations',
                      'tolerance', 'ls_tolerance', 'noslip_tolerance', 'wind', 'viscosity', 'density')
        # MJWarp maps auto's dense/sparse choice independently; both solve the
        # same equations. Verify the scene options on the common compiled spec.
        if any(not np.array_equal(getattr(loaded_opt, key), getattr(parent.option, key)) for key in comparable):
            raise ProbeUnavailable('loaded MuJoCo scene options differ from the reference probe options')
        if int(parent.option.disableflags) & int(mj.mjtDisableBit.mjDSBL_EQUALITY):
            raise ProbeUnavailable('scene disables native equalities')
        loaded_part = adapter._parts[entity]
        if not loaded_part.fixed or loaded_part.scale != 1.:
            raise ProbeUnavailable('soft equality reference requires a fixed, unscaled probe')
        part = Part(entity, entity, handle.ir, loaded_part.prefix, loaded_part.wrapper, fixed=True)
        path = None if handle.composition is not None else handle.file('mjcf')
        attach_physics(parent, path, part, root[0], handle, backend='mujoco')
        self.model = parent.compile()
        part.bind(self.model)
        self.part = part
        self.data = mj.MjData(self.model)
        self.evidence = {'mode': MODE, 'mujoco_version': mj.__version__, 'timestep_s': dt,
                         'integrator': mj.mjtIntegrator(int(parent.option.integrator)).name,
                         'scene_options': {k: np.asarray(getattr(parent.option, k)).tolist() for k in comparable},
                         'canonical_sources': inputs, 'joint_order': [j.name for j in handle.ir.movable_joints]}
        self.expected_constraints, self.native_constraints, self.changed = _validate_native(self.model, adapter, entity, mj)
        self.evidence['canonical_equalities'] = self.expected_constraints

    def step(self, q, targets):
        mj, model, data, part = self.mj, self.model, self.data, self.part
        mj.mj_resetData(model, data)
        data.qpos[part.q] = np.asarray(q, dtype=np.float32)[0]
        ids, scales = zip(*part.control)
        data.ctrl[list(ids)] = np.asarray(targets, dtype=np.float32) * np.asarray(scales)
        mj.mj_fwdPosition(model, data)
        if active_pairs(data):
            raise ProbeUnavailable('canonical soft equality reference has contact at the probe pose')
        mj.mj_step(model, data)
        if active_pairs(data):
            raise ProbeUnavailable('canonical soft equality reference makes contact on the probe step')
        return data.qvel[part.v].copy()


def reference(a, asset, world, adapter, entity, initial):
    """Decide the oracle before stepping; never use native reference for a variant."""
    record = a.evidence['transient_oracle'] = {'mode': 'hard_tangent'}
    if not (asset.ir.loop_closures or asset.ir.couplings) or not _declares_tuning(asset):
        return None
    if adapter.backend_name not in {'mujoco', 'mjwarp'}:
        record['reason'] = 'no matched canonical native reference for this backend/source'
        return None
    try:
        oracle = SoftEqualityReference(asset, world, adapter, entity, initial[ROOT_POSE])
    except ProbeUnavailable as exc:
        record['reason'] = str(exc)
        a.item('equality_parameters', entity, 'unavailable', detail=str(exc))
        return None
    a.evidence['transient_oracle'] = oracle.evidence
    a.item('equality_parameters', entity, 'failed' if oracle.changed else 'passed',
           expected=oracle.expected_constraints, actual=oracle.native_constraints,
           detail='native equality topology or tuning differs from canonical: ' + ', '.join(oracle.changed)
           if oracle.changed else 'native equality topology and tuning match canonical')
    return oracle
