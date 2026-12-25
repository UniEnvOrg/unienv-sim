"""Apply a reviewed mass table to single-body recipes. No fetching, staging or version edits.

--packages is a local collection of resolved <id>/<version> directories.
With --refit ID the reviewed digest still identifies the resolved parent;
only the collider overrides in the recipe may differ. Always reload a private
candidate and compare it to that parent before offering an edit.
"""

import argparse
import csv
from dataclasses import replace
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np
from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdShade
import trimesh
from unienv_sim.assets import Asset
from unienv_sim.assets._kinematics import tensor
from unienv_sim.assets.importers.primitives import tensor_components
from unienv_sim.assets.importers.usd import _orthogonal
from unienv_sim.assets.validate import _tensor_problem
from unienv_sim_assets import bump, external, store
from unienv_sim_assets.publish import checks, common, stage
from unienv_sim_assets.publish.pack import record
from unienv_sim_assets.ref import Version, _package_id
from unienv_sim_assets.spec import package_digest, package_json, read_lock, read_spec

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from library.objects.simready import build_collision, mass_policy
from scripts.refit_colliders import _bindings

FIELDS = ('id', 'digest', 'link', 'mass_kg', 'inertia', 'basis')
OUTPUT = (*FIELDS, 'before_kg', 'after_kg', 'before_com', 'after_com', 'before_tensor', 'after_tensor',
          'overlap',
          'compatibility', 'bump', 'status', 'detail')


