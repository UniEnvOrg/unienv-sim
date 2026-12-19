"""Validated, simulator-independent room recipe interchange (versions 1–3)."""
from dataclasses import asdict, dataclass, field
from hashlib import sha256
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
    dynamic: bool = False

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


# Axis along the wall (offsets increase towards +X or +Y), outward sign.
WALLS = {'north': (0, 1), 'south': (0, -1), 'west': (1, -1), 'east': (1, 1)}


@dataclass(frozen=True)
class ProceduralShell:
    size: tuple[float, float, float]
    door: tuple[float, float] | None
    window: tuple[float, float, float] | None
    baseboard: float
    name: str = 'shell'
    paint: dict = field(default_factory=dict)
    hallway_depth: float = 0.0
    door_wall: str = 'south'
    door_offset: float = 0.0
    window_wall: str = 'east'
    window_offset: float = 0.0


def passive_prop_joints(ir):
    """Physical DOFs of a loose articulated object, excluding its USD placement edge."""
    base = ir.standalone_scene_base
    if ir.scene_base is not None and (base is None or base.origin != Pose() or any(f.link == ir.root for f in ir.frames)):
        raise ValueError('Expected a standalone free root')
    if ir.actuators or ir.fixed_sum_drives or ir.spatial_tendon_drives or ir.controllers:
        raise ValueError('Expected a passive object without drives')
    joints = tuple(j for j in ir.movable_joints if j is not base)
    if not joints:
        raise ValueError('Expected an internal movable joint')
    for j in joints:
        lim = j.limits
        if (j.type not in ('revolute', 'prismatic') or lim is None
                or not all(map(isfinite, (lim.lower, lim.upper))) or lim.lower >= lim.upper):
            raise ValueError(f'{j.name}: expected a bounded scalar joint')
    return joints


@dataclass(frozen=True)
class RoomLayoutV2(RoomLayout):
    shell: Placement | ProceduralShell
    generator: dict
    objects: tuple[Placement, ...]
    materials: dict
    lighting: dict
    physics: dict

    @property
    def placements(self):
        shell = () if isinstance(self.shell, ProceduralShell) else (self.shell,)
        return (*shell, *self.fixtures, *self.objects)

    @property
    def media(self):
        return {**{f'material.{slot}': ref for slot, ref in self.materials.items()}, 'dome': self.lighting['dome']}

    @property
    def parts(self):
        return {**super().parts, **self.media}

    def validate_asset(self, placement, kind, ir):
        # Check the baked assignment against the actual pinned payload, both
        # on publish and at replay. A non-empty but partial table is not a bake.
        entity = self.physics[placement.name]
        masses = {link.name: link.inertial for link in ir.links if link.inertial}
        contacts = {f'{link.name}/{g.name}': g.contact for link in ir.links for g in link.collisions}
        if entity['mass'].keys() != masses.keys() or entity['contacts'].keys() != contacts.keys():
            raise ValueError(f'{placement.name}: baked physics does not match links and colliders')
        for link, inertial in masses.items():
            if inertial.source == 'file' and entity['mass'][link]['kg'] != inertial.mass:
                raise ValueError(f'{placement.name}: cannot override authored mass of {link}')
        for key, contact in contacts.items():
            for field, row in entity['contacts'][key].items():
                actual = getattr(contact, field)
                if actual is not None and row['value'] != actual:
                    raise ValueError(f'{placement.name}: cannot override authored {field} of {key}')
        if placement not in self.objects:
            return super().validate_asset(placement, kind, ir)
        if kind != 'object' or ir.deformable_rest:
            raise ValueError(f'{placement.name}: expected a non-deformable object')
        if ir.movable_joints:
            if not placement.dynamic:
                raise ValueError(f'{placement.name}: articulated objects must be dynamic')
            passive_prop_joints(ir)
        for name, r in self.receptacles.items():
            if r.entity == placement.name and r.link and r.link not in ir.mobile_links:
                raise ValueError(f'{name}: invalid object link')
        return {}


def _ref(text, pinned):
    ref = parse_ref(text)
    if ref.local or (pinned and (ref.repo is None or ref.digest is None or ref.spec is None
                                 or _version_spec(ref.spec)[0] != 'exact')):
        raise ValueError(f'Expected a {"digest-pinned hf://" if pinned else "publishable"} package ref')
    return text


