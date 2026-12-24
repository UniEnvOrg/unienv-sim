"""Fail closed when a pinned adapter hook is missing instead of patching a new attribute."""

from types import SimpleNamespace as NS

import pytest

from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim_genesis import _upstream as native


@pytest.mark.parametrize("hook", [native.bind_nyx_pose, native.install_nyx_recon])
def test_nyx_native_hooks_are_not_created_when_missing(hook, monkeypatch):
    monkeypatch.setattr(native, "_require_nyx_layout", lambda: None)
    renderer = NS(_deformable_verts_backend=object(), _deformable_indices_backend=object())
    camera = NS(_shared_metadata=NS(renderer=renderer))
    with pytest.raises(RuntimeError, match="missing .*hook"):
        hook(camera)
    assert not hasattr(renderer, "_update_recon_slot")


def test_renderer_versions(monkeypatch):
    versions = {"genesis-world": "1.7.0", "gs-nyx-plugin": "0.2.1", "gs-nyx": "0.2.1", "gs-madrona": "0.0.10"}
    monkeypatch.setattr(native, "version", versions.__getitem__)
    check_nyx = native._require_nyx_layout.__wrapped__
    check_nyx()
    native.require_madrona_layout()
    for name in ("gs-nyx-plugin", "gs-nyx", "genesis-world"):
        with monkeypatch.context() as patch:
            patch.setitem(versions, name, "0.0.0")
            with pytest.raises(RuntimeError, match="Genesis Nyx: require genesis-world"):
                check_nyx()
    versions["gs-madrona"] = "0.0.11"
    with pytest.raises(RuntimeError, match="gs-madrona 0.0.10"):
        native.require_madrona_layout()


def test_collision_pair_table_uses_global_geom_indices():
    import numpy as np

    pairs = np.array([[0, 2], [1, 3]], dtype=np.int32)
    inverse = np.full((4, 4), -1)
    inverse[0, 2] = inverse[2, 0] = 0
    inverse[1, 3] = inverse[3, 1] = 1
    collider = NS(geom_pair_idx=inverse)
    solver = NS(collider=collider, n_geoms=4)
    assert native.eligible_geom_pairs(solver) is None
    collider._valid_geom_pairs = pairs
    assert native.eligible_geom_pairs(solver) == {(0, 2), (1, 3)}
    inverse[3, 1] = 0  # correct count but wrong inverse for one orientation
    with pytest.raises(RuntimeError, match="collision filters disagree"):
        native.eligible_geom_pairs(solver)
    pairs[0, 1] = 4
    with pytest.raises(RuntimeError, match="invalid eligible collision geom indices"):
        native.eligible_geom_pairs(solver)


def test_collision_pair_table_excludes_same_link_and_fixed_pairs(world_factory):
    from dataclasses import replace

    from genesis_test_helpers import box_link
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetIR
    from unienv_sim.conformance.scenes import initialize

    box = box_link("base")
    second = replace(box.collisions[0], name="second", origin=Pose((.3, 0., 0.)))
    compound = replace(box, collisions=(*box.collisions, second))
    # Nothing touches. Both geoms on the free body can collide with each
    # fixed body, but not with each other, and the fixed bodies cannot collide.
    objects = [ObjectSpec(name, Asset(AssetIR(name, "base", (link,))), fixed=name != "free",
                          pose=Pose((float(i), 0., 0.)))
               for i, (name, link) in enumerate((("left", box), ("free", compound), ("right", box)))]
    w = initialize(world_factory(SceneSpec(.01, objects=objects)))
    moving = w._rigids["free"].native.geoms
    fixed = [w._rigids[name].native.geoms[0] for name in ("left", "right")]
    assert len(moving) == 2
    assert native.eligible_geom_pairs(w.native.rigid_solver) == {
        tuple(sorted((a.idx, b.idx))) for a in moving for b in fixed
    }


