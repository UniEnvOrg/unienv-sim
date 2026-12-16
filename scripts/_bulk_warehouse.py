"""NVIDIA Warehouse-01: reviewed CSV roots with local-only pinned dependencies."""
import csv
from dataclasses import dataclass, field
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote

import numpy as np
from pxr import Ar, Sdf, UsdGeom as Geom, UsdPhysics as Physics

from _bulk_artvip import author_hull, collision_topology
from _bulk_mdl import OMNI
from _bulk_usd_sources import Source, USD, closure, download, local_path, scrub
from _warehouse_mdl import parse_wrapper

REPO = 'nvidia/PhysicalAI-SimReady-Warehouse-01'
REV = 'c7fe115cb79c7ddbd0532630d7768b5736b0ecc4'
BASE = f'https://huggingface.co/datasets/{REPO}'
CSV = 'physical_ai_simready_warehouse_01.csv'
ONLINE = 'omniverse://simready.ov.nvidia.com/NVIDIA/Assets/simready_content/materials/physics/'
PHYSICS = {'cardboard', 'fabric', 'glass', 'metal', 'plastic', 'stone', 'wood'}


# Reviewed against the live SimReady geometry set at this revision.
REVIEWED = {
    'sm_cleaning_bottle_spray_a01_simready_01',
    'sm_convertiblesteelhandtruck_a02_red_01_physics',
    'sm_paint_container_jar_blue_b01_simready_01',
    'sm_paint_container_jar_green_b01_simready_01',
    'sm_paint_container_jar_green_c01_simready_01',
    'sm_paint_container_jar_peach_b01_simready_01',
    'sm_paint_container_jar_peach_c01_simready_01',
    'sm_paint_container_jar_pink_c01_simready_01',
    'sm_paint_container_jar_yellow_b01_simready_01',
    'sm_paint_container_tube_a02_simready_01',
    'sm_paint_container_tube_b02_simready_01',
    'sm_paint_container_tube_c01_simready_01',
    'sm_rackspecificationtable_a01_01_physics',
    'sm_rackspecificationtable_a03_01_physics',
    'sm_rackspecificationtable_a04_01_physics',
    'sm_rackspecificationtable_a06_01_physics',
    'sm_stationery_markers_alcohol_a01_simready_01',
    'sm_stationery_markers_alcohol_forest_green_a01_simready_01',
    'sm_stationery_markers_alcohol_light_blue_a01_simready_01',
    'sm_stationery_tacks_cork_a01_simready_01',
    'sm_tool_cutting_boxcutter_a01_simready_01',
    'sm_tool_cutting_scissors_a01_simready_01',
    'sm_tool_tape_duct_a01_simready_01',
}


def warehouse_index(data):
    """Keep original CSV IDs as selectors; never pick a sibling by extension."""
    index = {}
    for i, row in enumerate(csv.DictReader(io.StringIO(data.decode('utf-8-sig')))):
        path = PurePosixPath(row['relative_path'])
        if path.parts[:2] != ('Props', 'general') or row['classification'] not in (
                'Prop general', 'Prop general hand manipulation'):
            continue
        name = row['asset_name'].lower()
        if i == 0 and name == 'sm_accessory_eyeglasses_a01_simready_01' and not path.suffix:
            path = path.with_suffix('.usd')
        if ('..' in path.parts or '\\' in str(path) or path.suffix not in USD or name in index
                or path.stem.lower() != name):
            raise ValueError(f'Invalid or ambiguous Warehouse row: {name}')
        index[name] = (row['label'].lower().replace(' ', '_'), path, row['mass'])
    return index


def package_name(name, library):
    code = name.lower().removesuffix('_physics').removeprefix('sm_').removesuffix('_simready_01').removesuffix('_01')
    code = code.replace('rackspecificationtable_', 'rack_specification_table_')
    code = code.replace('convertiblesteelhandtruck_', 'convertible_steel_hand_truck_')
    code = code.replace('woodencrate_', 'wooden_crate_')
    for kind in ('objects', 'fixtures'):
        path = library / kind / 'simready' / code / 'package.toml'
        if path.is_file():
            import tomllib
            if tomllib.loads(path.read_text())['attribution'].get('source_id', '').lower() != name:
                return code + '_wh'
    return code