def _positive(value, field):
    if _number(value, field) <= 0:
        raise ValueError(f'{field} must be positive')
    return value


def _procedural(row):
    _fields(row, 'shell', required=('size', 'baseboard'), optional=(
        'door', 'window', 'paint', 'hallway_depth', 'door_wall', 'door_offset', 'window_wall', 'window_offset'))
    size = _vec(row['size'], 3, 'shell.size')
    h = size[2]
    base = _number(row['baseboard'], 'baseboard')
    door = _vec(row['door'], 2, 'door') if 'door' in row else None
    window = _vec(row['window'], 3, 'window') if 'window' in row else None
    if min(size) <= 0 or not 0 <= base < h:
        raise ValueError('Invalid shell dimensions')
    locations = {}
    for key, opening, default in (('door', door, 'south'), ('window', window, 'east')):
        wall = row.get(key + '_wall', default)
        offset = _number(row.get(key + '_offset', 0), key + '_offset')
        if not opening and (key + '_wall' in row or key + '_offset' in row):
            raise ValueError(f'{key} location requires a {key}')
        if not isinstance(wall, str) or wall not in WALLS:
            raise ValueError(f'Invalid {key} wall')
        length = size[WALLS[wall][0]]
        sill = opening[2] if opening and key == 'window' else 0.0
        if opening and not (0 < opening[0] < length - 2 * abs(offset) and 0 < opening[1] < h - sill
                            and (key == 'door' or sill >= base)):
            raise ValueError(f'{key.capitalize()} does not fit {wall} wall')
        locations[key + '_wall'] = wall
        locations[key + '_offset'] = offset
    if door and window and locations['door_wall'] == locations['window_wall']:
        raise ValueError('Window must face outside, not the entry hall')
    paint = _fields(row.get('paint', {}), 'shell.paint', required=(), optional=('wall', 'ceiling', 'baseboard'))
    colors = {slot: _vec(rgb, 3, f'shell.paint.{slot}') for slot, rgb in paint.items()}
    if any(not 0 <= channel <= 1 for rgb in colors.values() for channel in rgb):
        raise ValueError('Paint must be linear RGB in [0, 1]')
    depth = _positive(row['hallway_depth'], 'hallway depth') if 'hallway_depth' in row else 0.0
    if depth and not door:
        raise ValueError('A hallway requires a door')
    return ProceduralShell(size, door, window, base, paint=colors, hallway_depth=depth, **locations)


