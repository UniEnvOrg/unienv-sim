"""Interpret a loose triangle mesh as one rigid link, with cached derived geometry."""

from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory

import numpy as np

from ..cache_store import cache_home, entry_lock, lock, mark_used, start_expiry
from ..loss_policy import LOSS_POLICY_VERSION
from .._resources import _resource_hashes, dependencies
from ..convert import AssetError, Diagnostic, ImportResult, LossEntry, LossReport, native_exception
from ..ir import AssetIR, Box, CollisionGeom, Inertial, Link, Mesh, PBRMaterial, Provenance, VisualGeom
from ..mesh_options import MeshImport
from ...scene.spec import Pose
from .primitives import Findings, Location, name_for, solid_mesh, tensor_components, vec


class MeshImporter:
    formats = ('obj', 'stl', 'ply', 'dae', 'off', 'fbx')
    version = '5'  # discard cached OBJ imports with lost material names

    def load(self, path: Path, *, mesh: MeshImport | None = None) -> ImportResult:
        path = Path(path).resolve()
        options = MeshImport() if mesh is None else mesh
        f = Findings(path)
        fmt = path.suffix.lower()[1:]
        if fmt == 'fbx':
            f.add('error', 'MESH_FBX_UNSUPPORTED', 'FBX has no in-process importer', None,
                  'Export to GLB or OBJ in Blender, then load that file.')
            f.check()
        try:
            import trimesh as t

            root = cache_home()
            packages = ['trimesh', 'numpy', 'scipy']
            if fmt == 'dae':
                packages.append('pycollada')
            if options.collision == 'convex_decomposition':
                packages.append('coacd')
            versions = {package: version(package) for package in packages}
            refs = _resource_hashes(path, root / 'exports' / '.resources')
            digest = sha256(json.dumps([LOSS_POLICY_VERSION, self.version, versions, asdict(options), refs], sort_keys=True).encode()).hexdigest()
            directory = root / 'meshes' / digest
            marker = directory / '.mesh.json'
            start_expiry(root)
            with lock(entry_lock(directory)):
                if marker.is_file():
                    try:
                        cached = json.loads(marker.read_text(encoding='utf-8'))
                        ir = AssetIR.from_dict(cached['ir'])
                        if all(not isinstance(g.geometry, Mesh) or Path(g.geometry.path).is_file()
                               for link in ir.links for g in (*link.visuals, *link.collisions)):
                            result = ImportResult(ir, tuple(Diagnostic(**d) for d in cached['diagnostics']),
                                                  LossReport(tuple(LossEntry(**e) for e in cached['loss'])))
                            mark_used(directory)
                            return result
                    except (KeyError, ValueError, TypeError, OSError):
                        pass
                    from shutil import rmtree
                    rmtree(directory)
                source_hash = dict(refs)[str(path)]
                if source_hash is None:
                    raise FileNotFoundError(path)
                with TemporaryDirectory(prefix='.mesh-', dir=directory.parent) as stage:
                    staged = Path(stage)
                    payload = staged / 'data'
                    payload.mkdir()
                    result = self._build(t, f, options, fmt, source_hash, payload, directory)
                    if _resource_hashes(path, root / 'exports' / '.resources') != refs:
                        raise OSError('mesh source or a side file changed while importing; retry with stable inputs')
                    (payload / marker.name).write_text(json.dumps({'ir': result.ir.to_dict(),
                        'diagnostics': [asdict(d) for d in result.diagnostics],
                        'loss': [asdict(e) for e in result.loss.entries]}, allow_nan=False), encoding='utf-8')
                    payload.rename(directory)
                mark_used(directory)
                return result
        except AssetError:
            raise
        except (PackageNotFoundError, ImportError) as exc:
            extra = 'mesh-decomposition' if options.collision == 'convex_decomposition' else 'mesh'
            f.add('error', 'MESH_DEPENDENCY', str(exc), None, f'Install unienv-sim[{extra}].',
                  native=native_exception('Python', exc))
        except Exception as exc:
            f.add('error', 'MESH_READ', f'Could not import {fmt.upper()} triangles: {exc}', None,
                  'Check the file, side resources, and that the asset contains finite, non-degenerate triangles.',
                  native=native_exception('CoACD' if type(exc).__module__.startswith('coacd') else 'trimesh', exc))
        f.check()

    def _build(self, t, f, options, fmt, digest, staged, directory):
        from ..exporters._mesh import Y_TO_Z

        if fmt == 'ply':
            _check_ply(f)
        scene = _obj_scene(t, f.path) if fmt == 'obj' else t.load_scene(f.path, process=False)
        materials = _mtl(f) if fmt == 'obj' else {}
        transform = np.eye(4)
        transform[:3, :3] = options.unit * np.asarray({
            'x': ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
            'y': ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
            'z': ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        }[options.up])
        used, suffixes, visuals, positions, triangles = set(), {}, [], [], []
        offset = 0

        def store(mesh, filename):
            # The IR GLB reader interprets file coordinates as Y-up. Visuals
            # and collisions were already moved into the Z-up link frame.
            scene = t.Scene()
            scene.add_geometry(mesh, transform=Y_TO_Z.T)
            (staged / filename).write_bytes(t.exchange.gltf.export_glb(scene))
            return Mesh(str(directory / filename))

        for node in sorted(scene.graph.nodes_geometry, key=str):
            placement, name = scene.graph[node]
            original = scene.geometry[name]
            if not isinstance(original, t.Trimesh) or not len(original.faces):
                continue
            loc = Location(f'mesh[{node!r}]')
            mesh = original.copy().apply_transform(transform @ placement)
            if not np.isfinite(mesh.vertices).all() or not mesh.nondegenerate_faces().any():
                f.add('error', 'MESH_INVALID_TRIANGLES', 'mesh contains no finite non-degenerate triangles', loc,
                      'Repair the indexed triangle geometry before importing.')
                continue
            geom = store(mesh, f'visual-{len(visuals):05d}.glb')
            material = materials.get(getattr(getattr(mesh.visual, 'material', None), 'name', None))
            visual_name = str(original.metadata.get('name') or node)
            visuals.append(VisualGeom(name_for(visual_name, used, suffixes), geom, material=material, source=f.source(loc)))
            positions.append(np.asarray(mesh.vertices))
            triangles.append(np.asarray(mesh.faces) + offset)
            offset += len(mesh.vertices)
        if not visuals:
            f.add('error', 'MESH_NO_TRIANGLES', 'file contains no triangle meshes', None, 'Triangulate and export a surface mesh.')
        f.check()

        # Strip materials/UV seams before testing volume: STL triangle soup
        # and UV-split OBJ vertices can still represent a closed surface.
        surface = t.Trimesh(vertices=np.concatenate(positions), faces=np.concatenate(triangles), process=True)
        surface.update_faces(surface.unique_faces() & surface.nondegenerate_faces())
        solid, used_hull, winding_change = solid_mesh(surface)
        hull = solid if used_hull else None
        loc = Location('inertial')
        hint = 'Supply explicitly authored mass properties to control the dynamics.'
        inertial = None
        if solid is None:
            f.loss('MESH_INERTIA_NO_VOLUME', 'derived_inertia', 'the surface has no usable positive volume'
                   + (f'; {winding_change}' if winding_change else ''), loc, hint)
        else:
            props = solid.mass_properties
            density = options.density or 1000.
            mass = options.mass if options.mass is not None else props.volume * density
            inertial = Inertial(float(mass), vec(props.center_mass), tensor_components(props.inertia * (mass / props.mass)), 'computed')
            assumed = f'using {mass:g} kg authored mass' if options.mass is not None else f'at {density:g} kg/m³'
            f.loss('MESH_INERTIA_CONVEX_HULL' if used_hull else 'MESH_INERTIA_DERIVED', 'derived_inertia',
                   f'computed inertia from mesh volume {assumed}'
                   + ('; used the convex hull of the non-volume surface' if used_hull else '')
                   + (f'; {winding_change}' if winding_change else ''), loc, hint, action='approximated')

        source = f.source(Location('collision'))
        method = options.collision
        collisions = []
        if method == 'mesh':
            collisions.append(CollisionGeom('collision', store(surface, 'collision.glb'), mesh_approximation='mesh', source=source))
        elif method != 'none':
            f.loss('MESH_COLLISION_DERIVED', 'derived_collision', f'derived collision geometry using {method}',
                   Location('collision'), 'Choose MeshImport.collision explicitly to change this approximation.', action='approximated')
            if method == 'convex_hull':
                hull = hull if hull is not None else _convex_hull(surface)
                if hull is not None:
                    collisions.append(CollisionGeom('collision', store(hull, 'collision.glb'),
                                                    mesh_approximation='convex_hull', source=source))
                else:
                    f.add('warning', 'MESH_COLLISION_DEGENERATE', 'convex hull has no volume; used a thin bounding box instead',
                          Location('collision'), 'Use mesh collision for a fixed surface, or supply a solid hull.')
            elif method == 'convex_decomposition':
                import coacd

                pieces = coacd.run_coacd(coacd.Mesh(np.asarray(surface.vertices), np.asarray(surface.faces, dtype=np.int32)), seed=0)
                if not pieces:
                    raise ValueError('CoACD did not produce any convex pieces')
                for index, (v, faces) in enumerate(pieces):
                    name = f'collision_{index:03d}'
                    geom = store(t.Trimesh(vertices=v, faces=faces, process=False), name + '.glb')
                    collisions.append(CollisionGeom(name, geom, mesh_approximation='convex_hull', source=source))
            if not collisions:
                lower, upper = surface.bounds
                collisions.append(CollisionGeom('collision', Box(vec(np.maximum(upper - lower, 1e-4))),
                                                origin=Pose(vec((upper + lower) * .5)), source=source))
        name = f.path.stem
        ir = AssetIR(name, name, (Link(name, inertial, tuple(visuals), tuple(collisions), f.source(None)),),
                     provenance=Provenance(str(f.path), fmt, digest, type(self).__name__, self.version, options))
        if inertial is None and collisions:
            from ..repair import derive_missing_inertia
            from .._resources import bind

            # Cached collision meshes are still in the staging directory here.
            paths = {g.geometry.path: staged / Path(g.geometry.path).name for g in collisions if isinstance(g.geometry, Mesh)}
            ir = derive_missing_inertia(bind(ir, paths), f, density=options.density or 1000., mass=options.mass)
            ir = bind(ir, {})
        return f.result(ir)