def block_online(path):
    """G3 scans *all* layers. Clear only the reviewed references in the intake copy.

    Before MDL scrub, restore the exact list ops in an anonymous copy of the
    saved layer and compare the entire layer to its original serialization.
    """
    layer = Sdf.Layer.FindOrOpen(str(path))
    before = layer.ExportToString()
    removed = {}
    for kind in sorted(PHYSICS):
        key = f'/RootNode/Materials/physics_{kind}'
        prim = layer.GetPrimAtPath(key)
        if not prim:
            continue
        url = f'{ONLINE}physics_{kind}.usda'
        expected = Sdf.ReferenceListOp.Create(prependedItems=[Sdf.Reference(url)])
        if prim.GetInfo('references') == expected:
            removed[key] = url
            prim.referenceList.ClearEditsAndMakeExplicit()
    if removed:
        layer.Save()
        check = Sdf.Layer.OpenAsAnonymous(str(path))
        for key, url in removed.items():
            prim = check.GetPrimAtPath(key)
            if not prim.referenceList.isExplicit or prim.referenceList.GetAppliedItems():
                raise ValueError('Unblocked online reference')
            prim.referenceList.ClearEdits()
            prim.referenceList.prependedItems = [Sdf.Reference(url)]
        if check.ExportToString() != before:
            raise ValueError('Unrelated edit during online physics scrub')
    return removed


def tiles(pattern, names):
    if pattern.count('<UDIM>') != 1:
        raise ValueError('Invalid UDIM pattern')
    expr = re.compile(re.escape(pattern).replace('<UDIM>', r'[1-9][0-9]{3}'))
    found = sorted(name for name in names if expr.fullmatch(name))
    if not found:
        raise ValueError(f'Missing UDIM tiles: {pattern}')
    return found


@dataclass
class WarehouseSource(Source):
    csv_mass: float | None = None
    removed: dict = field(default_factory=dict)
    hashes: list = field(default_factory=list)
    atlas: str = ''
    scale: float = 1.
    noun: str = ''


def _atlas(source):
    # These MDL-only assets have no Preview reader; _bulk_mdl synthesizes
    # the same st reader. The atlas requires the primvar on every bound mesh.
    from importlib.util import module_from_spec, spec_from_file_location
    path = Path(__file__).resolve().parents[1] / 'library/objects/simready/udim_atlas.py'
    spec = spec_from_file_location('udim_atlas', path)
    udim_atlas = module_from_spec(spec)
    spec.loader.exec_module(udim_atlas)
    folder = source.root.parent
    with TemporaryDirectory(dir=folder.parent) as temp:
        dest = Path(temp) / 'packed'
        result = udim_atlas.build(folder, source.root.name, dest, default_uv='st')
        for rel in result['modified']:
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file():
                before = sha256(target.read_bytes()).hexdigest()
                after = sha256((dest / rel).read_bytes()).hexdigest()
                source.hashes.append(f'{rel} (atlas): {before} -> {after}')
                if 'source/' + rel not in source.modified:
                    source.modified_sha256.append(before)
            (dest / rel).replace(target)
            if 'source/' + rel not in source.modified:
                source.modified.append('source/' + rel)
        source.root = folder / result['entry']
        source.atlas = result['attribution']


def _mesh_data(prim, cache):
    mesh = Geom.Mesh(prim)
    matrix = np.asarray(cache.GetLocalToWorldTransform(prim))
    points, counts, indices = collision_topology(mesh)
    return points @ matrix[:3, :3] + matrix[3, :3], counts, indices


def _projected_area(data, origin, basis, band):
    """Project the part of an authored collision surface inside the decal band."""
    import shapely
    import trimesh
    from unienv_sim.assets.importers.usd import _triangles
    vertices, counts, indices = data
    points = (vertices - origin) @ basis.T
    if (counts == 3).all():
        faces = indices.reshape(-1, 3)
    else:
        faces = []
        for polygon in np.split(indices, np.cumsum(counts)[:-1]):
            triangles = _triangles(points[polygon])
            if not triangles:
                raise ValueError('Invalid Warehouse collision polygon')
            faces.extend(polygon[triangles])
    if band:
        surface = trimesh.Trimesh(points, faces, process=False)
        for sign in (-1, 1):
            surface = surface.slice_plane([0, 0, sign * band], [0, 0, -sign])
            if not len(surface.faces):
                return shapely.Polygon()
        points, faces = surface.vertices, surface.faces
    polygons = shapely.polygons(points[:, :2][np.asarray(faces)])
    return shapely.union_all(polygons[shapely.area(polygons) > 0], grid_size=1e-6)


