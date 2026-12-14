"""Restage changed public library packages and check their home in CPU MuJoCo."""
import argparse
import os
import shutil
from contextlib import closing
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory

import numpy as np
from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.manifest import package_tier, read_manifest
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state.fields import JOINT_POS
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim.state.layout import joint_slices
from unienv_sim_assets.publish import checks, frame
from unienv_sim_assets.publish.catalog import Catalog
from unienv_sim_assets.publish.common import LOCK, NO_PHYSICS, REPOS, SIDECAR
from unienv_sim_assets.publish.pack import record
from unienv_sim_assets.publish.stage import stage
from unienv_sim_assets.ref import AssetRef, Version, parse_ref
from unienv_sim_assets.spec import package_digest, read_lock, read_spec
from unienv_sim_assets.store import read_json

# Explicit non-input docs only; match the exclusions in stock-asset-smoke.yml.
DOCS = frozenset({
    'README.md', 'layouts/README.md', 'objects/simready/README.md',
    'robots/assembled/FR3-mount-audit.md',
    'robots/assembled/fr3__robotiq_2f85/README.md', 'robots/assembled/marvin_ccs_696_dual/README.md',
})
NO_NATIVE_CHECKS = 3  # distinct from staging or native failure; never a successful smoke


class Unsupported(Exception):
    """A public, credential-free job cannot obtain these package inputs."""


def tracked_files(library):
    paths = check_output(['git', 'ls-tree', '-r', '--name-only', '-z', 'HEAD', '--', str(library)])
    return [Path(os.fsdecode(name)) for name in paths.split(b'\0') if name]


def changed(base, library, files):
    packages = {path.parent for path in files if path.name == 'package.toml'}
    paths = check_output(['git', 'diff', '--name-only', '--no-renames', '-z', base, 'HEAD', '--', str(library)])
    ids = set()
    for name in filter(None, paths.split(b'\0')):
        path = Path(os.fsdecode(name))
        if path.relative_to(library).as_posix() in DOCS:
            continue
        parent = next((p for p in path.parents if p in packages), None)
        if parent is not None:
            ids.add(parent.relative_to(library).as_posix())
        if path.name == 'package.toml' and path.parent not in packages:
            print(f'UNSUPPORTED {path.parent.relative_to(library)}: no package at HEAD', flush=True)
    return sorted(ids)


def _checkout_copy(files, library, target):
    # Only checked-in plain inputs. Copy worktree bytes rather than Git blobs
    # so Git LFS inputs (if any) are materialized, never resolve symlinks.
    for path in files:
        resolved = path.absolute()
        if path.is_symlink() or resolved.resolve() != resolved or not path.is_file():
            raise ValueError(f'Expected plain checked-out file: {path}')
        dest = target / path.relative_to(library)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)


def _published(catalog, ref):
    version = Version.parse(ref.spec.removeprefix('='))
    index = catalog.snapshot('public').index
    checks.check_published_digest(index, ref.id, version, ref.digest)
    return str(version) in index['packages'].get(ref.id, {})


def _collect(id, library, catalog, planned, visiting=frozenset()):
    if id in visiting:
        raise ValueError(f'Cyclic checked part pins at {id}')
    if id in planned:
        return planned[id]
    spec = read_spec(library / id / 'package.toml')
    if spec.id != id:
        raise ValueError(f'Package id {spec.id!r} differs from its library path {id!r}')
    if package_tier(spec.licenses.values()) != 'public':
        raise Unsupported('not a public package')
    lock = read_lock(library / id / LOCK)
    if package_digest(lock.all_files(spec.external), alias_parts=lock.parts if spec.alias else None) != lock.digest:
        raise ValueError(f'{id}: committed lock digest does not match its file inventory')
    published_ref = AssetRef(id, str(spec.version), REPOS['public'], lock.digest)
    published = _published(catalog, published_ref)
    if not published and any(src.startswith('intake:') for src in spec.files.values()):
        raise Unsupported(f'{id}@{spec.version} has private intake and no published archive at {lock.digest}')
    for text in lock.parts.values():
        ref = parse_ref(text)
        if ref.repo != REPOS['public']:
            raise Unsupported(f'{id} has a non-public part pin: {text}')
        if not ref.digest:
            raise ValueError(f'{id}: part pin has no digest: {text}')
        author = library / ref.id
        if _published(catalog, ref):
            if ((author / 'package.toml').is_file() and ref.matches(read_spec(author / 'package.toml').version)
                    and read_lock(author / LOCK).digest != ref.digest):
                raise ValueError(f'{id}: library part conflicts with the immutable public pin {text}')
            continue
        if not (author / 'package.toml').is_file():
            raise ValueError(f'{id}: exact part pin is neither published nor in the library: {text}')
        part, pin = _collect(ref.id, library, catalog, planned, visiting | {id})
        if not ref.matches(part.version) or ref.digest != pin.digest:
            raise ValueError(f'{id}: library part does not match exact pin {text}')

    planned[id] = spec, lock
    return spec, lock


