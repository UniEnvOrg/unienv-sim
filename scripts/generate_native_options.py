#!/usr/bin/env python3
"""Introspect a simulator in its own interpreter; emit its lightweight option schema."""
from __future__ import annotations

import argparse
import ast
import dataclasses
from importlib import metadata
import inspect
import json
from pathlib import Path
import sys
import textwrap
from types import UnionType
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from unienv_sim.world.native_options import json_value

ROOT = Path(__file__).resolve().parents[1]
# Legacy adapter controls are not simulator properties. Declare the existing
# names so misspelled flat keys also fail before importing a backend.
_ADAPTER_KEYS = {
    'mujoco': ('timestep', 'substeps', 'iterations', 'integrator', 'threads', 'cone', 'impratio', 'render_gpu'),
    'mjwarp': ('timestep', 'substeps', 'iterations', 'integrator', 'cone', 'impratio', 'defer_step_graph',
               'nconmax', 'nccdmax', 'njmax', 'njmax_nnz'),
    'mjx': ('timestep', 'substeps', 'iterations', 'ls_iterations', 'integrator', 'solver', 'cone', 'impratio',
            'compilation_cache_dir'),
    'genesis': ('timestep', 'substeps', 'nyx_spp', 'nyx_denoise', 'logging_level'),
    'isaaclab': ('timestep', 'env_spacing'), 'isaaclab-newton': ('timestep', 'env_spacing'),
}
GENESIS_GROUPS = {'sim': 'SimOptions', 'rigid': 'RigidOptions', 'mpm': 'MPMOptions', 'sph': 'SPHOptions',
                  'pbd': 'PBDOptions', 'fem': 'FEMOptions', 'coupler': 'LegacyCouplerOptions'}
MANAGED = {'dt': 'Derived from the scene control period and top-level timestep/substeps.',
           'timestep': 'Use the top-level backend timestep; it must divide the scene control period.',
           'gravity': 'Set PhysicsSpec.gravity instead; it is shared by all backends.',
           'substeps': 'Use the top-level backend substeps; core accounts for them in the control period.'}


def describe(value):
    data = json_value(value)
    kind = {bool: 'boolean', int: 'integer', float: 'number', str: 'string', list: 'array', dict: 'object'}.get(type(data))
    result = {'default': data}
    if kind:
        result['type'] = kind
    if kind == 'array':
        result.update(minItems=len(data), maxItems=len(data), items={'type': 'number'})
    if data is None:
        result['nullable'] = True
    return result


def mj_options(name):
    from unienv_sim_mujoco.model import mj
    from unienv_sim_mujoco.options import ENUMS as MUJOCO_ENUMS
    from unienv_sim_mujoco.options import enum_values

    native, version_names = None, ['mujoco']
    if name == 'mjwarp':
        import mujoco_warp as native
        version_names.append('mujoco-warp')
    elif name == 'mjx':
        from mujoco import mjx as native
        version_names.append('mujoco-mjx')
    o = mj.MjSpec().option
    rules = {}
    supported = set(getattr(native.Option, '__annotations__', {})) if native else set()
    if name == 'mjwarp':
        # These two are consumed while translating the MuJoCo model, not stored verbatim.
        supported |= {'impratio', 'jacobian'}
    for field in sorted(k for k in dir(o) if not k.startswith('_')):
        value = getattr(o, field)
        row = describe(value)
        if field in MUJOCO_ENUMS:
            _, _, implementation = MUJOCO_ENUMS[field]
            native_enum = getattr(native, implementation, None) if native else None
            allowed = {int(v) for v in native_enum.__members__.values()} if native_enum else None
            choices = {k: v for k, v in enum_values(mj, field).items() if allowed is None or v in allowed}
            if field.endswith('flags'):
                row = {'type': 'array', 'items': {'type': 'string', 'enum': list(choices)}, 'uniqueItems': True,
                       'default': [k for k, v in choices.items() if int(value) & v]}
            else:
                row = {'type': 'string', 'enum': list(choices),
                       'default': next((k for k, v in choices.items() if v == int(value)), None)}
        if field.endswith(('iterations', 'tolerance')) or field in {'sdf_initpoints', 'density', 'viscosity'}:
            row['minimum'] = 1 if field == 'iterations' else 0
        if field == 'impratio':
            row['exclusiveMinimum'] = 0
        if name == 'mjwarp' and field == 'tolerance':
            row.update(minimum=1e-6, default=1e-6)
        if field in MANAGED:
            row['reserved'] = MANAGED[field]
        elif native and field not in supported:
            row['unsupported'] = f'{name} does not consume this mjOption field.'
        if field == 'integrator':
            row['default'] = 'implicitfast'
        doc = inspect.getdoc(getattr(type(o), field))
        row['description'] = doc or f'MuJoCo mjOption.{field}; see the MuJoCo XML option reference.'
        if name == 'mjwarp' and field == 'tolerance':
            row['description'] += ' The float32 translator clamps solver tolerance to at least 1e-6.'
        rules[field] = row
    return version_names, {'physics': {'option': rules}}


