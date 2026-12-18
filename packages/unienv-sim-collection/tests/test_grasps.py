"""P2 acceptance: deterministic offline generation, bounded cache and device ranking."""
import json
from contextlib import closing, contextmanager
from dataclasses import replace
from hashlib import sha256

import numpy as np
import pytest
import trimesh
from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import (
    AssetIR,
    Box,
    Capsule,
    CollisionGeom,
    Cylinder,
    Inertial,
    Link,
)
from unienv_sim.conformance.controllers import contract_arm
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state import fields as f
from unienv_sim_collection.embodiments import GripperProfile
from unienv_sim_collection.objects import ObjectEntry
from unienv_sim_collection.policies import (
    GeometryGraspProvider,
    GraspCache,
    ReachScorer,
    rank_grasps,
    tabletop_filter,
    world_grasps,
)
from xbarray import get_backend_from_tensor

GRIPPER = GripperProfile(("jaw",), (1.,), (0.,), .08, .02, .022, .01, (0., 0., 1.), (0., 1., 0.), ("pad",))


def _asset(name, geometry):
    return Asset(AssetIR(name, "base", (Link("base", Inertial(.1, inertia=(.001, .001, .001, 0., 0., 0.)),
                                             collisions=(CollisionGeom("shell", geometry),)),)))


def _bytes(candidates):
    return b"".join(getattr(candidates, key).tobytes() for key in ("position", "approach", "opening", "width", "quality"))


def test_geometry_grasp_seed_does_not_depend_on_inertial():
    original = _asset("handle", Cylinder(.02, .12))
    link, = original.ir.links
    revised = Asset(replace(original.ir, links=(replace(link, inertial=replace(link.inertial, mass=.2)),)))
    assert original.ir.content_hash() != revised.ir.content_hash()
    provider = GeometryGraspProvider(samples=180, clearance_samples=800)
    before = provider.candidates(original, 1., GRIPPER)
    assert len(before.width) > 0
    assert _bytes(before) == _bytes(provider.candidates(revised, 1., GRIPPER))