def _obj_scene(t, path):
    options = dict(process=False, group_material=False, split_objects=True, split_groups=True)
    obj = t.exchange.obj
    if getattr(obj.load_obj, '__module__', None) == obj.__name__:
        return t.load_scene(path, **options)

    # Importing Genesis can replace the process-wide OBJ loader. Its material
    # names no longer match usemtl, so our MTL lookup would silently fail.
    # Invoke Trimesh's original codec locally without changing either loader.
    codec = getattr(obj, '_obj_loaders', {}).get('obj')
    if codec is None or codec is obj.load_obj:
        raise RuntimeError('Trimesh OBJ loader was replaced and the original codec is unavailable; '
                           'OBJ material names would be lost')
    with path.open('rb') as stream:
        parsed = codec(stream, resolver=t.resolvers.FilePathResolver(path), **options)
    return t.load_scene(parsed, process=False)


def _convex_hull(surface):
    from scipy.spatial import QhullError

    if len(surface.vertices) < 4 or np.linalg.matrix_rank(surface.vertices - surface.vertices[0]) < 3:
        return None
    try:
        return surface.convex_hull
    except (QhullError, ValueError):
        return None


def _check_ply(f):
    with f.path.open('rb') as stream:
        header = stream.read(1024 * 1024).split(b'end_header', 1)[0]
    props = {line.split()[-1] for line in header.splitlines() if line.startswith(b'property ') and line.split()}
    if {b'f_dc_0', b'scale_0', b'rot_0', b'opacity'} <= props:
        f.add('error', 'MESH_PLY_SPLAT', 'PLY contains Gaussian splats, not a rigid triangle mesh', Location('vertex'),
              'Use SplatSpec or SplatBackdrop instead of Asset.load.')
        f.check()