def _recover_inputs(spec, lock, catalog, work):
    """Build stock stage's intake directory solely from exact public archives."""
    inputs = {name: src.removeprefix('intake:') for name, src in spec.files.items() if src.startswith('intake:')}
    if inputs:
        id = spec.id
        published_ref = AssetRef(id, str(spec.version), REPOS['public'], lock.digest)
        tree, _ = catalog.locate(str(published_ref), work / 'archives', published=True)
        for name, relative in inputs.items():
            src, dest = tree / name, work / 'archive-inputs' / relative
            digest = record(src)['sha256']
            if digest != lock.files[name] or dest.exists() and digest != record(dest)['sha256']:
                raise ValueError(f'{id}: archive intake bytes differ from the lock for {name}')
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)


def _frames(asset):
    frames = {f.name: f for f in asset.intrinsic_ir.frames}
    if asset.interface:
        frames.update(asset.interface.frames)
    return frames


def _pads(asset):
    package = read_json(asset.manifest.path.parent / 'package.json')
    frames = _frames(asset)
    result = {name: (frames[name].link, frames[name].origin) if name in frames else (name, Pose())
              for name in (package.get('frame') or {}).get('pads', ())}
    if asset.composition:
        for part, child in asset.composition.parts.items():
            names = {inner: outer for outer, (owner, inner) in asset.composition_names.items() if owner == part}
            result.update({f'{part}/{name}': (names[link], origin) for name, (link, origin) in _pads(child).items()})
    return result


def _native_home(asset, spec):
    ir = asset.intrinsic_ir
    key = ir.default_keyframe or 'home'
    home = ir.keyframes.get(key, {})
    scene = (SceneSpec(.01, robots=[RobotSpec('asset', asset, initial_joint_positions=home)])
             if ir.movable_joints and asset.intrinsic_scale == 1 and asset.intrinsic_mass is None
             else SceneSpec(.01, objects=[ObjectSpec('asset', asset, fixed=asset.intrinsic_mass is None)]))
    frames, declaration = _frames(asset), spec.frame or {}
    mount = [declaration[k] for k in ('mount_face', 'mount_to') if declaration.get(k)]
    tcp = [name for name in frames if name == 'tcp' or name.startswith('tcp_') or name.endswith('_tcp')]
    pads = _pads(asset)
    expected = link_pose_map(ir, home)
    with closing(make_world(scene, physics='mujoco', device='cpu', render=False)) as world:
        initialize(world, seed=0)
        model, data = world.native_snapshot(0)
        index = world.index['asset']
        bodies = dict(zip(index.body_names, index.native_body_ids))
        if home:
            q = world.state()['asset'][JOINT_POS][0]  # MuJoCo qpos in canonical joint order
            for name, (start, width, _, _) in joint_slices(ir).items():
                if name in home:
                    np.testing.assert_allclose(q[start:start + width], np.atleast_1d(home[name]), atol=1e-6, rtol=0, err_msg=name)

        def check_pose(name, link, offset):
            body = bodies.get(link, -1)
            if body < 0:
                raise ValueError(f'{name}: no loaded MuJoCo body for {link}')
            actual = matrix(Pose(tuple(data.xpos[body]), tuple(data.xquat[body]))) @ matrix(offset)
            np.testing.assert_allclose(actual, matrix(expected[link]) @ matrix(offset), atol=1e-4, rtol=0, err_msg=name)
            return actual

        landmarks = {name: check_pose(name, frames[name].link, frames[name].origin) for name in (*mount, *tcp)}
        if mount and (result := frame._mount_face(spec.kind, landmarks, declaration))['status'] == 'failed':
            raise ValueError(f'Mount face: {result}')
        explicit = set(model.pair_geom1) | set(model.pair_geom2)
        for name, (link, offset) in pads.items():
            check_pose(name, link, offset)
            body = bodies[link]
            start, count = model.body_geomadr[body], model.body_geomnum[body]
            if not any(model.geom_contype[i] or model.geom_conaffinity[i] or i in explicit
                       for i in range(start, start + count)):
                raise ValueError(f'{name}: no active MuJoCo collider on {link}')
    return (f'home={key if home else "default coordinates"}; mount={mount or "not declared"}; '
            f'tcp={tcp or "not declared"}; pads={sorted(pads) or "not declared"}')