def planar_colliders(stage, stats):
    """Single-body Warehouse roots only; compare whole patches, not just corners."""
    cache = Geom.XformCache()
    active = {p: _mesh_data(p, cache) for p in stage.Traverse()
              if p.IsA(Geom.Mesh) and p.HasAPI(Physics.CollisionAPI)
              and Physics.CollisionAPI(p).GetCollisionEnabledAttr().Get()}
    planar = {}
    for prim, (points, _, indices) in active.items():
        used = points[np.unique(indices)]
        center = used.mean(0)
        shifted = used - center
        basis = np.linalg.svd(shifted, full_matrices=False)[2]
        if len(basis) == 3 and np.max(np.abs(shifted @ basis[2])) <= 1e-6:
            planar[prim] = center, basis
    slabs = set()
    for prim, (center, basis) in planar.items():
        patch = _projected_area(active[prim], center, basis, 0.)
        for other, data in active.items():
            if other in planar:
                continue  # A backing must itself remain solid.
            backing = _projected_area(data, center, basis, .002)
            if not patch.is_empty and backing.buffer(1e-6).covers(patch):
                Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
                stats.setdefault('backed_planar_colliders', []).append(
                    f'{str(prim.GetPath())[1:]} backed by {str(other.GetPath())[1:]}')
                break
        else:
            slabs.add(prim)
    return slabs


def marker_hulls(stage, stats):
    """One solid per authored pen subtree and one for the common holder."""
    import trimesh
    from scipy.spatial import ConvexHull
    root = stage.GetDefaultPrim()
    geometry = root.GetPath().AppendChild('Geometry')
    cache = Geom.XformCache()
    to_link = cache.GetLocalToWorldTransform(root).GetInverse()
    groups, sources = {}, []
    for prim in stage.Traverse():
        if not (prim.HasAPI(Physics.CollisionAPI) and Physics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()):
            continue
        path = prim.GetPath()
        if not prim.IsA(Geom.Mesh) or not path.HasPrefix(geometry):
            raise ValueError(f'Unexpected marker collider: {path}')
        group = path.MakeRelativePath(geometry).GetPrefixes()[0].name
        if not re.fullmatch(r'sm_stationery_markers_alcohol_[a-z_]+_a01_0[12]', group):
            raise ValueError(f'Unexpected marker group: {group}')
        matrix = np.asarray(cache.GetLocalToWorldTransform(prim) * to_link)
        points, _, indices = collision_topology(Geom.Mesh(prim))
        groups.setdefault(group, []).append(points[np.unique(indices)] @ matrix[:3, :3] + matrix[3, :3])
        sources.append(prim)
    holder = 'sm_stationery_markers_alcohol_box_a01_01'
    if len(groups) != 13 or holder not in groups or any(
            len(parts) != (2 if key == holder else 6) for key, parts in groups.items()):
        raise ValueError('Expected twelve six-mesh pens and one two-mesh holder')
    for index, parts in enumerate(groups.values()):
        # Hull at USD point precision. Keep tiny triangles on the rounded
        # ends: removing them in a mesh cleanup pass opens the surface.
        vertices = np.concatenate(parts).astype(np.float32)
        hull = trimesh.Trimesh(vertices, ConvexHull(vertices).simplices, process=False)
        hull.remove_unreferenced_vertices()
        hull.fix_normals()
        if not hull.is_volume:
            raise ValueError('Non-solid marker hull')
        author_hull(stage, root, index, hull)
    for prim in sources:
        Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
    stats['marker_hulls'] = len(groups)
    return [str(prim.GetPath()) for prim in sources]