def test_grasp_cache_cap_and_content_identity(tmp_path, monkeypatch):
    box = _asset("tall", Box((.04, .05, .20)))
    cylinder = _asset("handle", Cylinder(.02, .12))
    provider = GeometryGraspProvider(samples=180, clearance_samples=800)
    record = ObjectEntry.from_metadata("tall", "missing://never-resolve", {"tags": ["box_gripper_graspable"],
                                       "obb": [(0., 0., 0.), (.04, .05, .20), (1., 0., 0., 0.)]})
    plain = GraspCache(provider, GRIPPER, max_candidates=48)
    first = plain.candidates(box, entry=record)
    down = first.approach[:, 2] < -.5
    assert down.any() and len(first.width) == 16
    capped = GraspCache(provider, GRIPPER, max_candidates=4).candidates(box, entry=record)
    assert len(capped.width) == 4
    np.testing.assert_array_equal(capped.position, first.position[:4])
    np.testing.assert_allclose(first.position[down, 2], .1 - GRIPPER.depth)
    assert not len(plain.candidates(replace(record, graspable=False)).width)
    assert not len(plain.candidates(box, 2., entry=record).width)  # requires the legacy jaw slack
    mesh = plain.candidates(cylinder)
    assert 2 <= len(mesh.width) <= 48 and np.all(mesh.width < GRIPPER.width - .01)
    np.testing.assert_allclose(mesh.opening[::2], -mesh.opening[1::2], atol=1e-6)
    assert not mesh.position.flags.writeable
    # Fresh store + equal canonical IR, not an in-memory or disk hit.
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "fresh"))
    same = GraspCache(provider, GRIPPER, max_candidates=48)
    assert _bytes(same.candidates(Asset(cylinder.ir))) == _bytes(mesh)
    # Keep exactly one entry. A later LRU miss must reuse the disk artifact,
    # not call the provider (including after a new cache instance).
    bounded = GraspCache(provider, GRIPPER, max_candidates=48, max_host_bytes=3200)
    assert _bytes(bounded.candidates(cylinder)) == _bytes(mesh)
    assert bounded.candidates(cylinder) is bounded.candidates(cylinder)
    bounded.candidates(box, entry=record)
    assert bounded.host_bytes <= bounded.max_host_bytes

    def forbidden(*args, **kwargs):
        pytest.fail("a cache hit called the candidate generator")

    with monkeypatch.context() as m:
        m.setattr(GeometryGraspProvider, "candidates", forbidden)
        assert _bytes(bounded.candidates(cylinder)) == _bytes(mesh)
        assert _bytes(GraspCache(provider, GRIPPER, max_candidates=48, max_host_bytes=0).candidates(cylinder)) == _bytes(mesh)
        assert bounded.host_bytes <= bounded.max_host_bytes

    # Keep the glTF document and bounds fixed. Changing only its external
    # position buffer must invalidate both an existing LRU and the disk key.
    from unienv_sim_collection.policies.grasp_providers import _identity, cache

    root = tmp_path / "packages"
    package = root / "objects" / "fixture" / "mesh"
    package.mkdir(parents=True)
    rail = trimesh.creation.box(extents=(.04, .04, .4))
    drawer = trimesh.creation.box(extents=(.04, .035, .1))
    drawer.apply_translation((.13, 0., 0.))
    for name, data in trimesh.exchange.gltf.export_gltf(trimesh.Scene(trimesh.util.concatenate((rail, drawer)))).items():
        (package / name).write_bytes(data)
    path = package / "model.gltf"
    (package / "manifest.json").write_text('{"sources":{"*":"model.gltf"}}')
    (package / "package.json").write_text('{"id":"objects/fixture/mesh","version":"0.1.0","licenses":{"**":"MIT"}}')
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(root))
    pkg = replace(record, ref="local://objects/fixture/mesh@0.1.0", obb=None)
    asset = Asset.load(path)
    doc = json.loads(path.read_text())
    primitive = doc["meshes"][0]["primitives"][0]
    accessor = doc["accessors"][primitive["attributes"]["POSITION"]]
    view = doc["bufferViews"][accessor["bufferView"]]
    sidecar = package / doc["buffers"][view["buffer"]]["uri"]
    memo = GraspCache(GeometryGraspProvider(), GRIPPER)
    old_loose = memo.candidates(asset)
    old_pkg = memo.candidates(pkg)
    assert _bytes(old_loose) == _bytes(old_pkg)

    with monkeypatch.context() as m:
        m.setattr(Asset, "load", forbidden)
        m.setattr(cache, "_resolve_entry", forbidden)
        m.setattr(_identity, "file_hash", forbidden)
        m.setattr(_identity, "resource_files", forbidden)
        m.setattr(GeometryGraspProvider, "candidates", forbidden)
        assert memo.candidates(asset) is old_loose
        assert memo.candidates(pkg) is old_pkg

    data = bytearray(sidecar.read_bytes())
    positions = np.frombuffer(data, dtype="<f4", count=accessor["count"] * 3,
                              offset=view.get("byteOffset", 0) + accessor.get("byteOffset", 0)).reshape(-1, 3)
    positions[positions[:, 0] > .05, 2] += .12
    sidecar.write_bytes(data)
    new_loose, new_pkg = memo.candidates(asset), memo.candidates(pkg)
    assert _bytes(new_loose) == _bytes(new_pkg) != _bytes(old_loose)
    with monkeypatch.context() as m:
        m.setattr(GeometryGraspProvider, "candidates", forbidden)
        disk = GraspCache(GeometryGraspProvider(), GRIPPER, max_host_bytes=0)
        assert _bytes(disk.candidates(asset)) == _bytes(new_loose)
        assert _bytes(disk.candidates(pkg)) == _bytes(new_pkg)

    # Different load-time options can share an unchanged package digest and
    # manifest default. Neither tier may serve the narrow box for the wide one.
    variants = package.with_name("sizes")
    variants.mkdir()
    for name, dims in (("small", ".04 .05 .20"), ("large", ".4 .5 2.")):
        (variants / f"{name}.urdf").write_text(
            f'<robot name="box"><link name="base"><collision><geometry><box size="{dims}"/>'
            '</geometry></collision></link></robot>')
    (variants / "manifest.json").write_text(json.dumps({"sources": {"*": {"options": [
        {"priority": i, "name": size, "file": f"{size}.urdf"} for i, size in enumerate(("small", "large"))]}}}))
    (variants / "package.json").write_text('{"id":"objects/fixture/sizes","version":"0.1.0","licenses":{"**":"MIT"}}')
    ref = "local://objects/fixture/sizes@0.1.0"
    small, large = (Asset.load(ref, canonical_option=size) for size in ("small", "large"))
    assert small.manifest.resolved_digest == large.manifest.resolved_digest
    assert len(memo.candidates(small).width) == 16
    assert len(memo.candidates(large).width) == 0
    with monkeypatch.context() as m:
        m.setattr(GeometryGraspProvider, "candidates", forbidden)
        disk = GraspCache(GeometryGraspProvider(), GRIPPER, max_host_bytes=0)
        assert len(disk.candidates(small).width) == 16
        assert len(disk.candidates(large).width) == 0


