"""Identity of the resolved collision models used by park search."""

from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from unienv_sim.assets._resources import replace_ir
from unienv_sim_assets import PackageNotFound, resolve
from unienv_sim_assets.ref import Version, parse_ref
from unienv_sim_collection import embodiments

from ._keep_out import PartKeepOut
from ._station_model import ARMS, package, station_geometry
from .catalog import canonical


# Bump when the optimisation or acceptance rules change, not for part releases.
REVISION = 'v3'


def _digest(data):
    return sha256(canonical(data).encode()).hexdigest()


def _pin(ref):
    """Exact published selectors are immutable. Resolve ranges and mutable local roots."""
    parsed = parse_ref(ref)
    if not parsed.local and parsed.spec:
        try:
            Version.parse(parsed.spec.removeprefix('='))
        except ValueError:
            pass
        else:
            return ref
    try:
        selected = resolve(ref, offline=True)
    except PackageNotFound:
        selected = package(ref)
    return selected.ref, selected.digest


def _alias_key(family, spec, tools):
    name = ARMS[family].split('@')[0]
    profile = embodiments.ARMS[name]
    seats = []
    for hand, ref in tools.items():
        seat = embodiments.ARM_EEF_SEATS.get((name, hand), embodiments.EEF_SEATS[hand])
        seats.append((_pin(ref), asdict(seat), embodiments.A50_ADAPTERS.get(hand)))
    adapter = _pin(profile.a50_adapter) if tools and profile.a50_adapter else None
    parts = [_pin(v.ref) for v in spec.keep_out if isinstance(v, PartKeepOut)]
    return _digest((REVISION, _pin('robots/parts/arms/' + ARMS[family]), station_geometry(family),
                    profile.flange, profile.flange_excludes, profile.flange_excludes_below,
                    adapter, seats, parts, spec._digest()))


def alias_path(root, family, spec, tools):
    try:
        key = _alias_key(family, spec, tools)
    except (FileNotFoundError, PermissionError):
        return None  # Missing optional package: let the original search handle it.
    return root / 'aliases' / (key + '.json')


def follow(alias, records, name):
    if alias is None or not alias.exists():
        return None
    physics = json.loads(alias.read_text())['physics']
    if not isinstance(physics, str) or not re.fullmatch('[a-f0-9]{64}', physics):
        raise ValueError(f'Invalid workstation alias: {alias}')
    path = records / physics / name
    return path if path.exists() else None


def physics_digest(asset):
    """Use Core's typed, resource-aware IR hash, including the attachment interface."""
    ir = asset.ir
    # Keep bundle bindings for collider files. content_hash ignores source and provenance.
    bare = replace_ir(ir, links=tuple(replace(link, visuals=()) for link in ir.links))
    interface = asset.interface
    if interface is None:
        return bare.content_hash()
    frames = {name: asdict(replace(frame, source=None)) for name, frame in interface.frames.items()}
    return _digest((bare.content_hash(), interface.role, frames))


def envelope_digest(family, tools):
    # Hash parts before grafting: composed mesh paths contain ordinals that
    # depend on the number of visual resources. Use the actual assembly for
    # adapter selection, mounts, exclusions and seat drive overrides.
    seats = []
    for hand, body in tools.items():
        recipe = body.composition
        parts = {name: physics_digest(part) for name, part in recipe.parts.items() if name != recipe.root}
        seats.append((hand, parts, [asdict(m) for m in recipe.mounts], asdict(body.overrides)))
    return _digest((station_geometry(family), seats))


def cache_key(arm, envelope, parts):
    return _digest((physics_digest(arm), envelope, [digest for _, digest in parts]))


# Migration only: envelope_digest and physics_digest measured at b3ae1a4a2
# (v2, releases .12–.14). Never refresh these when the live catalogue changes:
# v2 did not bind any tool or adapter identities into its records.
_V2_ENVELOPE = {
    'ur5e': 'a11dc3c7d62f438d40c7c9f1a0f802a91a6a812d8a23389e80cf93404fbd9eb4',
    'xarm7': '23ef7782863b8477924ef7e9b0277cf12b95be17fa69ae9bc78a70c3f63e094b',
    'gen3': '40b368d4f99e5c976fb6d83a6cd215f05a6ce6bc682d596c9c3e3e9d1c453b93',
    'iiwa14': '7d4805afaba5bc24883e4701efe757dba330e649250e381c923c8fe60988dbe2',
}
_V2_ZED = 'e243993579636f914d76ad8d560298d493e2a46b015eabc1b2d0ec378777c8d3'


def can_promote(family, envelope, parts):
    return REVISION == 'v3' and envelope == _V2_ENVELOPE.get(family) and all(
        parse_ref(ref).digest or (ref == 'robots/parts/cameras/zed_2i@0.1.1' and digest == _V2_ZED)
        for ref, digest in parts
    )


def read(path, spec):
    row = json.loads(path.read_text())
    result = type(spec).from_dict(row['spec'])
    if result._digest() != row['digest']:
        raise ValueError(f'Invalid workstation cache entry: {path}')
    return result


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=path.parent, delete=False) as tmp:
        tmp.write(canonical(data))
    Path(tmp.name).replace(path)