def _bake(data, names, pinned, procedural):
    from unienv_sim.physics.materials import material_class

    stats = ('footprint_resamples', 'scatter_shortfall', 'removed_furniture') if data['version'] == 3 else ()
    g = _fields(data['generator'], 'generator', required=('name','version','seed','catalog_snapshot'),
                optional=('mujoco_version', *stats))
    for tag, count in _mapping(g.get('scatter_shortfall', {}), 'scatter shortfall').items():
        _label(tag, 'scatter tag')
        if type(count) is not int or count < 1:
            raise ValueError('Invalid scatter shortfall')
    for name in _rows(g.get('removed_furniture', []), 'removed furniture', minimum=0):
        _label(name, 'removed furniture')
    n = g.get('footprint_resamples', 0)
    if type(n) is not int or n < 0:
        raise ValueError('Invalid footprint resample count')
    for key in g.keys() - {'seed', *stats}:
        _string(g[key], 'generator.'+key)
    if type(g['seed']) is not int or not re.fullmatch(r'sha256:[0-9a-f]{64}', g['catalog_snapshot']):
        raise ValueError('Expected integer seed and catalog_snapshot digest')
    materials = _fields(data['materials'], 'materials', required=('floor','wall','ceiling') if procedural else (),
                        optional=('baseboard','counter'))
    for ref in materials.values():
        _ref(ref, pinned)
    lights = _fields(data['lighting'], 'lighting', required=('ceiling','sun','dome','dome_intensity','exposure_ev100'))
    _ref(lights['dome'], pinned)
    _number(lights['exposure_ev100'], 'EV')
    _positive(lights['dome_intensity'], 'dome intensity')
    if not isinstance(lights['ceiling'], list) or not lights['ceiling']:
        raise ValueError('Expected ceiling lights')
    for light in lights['ceiling']:
        _fields(light, 'light', required=('position','size','power','temperature_k'))
        _vec(light['position'], 3, 'position')
        if min(_vec(light['size'], 2, 'light.size')) <= 0:
            raise ValueError('Invalid light dimensions')
        _positive(light['power'], 'power')
        _positive(light['temperature_k'], 'temperature')
    sun = _fields(lights['sun'], 'sun', required=('pose','illuminance','temperature_k'))
    _pose(sun['pose'], 'sun.pose')
    _positive(sun['illuminance'], 'illuminance')
    _positive(sun['temperature_k'], 'temperature')
    physics = _fields(data['physics'], 'physics', required=names | {'shell'})
    if procedural:
        for slot, row in _fields(physics['shell'], 'shell physics', required=materials).items():
            _fields(row, slot, required=('class','static_friction','dynamic_friction','restitution','source'))
            material_class(row['class'])
            if row['source'] != 'derived:material_class:'+row['class'] or not (
                    _number(row['static_friction'], slot) >= _number(row['dynamic_friction'], slot) >= 0
                    and 0 <= _number(row['restitution'], slot) <= 1):
                raise ValueError('Invalid shell material properties')
    for name in names if procedural else names | {'shell'}:
        entity = _fields(physics[name], name, required=('mass','contacts'))
        if not entity['mass'] or not entity['contacts']:
            raise ValueError(f'{name}: missing physics')
        for link, mass in _mapping(entity['mass'], 'mass').items():
            _fields(mass, link, required=('kg','source'))
            _positive(mass['kg'], 'mass')
            if not isinstance(mass['source'], list) or not mass['source']:
                raise ValueError('Missing mass provenance')
            for value in mass['source']:
                _string(value, 'mass source')
        for key, contact in _mapping(entity['contacts'], 'contacts').items():
            for field, record in _fields(contact, key, required=('friction','restitution')).items():
                _fields(record, field, required=('value','source'))
                _string(record['source'], 'contact source')
                v = _number(record['value'], field)
                if v < 0 or (field == 'restitution' and v > 1):
                    raise ValueError('Invalid contact physics')
    return g, materials, lights, physics


@dataclass(frozen=True)
class WorkstationTop:
    z: float
    edge: tuple[tuple[float, float], ...]
    free: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class WorkstationBase:
    pose: Pose

    @property
    def z(self):
        return self.pose.position[2]


@dataclass(frozen=True)
class WorkstationMount:
    """World mount pose and optional idle joint angles in controller order (radians)."""
    name: str
    pose: Pose
    park_q: tuple[float, ...] | None = None


@dataclass(frozen=True)
class ReservedBox:
    pose: Pose
    size: tuple[float, float, float]


@dataclass(frozen=True)
class WorkstationTable:
    name: str
    pose: Pose
    size: tuple[float, float, float]
    top: float
    leg: float
    tuned_contact: bool = True


@dataclass(frozen=True)
class WallClip:
    wall: str
    depth_from_edge: float


@dataclass(frozen=True)
class Workstation:
    mode: str
    surface: str | WorkstationTable
    top: WorkstationTop
    base: WorkstationBase
    footprint: tuple[tuple[float, float], ...]
    swept: tuple[ReservedBox, ...]
    approach: ReservedBox
    spec_sha256: str
    supports: tuple[str, ...]
    blocked_articulations: dict[str, tuple[str, ...]]
    clip: WallClip | None = None
    floor_z: float = 0.
    surface_compliance: dict | None = None
    surface_support_fraction: float | None = None
    random_table: bool = False
    mounts: tuple[WorkstationMount, ...] = ()
    flush_neighbors: tuple[str, ...] = ()


@dataclass(frozen=True)
class RoomLayoutV3(RoomLayoutV2):
    workstations: tuple[Workstation, ...]


# V1 seeds include even empty fields of the original decoded schema. Register
# EVERY new optional layout field here so its default cannot reseed old rooms.
# Each entry names a collection of records, then the fields to omit at default.
_DIGEST_DEFAULTS = {'workstations': {'flush_neighbors': ()}}


def layout_digest(recipe: RoomLayout) -> str:
    """Stable visual seed identity of a decoded layout, not its file hash."""
    data = asdict(recipe)
    for collection, defaults in _DIGEST_DEFAULTS.items():
        for record in data.get(collection, ()):
            for name, default in defaults.items():
                if record[name] == default:
                    del record[name]
    encoded = json.dumps(data, allow_nan=False, sort_keys=True, separators=(',', ':'))
    return 'sha256:' + sha256(encoded.encode()).hexdigest()