def read_table(path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"Expected {','.join(FIELDS)}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError('Expected six fields per row')
    if not rows or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Expected one row per package')
    return rows


def _parent(packages, spec, digest, refit):
    root = packages / spec.id
    for path in root.glob('*/manifest.json') if refit else [root / str(spec.version) / 'manifest.json']:
        hashes = {**store.read_json(path)['hashes'], 'manifest.json': record(path)['sha256']}
        if package_digest(hashes) == digest:
            if store._file_stats(path.parent).keys() != hashes.keys():
                raise ValueError('Resolved inventory differs from parent')
            store._verify(path.parent, hashes)
            return path.parent, hashes
    raise ValueError('No resolved package with the reviewed digest')


def _metadata(tree, spec, hashes):
    labels = checks.labels(spec, hashes.keys() | {'package.json', 'manifest.json'})
    data = package_json(replace(spec, licenses=labels))
    (tree / 'package.json').write_bytes(data)
    files = {**hashes, 'package.json': sha256(data).hexdigest()}
    manifest = stage.manifest_document(spec, files, {k: labels[k] for k in files if k in labels}, {})
    common.write(tree / 'manifest.json', manifest)
    return {**files, 'manifest.json': record(tree / 'manifest.json')['sha256']}


def _xml_frame(text):
    """Remove only contact geoms and meshes used exclusively by those geoms."""
    root = ET.fromstring(text)
    used = set()
    for body in root.iter('body'):
        for geom in body.findall('geom'):
            if geom.get('group') == '3' and (geom.get('contype'), geom.get('conaffinity')) != ('0', '0'):
                used.add(geom.get('mesh'))
                body.remove(geom)
    used -= {g.get('mesh') for g in root.iter('geom')}
    files, retained = set(), set()
    for assets in root.findall('asset'):
        for mesh in assets.findall('mesh'):
            if mesh.get('name', Path(mesh.get('file', '')).stem) in used:
                if mesh.get('file'):
                    files.add(mesh.get('file'))
                assets.remove(mesh)
            elif mesh.get('file'):
                retained.add(mesh.get('file'))
    return ET.canonicalize(ET.tostring(root), strip_text=True), files - retained


def _check_refit(parent, tree, source, old, new):
    changed = {k for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    collision_files = set()
    frames, metadata = [], []
    for root in (parent, tree):
        text = (root / source).read_text()
        data = store.read_json(root / 'package.json')
        data.pop('version')
        attr = data['attribution']
        if source == 'asset.usda':
            before, _, after = _bindings(text)
            frames.append((before, after))
            collision_files.add('collision.usda')
            for key in ('collision', 'generated'):
                attr['physics'].pop(key, None)
        else:
            frame, files = _xml_frame(text)
            frames.append(frame)
            collision_files.update(files)
        metadata.append(data)
    # Some GSO collision meshes remain pinned as external files even after
    # their geoms are replaced. Only ignore attribution for collision files.
    for data in metadata:
        attr = data['attribution']
        for file in collision_files:
            data['licenses'].pop(file, None)
        if 'modified' in attr:
            attr['modified'] = [f for f in attr['modified'] if f not in collision_files]
    allowed = collision_files | {source, 'package.json', 'manifest.json'}
    if not changed & (collision_files | {source}):
        raise ValueError('No collider refit found')
    if frames[0] != frames[1] or metadata[0] != metadata[1] or changed - allowed:
        raise ValueError(f"Changes outside collider refit: {sorted(changed - allowed) or 'source or metadata'}")
    print(f"Refit {metadata[0]['id']}: {', '.join(sorted(changed))}", file=sys.stderr)


def _prepare(directory, parent, tree, spec, lock, old, source, refit):
    inputs = {}
    for name, origin in spec.files.items():
        if origin.startswith('repo:'):
            inputs[name] = stage._plain_input(directory, None, name, origin)
        elif refit and old.get(name) != lock.files.get(name):
            # A restaged refit can replace an intake mesh, even at the same path.
            inputs[name] = parent.parent / str(spec.version) / name
        else:
            inputs[name] = parent / name
    for item in spec.external:
        for _, name, digest in external.external_files(item, lock.external[item.name]):
            if name in inputs or old.get(name) != digest:
                raise ValueError(f'External {name} differs from parent or overlaps another file')
            inputs[name] = parent / name
    for name, path in inputs.items():
        dest = tree / store._file_path(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    hashes = {n: record(tree / n)['sha256'] for n in inputs}
    new = _metadata(tree, spec, hashes)
    if refit:
        _check_refit(parent, tree, source, old, new)
        if lock.digest not in {package_digest(old), package_digest(new)}:
            raise ValueError('Lock digest is neither parent nor collider refit')
    elif new != old:
        raise ValueError('Recipe differs from locked parent: ' + ', '.join(
            k for k in old.keys() | new.keys() if old.get(k) != new.get(k)))
    locked = old if lock.digest == package_digest(old) else new
    if any(locked.get(k) != v for k, v in lock.files.items()):
        raise ValueError('Lock files disagree with the package digest')
    return hashes


def _body(asset, name):
    links = asset.intrinsic_ir.links
    if len(links) != 1:
        raise ValueError('Expected one free rigid link')
    link = links[0]
    if name != link.name and (not link.source or name != link.source.element_path):
        raise ValueError(f'Expected link {name}, found {link.name}')
    inertia = link.inertial
    if (not inertia or not np.isfinite([inertia.mass, *inertia.com]).all() or inertia.mass <= 0
            or _tensor_problem(inertia)):
        raise ValueError('Nonphysical link mass or tensor')
    return link


def _distribution(ir, link, mass, result):
    if result['inertia'] == 'scale':
        old = link.inertial
        return np.asarray(old.com), tensor(old.inertia) * (mass / old.mass)
    # G8's Manifold union uses the canonical pieces in link coordinates,
    # preserving double precision. Integrating the union counts overlap once.
    union = bump._union(ir, link.collisions)
    total = sum(bump._solid(ir, geom).volume for geom in link.collisions)
    result['overlap'] = max(0., 1 - union.volume / total)
    return union.center_mass, union.moment_inertia * (mass / union.volume)


def _usd(path, link, ir, mass, center, inertia, result):
    stage = Usd.Stage.Open(str(path))
    if (UsdGeom.GetStageMetersPerUnit(stage), UsdPhysics.GetStageKilogramsPerUnit(stage),
            UsdGeom.GetStageUpAxis(stage)) != (1, 1, 'Z'):
        raise ValueError('Expected SI, Z-up SimReady USD')
    prim = stage.GetPrimAtPath(link.source.element_path)
    bindings = tuple(material.GetPrim().GetName() for p in Usd.PrimRange(prim)
                     if p.HasAPI(UsdPhysics.CollisionAPI)
                     if (material := UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial('physics')[0]))
    # The gate is calibrated to the sum of volumes, not the union.
    mesh = trimesh.util.concatenate([bump._solid(ir, geom) for geom in link.collisions])
    mass_policy.gate(mass_policy.Package(result['id'], mesh.extents, mass,
                     (mass_policy.Link(mass, mesh.volume),), bindings, result['basis']))
    # The canonical single free body is rebased at the stage origin. Return
    # COM and tensor to the authored rigid frame, not to the hull's frame.
    layer = Sdf.Layer.OpenAsAnonymous(str(path))
    attrs = layer.GetPrimAtPath(prim.GetPath()).attributes
    if result['inertia'] == 'solid':
        transform = np.asarray(UsdGeom.XformCache().GetLocalToWorldTransform(prim)).T
        linear = transform[:3, :3]
        local = np.linalg.solve(linear, center - transform[:3, 3])
        rotation = _orthogonal(linear)
        _, com, moments, axes = build_collision._principal_mass(mass, local, rotation.T @ inertia @ rotation)
        attrs['physics:centerOfMass'].default = com
        attrs['physics:principalAxes'].default = axes
    else:
        diagonal = np.asarray(attrs['physics:diagonalInertia'].default, dtype=float)
        moments = build_collision._generated_diagonal_inertia(diagonal * (mass / link.inertial.mass))
    attrs['physics:mass'].default = mass
    attrs['physics:diagonalInertia'].default = moments
    return layer.ExportToString()


def _mjcf(path, link, mass, center, inertia, mode):
    text = path.read_text()
    root = ET.fromstring(text)
    body, = root.iter('body')
    if body.get('name') != link.name:
        raise ValueError('MJCF body does not match')
    compiler = root.find('compiler')
    if compiler is not None and compiler.get('inertiafromgeom') == 'true':
        text = re.sub(r'''inertiafromgeom\s*=\s*["']true["']''', 'inertiafromgeom="false"', text)
    # Once explicit, leave no competing geom mass or density declarations.
    amount = re.compile(r"""\s+(?:mass|density)\s*=\s*(?:"[^"]*"|'[^']*')""")
    text = re.sub(r'<geom\b[^>]*>', lambda m: amount.sub('', m[0]), text)
    old = body.find('inertial')
    if mode == 'scale' and old is not None and link.inertial.source == 'file':
        key = 'diaginertia' if 'diaginertia' in old.attrib else 'fullinertia'
        old.set(key, ' '.join(str(float(v) * mass / link.inertial.mass) for v in old.get(key).split()))
        old.set('mass', str(mass))
        element = old
    else:
        element = ET.Element('inertial', pos=' '.join(map(str, center)), mass=str(mass),
                             fullinertia=' '.join(map(str, tensor_components(inertia))))
    element.tail = None
    xml = ET.tostring(element, encoding='unicode')
    if old is not None:
        text, count = re.subn(r'<inertial\b[^>]*(?:/>|>\s*</inertial>)', xml, text)
    else:
        text, count = re.subn(r'(<body\b[^>]*>)(\s*)', lambda m: m[0] + xml + m[2], text)
    if count != 1:
        raise ValueError('Expected one MJCF body and at most one inertial')
    return text.replace('Collision-only inferred COM/tensor with legacy mass policy', 'Reviewed explicit inertia')


def _field(text, section, key, value):
    """Edit one scalar without serialising unrelated tables."""
    heading = f'[{section}]\n'
    if heading not in text:
        text = text.rstrip() + '\n\n' + heading
    prefix, body = text.split(heading)
    body, sep, suffix = body.partition('\n[')
    pattern = rf'^("?{key}"?\s*=\s*).+$'
    literal = json.dumps(value, ensure_ascii=False, allow_nan=False)
    body, count = re.subn(pattern, lambda m: m[1] + literal, body, flags=re.MULTILINE)
    if not count:
        body = body.rstrip() + f'\n{key} = {literal}\n'
    return prefix + heading + body + sep + suffix


def _notes(directory, spec, mass, result):
    text = (directory / 'package.toml').read_text()
    basis = result['basis']
    method = ('Uniform density over the union of the collision pieces.'
              if result['inertia'] == 'solid' else 'Original COM and principal axes; moments scaled by mass.')
    edits = {}
    if 'physics' in spec.attribution:
        text = _field(text, 'attribution.physics', 'mass_kg', mass)
        text = _field(text, 'attribution.physics', 'mass_basis', f'{basis} {method}')
    if 'mass' in spec.metadata or 'physics' not in spec.attribution:
        text = _field(text, 'metadata', 'mass', mass)
    if 'simulation_model' in spec.attribution:
        old = spec.attribution['simulation_model']
        match = re.match(r'Dynamic: [\d.e+-]+ kg from .*?not measurements\.', old)
        if not match:
            raise ValueError('Unrecognized mass derivation')
        revised = f'Dynamic: {mass} kg. {basis} {method}'
        text = _field(text, 'attribution', 'simulation_model', revised + old[match.end():])
        if 'DERIVATION.md' in spec.files:
            doc = (directory / 'DERIVATION.md').read_text()
            if doc.count(match[0]) != 1:
                raise ValueError('Inconsistent DERIVATION.md')
            edits['DERIVATION.md'] = doc.replace(match[0], revised)
    if 'mass' in spec.attribution or not {'physics', 'simulation_model'} & spec.attribution.keys():
        # Discard obsolete citations to the previous mass rule, not the scan credits.
        text = re.sub(r'(?ms)^\[attribution\.mass\]\n.*?(?=^\[|\Z)', '', text)
        text = _field(text, 'attribution.mass', 'method', basis)
        text = _field(text, 'attribution.mass', 'inertia', method)
    return {**edits, 'package.toml': text}


def _stale(tree, names, old, spec):
    masses = {old, spec.metadata.get('mass', old), spec.attribution.get('physics', {}).get('mass_kg', old)}
    numbers = {float(s) for n in masses for s in (n, f'{n:.6f}', f'{n:.8g}', f'{n:.6g}')}
    token = r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    # A vertex, index or version number is not a mass. Also check plain prose
    # and arbitrary new text payloads, not just known attribution fields.
    stated = re.compile(rf'(?i)(?:\bmass(?:_kg)?\b[\s:=\"\']*|(?<![.\w-])(?=(?:{token})\s*kg\b))'
                         rf'({token})(?![.\d])')
    bare = re.compile(r'(?<![.\w-])(\d+\.\d+(?:[eE][-+]?\d+)?)(?![.\w])')
    for name in names:
        path = tree / name
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue
        structured = path.suffix.lower() in {'.obj', '.mtl', '.usda', '.xml', '.json', '.toml'}
        if any(float(m[1]) in numbers for m in stated.finditer(text)) or (
                not structured and any(float(m[1]) in numbers for m in bare.finditer(text))):
            raise ValueError(f'Stale mass in {name}')


def revise(row, library, packages, refit, result):
    mass = float(row['mass_kg'])
    if not math.isfinite(mass) or mass < mass_policy.MIN_LINK_KG:
        raise ValueError(f'Expected finite mass >= {mass_policy.MIN_LINK_KG} kg')
    if row['inertia'] not in ('scale', 'solid') or not row['basis'].strip():
        raise ValueError('Expected scale or solid and a nonempty basis')
    directory = library / _package_id(row['id'])
    if not directory.resolve().is_relative_to(library):
        raise ValueError('Recipe outside library')
    spec = read_spec(directory / 'package.toml')
    lock = read_lock(directory / 'package.lock.json')
    if not refit and row['digest'] != lock.digest:
        raise ValueError('Wrong lock digest')
    if spec.id != row['id'] or spec.kind != 'object' or spec.sources.keys() != {'*'}:
        raise ValueError('Expected the matching single-source object recipe')
    source = spec.sources['*']
    if source != 'asset.usda' and not source.endswith('.xml'):
        raise ValueError('Expected SimReady USD or MJCF')
    if spec.files[source] != 'repo:' + source:
        raise ValueError('Expected an authored source next to package.toml')
    parent, old = _parent(packages, spec, row['digest'], refit)
    previous = Asset.load(parent)
    version = Version.parse(store.read_json(parent / 'package.json')['version'])
    with TemporaryDirectory() as tmp:
        tree = Path(tmp) / 'tree'
        hashes = _prepare(directory, parent, tree, spec, lock, old, source, refit)
        current = Asset.load(tree) if refit else previous
        link = _body(current, row['link'])
        before = link.inertial
        result.update(before_kg=before.mass, before_com=before.com, before_tensor=before.inertia)
        keep = row['inertia'] == 'scale' and math.isclose(mass, before.mass, rel_tol=1e-8)
        com, matrix = _distribution(current.intrinsic_ir, link, mass, result)
        if source == 'asset.usda':
            model = _usd(tree / source, link, current.intrinsic_ir, mass, com, matrix, result)
        else:
            model = _mjcf(tree / source, link, mass, com, matrix, row['inertia'])
        if keep:
            edits, new = {}, current
        else:
            edits = {source: model, **_notes(directory, spec, mass, result)}
            for name, text in edits.items():
                if name != 'package.toml' and spec.files[name] != 'repo:' + name:
                    raise ValueError(f'Expected repo:{name}')
                (tree / name).write_text(text)
                if name != 'package.toml':
                    hashes[name] = record(tree / name)['sha256']
            _metadata(tree, read_spec(tree / 'package.toml'), hashes)
            _stale(tree, [*spec.files, 'package.json', 'manifest.json', 'package.toml'], before.mass, spec)
            (tree / 'package.toml').unlink()
            new = Asset.load(tree)
        after = _body(new, row['link']).inertial
        result.update(after_kg=after.mass, after_com=after.com, after_tensor=after.inertia)
        if (not math.isclose(mass, after.mass, rel_tol=1e-7) or not np.allclose(com, after.com, atol=1e-7, rtol=1e-6)
                or np.linalg.norm(matrix - tensor(after.inertia)) > 1e-5 * np.linalg.norm(matrix)):
            raise ValueError('Canonical mass, centre or tensor did not round-trip')
        tolerance = bump.BumpTolerances(**spec.parity.get('tolerances', {}))
        report = bump.required_bump(previous, new, tolerances=tolerance)
        result.update(compatibility=report.required, bump=bump.release_bump(report.required, version),
                      status='keep' if keep else 'change')
        return {directory / k: v for k, v in edits.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('table', 'library', 'packages'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--report', type=Path, help='Defaults to TABLE.report.csv')
    parser.add_argument('--refit', action='append', default=[], metavar='ID')
    parser.add_argument('--write', action='store_true', help='Apply only if the entire table passes')
    args = parser.parse_args(argv)
    rows = read_table(args.table)
    if set(args.refit) - {r['id'] for r in rows}:
        parser.error('Unknown --refit id')
    report = args.report or args.table.with_suffix('.report.csv')
    if report.resolve() == args.table.resolve() or any(
            report.resolve().is_relative_to(root.resolve()) for root in (args.library, args.packages)):
        parser.error('Report cannot overwrite table, library or resolved packages')
    edits = {}
    failed = False
    with report.open('w', newline='') as f:
        writers = [csv.DictWriter(out, OUTPUT) for out in (sys.stdout, f)]
        for writer in writers:
            writer.writeheader()
        for row in rows:
            result = dict(row)
            try:
                edits.update(revise(row, args.library.resolve(), args.packages, row['id'] in args.refit, result))
            except Exception as exc:
                failed = True
                result.update(status='refused', detail=f'{type(exc).__name__}: {exc}')
            for writer in writers:
                writer.writerow(result)
            f.flush()
    if args.write and not failed:
        for path, text in edits.items():
            common.write_bytes(path, text.encode())
    if failed:
        print(f'No recipes written; see refused rows in {report}', file=sys.stderr)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
