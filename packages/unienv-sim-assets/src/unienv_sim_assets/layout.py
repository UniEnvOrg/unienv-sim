"""Validated, simulator-independent room recipe interchange (version 1)."""
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re

from unienv_sim.scene import Pose

from .ref import AssetRef, _version_spec, parse_ref
from .spec import _hashes, _mapping, _string

LAYOUT_FILE = 'layout.json'
LAYOUT_METADATA = frozenset({'manifest.json', 'package.json'})
_NOTICE = re.compile(r'(?:LICENSE|LICENCE|NOTICE|COPYING|ATTRIBUTION)(?:[-_][A-Z0-9_-]+)?(?:\.(?:TXT|MD))?', re.I | re.ASCII)


def is_notice_filename(name):
    return isinstance(name, str) and _NOTICE.fullmatch(name) is not None


def check_layout_attribution(attribution):
    _fields(attribution, 'layout attribution', optional=('text', 'notices'))
    if 'text' in attribution:
        _string(attribution['text'], 'layout attribution.text')
    notices = attribution.get('notices', [])
    if (not isinstance(notices, list) or not all(map(is_notice_filename, notices))
            or len(set(notices)) != len(notices)):
        raise ValueError('Layout attribution.notices must name distinct plain root-level license or notice files')
    return notices


def check_layout_payload(files, attribution, *, external=(), metadata=(), root=None):
    """G7-exempt layouts ship only their recipe, metadata and inert text notices."""
    if external:
        raise ValueError('A layout cannot contain external payloads')
    notices = check_layout_attribution(attribution)
    expected = {LAYOUT_FILE, *metadata, *notices}
    if set(files) != expected:
        raise ValueError(f'Layout payload must contain only layout.json, metadata and declared notices '
                         f'(unexpected: {sorted(set(files) - expected)}, missing: {sorted(expected - set(files))})')
    if root is not None:
        for name in notices:
            try:
                with (root / name).open('rb') as stream:
                    raw = stream.read(64 * 1024 + 1)
                if len(raw) > 64 * 1024:
                    raise ValueError(f'Layout notice {name!r} exceeds 64 KiB')
                text = raw.decode('utf-8-sig')
            except UnicodeError as exc:
                raise ValueError(f'Layout notice {name!r} must be plain UTF-8 text') from exc
            if not text.strip() or any((ord(c) < 32 and c not in '\t\n\r') or 127 <= ord(c) <= 159 for c in text):
                raise ValueError(f'Layout notice {name!r} must be nonempty text without control characters')
            if text.lstrip().startswith('<'):
                raise ValueError(f'Layout notice {name!r} must not begin with markup (<)')


def check_layout_documents(metadata, manifest, *, id, version, files, hashes=None):
    """Check the generated on-disk documents, not merely their filenames."""
    _fields(metadata, 'layout package.json', required=('id', 'kind', 'version', 'licenses',
                                                        'attribution', 'variants', 'parity', 'metadata'))
    if (metadata['id'], metadata['version'], metadata['kind']) != (id, str(version), 'layout'):
        raise ValueError('Layout package.json identity mismatch')
    if any(metadata[key] != {} for key in ('variants', 'parity', 'metadata')):
        raise ValueError('Layout package.json cannot declare variants, parity or extension metadata')
    check_layout_attribution(metadata['attribution'])
    labels = _mapping(metadata['licenses'], 'layout package.json licenses')
    if labels.keys() != set(files):
        raise ValueError('Layout package.json licenses do not match the payload')
    for label in labels.values():
        _string(label, 'layout license')
    _fields(manifest, 'layout manifest.json', required=('version', 'sources', 'hashes', 'licenses'))
    if type(manifest['version']) is not int or manifest['version'] != 1 or manifest['sources'] != {'*': LAYOUT_FILE}:
        raise ValueError('A layout manifest must select only layout.json')
    included = set(files) - {'manifest.json'}
    declared = _hashes(manifest['hashes'], 'layout manifest.json hashes')
    if (declared.keys() != included or manifest['licenses'] != {name: labels[name] for name in included}
            or hashes is not None and declared != {name: hashes[name] for name in included}):
        raise ValueError('Layout manifest.json hashes or licenses do not match the payload')