@contextmanager
def _assert_async_cuda(values, record_property):
    if not str(getattr(values, "device", None)).startswith("cuda:") or type(values).__module__ != "torch":
        yield
        return
    import torch

    mode = torch.cuda.get_sync_debug_mode()
    torch.cuda.set_sync_debug_mode("error")
    try:
        yield
    finally:
        torch.cuda.set_sync_debug_mode(mode)
    record_property("torch_cuda_sync_debug", "pass")


@pytest.mark.b7
def test_grasp_candidates_and_rank(collection_backend, tmp_path, monkeypatch, record_property):
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "p2-cache"))
    arm = Asset(contract_arm())
    box = _asset("tall", Box((.04, .05, .20)))
    handle = _asset("handle", Capsule(.02, .08))
    record = ObjectEntry.from_metadata("handle", "missing://passed-as-ir", {"graspable": True})
    # Two reset rows on the actual consumer, with identical canonical assets.
    scene = SceneSpec(.02, robots=[RobotSpec("arm", arm, Pose((.01, .02, .03)))],
                      objects=[ObjectSpec("box", box, Pose((.1, .1, .1)), fixed=True),
                               ObjectSpec("handle", handle, Pose((.1, -.1, .1)), fixed=True)])
    world = make_world(scene, physics=collection_backend, num_envs=2)
    with closing(world):
        initialize(world)
        state = world.state()
        q0 = state["arm"][f.JOINT_POS]
        root = state["arm"][f.ROOT_POSE]
        xp = get_backend_from_tensor(q0)
        device = xp.device(q0)

        def arr(v, dtype=xp.float32):
            return xp.asarray(v, dtype=dtype, device=device)

        p = GeometryGraspProvider(samples=180, clearance_samples=800)
        cache = GraspCache(p, GRIPPER, max_candidates=48)
        sets = (cache.candidates(box), cache.candidates(handle, entry=record))
        digest = sha256(b"".join(_bytes(s) for s in sets)).hexdigest()
        record_property("candidate_sha256", digest)
        record_property("counts", [len(s.width) for s in sets])
        table = cache.table((box, handle), xp=xp, device=device, entries=(None, record))
        record_property("array_backend", str(xp))
        record_property("device", str(device))
        ids = arr([0, 1], xp.default_index_dtype)
        obj = xp.stack((state["box"][f.ROOT_POSE][0], state["handle"][f.ROOT_POSE][1]))
        current = root
        prefer = tabletop_filter(GRIPPER, table_z=-.05, prefer_top_down=False)

        def cost(xp, view):
            # Nonuniform cost with no pose conventions hidden in the oracle.
            return xp.abs(view.candidates.position[..., 2]) * .2

        reach = ReachScorer(arm.ir, "tcp", tuple(f"q{i}" for i in range(6)), xp=xp, device=device, iterations=8)
        rows = reach.bind(base_pose=root, joint_pos=q0)
        targets = root[:, None, :] + arr([[[.1, 0., 0., 0., 0., 0., 0.], [1.2, 0., 0., 0., 0., 0., 0.]]])
        with _assert_async_cuda(q0, record_property):
            rank = rank_grasps(xp, table, ids, obj, current, k=5, filter=prefer, cost=cost)
            view = world_grasps(xp, table, ids, obj)
            residual = rows(xp, targets)
            best, joints = reach.solve(xp, targets, base_pose=root, joint_pos=q0)
        poses, tcp = (xp.to_numpy(v) for v in (view.tcp, current))
        keep = xp.to_numpy(prefer(xp, view))
        expected = []
        for i, s in enumerate(sets):
            scores = []
            for j, quality in enumerate(s.quality):
                if keep[i, j]:
                    p, q = poses[i, j, :3], poses[i, j, 3:]
                    angle = 2*np.arccos(np.clip(abs(tcp[i, 3:] @ q / np.linalg.norm(q)), 0., 1.))
                    scores.append((float(np.linalg.norm(tcp[i, :3]-p) + angle + .2*abs(p[2]) - quality), j))
            selected = [j for _, j in sorted(scores)[:5]]
            expected.append(selected + [-1] * (5 - len(selected)))
        np.testing.assert_array_equal(xp.to_numpy(rank), expected)
        np.testing.assert_array_equal(xp.to_numpy(rank_grasps(xp, table, -xp.ones_like(ids), obj, current, k=3)), -1)
        # Nonidentity base and live joint context belong to the packed rows;
        # target B is outside the physical slide limit, not just expensive.
        residual = xp.to_numpy(residual)
        np.testing.assert_allclose(xp.to_numpy(best), residual)
        np.testing.assert_allclose(xp.to_numpy(joints)[..., 0], [[.1, .5], [.1, .5]], atol=1e-4)
        np.testing.assert_allclose(residual[:, 0], 0., atol=1e-4)
        assert np.all(residual[:, 1] > .69)
        record_property("reach_residuals", residual.tolist())
