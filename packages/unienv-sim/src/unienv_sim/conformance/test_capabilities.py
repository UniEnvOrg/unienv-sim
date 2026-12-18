"""Behavioral probes for optional claims exercised by the bundled scenes."""

from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
from unienv_sim.plugins import get_backend

from .scenes import arm_scene, asset, assert_close, host, initialize
from .helpers import CASES


def test_tendon_and_coupling(create_world, physics):
    if physics.capabilities.tendon_kinds == frozenset():
        pytest.skip("tendons not claimed")
    finger = asset("finger.xml")
    assert finger.ir.tendons and finger.ir.couplings
    scene = SceneSpec(.02, objects=[ObjectSpec("fingers", finger, pose=Pose((0, 0, .5)), fixed=True)])
    world = initialize(create_world(scene, num_envs=2))
    world.set_actuator_targets("fingers", "position", [[.03], [.06]])
    for _ in range(round(.55 / world.world_timestep)):
        world.step()
    q = host(world.state()["fingers"]["joint_pos"])
    np.testing.assert_allclose(q[:, 0], [.03, .06], atol=.008)
    np.testing.assert_allclose(q[:, 1], q[:, 0], atol=.004)
    if physics.capabilities.coupling_active:
        # Simulate a gripper packet from before coupling_active was recorded.
        legacy = world.record_state(level="L0")
        del legacy["physics"]["fingers"]["coupling_active"]
        world.write_state(legacy["physics"])
        np.testing.assert_array_equal(host(world.coupling_active("fingers", "follower")), [True, True])
        world.set_coupling_active("fingers", "follower", [False, False])
        world.write_state(legacy["physics"])  # patch, not a restore
        np.testing.assert_array_equal(host(world.coupling_active("fingers", "follower")), [False, False])
        world.write_record_state(legacy)
        np.testing.assert_array_equal(host(world.coupling_active("fingers", "follower")), [True, True])
        assert "coupling_active" not in legacy["physics"]["fingers"]

        # Exercise the equality on the gripper as well as generated IR.
        world.reset()
        world.set_coupling_active("fingers", "follower", [False], mask=[True, False])
        world.set_actuator_targets("fingers", "position", [[.04], [.04]])
        for _ in range(round(.55 / world.world_timestep)):
            world.step()
        state = world.state()["fingers"]
        np.testing.assert_array_equal(host(state["coupling_active"]), [[False], [True]])
        np.testing.assert_allclose(host(state["joint_pos"])[:, 1], [0., .04], atol=.004)


def test_declared_extensions_have_probes(sim_backend):
    spec = get_backend(sim_backend)
    pending = []
    if spec.physics:
        caps = spec.physics.capabilities
        if "native" in caps.slot_modes:
            pending.append("slot:native")
        for kind in spec.physics.components.keys() - {"Contact", "BodyProperties", "Deformables", "Particles"}:
            pending.append(f"component:{kind}")
        covered = set(CASES) | {"EEFPoseController"}
        if "mujoco" in spec.families:
            covered.update({"JointState", "LinkPose"})
        pending.extend(f"override:{kind}" for kind in spec.physics.overrides.keys() - covered)
    if spec.render:
        caps = spec.render.capabilities
        for variant in caps.renderers:
            variant_caps = caps.for_variant(variant)
            if (variant_caps.pbr in {"scalar", "full"} and not variant_caps.resolve_authored_materials
                    and variant != "filament"):
                pending.append(f"pbr:{variant}:{variant_caps.pbr}")
        covered = {"VisualMaterials"} if "mujoco" in spec.families else set()
        pending.extend(f"component:{kind}" for kind in spec.render.components.keys() - covered)
    if pending:
        pytest.skip("declared, no fixture probe in this kit yet: " + ", ".join(sorted(pending)))


@pytest.mark.parametrize("kind", ["point", "weld"])
def test_loop_closure(create_world, physics, kind):
    if physics.capabilities.loop_closure_kinds == frozenset():
        pytest.skip("loop closures not claimed")
    kinds = physics.capabilities.loop_closure_kinds
    if kind == "weld" and (kinds is None or "weld" not in kinds):
        pytest.skip("weld loop closures not separately claimed")
    mechanism = asset("loop.xml")
    assert mechanism.ir.loop_closures
    if kind == "weld":
        mechanism = Asset(replace(mechanism.ir, loop_closures=tuple(replace(c, kind=kind) for c in mechanism.ir.loop_closures)))
    world = initialize(create_world(SceneSpec(.02, objects=[ObjectSpec("loop", mechanism, fixed=True)])))
    world.set_actuator_targets("loop", "position", [[.06]])
    for _ in range(round(.5 / world.world_timestep)):
        world.step()
    q = host(world.state()["loop"]["joint_pos"])[0]
    assert q[0] == pytest.approx(.06, abs=.005)
    assert q[0] == pytest.approx(q[1], abs=.004)


@pytest.mark.parametrize("kind", ["JointState", "LinkPose"])
def test_mjwarp_rigid_override_matches_generic(sim_backend, create_world, physics, kind, monkeypatch):
    if "mujoco" not in get_backend(sim_backend).families or kind not in physics.overrides:
        pytest.skip("requires an MJWarp CUDA node override")
    from unienv_sim.nodes import JointStateNode, LinkPoseNode

    world = initialize(create_world(arm_scene(), num_envs=3))
    node = JointStateNode if kind == "JointState" else LinkPoseNode
    opts = {"joints": "elbow"} if kind == "JointState" else {"links": "tcp", "frame": "base"}
    native = node(world, "native", "arm", **opts)
    generic = node(world, "generic", "arm", impl="generic", **opts)
    assert type(native) is not type(generic)
    native.after_reload()
    generic.after_reload()
    world.set_actuator_targets("arm", "position", [[-.3, .2], [.2, .5], [.1, -.3]])
    for _ in range(4):
        world.step()
    expected = generic.get_observation()

    def forbidden(*args, **kwargs):
        pytest.fail("native observation may not read the full state")

    monkeypatch.setattr(world, "state", forbidden)
    for field, value in native.get_observation().items():
        assert_close(value, expected[field], atol=2e-6)