def check_layout_sidecar(sidecar, inventory, repo):
    """Validate the published record also embedded in the resolver cache."""
    _fields(sidecar, 'layout sidecar', required=(
        'schema', 'id', 'version', 'kind', 'tier', 'licenses', 'file_licenses', 'attribution',
        'interface', 'frame', 'composition', 'variants', 'parts', 'external', 'digest', 'files',
        'parity', 'physics_class', 'packing', 'manifest', 'archives'), optional=('human_validated', 'approver'))
    if (type(sidecar['schema']) is not int or sidecar['schema'] != 1 or sidecar['external'] != []
            or any(sidecar[key] is not None for key in ('interface', 'frame', 'composition', 'physics_class'))
            or any(sidecar[key] != {} for key in ('variants', 'parity'))):
        raise ValueError('Invalid layout sidecar fields')
    if 'human_validated' in sidecar or 'approver' in sidecar:
        if sidecar.get('human_validated') is not True:
            raise ValueError('Invalid layout sidecar attestation')
        _string(sidecar.get('approver'), 'layout approver')
    for item in sidecar['files'].values():
        _fields(item, 'layout file record', required=('sha256', 'size'))
    for item in sidecar['archives']:
        _fields(item, 'layout archive record', required=('name', 'sha256', 'size'))
    packing = _fields(sidecar['packing'], 'layout packing', required=('format', 'packer', 'zlib', 'zlib_runtime'))
    if (packing['format'] != 'zip-v1' or type(packing['packer']) is not int or packing['packer'] != 1
            or any(not isinstance(packing[key], str) or not re.fullmatch(r'\d+(?:\.\d+)+', packing[key])
                   for key in ('zlib', 'zlib_runtime'))):
        raise ValueError('Invalid layout packing metadata')
    labels = _mapping(sidecar['file_licenses'], 'layout file licenses')
    if labels.keys() != inventory.files.keys() or not set(labels.values()) <= set(sidecar['licenses']):
        raise ValueError('Layout file licenses do not match the inventory')
    ref = str(AssetRef(sidecar['id'], sidecar['version'], repo, sidecar['digest']))
    expected = {'version': 1, 'sources': {'*': LAYOUT_FILE},
                'hashes': {n: h for n, h in inventory.hashes.items() if n != 'manifest.json'},
                'licenses': {n: v for n, v in labels.items() if n != 'manifest.json'},
                'package': {k: sidecar[k] for k in ('id', 'version', 'tier', 'digest', 'attribution')} | {'ref': ref}}
    if sidecar['manifest'] != expected:
        raise ValueError('Layout sidecar manifest does not match the inventory')


def _fields(value, field, *, required=(), optional=()):
    value = _mapping(value, field)
    missing = set(required) - value.keys()
    unexpected = value.keys() - set(required) - set(optional)
    if missing or unexpected:
        raise ValueError(f'{field}: missing fields {sorted(missing)}; unknown fields {sorted(unexpected)}')
    return value