def test_audit_detects_batched_self_contacts_without_stepping(world_factory):
    from genesis_test_helpers import box_link
    from unienv_sim import Asset, Pose, RobotSpec, SceneSpec
    from unienv_sim.assets import AssetIR, Joint, JointLimits
    from unienv_sim.assets._loaded_model import contact_evidence
    from unienv_sim.conformance.scenes import initialize

    links = tuple(box_link(name) for name in ("base", "left", "right"))
    joints = tuple(Joint(name, "prismatic", "base", name, origin=Pose((x, 0., .5)), axis=(1., 0., 0.),
                         limits=JointLimits(-1., 1.)) for name, x in (("left", -.2), ("right", .2)))
    robot = RobotSpec("asset", Asset(AssetIR("slider", "base", links, joints)), fixed_base=True)
    w = initialize(world_factory(SceneSpec(.01, robots=[robot])))
    assert contact_evidence(w._composed_world, "asset")["active_pairs"] == 0
    w.write_state({"asset": {"joint_pos": [[.15, -.15]]}})
    assert contact_evidence(w._composed_world, "asset")["active_pairs"] == 1


def test_nyx_refreshes_all_cameras_once_after_pose_writes():
    import torch
    from unienv_sim_genesis._render.nyx import Nyx

    events = []
    adapter = Nyx.__new__(Nyx)
    adapter.cameras = NS(world=NS(batch_size=2), transform=lambda *_: torch.eye(4), pack=lambda *args: args[3])
    adapter._transforms = {}
    adapter._forget_frames = lambda: events.append("refresh")
    adapter._set_pose = {}
    adapter.native = {}
    names = ("left", "right")
    for name in names:
        adapter._set_pose[name] = lambda pose, name=name: events.append(("write", name))
        adapter.native[name] = NS(read=lambda name=name: events.append(("read", name)) or NS(rgb=torch.zeros(2, 2, 2, 3)))
    adapter.render([(name, None) for name in names], slice(None), {name: {} for name in names})
    assert events == [("write", "left"), ("write", "right"), "refresh", ("read", "left"), ("read", "right")]


def test_nyx_fixed_slots_use_public_set_light_without_sdk_bridge():
    from unienv_sim import DistantLight, Lighting
    from unienv_sim_genesis._render.nyx import Nyx

    calls = []
    # There is no shared metadata or stale flag in this fixed-light path.
    camera = NS(set_light=lambda slot, light: calls.append((slot, light)))
    adapter = Nyx.__new__(Nyx)
    adapter.native = {"cam": camera}
    adapter._lighting = (Lighting(dome=None, lights=(DistantLight("sun", illuminance=100.),)),)
    adapter._replace_dome = None
    rig = Lighting(dome=None, lights=(DistantLight("sun", illuminance=300.),))
    adapter.apply_lighting(None, (rig,))
    assert calls == [(0, adapter._nyx_lights(rig)[0])]
    assert adapter._replace_dome is None


def test_nyx_dome_bridge_refuses_wrong_renderer_or_dynamic_textures(monkeypatch):
    pytest.importorskip("genesis")
    pytest.importorskip("gs_nyx.nyx_py_renderer")
    monkeypatch.setattr(native, "_require_nyx_layout", lambda: None)
    mesh = object()
    textures = {}
    scene = NS(rigid_solver=NS(vgeoms=[NS(vmesh=mesh)], render_context=NS(dynamic_textures=textures)))
    camera = NS(_shared_metadata=NS(renderer=NS(_renderer=object()),
                                      scene_exporter=NS(_entity_uuid_pairs=[], scene_asset=object())))
    with pytest.raises(GraphicsUnavailable, match="unexpected SDK renderer type"):
        native.bind_nyx_dome_replacement(camera, scene)
    textures[mesh] = object()
    with pytest.raises(GraphicsUnavailable, match="dynamic textures"):
        native.bind_nyx_dome_replacement(camera, scene)


def test_madrona_rebuild_refuses_missing_retriever():
    pytest.importorskip("genesis")
    with pytest.raises(RuntimeError, match="missing geometry retriever"):
        native.bind_batch_geometry_reset(NS())
