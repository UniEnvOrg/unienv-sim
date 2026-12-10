"""Versioned receipt for a loaded OVRTX still; usable without a simulator or USD."""
import re
from pathlib import PurePosixPath

ROUTE = 'isaaclab-newton.ovrtx'
PHYSICS = 'isaaclab-newton'
METHOD = 'native_usd_mesh_alignment'
IMPLEMENTATION = 1
STILL_EPOCH = 5  # Unaffected stills remain epoch 3; motion remains epoch 4.
IDENTITY = {'method': METHOD, 'implementation': IMPLEMENTATION}
_SOURCE = {'source', 'link', 'source_body', 'source_mesh', 'source_to_link_row_major', 'dependencies', 'binding_graph_sha256'}
_LOADED = {'rigid_prim', 'visual_prim'}
_HASH = re.compile(r'[0-9a-f]{64}')
_PRIM = re.compile(r'(?:/[A-Za-z_][A-Za-z_0-9]*)+')


def expected(asset):
    """Independently prove the source and a reference composition, using only CPU OpenUSD."""
    if asset is None or not hasattr(asset, 'handle'):
        return None
    handle = asset.handle(PHYSICS, 'render', variant='ovrtx')
    if handle.canonical_rebased_usd() is None:
        return None
    from ._native_visual import native_visual

    plan = native_visual(handle)
    return plan.proof if plan is not None else None


def _path(value):
    return (isinstance(value, str) and bool(value) and ':' not in value and '\\' not in value
            and not PurePosixPath(value).is_absolute() and '..' not in PurePosixPath(value).parts
            and value == PurePosixPath(value).as_posix() and value != '.')


def _hex(value):
    return isinstance(value, str) and _HASH.fullmatch(value) is not None


def _prim(value):
    return isinstance(value, str) and _PRIM.fullmatch(value) is not None


def validate(info, key, *, source=None, hashes=None):
    """Check the loaded-stage witness, optionally against the independently proven source.

    Source-less callers can recognise the method and exact digest but cannot certify a
    loaded stage; release callers supply the independent predicate for epoch 5.
    """
    import numpy as np

    if (info.get('content_hash') != key or info.get('renderer') != ROUTE or info.get('physics') != PHYSICS
            or info.get('render_mode') != 'loaded' or info.get('physics_realized') is not True
            or info.get('render_api') != 'ovrtx' or type(info.get('frames')) is not int or info['frames'] != 1
            or info.get('motion_version') != 1 or info.get('render_epoch') != STILL_EPOCH
            or 'loaded_route_refusal' in info):
        raise ValueError('Native aligned OVRTX requires one current-epoch still with loaded Newton physics')
    proof = info.get('render_realization')
    if (not isinstance(proof, dict) or set(proof) != IDENTITY.keys() | _SOURCE | _LOADED
            or any(proof.get(k) != v for k, v in IDENTITY.items()) or type(proof['implementation']) is not int):
        raise ValueError('Invalid OVRTX visual realization method/version')
    body, mesh, rigid, visual = (proof[k] for k in ('source_body', 'source_mesh', 'rigid_prim', 'visual_prim'))
    if (not all(map(_prim, (body, mesh, rigid, visual))) or mesh.rsplit('/', 1)[0] != body
            or not rigid.startswith('/World/envs/env_0/') or visual != rigid + '/NativeVisualAlignment/Visual_0'
            or not isinstance(proof['link'], str) or not proof['link'] or not _hex(proof['binding_graph_sha256'])):
        raise ValueError('Invalid OVRTX visual ownership witness')
    deps = proof['dependencies']
    if (not isinstance(deps, dict) or not _path(proof['source']) or proof['source'] not in deps
            or any(not _path(k) or not _hex(v) or (hashes is not None and hashes.get(k) != v) for k, v in deps.items())):
        raise ValueError('Unpinned OVRTX visual dependencies')
    m = proof['source_to_link_row_major']
    if (not isinstance(m, list) or len(m) != 4 or any(not isinstance(row, list) or len(row) != 4
                                                      or any(type(x) not in (float, int) for x in row) for row in m)):
        raise ValueError('Invalid OVRTX source-to-link matrix')
    m = np.asarray(m, dtype=float)
    r = m[:3, :3]
    if (not np.isfinite(m).all() or not np.array_equal(m[:, 3], [0., 0., 0., 1.])
            or not np.allclose(r.T @ r, np.eye(3), rtol=0., atol=1e-10)
            or np.linalg.det(r) <= 0 or np.array_equal(m, np.eye(4))):
        raise ValueError('Invalid OVRTX source-to-link matrix')
    if source is not None:
        from .exporters.primitives import usd_identifier

        owner = '/World/envs/env_0/Entity0/Asset/Asset/L0_' + usd_identifier(source['link'])
        if rigid != owner or {k: v for k, v in proof.items() if k not in _LOADED} != source:
            raise ValueError('Loaded OVRTX visual realization does not match the exact source predicate')
    return proof
