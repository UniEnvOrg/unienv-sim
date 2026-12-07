"""Behavioral probes for optional claims exercised by the bundled scenes."""

import numpy as np
import pytest

from unienv_sim import ObjectSpec, Pose, SceneSpec
from unienv_sim.plugins import get_backend

from ._arrays import assert_allclose, host_array
from .scenes import asset, initialize


def test_tendon_and_coupling(create_world, physics):
    if not physics.capabilities.tendons:
        pytest.skip("tendons not claimed")
    finger = asset("finger.xml")
    assert finger.ir.tendons and finger.ir.couplings
    scene = SceneSpec(.02, objects=[ObjectSpec("fingers", finger, pose=Pose((0, 0, .5)), fixed=True)])
    world = initialize(create_world(scene, num_envs=2))
    world.set_actuator_targets("fingers", "position", [[.03], [.06]])
    for _ in range(round(.55 / world.world_timestep)):
        world.step()
    q = world.state()["fingers"]["joint_pos"]
    assert_allclose(q[:, 0], [.03, .06], atol=.008)
    assert_allclose(q[:, 1], q[:, 0], atol=.004)


def test_declared_extensions_have_probes(sim_backend):
    spec = get_backend(sim_backend)
    pending = []
    if spec.physics:
        caps = spec.physics.capabilities
        pending.extend(f"deformables:{kind}" for kind in caps.deformables)
        pending.extend(f"particles:{kind}" for kind in caps.particles)
        if caps.heterogeneous_slots:
            pending.append("heterogeneous_slots")
        for kind in spec.physics.components.keys() - {"Contact", "BodyProperties"}:
            pending.append(f"component:{kind}")
        pending.extend(f"override:{kind}" for kind in spec.physics.overrides)
    if spec.render:
        caps = spec.render.capabilities
        if caps.pbr in {"scalar", "full"}:
            pending.append(f"pbr:{caps.pbr}")
        for feature in ("env_map_lighting", "splats", "deformable_surfaces"):
            if getattr(caps, feature):
                pending.append(feature)
        pending.extend(f"component:{kind}" for kind in spec.render.components)
    if pending:
        pytest.skip("declared, no fixture probe in this kit yet: " + ", ".join(sorted(pending)))


def test_loop_closure(create_world, physics):
    if not physics.capabilities.loop_closures:
        pytest.skip("loop closures not claimed")
    mechanism = asset("loop.xml")
    assert mechanism.ir.loop_closures
    world = initialize(create_world(SceneSpec(.02, objects=[ObjectSpec("loop", mechanism, fixed=True)])))
    world.set_actuator_targets("loop", "position", [[.06]])
    for _ in range(round(.5 / world.world_timestep)):
        world.step()
    q = host_array(world.state()["loop"]["joint_pos"])[0]
    assert q[0] == pytest.approx(.06, abs=.005)
    assert q[0] == pytest.approx(q[1], abs=.004)