def _rows(value, field, count=None, minimum=1):
    if not isinstance(value, list) or len(value) < minimum or (count is not None and len(value) != count):
        raise ValueError(f'{field}: invalid list or length')
    return value


def _station(row, fixed, names):
    _fields(row, 'workstation', required=('mode', 'surface', 'top', 'base', 'footprint', 'swept',
                                         'approach', 'spec_sha256'),
            optional=('supports', 'blocked_articulations', 'clip', 'surface_compliance', 'surface_support_fraction',
                      'random_table', 'mounts', 'flush_neighbors'))

    def pose(value):
        xyz = _vec(value, 7, 'workstation pose')
        p = _pose({'position': list(xyz[:3]), 'quat': list(xyz[3:])}, 'workstation pose')
        if p.quat[1] or p.quat[2]:
            raise ValueError('Expected an upright workstation')
        return p

    def points(value, n=None):
        return tuple(_vec(p, 2, 'point') for p in _rows(value, 'workstation polygon', n, n or 3))

    def volume(value):
        lo, hi = (_vec(p, 3, 'box corner') for p in _rows(value, 'workstation bounds', 2))
        size = tuple(_positive(b-a, 'box size') for a, b in zip(lo, hi))
        return ReservedBox(Pose(tuple(a+d/2 for a, d in zip(lo, size))), size)

    digest = _string(row['spec_sha256'], 'spec_sha256')
    if not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Expected workstation spec_sha256')
    t = _fields(row['top'], 'workstation.top', required=('z', 'edge', 'free'))
    top = WorkstationTop(_positive(t['z'], 'top height'), points(t['edge'], 2), points(t['free'], 4))
    base = _fields(row['base'], 'workstation.base', required=('pose', 'z'))
    if (station_base := WorkstationBase(pose(base['pose']))).z != _positive(base['z'], 'base height'):
        raise ValueError('Workstation base.z and pose disagree')
    mounts = []
    if 'mounts' in row:
        for m in _rows(row['mounts'], 'workstation.mounts'):
            _fields(m, 'workstation mount', required=('name', 'pose'), optional=('park_q',))
            q = m.get('park_q')
            if q is not None:
                q = tuple(_number(v, 'park_q') for v in _rows(q, 'park_q'))
            mount = WorkstationMount(_string(m['name'], 'mount name'), pose(m['pose']), q)
            if mount.pose.position[2] != station_base.z:
                raise ValueError('Expected workstation mount at base height')
            mounts.append(mount)
        if len({m.name for m in mounts}) != len(mounts):
            raise ValueError('Workstation mount names must be unique')
    surface = row['surface']
    mode = row['mode']
    default = [surface] if mode == 'furniture' else []
    supports = tuple(_label(s, 'workstation support') for s in _rows(
        row.get('supports', default), 'supports', minimum=0))
    if len(set(supports)) != len(supports) or not set(supports) <= fixed:
        raise ValueError('Expected distinct fixed workstation supports')
    neighbors = tuple(_label(s, 'flush neighbor') for s in _rows(
        row.get('flush_neighbors', []), 'flush_neighbors', minimum=0))
    if (len(set(neighbors)) != len(neighbors) or not set(neighbors) <= fixed - set(supports)
            or neighbors and not supports):
        raise ValueError('Expected distinct fixed flush_neighbors separate from workstation supports')
    if mode == 'table':
        _fields(surface, 'workstation table', required=('name', 'pose', 'size', 'top', 'leg'),
                optional=('tuned_contact',))
        tuned = surface.get('tuned_contact', True)
        if not isinstance(tuned, bool):
            raise ValueError('Expected a boolean tuned_contact')
        name = _label(surface['name'], 'table name')
        w, d, h = _vec(surface['size'], 3, 'table size')
        thickness = _positive(surface['top'], 'table thickness')
        leg = _positive(surface['leg'], 'table leg')
        surface = WorkstationTable(name, pose(surface['pose']), (w, d, h), thickness, leg, tuned)
        if (name in names or supports or h != top.z or surface.pose.position[2] != 0
                or thickness >= h or 2*leg >= min(w, d)):
            raise ValueError('Invalid workstation table')
        names.add(name)
    elif mode != 'furniture' or surface not in supports:
        raise ValueError('Expected a workstation table or fixed work surface')
    blocked = {}
    for name, joints in _mapping(row.get('blocked_articulations', {}), 'blocked_articulations').items():
        if name not in supports:
            raise ValueError('Only workstation supports can have blocked joints')
        blocked[name] = tuple(_string(j, 'joint') for j in _rows(joints, 'blocked joints'))
    clip = None
    if 'clip' in row:
        c = _fields(row['clip'], 'workstation clip', required=('wall', 'depth_from_edge'))
        if _label(c['wall'], 'clip.wall') not in WALLS or not supports:
            raise ValueError('Expected a wall behind the supporting furniture')
        clip = WallClip(c['wall'], _positive(c['depth_from_edge'], 'clip depth'))
    random_table = row.get('random_table', False)
    if 'random_table' in row and (mode != 'table' or random_table is not True):
        raise ValueError('Only a sampled dedicated table may have random_table=true')
    fraction = None
    if 'surface_support_fraction' in row:
        fraction = _number(row['surface_support_fraction'], 'surface_support_fraction')
        if not supports or not 0 <= fraction <= 1:
            raise ValueError('Invalid surface support fraction')
    compliance = None
    if 'surface_compliance' in row:
        from unienv_sim.physics.materials import material_class
        c = _fields(row['surface_compliance'], 'surface compliance',
                    required=('modelled', 'material_class'), optional=('solref', 'solimp'))
        if not supports or type(c['modelled']) is not bool:
            raise ValueError('Invalid surface compliance')
        material_class(_label(c['material_class'], 'material_class'))
        for key, length in (('solref', 2), ('solimp', 5)):
            if key in c:
                _vec(c[key], length, key)
        compliance = dict(c)
    return Workstation(mode, surface, top, station_base, points(row['footprint']),
                       tuple(map(volume, _rows(row['swept'], 'swept'))), volume(row['approach']),
                       digest, supports, blocked, clip, surface_compliance=compliance,
                       surface_support_fraction=fraction, random_table=random_table, mounts=tuple(mounts),
                       flush_neighbors=neighbors)