def _mtl(f):
    materials = {}
    texture_keys = {'map_kd': 'base_color_texture', 'map_pm': 'metallic_texture', 'map_pr': 'roughness_texture',
                    'map_d': 'opacity_texture', 'norm': 'normal_texture', 'map_ke': 'emissive_texture'}
    for ref in dependencies(f.path):
        path = f.path.parent / ref
        if not path.is_file():
            f.add('warning', 'MESH_MTL_NOT_FOUND', f'missing material library {ref!r}', Location('mtllib'),
                  'Place the MTL beside the OBJ or correct mtllib.')
            continue
        name, fields, start = None, {}, 0
        for line, text in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            args = shlex.split(text, comments=True)
            if not args:
                continue
            key, *args = args
            key = key.lower()
            if key == 'newmtl':
                if name is not None:
                    materials[name] = _material(f, name, fields, path, start, texture_keys)
                name, fields, start = ' '.join(args), {}, line
            elif name is not None:
                fields[key] = (args, line)
        if name is not None:
            materials[name] = _material(f, name, fields, path, start, texture_keys)
    return materials


def _material(f, name, fields, path, line, texture_keys):
    location = Location(f'newmtl {name}', line, str(path))

    def numbers(key, default):
        args, at = fields.get(key, ((), line))
        if key not in fields:
            return default
        try:
            values = tuple(float(x) for x in args[:len(default)])
            if len(values) == len(default) and np.isfinite(values).all():
                return values
        except ValueError:
            pass
        f.add('warning', 'MESH_MTL_VALUE', f'invalid {key} for {name!r}; used {default}', Location(key, at, str(path)),
              'Supply finite numeric material properties.')
        return default

    maps = {}
    for key, channel in texture_keys.items():
        args, at = fields.get(key, ((), line))
        if args:
            # Quoted filenames or standard MTL map parameters followed by a filename.
            texture = (path.parent / args[-1]).resolve()
            if texture.is_file():
                maps[channel] = str(texture)
            else:
                f.add('warning', 'TEXTURE_NOT_FOUND', f'missing {channel}: {texture}', Location(key, at, str(path)),
                      'Place the texture beside the MTL or correct its map path.')
    exponent, = numbers('ns', (0.,))
    if 'pr' not in fields and 'ns' in fields:
        f.add('info', 'MESH_MTL_PHONG', 'mapped Phong Ns to roughness sqrt(2 / (Ns + 2))', location,
              'Set the PBR Pr field to author roughness directly.')
    roughness, = numbers('pr', (float(np.sqrt(2 / (max(0., exponent) + 2))),))
    metallic, = numbers('pm', (0.,))
    transparency, = numbers('tr', (0.,))
    alpha, = numbers('d', (1. - transparency,))
    rgb = numbers('kd', (1., 1., 1.))
    return PBRMaterial(name, (*rgb, alpha), metallic=metallic, roughness=roughness,
                       emissive=numbers('ke', (0., 0., 0.)), alpha_mode='blend' if alpha < 1 or 'opacity_texture' in maps else 'opaque',
                       source=f.source(location), **maps)
