"""Snapshot-bound placement data. No Hub access is required with a primed cache."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import product
from math import ceil, isfinite, pi
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

import numpy as np
from unienv_sim.assets import Asset, Box, TriangleMesh
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.physics.materials import MATERIALS, apply_physics
from unienv_sim_assets import resolve, store
from unienv_sim_assets.layout import passive_prop_joints
from unienv_sim_assets.ref import AssetRef, Version
from unienv_sim_assets.resolver import PUBLIC
from unienv_sim_collection.objects.affordances import oriented_bounds, standing_poses

# Explicit placement annotations for releases predating the ABO metadata schema.
# These target ^0.1.0 unless another series is explicitly reviewed below.
# A reviewed articulated ID must really have a moving part; never substitute
# a closed rigid model under its annotation.
ARTICULATED_PROPS = {
    'objects/simready/kitchenware_kettle_n01': ('appliance', 'kettle', 'steel'),
    'objects/simready/food_processed_eggcontainer_a01': ('tabletop_object', 'egg_carton', 'paper'),
    'objects/simready/instrument_storage_a01': ('tabletop_object', 'sliding_case', 'abs'),
}
ANNOTATIONS = {
    **ARTICULATED_PROPS,
    **{
        'objects/abo/' + sku: ('wall_mounted', 'wall_art', 'paper')
        for sku in (
            'b073p1hyfv',
            'b075yltdwl',
            'b073p1f2gp',
            'b075ynhld5',
            'b073p1wwts',
            'b073p1bvjy',
            'b073p54pyl',
        )
    },
    'objects/abo/b07b4m6cn1': ('floor_furniture', 'sofa', 'fabric'),
    'objects/abo/b075np5k3l': ('floor_furniture', 'sofa', 'fabric'),
    'objects/abo/b07db92gsy': ('floor_furniture', 'armchair', 'fabric'),
    'objects/abo/b07b83kvgk': ('floor_furniture', 'chair', 'hardwood'),
    'objects/abo/b07hk3hj6p': ('decor', 'lamp', 'steel'),
    'objects/abo/b07177355j': ('floor_furniture', 'end_tables', 'hardwood'),
    # Flat collision tops spanning at least 0.95 x 0.55 m on the 0.1.1 releases.
    'objects/abo/b07dbffg9z': ('floor_furniture', 'coffee_tables', 'wood'),
    'objects/abo/b072zn4nds': ('floor_furniture', 'coffee_tables', 'wood'),
    'objects/abo/b07qc861l7': ('floor_furniture', 'coffee_tables', 'wood'),
    'objects/abo/b07hsh278q': ('floor_furniture', 'end_tables', 'hardwood'),
    'fixtures/simready/fixture_cabinet_pantry_a01': ('floor_furniture', 'pantry', 'laminate'),
    'fixtures/simready/fixture_cabinet_undersink_a01': ('floor_furniture', 'sink_base', 'laminate'),
    'fixtures/simready/appliance_toaster_b01': ('appliance', 'toaster', 'steel'),
    'objects/simready/kitchenware_kettle_i01': ('appliance', 'kettle', 'steel'),
    'objects/simready/dishware_mug_a01': ('tabletop_object', 'mug', 'ceramic_tile'),
    'objects/simready/dishware_mug_b01': ('tabletop_object', 'mug', 'ceramic_tile'),
    'objects/simready/dishware_plate_a02': ('tabletop_object', 'plate', 'ceramic_tile'),
    'objects/simready/dishware_bowl_a01': ('tabletop_object', 'bowl', 'ceramic_tile'),
    'objects/simready/decor_book_cooking_a03': ('tabletop_object', 'book', 'paper'),
    'objects/simready/computer_keyboard_a01': ('tabletop_object', 'keyboard', 'abs'),
    'objects/simready/chair_office_amf_black_a01': ('floor_furniture', 'chair', 'abs'),
    'objects/simready/decor_wallclock_vintage_a01': ('wall_mounted', 'clock', 'steel'),
    'objects/abo/b075ynl763': ('wall_mounted', 'wall_art', 'paper'),
    'objects/abo/b075yl2rqn': ('wall_mounted', 'wall_art', 'paper'),
    'objects/abo/b075yl5lcl': ('wall_mounted', 'wall_art', 'paper'),
    'fixtures/molmospaces/bed_3': ('floor_furniture', 'bed', 'hardwood'),
    'fixtures/molmospaces/bed_17': ('floor_furniture', 'bed', 'hardwood'),
    'fixtures/molmospaces/nightstand_46': ('floor_furniture', 'nightstand', 'laminate'),
    'fixtures/molmospaces/dresser_96': ('floor_furniture', 'dresser', 'laminate'),
    'fixtures/molmospaces/dining_table_203_1': ('floor_furniture', 'dining_table', 'hardwood'),
    'fixtures/molmospaces/dining_table_204_1': ('floor_furniture', 'dining_table', 'hardwood'),
    'fixtures/molmospaces/chair_203_1': ('floor_furniture', 'dining_chair', 'hardwood'),
    'fixtures/molmospaces/chair_203_3': ('floor_furniture', 'dining_chair', 'hardwood'),
    'fixtures/molmospaces/tv_stand_223_1': ('floor_furniture', 'tv_stand', 'hardwood'),
    'fixtures/molmospaces/shelving_unit_319_1': ('floor_furniture', 'shelving_unit', 'hardwood'),
    'fixtures/artvip/wardrobe_4': ('floor_furniture', 'wardrobe', 'laminate'),
    'fixtures/artvip/wardrobe_8': ('floor_furniture', 'wardrobe', 'laminate'),
    'fixtures/molmospaces/doorway_4': ('floor_furniture', 'door', 'laminate'),
    'fixtures/molmospaces/doorway_10': ('floor_furniture', 'door', 'laminate'),
    'fixtures/molmospaces/cabinet_corner_120': ('floor_furniture', 'corner_120', 'laminate'),
    'fixtures/molmospaces/cabinet_base_60': ('floor_furniture', 'base_60', 'laminate'),
    'fixtures/molmospaces/cabinet_drawers_60': ('floor_furniture', 'drawers_60', 'laminate'),
    'fixtures/molmospaces/cabinet_sink_80': ('floor_furniture', 'sink_80', 'laminate'),
    'fixtures/molmospaces/cabinet_wall_60': ('wall_mounted', 'wall_60', 'laminate'),
    'fixtures/molmospaces/ikeacabinet_1': ('floor_furniture', 'cabinet', 'laminate'),
    'fixtures/molmospaces/fridge_21': ('appliance', 'refrigerator', 'steel'),
    'fixtures/molmospaces/fridge_26': ('appliance', 'refrigerator', 'steel'),
    'fixtures/molmospaces/microwave_1': ('appliance', 'microwave', 'steel'),
    'fixtures/molmospaces/microwave_2': ('appliance', 'microwave', 'steel'),
    'fixtures/molmospaces/toaster_1': ('appliance', 'toaster', 'steel'),
    'fixtures/molmospaces/toaster_2': ('appliance', 'toaster', 'steel'),
    'objects/simready/desk_a01': ('floor_furniture', 'desk', 'laminate'),
    'objects/simready/computer_monitor_office_a01': ('tabletop_object', 'monitor', 'abs'),
    'objects/simready/fixture_countertop_laminatedbrown_a01': ('floor_furniture', 'countertop', 'laminate'),
}
# The wood ABO releases below describe individual solid wood pieces in their listings.
# Other ABO wood falls back to the generic 'wood' prior (species unspecified).
WOOD = {
    'b07mbfdx7l': 'softwood',
    'b07mbfdl34': 'softwood',
    'b07dbffg9z': 'hardwood',
    'b07qc876z6': 'hardwood',
    'b07q2mhlh1': 'hardwood',
    'b01d3c7z4a': 'hardwood',
}

# Reviewed physics proxies for fixed ABO lights marked "mixed" in the
# ^0.1.0 series: metal rods/hood or mesh on pendants, shade on the flush mounts.
CEILING_MATERIALS = {
    'objects/abo/b071f6w28t': 'steel',  # Metal fixture and mesh diffuser.
    'objects/abo/b071hsmwgb': 'steel',
    'objects/abo/b07qc9y53f': 'glass',
    'objects/abo/b07qghtcy4': 'glass',
    'objects/abo/b07qhmybj5': 'glass',
}


# Additional series reviewed for these IDs only. The end table opens the
# upper bay; the cabinet levels the top, whose height comes from G13 bounds.
_REVIEWED_SERIES = {
    'objects/simready/decor_book_cooking_a03': '^0.2.0',  # Flat cover sole; same frame and mass.
    'objects/abo/b07177355j': '^0.2.0',
    'objects/simready/desk_a01': '^0.2.0',  # Level worktop and feet; same datum and front.
    'objects/simready/instrument_storage_a01': '^0.2.0',  # Base sole; unchanged lid and frame.
    'fixtures/molmospaces/ikeacabinet_1': '^0.2.0',
}


def _reviewed(pid, version):
    extra = _REVIEWED_SERIES.get(pid)
    return AssetRef(pid, '^0.1.0').matches(version) or (extra is not None and AssetRef(pid, extra).matches(version))


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':'))


def corners(bounds):
    return np.array(list(product(*zip(*bounds))))


def transform(points, pose):
    return np.asarray(points) @ rotation(pose.quat).T + pose.position


def swept_bounds(ir, home):
    """Bound all joint combinations, not just the closed and open configurations.

    Propagate boxes up the tree; a circular arc lies within its chord plus
    r*dtheta²/8. Prismatic endpoints suffice. Exclude unsupported geometry.
    """
    ir = ir.with_pinned_scene_base() if ir.standalone_scene_base else ir
    if not ir.movable_joints:
        return home
    clouds = {l.name: [] for l in ir.links}
    for link in ir.links:
        for geom in link.collisions:
            shape = geom.geometry
            if isinstance(shape, TriangleMesh):
                points = shape.vertices
            elif isinstance(shape, Box):
                points = corners(np.outer([-0.5, 0.5], shape.size))
            else:
                return None
            clouds[link.name].append(transform(points, geom.origin))
    for joint in reversed(ir.joints):
        if not clouds[joint.child]:
            continue
        points = np.concatenate(clouds[joint.child])
        pad = 0.0
        if joint.type == 'fixed':
            swept = transform(points, joint.origin)
        else:
            lim = joint.limits
            if not lim or not all(map(isfinite, (lim.lower, lim.upper))) or lim.lower >= lim.upper:
                return None
            lo, hi = lim.lower - joint.default_position, lim.upper - joint.default_position
            axis = np.array(joint.axis)
            if joint.type == 'prismatic':
                swept = transform(np.vstack([points + axis * t for t in (lo, hi)]), joint.origin)
            elif joint.type == 'revolute':
                n = ceil(min(hi - lo, 2 * pi) / 0.08)
                offsets = points - joint.pivot
                radial = offsets - np.outer(offsets @ axis, axis)
                tangent = np.cross(axis, radial)
                pad = np.linalg.norm(radial, axis=1).max() * 0.08**2 / 8
                angles = np.linspace(lo, min(hi, lo + 2 * pi), n + 1)
                swept = transform(
                    np.vstack([points + (np.cos(t) - 1) * radial + np.sin(t) * tangent for t in angles]),
                    joint.origin,
                )
            else:
                return None
        clouds[joint.parent].append(corners([swept.min(0) - pad, swept.max(0) + pad]))
    points = np.vstack([*clouds[ir.root], home])
    return [points.min(0).tolist(), points.max(0).tolist()]


@dataclass(frozen=True)
class Item:
    ref: str
    kind: str
    category: str
    tags: list
    bounds: list
    swept: list
    front: str
    tier: str
    fixed: bool
    material: str
    mass: float
    standing: list
    obb: list | None
    physics: dict
    door_joint: str | None = None
    articulated: bool = False
    mount: list[float] | None = None


def light_mount(declaration, bounds, ceiling):
    if not isinstance(declaration, dict):
        return None
    position = declaration.get('position_m')
    if (
        declaration.get('surface') != ('ceiling' if ceiling else 'wall')
        or declaration.get('normal') != ('+z' if ceiling else '-x')
        or not isinstance(position, list)
        or len(position) != 3
        or not all(type(v) in (int, float) and isfinite(v) for v in position)
    ):
        return None
    # G13 uses collision bounds. On the ABO ceiling lights a hull can
    # extend 0.10 mm beyond the authored contact plane. Don't move the mount.
    axis, face, tolerance = (2, 1, 0.000101) if ceiling else (0, 0, 1e-6)
    if abs(position[axis] - bounds[face][axis]) > tolerance:
        return None
    if any(not bounds[0][i] <= v <= bounds[1][i] for i, v in enumerate(position) if i != axis):
        return None
    return position


def inspect(ref, path, sidecar):
    _, package = read_local_package(path)
    meta = package.get('metadata', {})
    pid = package['id']
    category, material = meta.get('category'), meta.get('material_class')
    tags, fixed = meta.get('tags'), meta.get('fixed')
    version = Version.parse(package['version'])
    annotated = pid in ANNOTATIONS and _reviewed(pid, version)
    articulated = annotated and pid in ARTICULATED_PROPS
    if annotated:
        category, tag, material = ANNOTATIONS[pid]
        tags, fixed = [tag], not articulated and tag not in {'mug', 'plate', 'bowl', 'book', 'kettle'}
        if tag in ('pantry', 'sink_base', 'end_tables', 'coffee_tables', 'nightstand', 'dresser', 'dining_table'):
            tags.append('table')
    if pid.startswith('objects/abo/'):
        if category == 'rug':
            category = 'floor_furniture'
        if material == 'wood':
            material = WOOD.get(pid.split('/')[-1], 'wood')
        elif material == 'ceramic':
            material = 'ceramic_tile'
    ceiling = category == 'ceiling_mounted'
    if (
        ceiling
        and material == 'mixed'
        and pid in CEILING_MATERIALS
        and _reviewed(pid, version)
    ):
        material = CEILING_MATERIALS[pid]
    frame = sidecar.get('frame') or {}
    bounds = (sidecar.get('frame_check') or {}).get('bounds_m')
    if (
        (not tags and not ceiling)
        or not isinstance(fixed, bool)
        or material not in MATERIALS
        or category not in {
            'floor_furniture', 'appliance', 'wall_mounted', 'ceiling_mounted', 'tabletop_object', 'decor'
        }
        or frame.get('up') != '+z'
        or frame.get('front') not in {'+x', '+y', '-x', '-y', 'none'}
        or np.shape(bounds) != (2, 3)
        or not np.isfinite(bounds).all()
        or np.any(np.subtract(*bounds) >= 0)
        or sidecar.get('tier') != 'public'
    ):
        return None
    standing = [asdict(p) for p in standing_poses(meta)] if meta.get('standing') else []
    obb = oriented_bounds(meta)
    mount = None
    if ceiling or {'wall_lights', 'wall_lamps_sconces', 'wall_light'} & set(tags):
        if not fixed or package['kind'] != 'object':
            return None
        if not ceiling and (category != 'wall_mounted' or frame['front'] != '+x'):
            return None
        if obb:
            # Include the scan where it extends past simplified colliders.
            center, size, quat = obb
            points = corners(np.outer([-0.5, 0.5], size)) @ rotation(quat).T + center
            all_points = np.vstack([bounds, points])
            bounds = [all_points.min(0).tolist(), all_points.max(0).tolist()]
        mount = light_mount(meta.get('mount'), bounds, ceiling)
        if mount is None:
            return None
        tags = ['ceiling_light' if ceiling else 'wall_light']
    # These individual SimReady releases stand on their base in the G13
    # frame. Their upright bounding boxes are conservative local OBBs.
    if annotated and not fixed:
        standing = [{'position': [0.0, 0.0, -bounds[0][2]], 'quat': [1.0, 0.0, 0.0, 0.0]}]
        obb = [np.mean(bounds, axis=0).tolist(), np.ptp(bounds, axis=0).tolist(), [1.0, 0.0, 0.0, 0.0]]
    if not fixed and (not standing or not obb):
        return None
    asset = Asset.load(path)
    ir = asset.ir
    if ir.deformable_rest:
        return None
    if articulated:
        if package['kind'] != 'object' or np.ptp(bounds, axis=0).max() > 0.65:
            return None
        try:
            passive_prop_joints(ir)
        except ValueError:
            return None
    elif package['kind'] == 'object' and ir.movable_joints:
        return None
    door_joint = None
    if 'door' in tags:
        # Public prehung THOR: -Y jamb, leaf swings into -X;
        # viewed from the room on a south wall this is the west jamb.
        if not annotated or frame['front'] != '+x':
            return None
        hinges = [j for j in ir.movable_joints if j.type == 'revolute']
        if len(hinges) != 2:
            return None
        leaf, handle = hinges
        if not (
            leaf.limits
            and leaf.limits.upper == 0
            and np.isclose(leaf.limits.lower, -pi / 2)
            and handle.limits
            and handle.limits.lower == 0
        ):
            return None
        tags.append('hinge_west')
        door_joint = leaf.name
    swept = swept_bounds(ir, bounds)
    if swept is None:
        return None
    implicit = [
        l.name
        for l in ir.links
        if l.inertial
        and l.inertial.source == 'computed'
        and pid.startswith('objects/abo/')
        and fixed
        and not asset.physics_provenance
    ]
    ir, derived = apply_physics(ir, {'material_class': material}, implicit_mass=implicit)
    origins = {**asset.physics_provenance, **derived}
    masses, contacts = {}, {}
    for link in ir.links:
        if link.inertial:
            key = f'{link.name}/mass'
            masses[link.name] = {'kg': link.inertial.mass, 'source': origins.get(key, [link.inertial.source])}
        for geom in link.collisions:
            key = f'{link.name}/{geom.name}'
            contacts[key] = {
                field: {'value': getattr(geom.contact, field), 'source': origins.get(f'{key}/{field}', 'file')}
                for field in ('friction', 'restitution')
            }
    total = sum(m['kg'] for m in masses.values())
    if not contacts or total <= 0 or not isfinite(total):
        return None
    if articulated:
        if total > 20 or swept[0][2] < bounds[0][2] - 1e-6:
            return None  # Opening must not dip below the standing surface.
        # Scatter centres and sizes its support footprint using bounds, and
        # reserves the full 3D sweep against neighbours. Keep authored Z.
        bounds = [[*xy[:2], home[2]] for xy, home in zip(swept, bounds)]
    # SimReady's source +X datum is not the functional facing axis here:
    # the backrest lies on +Y, the sitter faces -Y.
    front = frame['front']
    if annotated and pid == 'objects/simready/chair_office_amf_black_a01':
        front = '-y'
    return Item(
        ref,
        package['kind'],
        category,
        tags,
        bounds,
        swept,
        front,
        sidecar['tier'],
        fixed,
        material,
        total,
        standing,
        obb,
        {'mass': masses, 'contacts': contacts},
        door_joint,
        articulated,
        mount,
    )


@dataclass(frozen=True)
class RoomCatalog:
    snapshot: str
    items: tuple[Item, ...]
    media: dict

    @classmethod
    def build(cls, index, cache, *, ids=None, offline=True, pause=2.0):
        """Resolve selected snapshot entries by exact digest; cache compact JSON.

        ``ids`` pins an explicit working set. Never turn network errors into a
        silently different snapshot. The default is cache-only, no Hub reads.
        """
        if index.get('tier') != 'public' or index.get('schema') != 1:
            raise ValueError('Expected public index schema 1')
        selection = sorted(set(ids if ids is not None else index['packages']))
        key = sha256(canonical([index, selection, 10]).encode()).hexdigest()
        cache = Path(cache)
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / f'{key}.json'
        # Check annotated fixtures even on cache hits: older caches can
        # silently omit a door after a patch release.
        cached = path.exists()
        required, items, media = {}, [], {}
        for pid in selection:
            annotated = pid in ANNOTATIONS and pid.startswith('fixtures/')
            if cached and not annotated and pid not in CEILING_MATERIALS:
                continue
            versions = index['packages'][pid]
            eligible = [
                v
                for v, r in versions.items()
                if r.get('yanked') is None and r['kind'] in ('object', 'fixture', 'hdri', 'material')
            ]
            if not eligible:
                if annotated:
                    raise ValueError(f'Annotated fixture {pid} has no available version')
                continue
            version = max(eligible, key=lambda v: (Version.parse(v).precedence, v))
            row = versions[version]
            ref = str(AssetRef(pid, version, PUBLIC, row['digest']))
            if pid in CEILING_MATERIALS:
                if not _reviewed(pid, Version.parse(version)):
                    raise ValueError(f'Ceiling material for {ref} requires review outside ^0.1.0')
                if cached:
                    continue
            if annotated:
                if not _reviewed(pid, Version.parse(version)):
                    raise ValueError(f'Annotated fixture {ref} requires review for this version')
                required[ref] = ANNOTATIONS[pid][1]
                if cached:
                    continue
            if row['kind'] in ('material', 'hdri'):
                media[pid] = ref
                continue
            if not offline:
                sleep(pause)
            package = resolve(ref, offline=offline, strict=True)
            sidecar = store.read_json(package.path / store.SIDECAR)['sidecar']
            item = inspect(ref, package.path, sidecar)
            if item:
                items.append(asdict(item))
        if not cached:
            data = {'snapshot': 'sha256:' + key, 'items': items, 'media': media}
        else:
            data = json.loads(path.read_text())
        if data['snapshot'] != 'sha256:' + key:
            raise ValueError('Catalogue snapshot mismatch')
        fixtures = {i['ref']: i for i in data['items'] if i['kind'] == 'fixture'}
        for ref, tag in required.items():
            item = fixtures.get(ref)
            if not item or tag not in item['tags'] or (tag == 'door' and not item.get('door_joint')):
                raise ValueError(f'Annotated fixture {ref} missing or incompatible with {tag} annotation')
        if not cached:
            with NamedTemporaryFile('w', dir=cache, delete=False) as f:
                f.write(canonical(data))
            Path(f.name).replace(path)
        return cls(data['snapshot'], tuple(Item(**i) for i in data['items']), data['media'])
