"""Opt-in B7 acceptance with the legacy Franka Hand part (no network access)."""
import json
import math
import os
from pathlib import Path
import shutil

import numpy as np
import pytest

from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import Frame
from unienv_sim.assets.composition import Composition, Mount, PartInterface
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.assets.ir import MINIMAL_LINK_INERTIAL
from unienv_sim.conformance.controllers import errors
from unienv_sim.conformance.scenes import initialize
from unienv_sim_assets.spec import read_spec


BACKENDS = ("mujoco", "mjwarp", "mjx", "genesis", "isaaclab", "isaaclab-newton", "ovphysx")
RAIL = Path(__file__).resolve().parents[1] / "library/robots/parts/mounts/floating_6dof"
AXES = ("x", "y", "z", "roll", "pitch", "yaw")
BASE = Pose((0.0, 0.0, 0.65))


def _part(tmp_path):
    spec = read_spec(RAIL / "package.toml")
    for path, source in spec.files.items():
        shutil.copyfile(RAIL / source.removeprefix("repo:"), tmp_path / path)
    (tmp_path / "manifest.json").write_text(json.dumps({"sources": spec.sources, "interface": spec.interface}))
    return Asset.load(tmp_path)


def _expected_tcp(target, tcp):
    pose = Pose(tuple(np.array(BASE.position) + target[:3]))
    for axis, coordinate in enumerate(target[3:]):
        vector = [0., 0., 0.]
        vector[axis] = math.sin(coordinate / 2)
        pose = compose_pose(pose, Pose(quat=(math.cos(coordinate / 2), *vector)))
    return compose_pose(pose, tcp.origin)


@pytest.mark.parametrize("backend", BACKENDS)
def test_floating_franka_hand(tmp_path, backend, record_property):
    if os.environ.get("UNIENV_SIM_FLOATING_BACKEND") != backend:
        pytest.skip("select one runtime with UNIENV_SIM_FLOATING_BACKEND")
    directory = os.environ["UNIENV_SIM_LEGACY_GENESIS_ROBOTS"]
    hand = Asset.load(Path(directory) / "eef/hand.xml")
    tcp = Frame("tcp", "hand", Pose((0., 0., .1114)))
    hand._interface = PartInterface("eef", {"mount": Frame("mount", "hand"), "tcp": tcp})
    rail = _part(tmp_path)
    assert [link.inertial for link in rail.ir.links if link.inertial is not None] == [MINIMAL_LINK_INERTIAL] * 6
    recipe = Composition("rail", {"rail": rail, "hand": hand}, (Mount("hand", "rail", "child", prefix="g_"),))
    asset = Asset.compose(recipe, name="floating_franka_hand")
    world = make_world(SceneSpec(.02, robots=[RobotSpec("hand", asset, base_pose=BASE, fixed_base=True)]), physics=backend)
    try:
        initialize(world)
        ir = world.asset_ir("hand")
        if backend in ("isaaclab", "isaaclab-newton", "ovphysx"):
            from unienv_sim.assets._loaded_model import snapshot
            from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _static

            audit = Audit(backend, ir, ParityTolerances())
            _static(audit, snapshot(world._composed_world, "hand"))
            evidence = audit.evidence.get("massless_links", {})
            assert set(evidence) == {link.name for link in ir.links if link.inertial is None}
            assert all(value is not None for fields in evidence.values() for value in fields.values())
            assert not [item for item in audit.items if item["check"].startswith("inertia")], audit.items
            record_property("massless_links", evidence)
        acts = {act.name: i for i, act in enumerate(ir.actuators)}
        ids = tuple(acts[axis] for axis in AXES)
        links = world.index["hand"].body_names
        stage = next(frame for frame in ir.frames if frame.name == "g_tcp")
        body_id = links.index(stage.link)
        row = world.build_report()["assets"][f"{backend}:physics"]["hand"]
        rule = "generated" if backend == "genesis" else "verbatim"
        assert any(item["rule_id"] == f"asset.composition.{rule}" for item in row["decisions"])
        assert world.physics_assets["hand"].consistency_passed or backend == "genesis"

        def drive(target, steps):
            world.set_actuator_targets("hand", "position", world.backend.asarray(target[None], device=world.device), ids)
            for _ in range(steps):
                world.step()
            body = world.backend.to_numpy(world.body_poses("hand"))[0, body_id]
            actual = compose_pose(Pose(tuple(body[:3]), tuple(body[3:])), stage.origin)
            expected = _expected_tcp(target, tcp)
            return errors(np.array([*actual.position, *actual.quat]), np.array([*expected.position, *expected.quat]))

        initial = np.array([.035, -.025, .06, .12, -.15, .17], dtype=np.float32)
        hold = drive(initial, 75)
        path = [drive(initial + np.array([.01 * math.sin(a), .01 * (1 - math.cos(a)), .01 * math.sin(a),
                                          .06 * math.sin(a), .06 * math.sin(a), .06 * math.sin(a)]), 20)
                for a in np.linspace(0., 2 * math.pi, 9)]
        tracking = np.max(path, axis=0)
        record_property("floating_tcp", {"hold": list(map(float, hold)), "tracking": list(map(float, tracking))})
        assert hold[0] <= .003 and hold[1] <= .01, hold
        assert tracking[0] <= .003 and tracking[1] <= .01, tracking
    finally:
        world.close()

    # Using an EEF as the composition root keeps its own frame and base pose.
    root = Asset.compose(Composition("hand", {"hand": hand}, ()), name="standalone_franka_hand")
    world = make_world(SceneSpec(.02, robots=[RobotSpec("hand", root, base_pose=BASE, fixed_base=False)]), physics=backend)
    try:
        initialize(world)
        assert {"mount", "tcp"} <= {frame.name for frame in world.asset_ir("hand").frames}
        state = world.backend.to_numpy(world.state()["hand"]["root_pose"])[0]
        np.testing.assert_allclose(state, [*BASE.position, *BASE.quat], atol=1e-5, rtol=0.)
    finally:
        world.close()