def decode_layout(data, *, pinned=False):
    v2 = _mapping(data, 'layout').get('version') in (2, 3)
    v3 = data.get('version') == 3
    extra = ('generator', 'objects', 'materials', 'lighting', 'physics') if v2 else ()
    _fields(data, 'layout', required=('version', 'shell', 'fixtures', *extra), optional=('receptacles', 'workstations') if v3 else ('receptacles',))
    if type(data['version']) is not int or data['version'] not in (1, 2, 3):
        raise ValueError('Expected layout version 1, 2 or 3')

    def placement(name, row, *, shell=False, obj=False):
        optional = ('pose', 'yaw') if shell else ('pose', 'yaw', 'initial_open')
        if obj:
            _fields(row, name, required=('pose', 'ref', 'mode'), optional=('yaw',))
            if row['mode'] not in ('fixed', 'dynamic'):
                raise ValueError(f'{name}: expected fixed or dynamic')
        else:
            _fields(row, f'placement {name}', required=('ref',), optional=optional)
        _ref(row['ref'], pinned)
        openings = {}
        for joint, fraction in _mapping(row.get('initial_open', {}), f'{name}.initial_open').items():
            f = _number(fraction, f'{name}.{joint} open fraction')
            if not 0. <= f <= 1.:
                raise ValueError(f'{name}.{joint}: open fraction must be in [0, 1]')
            openings[_label(joint, 'joint name')] = f
        return Placement(name, row['ref'], _pose(row.get('pose', {}), name + '.pose'),
                         _number(row.get('yaw', 0.), name + '.yaw'), openings, row.get('mode') == 'dynamic')

    procedural = v2 and 'ref' not in _mapping(data['shell'], 'shell')
    shell = _procedural(data['shell']) if procedural else placement('shell', data['shell'], shell=True)
    fixtures = tuple(placement(_label(name, 'fixture name'), row)
                     for name, row in _mapping(data['fixtures'], 'fixtures').items())
    objects = tuple(placement(_label(name, 'object name'), row, obj=True)
                    for name, row in _mapping(data.get('objects', {}), 'objects').items())
    names = {p.name for p in (*fixtures, *objects)}
    if len(names) != len(fixtures) + len(objects) or v2 and any(n == 'dome' or n.startswith('material.') for n in names):
        raise ValueError('Duplicate or reserved room name')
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
        if procedural and entity == 'shell' and link not in (None, 'base'):
            raise ValueError(f'{name}: invalid procedural shell link')
        receptacles[name] = Receptacle(entity, link, _pose(row.get('pose', {}), name + '.pose'), size)
    if v2:
        generator, materials, lighting, physics = _bake(data, names, pinned, procedural)
        if any(o.dynamic for o in objects) and 'mujoco_version' not in generator:
            raise ValueError('Dynamic objects require a recorded MuJoCo version')
        if v3:
            fixed = {p.name for p in (*fixtures, *objects) if not p.dynamic}
            taken = names | {'shell', 'dome'}
            rows = _rows(data.get('workstations', []), 'workstations', minimum=0)
            return RoomLayoutV3(shell, fixtures, receptacles, generator, objects, materials, lighting, physics,
                                tuple(_station(row, fixed, taken) for row in rows))
        return RoomLayoutV2(shell, fixtures, receptacles, generator, objects, materials, lighting, physics)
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
    result = {**data}
    if 'ref' in data['shell']:
        result['shell'] = {**data['shell'], 'ref': pins['shell']}
    for section in ('fixtures', 'objects'):
        if section in data:
            result[section] = {name: {**row, 'ref': pins[name]} for name, row in data[section].items()}
    if data['version'] in (2, 3):
        result['materials'] = {slot: pins[f'material.{slot}'] for slot in data['materials']}
        result['lighting'] = {**data['lighting'], 'dome': pins['dome']}
    return result


