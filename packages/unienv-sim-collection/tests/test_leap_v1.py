"""B7 acceptance for the pinned FR3 × LEAP v1 packages and legacy frames."""
from contextlib import closing
import json
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.ir import MINIMAL_LINK_INERTIAL
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_collection.embodiments import Embodiment
from unienv_sim_collection.stage_leap_v1 import ARM, ASSEMBLY, HAND, KP, KD, PADS, VERSION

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


def _poses(named, frames):
    return {**{name: named[f"g_{name}"] for name in PADS},
            **{name: named[frame.link] @ matrix(frame.origin) for name, frame in frames.items()}}


def _error(poses, golden):
    return max(float(np.max(np.abs(value - golden[name]))) for name, value in poses.items())


@pytest.mark.b7
def test_fr3_leap_v1(collection_backend, monkeypatch, record_property):
    if staged := os.environ.get("UNIENV_SIM_E3_LEAP_V1_LIBRARY"):
        root = Path(staged)
    else:
        pytest.skip("set UNIENV_SIM_E3_LEAP_V1_LIBRARY to the audited LEAP v1 stage")
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(root))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    _prepare(backend, device)
    emb = Embodiment.from_assembled(f"local://{ASSEMBLY}@{VERSION}")
    asset, ir = emb.asset, emb.asset.ir
    parts = asset.composition.parts
    assert set(parts["body"].interface.frames) == {"flange"}
    assert set(parts["eef_arm"].interface.frames) == {"mount", "tcp"}
    assert (root / ARM / "LICENSE").is_file()
    assert all((root / HAND / note).is_file() for note in ("LICENSE-Agarwal", "LICENSE-UniEnv", "NOTICE"))
    assert emb.frames == {"arm": "tcp"} and emb.flanges == {"arm": "flange"}
    arm, hand = emb.arms["arm"], emb.eefs["arm"].hand
    assert arm.reference_speed == .4
    assert dict(hand.pads) == {name: f"g_{name}" for name in PADS}
    names = tuple(j.name for j in ir.movable_joints)
    assert names == arm.joints + hand.joints
    frames = {f.name: f for f in ir.frames if f.name in {"tcp", "flange"}}
    assert set(frames) == {"tcp", "flange"}
    golden = json.loads((Path(__file__).parent / "data/leap-v1-fk.json").read_text())
    home = golden["home"]["joints_rad"]
    np.testing.assert_allclose([ir.keyframes["home"][name] for name in names], home, atol=1e-10)
    for label in ("home", "articulated"):
        row = golden[label]
        fk = link_pose_map(ir, dict(zip(names, row["joints_rad"])))
        err = _error(_poses({name: matrix(pose) for name, pose in fk.items()}, frames), row["poses"])
        record_property(f"portable_{label}_max_matrix_error", err)
        assert err < 3e-6

    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    with closing(make_world(spec, physics=backend, device=device)) as world:
        entity = emb.attach(world).entity
        initialize(world, seed=0)
        selection = world.physics_assets[entity]
        record_property("realization", selection.composition.realization)
        record_property("reason", selection.composition.reason)
        np.testing.assert_allclose(host(world.state()[entity][fields.JOINT_POS])[0], home, atol=3e-5)
        selected = world.asset_ir(entity)
        if backend in _ISAAC:
            # A collider-free palm must not exceed the shared Isaac floor.
            palm = next(i for i, link in enumerate(selected.links) if link.name == "g_palm")
            assert selected.links[palm].inertial is None
            native = world.native_assets[entity].data
            index = world.index[entity].native_body_ids[palm]
            mass = float(host(native.body_mass.torch)[0, index])
            tensor = host(native.body_inertia.torch)[0, index].reshape(3, 3)
            record_property("palm_body_mass_kg", mass)
            record_property("palm_body_inertia_diagonal_kg_m2", np.diag(tensor).tolist())
            floor = MINIMAL_LINK_INERTIAL
            assert 0 <= mass <= floor.mass + 1e-7
            assert np.linalg.norm(tensor, ord=2) <= floor.inertia[0] + 1e-8
        pads = {link.name for link in selected.links if link.collisions and link.name in hand.pads.values()}
        assert pads == set(hand.pads.values())
        drives = {a.joint: (a.kp, a.kd) for a in selected.actuators}
        assert [drives[name] for name in arm.joints] == list(zip((4500, 4500, 3500, 3500, 2000, 2000, 2000),
                                                                (450, 450, 350, 350, 200, 200, 200)))
        assert [drives[name] for name in hand.joints] == [(KP, KD)] * 16
        assert not selected.couplings
        for label in ("home", "articulated"):
            row = golden[label]
            if label != "home":
                world.write_state({entity: {fields.JOINT_POS: np.asarray([row["joints_rad"]])}})
            if backend in _ISAAC:
                native = host(world.native_assets[entity].data.body_link_pose_w.torch)[0]
                values = native[list(world.index[entity].native_body_ids)][:, [0, 1, 2, 6, 3, 4, 5]]
            else:
                values = host(world.state()[entity][fields.BODY_POSE])[0]
            named = {link.name: matrix(Pose(tuple(v[:3]), tuple(v[3:]))) for link, v in zip(selected.links, values)}
            err = _error(_poses(named, frames), row["poses"])
            record_property(f"native_{label}_max_matrix_error", err)
            assert err < 1e-4