def _expand(rule, definitions):
    if '$ref' in rule:
        return _expand(definitions[rule['$ref'].rsplit('/', 1)[1]], definitions)
    keys = {'type', 'enum', 'default', 'description', 'minimum', 'maximum', 'exclusiveMinimum', 'exclusiveMaximum',
            'minItems', 'maxItems', 'uniqueItems', 'additionalProperties', 'items', 'anyOf', 'const', 'prefixItems'}
    out = {k: _expand(v, definitions) if isinstance(v, dict) else
           [_expand(x, definitions) if isinstance(x, dict) else x for x in v] if isinstance(v, list) else v
           for k, v in rule.items() if k in keys}
    if 'const' in out:
        out['enum'] = [out.pop('const')]
    if out.pop('type', None) == 'null':
        out['enum'] = [None]
    elif 'type' in rule:
        out['type'] = rule['type']
    if 'prefixItems' in out:
        items = out.pop('prefixItems')
        if items and all(item == items[0] for item in items):
            out['items'] = items[0]
    return out


def _docs(cls):
    fields = {}
    for parent in reversed(cls.__mro__):
        try:
            body = ast.parse(textwrap.dedent(inspect.getsource(parent))).body[0].body
        except (OSError, TypeError, AttributeError):
            continue
        for node, next_node in zip(body, body[1:]):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and isinstance(next_node, ast.Expr):
                if isinstance(next_node.value, ast.Constant) and isinstance(next_node.value.value, str):
                    fields[node.target.id] = inspect.cleandoc(next_node.value.value)
    return fields


def genesis_options():
    from genesis import options

    groups = {}
    for group, name in GENESIS_GROUPS.items():
        cls = getattr(options, name)
        schema = cls.model_json_schema()
        fields, docs = {}, _docs(cls)
        defaults = cls().model_dump(mode='json')
        for k, rule in schema['properties'].items():
            if k not in cls.model_fields:
                continue
            row = _expand(rule, schema.get('$defs', {}))
            row.update(default=defaults.get(k), description=row.get('description') or docs.get(k, f'Genesis {name}.{k}.'))
            if k in MANAGED:
                row['reserved'] = MANAGED[k]
            elif (group, k) in {('rigid', 'batch_links_info'), ('rigid', 'batch_dofs_info'), ('fem', 'enable_vertex_constraints')}:
                row['reserved'] = 'Core derives this from batching, overrides or attachment requirements.'
            fields[k] = row
        groups[group] = fields
    return ['genesis-world'], {'physics': groups}


def typed(annotation):
    origin, args = get_origin(annotation), get_args(annotation)
    if annotation in (int, float, str, bool):
        return {'type': {int:'integer',float:'number',str:'string',bool:'boolean'}[annotation]}
    if annotation is type(None):
        return {'enum': [None]}
    if origin in (Union, UnionType):
        return {'anyOf': [typed(arg) for arg in args]}
    if origin is Literal:
        return {'enum': list(args)}
    if origin is Annotated:
        return typed(args[0])
    if origin is dict and args and args[0] is str:
        return {'type': 'object', 'additionalProperties': typed(args[1])}
    if origin in (list, tuple) and args:
        return {'type': 'array', 'items': typed(args[0])}
    return {'unsupported': 'This native field is not a portable scalar or container.'}