def _box_in_view(low, high, sides, radius):
    """Does the view cone intersect this box within the given radius?

    Coordinates are relative to the eye. The closest point of the clipped
    box is the projection of the origin onto a face, an edge or a vertex
    (one to three active planes). Test only boxes close enough to matter.
    """
    from itertools import combinations
    import numpy as np

    closest = np.clip(np.zeros(3), low, high)
    if np.linalg.norm(closest) > radius:
        return False
    if np.all(sides @ closest <= 0):
        return True
    normals = np.vstack((np.eye(3), -np.eye(3), sides))
    limits = np.r_[high, -low, np.zeros(4)]
    for n in (2, 3):  # at least one box face and one frustum plane
        for subset in combinations(range(len(limits)), n):
            if subset[0] >= 6 or subset[-1] < 6:
                continue
            rows = list(subset)
            planes = normals[rows]
            point = np.linalg.lstsq(planes, limits[rows], rcond=None)[0]
            if np.linalg.norm(point) <= radius and np.all(normals @ point <= limits + 1e-9):
                return True
    return False


def _framing_score(low, high, eye, sides):
    """Reward whole subjects and penalise crops by their XY footprint."""
    import numpy as np

    # Calculate in world coordinates so candidate-relative roundoff does
    # not break equal-area ties.
    low, high = np.asarray(low), np.asarray(high)
    area = np.prod((high - low)[:2])
    low, high = low - eye, high - eye
    # The extremal corners for each frustum plane certify either full
    # containment or a separating plane. A crop can have no corners in
    # view (e.g. a counter crossing both edges of the image).
    a, b = sides * low, sides * high
    if np.all(np.maximum(a, b).sum(axis=1) <= 0):
        return area
    if np.any(np.minimum(a, b).sum(axis=1) > 0):
        return 0.
    return -area if _box_in_view(low, high, sides, np.inf) else 0.


def _visible_floor(eye, sides, samples, blockers):
    """Count equal-area samples with a clear sight line, or reject an embedded lens."""
    import numpy as np

    rays = samples - eye
    visible = np.all(rays @ sides.T <= 0, axis=1)
    # Slab intersection on the segment from the eye (t=0) to each
    # floor sample (t=1); parallel rays stay in their original slab.
    for low, high in blockers:
        a, b = np.asarray(low) - eye, np.asarray(high) - eye
        if np.all(a <= .03) and np.all(b >= -.03):
            return None
        near = np.divide(a, rays, where=rays != 0, out=np.full_like(rays, -np.inf))
        far = np.divide(b, rays, where=rays != 0, out=np.full_like(rays, np.inf))
        enter = np.maximum(0, np.minimum(near, far).max(axis=1))
        leave = np.minimum(1, np.maximum(near, far).min(axis=1))
        outside = np.any((rays == 0) & ((a > 0) | (b < 0)), axis=1)
        visible &= outside | (enter > leave)
    return np.count_nonzero(visible)