def _label(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', value):
        raise ValueError(f'Invalid {field}: {value!r}')
    return value


def _number(value, field):
    if type(value) not in {int, float} or not isfinite(value):
        raise ValueError(f'{field} must be a finite number')
    return float(value)


def _vec(value, n, field):
    if not isinstance(value, list) or len(value) != n:
        raise ValueError(f'{field} requires {n} numbers')
    return tuple(_number(v, field) for v in value)


def _pose(value, field):
    value = _fields(value, field, optional=('position', 'quat'))
    pos = _vec(value.get('position', [0, 0, 0]), 3, field + '.position')
    quat = _vec(value.get('quat', [1, 0, 0, 0]), 4, field + '.quat')
    if abs(sum(q*q for q in quat) - 1.) > 1e-6:
        raise ValueError(f'{field}.quat must be a unit wxyz quaternion')
    return Pose(pos, quat)


@dataclass(frozen=True)
class Placement:
    name: str
    ref: str
    pose: Pose
    yaw: float
    initial_open: dict[str, float]

    def initial_positions(self, ir):
        """Interpolate from the lower to upper canonical stop, as in legacy rooms."""
        joints = {joint.name: joint for joint in ir.movable_joints}
        followers = {c.follower for c in ir.couplings}
        positions = {}
        for name, fraction in self.initial_open.items():
            joint = joints.get(name)
            limits = joint.limits if joint is not None else None
            if (joint is None or joint.type not in {'prismatic', 'revolute'} or name in followers
                    or limits is None or not all(map(isfinite, (limits.lower, limits.upper)))
                    or limits.lower >= limits.upper):
                raise ValueError(f'{self.name}: {name!r} must be an independent bounded scalar joint')
            positions[name] = (1. - fraction) * limits.lower + fraction * limits.upper
        return positions


@dataclass(frozen=True)
class Receptacle:
    entity: str
    link: str | None
    pose: Pose
    size: tuple[float, float, float]


@dataclass(frozen=True)
class RoomLayout:
    shell: Placement
    fixtures: tuple[Placement, ...]
    receptacles: dict[str, Receptacle]

    @property
    def placements(self):
        return (self.shell, *self.fixtures)

    @property
    def parts(self):
        return {p.name: p.ref for p in self.placements}

    def validate_asset(self, placement, kind, ir):
        shell = placement.name == self.shell.name
        if kind != ('scene' if shell else 'fixture'):
            raise ValueError(f'{placement.name}: expected a {"scene" if shell else "fixture"} package, got {kind!r}')
        if ir.deformable_rest or (shell and ir.movable_joints):
            raise ValueError(f'{placement.name}: shell must be fixed and fixtures must be rigid or articulated')
        for name, receptacle in self.receptacles.items():
            if receptacle.entity == placement.name and receptacle.link is not None and not any(
                    link.name == receptacle.link for link in ir.links):
                raise ValueError(f'{name}: no link {receptacle.link!r} on {placement.name!r}')
        return placement.initial_positions(ir)


def decode_layout(data, *, pinned=False):
    _fields(data, 'layout', required=('version', 'shell', 'fixtures'), optional=('receptacles',))
    if type(data['version']) != int or data['version'] != 1:
        raise ValueError('Expected layout version 1')

    def placement(name, row, *, shell=False):
        optional = ('pose', 'yaw') if shell else ('pose', 'yaw', 'initial_open')
        _fields(row, f'placement {name}', required=('ref',), optional=optional)
        ref = parse_ref(row['ref'])
        if ref.local or (pinned and (ref.repo is None or ref.digest is None or ref.spec is None
                                     or _version_spec(ref.spec)[0] != 'exact')):
            raise ValueError(f'{name}: expected a {"digest-pinned hf://" if pinned else "publishable"} package ref')
        openings = {}
        for joint, fraction in _mapping(row.get('initial_open', {}), f'{name}.initial_open').items():
            f = _number(fraction, f'{name}.{joint} open fraction')
            if not 0. <= f <= 1.:
                raise ValueError(f'{name}.{joint}: open fraction must be in [0, 1]')
            openings[_label(joint, 'joint name')] = f
        return Placement(name, row['ref'], _pose(row.get('pose', {}), name + '.pose'),
                         _number(row.get('yaw', 0.), name + '.yaw'), openings)

    shell = placement('shell', data['shell'], shell=True)
    fixtures = tuple(placement(_label(name, 'fixture name'), row)
                     for name, row in _mapping(data['fixtures'], 'fixtures').items())
    names = {p.name for p in fixtures}
    if 'shell' in names:
        raise ValueError("Fixture name 'shell' is reserved")
    receptacles = {}
    for name, row in _mapping(data.get('receptacles', {}), 'receptacles').items():
        _label(name, 'receptacle name')
        _fields(row, name, required=('entity', 'size'), optional=('link', 'pose'))
        entity = _label(row['entity'], f'{name}.entity')
        if entity not in names | {'shell'}:
            raise ValueError(f'{name}: unknown receptacle entity {entity!r}')
        size = _vec(row['size'], 3, name + '.size')
        if min(size) <= 0.:
            raise ValueError(f'{name}.size must be positive')
        link = _label(row['link'], name + '.link') if 'link' in row else None
        receptacles[name] = Receptacle(entity, link, _pose(row.get('pose', {}), name + '.pose'), size)
    return RoomLayout(shell, fixtures, receptacles)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate key in layout recipe')
    return result


def layout_document(path):
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=_unique)


def read_layout(path, *, pinned=False):
    return decode_layout(layout_document(path), pinned=pinned)


def pin_layout(data, pins):
    """Keep authored placement data, replacing only the asset selectors."""
    return {**data, 'shell': {**data['shell'], 'ref': pins['shell']},
            'fixtures': {name: {**row, 'ref': pins[name]} for name, row in data['fixtures'].items()}}