class Warehouse:
    revision = REV

    def __init__(self, mirror=None):
        self.mirror = mirror.resolve() if mirror else None
        self.csv = self.read(CSV)
        if sha256(self.csv).hexdigest() != 'f2bda7a5e6b1e80e5ce588ce678ec381fe4819b76250e28ca9c01860ca7d73c8':
            raise ValueError('Unexpected Warehouse CSV hash')
        self.index = warehouse_index(self.csv)

    def read(self, key):
        if self.mirror:
            return local_path(self.mirror, self.mirror, key).read_bytes()
        return download(f'{BASE}/resolve/{REV}/' + quote(key))

    def tile_names(self, key):
        parent = key.parent
        if self.mirror:
            folder = local_path(self.mirror, self.mirror, str(parent))
            names = [p.name for p in folder.iterdir() if p.is_file()]
        else:
            url = f'https://huggingface.co/api/datasets/{REPO}/tree/{REV}/' + quote(str(parent))
            entries = json.loads(download(url))
            if len(entries) >= 1000:
                raise ValueError('UDIM directory listing may be incomplete')
            names = [PurePosixPath(p['path']).name for p in entries if p['type'] == 'file']
        return tiles(key.name, names)

    def entry(self, name):
        if name not in REVIEWED:
            raise ValueError('Outside reviewed Warehouse scope')
        return self.index[name]

    def fetch(self, name, folder, pins):
        if not isinstance(Ar.GetUnderlyingResolver(), Ar.DefaultResolver):
            raise ValueError('Warehouse requires the local USD resolver')
        family, root, mass = self.entry(name)
        pins.check(CSV, self.csv)
        folder = folder.resolve()
        src = WarehouseSource(folder / root.name, f'{BASE}/blob/{REV}/' + quote(str(root)), '',
                              csv_mass=float(mass) if mass else None)
        if name == 'sm_tool_cutting_boxcutter_a01_simready_01':
            src.scale = .1  # reviewed 1.642 m -> 164 mm
        if name == 'sm_stationery_markers_alcohol_a01_simready_01':
            src.noun = 'marker set'
        tiled = set()

        def read(path):
            key = str(root.parent / path.relative_to(folder))
            data = self.read(key)
            return data, pins.check(key, data)

        def module(path, ref):
            if ref in OMNI:
                return ref
            mdl = local_path(folder, path.parent, ref)
            if mdl.suffix != '.mdl':
                raise ValueError('mdl-wrapper: invalid source')
            data, _ = read(mdl)
            defaults = parse_wrapper(data.decode('utf-8'), mdl.stem)
            for key, val in defaults.items():
                if isinstance(val, Sdf.AssetPath) and val.path:
                    tex = local_path(folder, mdl.parent, val.path)
                    if tex.suffix.lower() not in ('.png', '.jpg') or '<UDIM>' in tex.name:
                        raise ValueError('mdl-wrapper: unexpected texture type')
                    fetch_one(tex)
                    defaults[key] = Sdf.AssetPath(val.path, str(tex))
            return defaults

        def fetch_one(path):
            if path.is_file():
                return
            if path.suffix.lower() not in USD | {'.png', '.jpg'}:
                raise ValueError(f'Forbidden Warehouse dependency: {path.name}')
            data, digest = read(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if path == src.root:
                src.original_sha256 = digest
            if path.suffix.lower() not in USD:
                return
            removed = block_online(path)
            src.removed.update(removed)
            assets = {}
            changed, scripts, refs = scrub(path, mdl_assets=assets, full_paths=True)
            rel = path.relative_to(folder).as_posix()
            if assets:
                src.mdl_assets[rel] = {site: module(path, ref) for site, ref in assets.items()}
            if removed or changed:
                src.modified.append('source/' + rel)
                src.modified_sha256.append(digest)
                src.hashes.append(f'{rel}: {digest} -> {sha256(path.read_bytes()).hexdigest()}')
                src.scripts.extend(scripts)
                src.mdl_paths.extend(refs)

        def expand(path):
            names = self.tile_names(root.parent / path.relative_to(folder))
            paths = [path.with_name(name) for name in names]
            tiled.update(paths)
            return paths

        closure(src.root, fetch_one, expand=expand)
        if tiled:
            _atlas(src)
            for tile in tiled:
                tile.unlink()
            closure(src.root)
        return src