def layout_review_camera(floors, subjects=(), *, doors=(), decor=(), resolution=(640, 480)):
    """Interior camera for a room in metres, with floor at z=0.

    ``floors`` are XY rectangles (min, max). ``subjects`` are fixture and
    object XYZ bounds in the authored pose. Doors can occlude but are not
    subjects; decor (rugs, wall art, mounted lights) affects only floor and
    lens clearance.
    Prefer fewest foreground occluders, then whole over cropped subjects
    weighted by footprint, then visible floor area. Try SW, SE, NW, NE,
    then wall midpoints S, N, W, E in that order to resolve ties.
    """
    from math import fsum
    import numpy as np
    from unienv_sim.assets._kinematics import quaternion
    from unienv_sim.scene import CameraSpec, Intrinsics

    rects = np.asarray(floors, dtype=float)
    if (rects.ndim != 3 or rects.shape[1:] != (2, 2) or not len(rects)
            or not np.isfinite(rects).all() or np.any(rects[:, 0] >= rects[:, 1])):
        raise ValueError('Expected nonempty floor rectangles (min_xy, max_xy)')
    lo, hi = rects[:, 0].min(0), rects[:, 1].max(0)
    if np.any(hi - lo <= .70):
        raise ValueError('Room too narrow for a 35 cm camera inset')

    def inside(xy):
        return np.any([np.all((a <= xy) & (xy <= b), axis=-1) for a, b in rects], axis=0)

    subjects = list(subjects)
    # A stable order also makes the floating point sum reproducible.
    centres = np.array(sorted(tuple((np.asarray(a) + b) / 2) for a, b in subjects)).reshape(-1, 3)
    boxes = [*subjects, *doors]
    blockers = [*boxes, *decor]
    # For non-convex footprints (e.g. an L), block sight lines that
    # leave and re-enter the room. Floor edges partition the bounding box
    # into rectangles wholly inside or wholly outside the footprint.
    xs, ys = (np.unique(rects[..., axis]) for axis in (0, 1))
    for x0, x1 in zip(xs, xs[1:]):
        for y0, y1 in zip(ys, ys[1:]):
            if not inside(np.array([(x0 + x1) / 2, (y0 + y1) / 2])):
                blockers.append(((x0, y0, 0.), (x1, y1, 1.60)))

    grid = lo + (np.indices((48, 48)).reshape(2, -1).T + .5) / 48 * (hi - lo)
    floor = grid[inside(grid)]
    samples = np.column_stack((floor, np.zeros(len(floor))))
    target = np.r_[centres[:, :2].mean(axis=0) if len(centres) else (lo + hi) / 2, .90]
    width, height = resolution
    focal = width / (2 * np.tan(np.deg2rad(75 / 2)))
    best, pose = None, None
    west, south = lo + .35
    east, north = hi - .35
    cx, cy = (lo + hi) / 2
    for x, y in ((west, south), (east, south), (west, north), (east, north),
                 (cx, south), (cx, north), (west, cy), (east, cy)):
        eye = np.array([x, y, 1.60])
        if not inside(eye[:2]):
            continue
        forward = target - eye
        forward /= np.linalg.norm(forward)
        right = np.cross(forward, (0., 0., 1.))
        if np.linalg.norm(right) < 1e-9:
            continue
        right /= np.linalg.norm(right)
        down = np.cross(forward, right)
        basis = np.column_stack((right, down, forward))
        sides = np.array([axis * focal - forward * size / 2
                          for axis, size in ((right, width), (-right, width), (down, height), (-down, height))])
        visible = _visible_floor(eye, sides, samples, blockers)
        if visible is None:
            continue
        foreground = sum(_box_in_view(a - eye, b - eye, sides, .8) for a, b in boxes)
        framing = fsum(_framing_score(a, b, eye, sides) for a, b in subjects)
        score = (-foreground, framing, visible)
        if best is None or score > best:
            best, pose = score, Pose(tuple(eye), quaternion(basis))
    if pose is None:
        raise ValueError('No unobstructed interior camera position')
    return CameraSpec('preview', resolution, Intrinsics(focal, focal, width / 2, height / 2),
                      pose=pose, near=.03, far=40.)