def isaac_options(name):
    if name == 'isaaclab':
        from isaaclab_physx.physics import PhysxCfg as cls
        group, version_names = 'physx', ['isaaclab', 'isaacsim']
    else:
        from isaaclab_newton.physics import MJWarpSolverCfg as cls
        group, version_names = 'solver', ['isaaclab', 'newton']
    config = cls()
    hints = {}
    for base in reversed(cls.__mro__):
        for key, annotation in inspect.get_annotations(base).items():
            try:
                hints[key] = eval(annotation, vars(sys.modules[base.__module__])) if isinstance(annotation, str) else annotation
            except NameError:  # Native handles imported only under TYPE_CHECKING.
                hints[key] = Any
    fields, docs = {}, _docs(cls)
    for f in dataclasses.fields(config):
        key = f.name
        row = typed(hints.get(key, Any))
        row.update(default=json_value(getattr(config, key)), description=docs.get(key, f'Isaac Lab {cls.__name__}.{key}.'))
        if key in {'class_type', 'device', 'solver_type'} and not (group == 'physx' and key == 'solver_type'):
            row['reserved'] = 'Backend owns the simulator implementation and device.'
        if group == 'physx':
            if key == 'solver_type':
                row['aliases'] = {'pgs': 0, 'tgs': 1}
            if key == 'enable_ccd':
                row['unsupported'] = 'Isaac Lab disables PhysX CCD on CUDA; this plugin is GPU only.'
            if key.endswith('_iteration_count'):
                row.update(minimum=0 if 'velocity' in key else 1, maximum=255)
            if key.startswith('gpu_'):
                row['minimum'] = 1
        if group == 'solver':
            if key == 'integrator':
                row.update(enum=['euler', 'rk4', 'implicitfast'], default='implicitfast')
            if key == 'solver':
                row['enum'] = ['cg', 'newton']
            if key == 'cone':
                row['enum'] = ['pyramidal', 'elliptic']
            if key in {'njmax', 'iterations', 'ls_iterations', 'ccd_iterations'}:
                row['minimum'] = 0
            if key == 'update_data_interval':
                row.update(enum=[1], description='UniEnv requires per-step synchronization so indexed state writes '
                           'are visible to MuJoCo Warp on the next step.')
            if key == 'disable_sensors':
                row['description'] = ('Whether to disable MuJoCo Warp internal sensor computation. '
                                      'Must be false for native IMU and joint wrench sensors, which require '
                                      'solver-computed acceleration and interaction wrench, respectively.')
            if key == 'impratio':
                row['exclusiveMinimum'] = 0
            if key == 'ls_parallel':
                row['unsupported'] = 'Isaac Lab deprecates this field and ignores True.'
            if key in {'use_mujoco_cpu', 'default_actuator_gear', 'actuator_gears', 'save_to_mjcf'}:
                row['reserved'] = 'Managed simulator device, actuator transmission or filesystem output.'
        fields[key] = row
    return version_names, {'physics': {group: fields}}


def blender_options():
    import bpy

    scene = bpy.context.scene
    groups = {}
    for group, obj in (('cycles', scene.cycles), ('eevee', scene.eevee), ('view', scene.view_settings)):
        fields = {}
        for prop in obj.bl_rna.properties:
            k = prop.identifier
            if k == 'rna_type':
                continue
            row = {'description': prop.description or prop.name}
            scalar = {'BOOLEAN': 'boolean', 'INT': 'integer', 'FLOAT': 'number', 'STRING': 'string', 'ENUM': 'string'}.get(prop.type)
            if prop.is_readonly or scalar is None:
                row['unsupported'] = 'Read-only or nested RNA; there is no scalar setting on this option object.'
            else:
                value = getattr(obj, k)
                arr = getattr(prop, 'is_array', False)
                row.update(type='array' if arr else scalar, default=json_value(list(value) if arr else value))
                check = row
                if arr:
                    row.update(minItems=len(value), maxItems=len(value), items={'type': scalar})
                    check = row['items']
                if prop.type in ('INT', 'FLOAT'):
                    check.update(minimum=prop.hard_min, maximum=prop.hard_max)
                if prop.type == 'ENUM':
                    items = [v.identifier for v in prop.enum_items if v.identifier]
                    if items and value in items:
                        row['enum'] = items
            if group == 'cycles' and k == 'device':
                row['reserved'] = 'Select the rendering hardware with make_world(render_options=...).'
            fields[k] = row
        groups[group] = fields
    return ['bpy'], {'render': groups}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', choices=('mujoco', 'mjwarp', 'mjx', 'genesis', 'isaaclab', 'isaaclab-newton', 'blender'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    name = args.backend
    if name.startswith('isaaclab'):
        versions, roles = isaac_options(name)
    elif name == 'genesis':
        versions, roles = genesis_options()
    elif name == 'blender':
        versions, roles = blender_options()
    else:
        versions, roles = mj_options(name)
    for groups in roles.values():
        for fields in groups.values():
            for row in fields.values():
                row['needs_rebuild'] = True
    package = name.removesuffix('-newton')
    path = args.output or ROOT / f'packages/unienv-sim-{package}/src/unienv_sim_{package}/native_options_{name}.json'
    schema = {'schema_version': 1, 'backend': name, 'versions': {v: metadata.version(v) for v in versions}, **roles}
    if 'physics' in roles:
        schema['physics_adapter_keys'] = sorted(_ADAPTER_KEYS[name])
    path.write_text(json.dumps(schema, indent=2, allow_nan=False, sort_keys=True) + '\n', encoding='utf-8')
    print(f'{name}: {sum(len(f) for gs in roles.values() for f in gs.values())} fields, {path.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
