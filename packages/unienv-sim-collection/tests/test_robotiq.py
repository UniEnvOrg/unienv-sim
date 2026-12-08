"""B7: exercise the staged closed-chain 2F-85 through one normalized gripper action."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim_collection.embodiments import Embodiment, GripperActionNode
from unienv_sim_collection.stage_robotiq import ASSEMBLY, ROBOTIQ

_ISAAC = {"isaaclab", "isaaclab-newton", "ovphysx"}


def _library(tmp_path):
    if staged := os.environ.get("UNIENV_SIM_E2_STAGED_LIBRARY"):
        return Path(staged)
    if not (legacy := os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")):
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to stage the legacy FR3 and Robotiq parts")
    # Stage outside the runtime process so Kit can initialize its own USD ABI.
    destination = tmp_path / "library"
    subprocess.run([sys.executable, "-m", "unienv_sim_collection.stage_robotiq", legacy, str(destination)], check=True)
    return destination


def _body_poses(world, entity, state, backend):
    if backend in _ISAAC:
        # Check actual solver poses, not generic tree FK which can mask loop errors.
        native = host(world.native_assets[entity].data.body_link_pose_w.torch)[0]
        return native[list(world.index[entity].native_body_ids)][:, [0, 1, 2, 6, 3, 4, 5]]
    return host(state[fields.BODY_POSE])[0]


def _geometry(world, entity, ir, state, backend):
    pose = _body_poses(world, entity, state, backend)
    links = {link.name: (link, matrix(Pose(tuple(pose[i, :3]), tuple(pose[i, 3:])))) for i, link in enumerate(ir.links)}
    base = links["g_base"][1]

    def pad(name):
        body, transform = links[name]
        center = np.mean([geom.origin.position for geom in body.collisions], axis=0)
        return (np.linalg.solve(base, transform) @ np.append(center, 1.))[:3]

    left, right = pad("g_left_pad"), pad("g_right_pad")
    residuals = [np.linalg.norm((links[c.link_a][1] @ matrix(c.anchor_a))[:3, 3] -
                                (links[c.link_b][1] @ matrix(c.anchor_b))[:3, 3]) for c in ir.loop_closures]
    symmetry = np.linalg.norm(left - right * (-1, -1, 1))
    return float(right[0] - left[0]), float(symmetry), float(max(residuals))


@pytest.mark.b7
def test_fr3_robotiq_four_bar(collection_backend, tmp_path, monkeypatch, record_property):
    library = _library(tmp_path)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(library))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    if backend in _ISAAC:
        from unienv_sim_isaaclab._runtime import prepare_kit_assets, prepare_newton_assets, prepare_ovphysx_assets

        if backend == "isaaclab":
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == "ovphysx":
                prepare_ovphysx_assets()
    emb = Embodiment.from_assembled(f"local://{ASSEMBLY}@1.0.0")
    robot = emb.asset.ir
    assert {c.name for c in robot.loop_closures if c.kind == "point"} == {"g_left_four_bar", "g_right_four_bar"}
    assert len(robot.couplings) == 1
    # Newton benefits from a smaller solver step on the combined drive and loop.
    options = {"timestep": .002} if backend == "isaaclab-newton" else None
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = make_world(scene, physics=backend, device=device, options=options)
    with closing(world):
        handle = emb.attach(world)
        initialize(world, seed=0)
        selection = world.physics_assets[handle.entity]
        realization = selection.composition.realization
        record_property("realization", realization)
        part = selection.composition.parts["eef_arm"]
        if backend == "mjx":
            manifest = json.loads((library / ROBOTIQ / "manifest.json").read_text())
            package = json.loads((library / ROBOTIQ / "package.json").read_text())
            assert manifest["sources"]["mjx"]["strict"] is False and "mjx" in package["variants"]
            assert part.source_key == "mjx" and part.input_path.name == "model_mjx.xml"
            record_property("variant", "mjx (strict=false)")
        if backend in _ISAAC:
            assert realization == "supplied" and selection.provenance.native and selection.consistency.ok
        if backend in ("mujoco", "mjwarp", "mjx"):
            assert realization == "verbatim" and part.native and selection.consistency.ok

        profile = emb.eefs["arm"].gripper
        drive = GripperActionNode(world, "gripper", handle.entity, profile)
        drive.after_reload()
        measurements = []
        for action in (-1., -.5, 0., .5, 1., -1.):
            drive.set_next_action([[action]])
            drive.pre_environment_step(world.world_timestep)
            for _ in range(round(.7 / world.world_timestep)):
                world.step()
            state = world.state()[handle.entity]
            measurements.append(_geometry(world, handle.entity, robot, state, backend))
        assert np.isfinite(measurements).all()
        widths, symmetries, closure_errors = np.asarray(measurements).T
        record_property("pad_centers_mm", (1000 * widths).tolist())
        record_property("worst_pad_symmetry_mm", 1000 * symmetries.max())
        record_property("worst_closure_mm", 1000 * closure_errors.max())
        assert .087 < widths[0] < .094 and .002 < widths[4] < .010 and abs(widths[0] - widths[5]) < .003, widths
        assert (np.diff(widths[:5]) < 0).all(), widths
        assert symmetries.max() < .0005, symmetries
        ceiling = .0001 if backend in ("mujoco", "mjwarp") else .0007
        assert closure_errors.max() < ceiling, closure_errors
