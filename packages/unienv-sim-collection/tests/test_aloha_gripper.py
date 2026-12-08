"""B7: audited FR3 + ALOHA gripper FK against legacy, and paired finger travel."""
from contextlib import closing
import json
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.ir import Sphere
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_collection.embodiments import Embodiment, GripperActionNode
from unienv_sim_collection.stage_aloha import ARM, ASSEMBLY, HAND, PADS, VERSION

_ISAAC = ("isaaclab", "isaaclab-newton", "ovphysx")


def _prepare(backend, device):
    if backend in _ISAAC:
        from unienv_sim_isaaclab._runtime import prepare_kit_assets, prepare_newton_assets, prepare_ovphysx_assets

        if backend == "isaaclab":
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == "ovphysx":
                prepare_ovphysx_assets()


def _error(named, frames, golden):
    poses = {name: named[f"g_{name}"] for name in PADS}
    poses.update({name: named[frame.link] @ matrix(frame.origin) for name, frame in frames.items()})
    return max(float(np.max(np.abs(value - golden[name]))) for name, value in poses.items())


@pytest.mark.b7
def test_fr3_aloha_gripper(collection_backend, monkeypatch, record_property):
    if not (staged := os.environ.get("UNIENV_SIM_E3_ALOHA_LIBRARY")):
        pytest.skip("set UNIENV_SIM_E3_ALOHA_LIBRARY to the audited ALOHA stage")
    root = Path(staged)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", staged)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    _prepare(backend, device)
    emb = Embodiment.from_assembled(f"local://{ASSEMBLY}@{VERSION}")
    asset, ir = emb.asset, emb.asset.ir
    parts = asset.composition.parts
    assert set(parts["body"].interface.frames) == {"flange"}
    assert {key: frame.link for key, frame in parts["eef_arm"].interface.frames.items()} == {"mount": "gripper_base", "tcp": "palm"}
    assert (root / ARM / "LICENSE").is_file()
    assert all((root / HAND / note).is_file() for note in ("LICENSE-Trossen", "LICENSE-UniEnv", "NOTICE"))
    assert emb.frames == {"arm": "tcp"} and emb.flanges == {"arm": "flange"}
    arm, gripper = emb.arms["arm"], emb.eefs["arm"].gripper
    assert arm.reference_speed == .4
    assert gripper.pads == tuple(f"g_{name}" for name in PADS)
    names = tuple(j.name for j in ir.movable_joints)
    assert names == arm.joints + gripper.joints
    frames = {f.name: f for f in ir.frames if f.name in {"tcp", "flange"}}
    assert set(frames) == {"tcp", "flange"}
    golden = json.loads((Path(__file__).parent / "data/aloha-gripper-fk.json").read_text())
    home = golden["home"]["joints"]
    np.testing.assert_allclose([ir.keyframes["home"][name] for name in names], home, atol=1e-10)
    for label in ("home", "articulated"):
        row = golden[label]
        fk = link_pose_map(ir, dict(zip(names, row["joints"])))
        err = _error({name: matrix(pose) for name, pose in fk.items()}, frames, row["poses"])
        record_property(f"portable_{label}_max_matrix_error", err)
        assert err < 3e-6

    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.), backends={backend: {"adapter": {"timestep": .002}}}))
    with closing(make_world(spec, physics=backend, device=device)) as world:
        entity = emb.attach(world).entity
        initialize(world, seed=0)
        selection = world.physics_assets[entity]
        record_property("realization", selection.composition.realization)
        record_property("reason", selection.composition.reason)
        part = selection.composition.parts["eef_arm"]
        if backend == "mjx":
            manifest = json.loads((root / HAND / "manifest.json").read_text())
            assert manifest["sources"]["mjx"]["strict"] is False
            assert part.source_key == "mjx" and part.input_path.name == "aloha_mjx.xml"
            assert part.consistency.collision_variant and not part.consistency.native_differences
            record_property("variant", "mjx (strict=false)")
        else:
            assert part.source_key != "mjx"
        np.testing.assert_allclose(host(world.state()[entity][fields.JOINT_POS])[0], home, atol=3e-5)
        selected = world.asset_ir(entity)
        if backend in _ISAAC:
            # FK and drive checks alone do not certify these welded, massless
            # frames. Keep native readback separate from the FK pass.
            palm = next(i for i, link in enumerate(selected.links) if link.name == "g_palm")
            assert selected.links[palm].inertial is None
            native = world.native_assets[entity].data
            index = world.index[entity].native_body_ids[palm]
            record_property("palm_body_mass_kg", float(host(native.body_mass.torch)[0, index]))
            record_property("palm_body_inertia_diagonal_kg_m2",
                            np.diag(host(native.body_inertia.torch)[0, index].reshape(3, 3)).tolist())
        pads = {link.name: link for link in selected.links if link.name in gripper.pads}
        assert set(pads) == set(gripper.pads)
        for link in pads.values():
            radii = [geom.geometry.radius for geom in link.collisions if isinstance(geom.geometry, Sphere)]
            np.testing.assert_allclose(radii, [.0006] * 3)
        left, right = gripper.joints
        assert [(c.follower, c.leader, c.multiplier, c.offset) for c in selected.couplings] == [(right, left, 1., 0.)]
        drives = {a.joint: (a.kp, a.kd) for a in selected.actuators}
        assert [drives[name] for name in arm.joints] == list(zip((4500, 4500, 3500, 3500, 2000, 2000, 2000),
                                                                (450, 450, 350, 350, 200, 200, 200)))
        assert [drives[name] for name in gripper.joints] == [(2000, 124)] * 2
        for label in ("home", "articulated"):
            row = golden[label]
            if label != "home":
                world.write_state({entity: {fields.JOINT_POS: np.asarray([row["joints"]])}})
            if backend in _ISAAC:
                native = host(world.native_assets[entity].data.body_link_pose_w.torch)[0]
                values = native[list(world.index[entity].native_body_ids)][:, [0, 1, 2, 6, 3, 4, 5]]
            else:
                values = host(world.state()[entity][fields.BODY_POSE])[0]
            named = {link.name: matrix(Pose(tuple(v[:3]), tuple(v[3:]))) for link, v in zip(selected.links, values)}
            err = _error(named, frames, row["poses"])
            record_property(f"native_{label}_max_matrix_error", err)
            assert err < 1e-4

        drive = GripperActionNode(world, "gripper", entity, gripper)
        drive.after_reload()
        widths, asymmetry = [], []
        for action in (-1., 0., 1., -1.):
            drive.set_next_action([[action]])
            drive.pre_environment_step(world.world_timestep)
            for _ in range(round(.70 / world.world_timestep)):
                world.step()
            q = host(world.state()[entity][fields.JOINT_POS])[0, -2:]
            widths.append(float(q.sum()) * 1000)
            asymmetry.append(float(abs(q[0] - q[1])) * 1000)
        record_property("finger_travel_sum_mm", widths)
        record_property("worst_finger_asymmetry_mm", max(asymmetry))
        np.testing.assert_allclose([widths[i] for i in (0, 1, 3)], [74., 39., 74.], atol=3.)
        # The real sphere pads meet at ~16.5 mm of combined slide travel.
        assert 13. < widths[2] < 21., widths
        assert max(asymmetry) < .5, asymmetry
