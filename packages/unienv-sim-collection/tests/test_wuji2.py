"""B7 acceptance for the pinned FR3 × Wuji Hand 2.2 packages and legacy frames."""
import json
import os
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import Asset, Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.ir import MINIMAL_LINK_INERTIAL
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.scene import PhysicsSpec, RobotSpec
from unienv_sim.state import fields
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_collection.embodiments import Embodiment
from unienv_sim_collection.stage_wuji2 import (
    ARM,
    ASSEMBLY,
    GAINS,
    JOINTS,
    PADS,
    SIDES,
    VERSION,
)

_ISAAC = ("isaaclab", "isaaclab-newton", "ovphysx")


def _prepare(backend, device):
    if backend in _ISAAC:
        from unienv_sim_isaaclab._runtime import (
            prepare_kit_assets,
            prepare_newton_assets,
            prepare_ovphysx_assets,
        )

        if backend == "isaaclab":
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == "ovphysx":
                prepare_ovphysx_assets()


def _error(named, frames, golden, prefix):
    poses = {key: named[prefix + key] for key in (*PADS, "mount")}
    poses.update({key: named[frame.link] @ matrix(frame.origin) for key, frame in frames.items()})
    assert poses.keys() == golden.keys()
    return max(float(np.max(np.abs(value - golden[key]))) for key, value in poses.items())


@pytest.mark.b7
def test_wuji2(collection_backend, monkeypatch, record_property):
    if not (staged := os.environ.get("UNIENV_SIM_E3_WUJI2_LIBRARY")):
        pytest.skip("set UNIENV_SIM_E3_WUJI2_LIBRARY to the audited Wuji 2.2 stage")
    root = Path(staged)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", staged)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    _prepare(backend, device)
    assert (root / ARM / "LICENSE").is_file()
    hand = {side: Asset.load(f"local://{part}@{VERSION}") for side, part in SIDES.items()}
    for side, asset in hand.items():
        assert {name: frame.link for name, frame in asset.interface.frames.items()} == {"mount": "mount", "tcp": "palm"}
        mount = next(link for link in asset.ir.links if link.name == "mount")
        assert mount.inertial.mass == pytest.approx(.069)
        assert len(mount.collisions) == 1 and mount.collisions[0].geometry.path == f"meshes/{side}/{side[0]}_mount.STL"
        assert tuple(j.name for j in asset.ir.movable_joints) == JOINTS
        assert all((root / SIDES[side] / note).is_file() for note in ("LICENSE-Wuji", "LICENSE-UniEnv", "NOTICE"))
    emb = Embodiment.from_assembled(f"local://{ASSEMBLY}@{VERSION}")
    assert emb.asset.composition.parts["eef_arm"].name == "wuji2_right"
    assert emb.frames == {"arm": "tcp"} and emb.flanges == {"arm": "flange"}
    arm = emb.arms["arm"]
    assert arm.reference_speed == .4
    assert dict(emb.eefs["arm"].hand.pads) == {name: f"g_{name}" for name in PADS}
    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    golden = json.loads((Path(__file__).parent / "data/wuji2-fk.json").read_text())
    for side in ("right", "left"):
        asset, prefix = (emb.asset, "g_") if side == "right" else (hand[side], "")
        ir = asset.ir
        frames = ({f.name: f for f in ir.frames if f.name in {"tcp", "flange"}} if prefix
                  else {"tcp": asset.interface.frames["tcp"]})
        names = tuple(j.name for j in ir.movable_joints)
        assert names == (arm.joints if prefix else ()) + tuple(prefix + name for name in JOINTS)
        home = golden[f"{side}_home"]["joints_rad"]
        np.testing.assert_allclose([ir.keyframes["home"][name] for name in names], home, atol=1e-10)
        for label in ("home", "articulated"):
            row = golden[f"{side}_{label}"]
            fk = link_pose_map(ir, dict(zip(names, row["joints_rad"])))
            err = _error({name: matrix(pose) for name, pose in fk.items()}, frames, row["poses"], prefix)
            record_property(f"portable_{side}_{label}_max_matrix_error", err)
            assert err < 3e-6
        with closing(make_world(spec, physics=backend, device=device)) as world:
            if prefix:
                entity = emb.attach(world).entity
            else:
                entity = "hand"
                world.scene.add_robot(RobotSpec(entity, asset, fixed_base=True))
            initialize(world, seed=0)
            selection = world.physics_assets[entity]
            if prefix:
                record_property("realization", selection.composition.realization)
                record_property("reason", selection.composition.reason)
            np.testing.assert_allclose(host(world.state()[entity][fields.JOINT_POS])[0], home, atol=3e-5)
            selected = world.asset_ir(entity)
            if backend in _ISAAC:
                palm = next(i for i, link in enumerate(selected.links) if link.name == f"{prefix}palm")
                assert selected.links[palm].inertial is None
                native = world.native_assets[entity].data
                idx = world.index[entity].native_body_ids[palm]
                mass = float(host(native.body_mass.torch)[0, idx])
                tensor = host(native.body_inertia.torch)[0, idx].reshape(3, 3)
                record_property(f"{side}_palm_mass_kg", mass)
                record_property(f"{side}_palm_inertia_diagonal_kg_m2", np.diag(tensor).tolist())
                floor = MINIMAL_LINK_INERTIAL
                assert 0 <= mass <= floor.mass + 1e-7
                assert np.linalg.norm(tensor, ord=2) <= floor.inertia[0] + 1e-8
            pads = {link.name for link in selected.links if link.collisions}
            assert {prefix + pad for pad in PADS} <= pads
            drives = {a.joint: (a.kp, a.kd) for a in selected.actuators}
            assert {name: drives[prefix + name] for name in JOINTS} == GAINS
            limits = {j.name: j.limits.effort for j in selected.movable_joints}
            assert [limits[prefix + name] for name in JOINTS] == [.6, .6, .3, .3] + [2., .2, .3, .3] * 4
            for label in ("home", "articulated"):
                row = golden[f"{side}_{label}"]
                if label != "home":
                    world.write_state({entity: {fields.JOINT_POS: np.asarray([row["joints_rad"]])}})
                if backend in _ISAAC:
                    native = host(world.native_assets[entity].data.body_link_pose_w.torch)[0]
                    values = native[list(world.index[entity].native_body_ids)][:, [0, 1, 2, 6, 3, 4, 5]]
                else:
                    values = host(world.state()[entity][fields.BODY_POSE])[0]
                named = {link.name: matrix(Pose(tuple(v[:3]), tuple(v[3:]))) for link, v in zip(selected.links, values)}
                err = _error(named, frames, row["poses"], prefix)
                record_property(f"native_{side}_{label}_max_matrix_error", err)
                assert err < 1e-4