def smoke(ids, library, work, catalog):
    # 'library' is an owned scratch copy. Only stage() writes its lockfiles.
    (work / 'archives').mkdir()
    planned, supported = {}, set()
    for id in ids:
        candidate = dict(planned)
        try:
            _collect(id, library, catalog, candidate)
        except Unsupported as exc:
            print(f'UNSUPPORTED {id}: {exc}', flush=True)
        else:
            planned = candidate
            supported.add(id)
    if not supported:
        return 0
    for spec, lock in planned.values():
        _recover_inputs(spec, lock, catalog, work)
    out = work / 'stage'
    inputs = work / 'archive-inputs'
    envelopes = stage(planned, library=library, intake=inputs if inputs.exists() else None, out=out, catalog=catalog)
    passed = 0
    for staged in envelopes:
        sidecar = read_json(staged / SIDECAR)
        id = sidecar['id']
        spec, locked = planned[id]
        if read_lock(staged / LOCK) != locked:
            raise ValueError(f'{id}: stock staging differs from the committed package lock or exact part pins')
        tree = staged / 'tree'
        checks.closure(read_manifest(tree), locked.all_files(spec.external))
        if spec.kind in NO_PHYSICS:
            for ref in locked.parts.values():
                catalog.locate(ref, work / 'archives')
            if id in supported:
                print(f'UNSUPPORTED {id}: pins verified; no physics source', flush=True)
            continue
        recipe = catalog.recipe_tree(tree, sidecar, work / 'archives')
        if id not in supported:
            continue
        print(f'CHECK {id}@{spec.version}#{locked.digest}', flush=True)
        asset = Asset.load(recipe)
        print(f'PASS {id}: pins verified; {_native_home(asset, spec)}', flush=True)
        passed += 1
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, help='Git revision to compare with HEAD')
    args = parser.parse_args()
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN'] = '1'
    os.environ['UNIENV_SIM_ASSETS_POLICY'] = 'public-only'
    # CI checks out the PR merge HEAD; refuse local edits to committed inputs.
    library = Path('library')
    if check_output(['git', 'diff', '--name-only', 'HEAD', '--', str(library)]):
        parser.error('library has uncommitted changes; check a committed HEAD')
    files = tracked_files(library)
    if ids := changed(args.base, library, files):
        with TemporaryDirectory(prefix='stock-smoke-') as directory:
            work = Path(directory)
            _checkout_copy(files, library, work / 'library')
            # No MuJoCo logs, local host config, or derived cache in the checkout.
            os.environ['UNIENV_SIM_CACHE'] = str(work / 'cache')
            os.chdir(work)
            if smoke(ids, work / 'library', work, Catalog('public')):
                return 0
        print('NO NATIVE COVERAGE: all changed packages were unsupported.', flush=True)
    else:
        print('NO NATIVE COVERAGE: no changed stock package inputs under library/.', flush=True)
    return NO_NATIVE_CHECKS


if __name__ == '__main__':
    raise SystemExit(main())
