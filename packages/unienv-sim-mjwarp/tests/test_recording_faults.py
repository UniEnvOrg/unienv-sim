"""Two real solver lanes. Only lane 1 needs more than four constraint rows."""

import importlib.util

import numpy as np
import pytest
import torch

from unienv_sim import PhysicsFaultError, make_env, make_world
from unienv_sim.conformance.scenes import contact_scene
from unienv_sim.nodes import RecordingNode, TaskNode, TaskSignals
from unienv_sim.recording import Episode

pytestmark = pytest.mark.skipif(not torch.cuda.is_available() or importlib.util.find_spec("mujoco_warp") is None,
                                reason="requires CUDA and the mjwarp[sim] dependencies")
FAULT = ("mjwarp.overflow:NEFC",)


class Finish(TaskNode):
    def evaluate(self, state):
        return TaskSignals([0., 0.], [True, True], [False, False])


def recording(path, *, terminate=False, **kwargs):
    pytest.importorskip("h5py")
    world = make_world(contact_scene(), physics="mjwarp", render=False, num_envs=2, options={"adapter": {"njmax": 4}})
    recorder = RecordingNode(world, directory=path, **kwargs)
    env = make_env(world, [Finish(world), recorder] if terminate else [recorder])
    env.reset()
    world.tensor("qpos")[1, 2] = .089
    return env, recorder


def only_clean(recorder, reason):
    ref, = recorder.episodes
    with Episode(ref) as ep:
        assert ep.metadata["env_index"] == 0 and ep.metadata["outcome"]["reason"] == reason
        assert ep.faults == ()
    with pytest.raises(IndexError, match="not published"):
        Episode(ref.dataset, 1)


@pytest.mark.parametrize("boundary", ["terminated", "reset", "accepted", "closed", "partial"])
def test_fault_before_publication(tmp_path, boundary):
    env, rec = recording(tmp_path, terminate=boundary == "terminated", save_steps=1,
                         episode_decision="manual" if boundary == "accepted" else "auto")
    try:
        if boundary != "terminated":
            env.step(None)
            assert env.world.physics_faults() == [(), FAULT]
        if boundary == "partial":
            env.reset(mask=np.array([True, False]))
            assert len(rec.episodes) == 1
            assert env.world.physics_faults([False, True]) == [FAULT]
        with pytest.raises(PhysicsFaultError) as exc:
            if boundary == "terminated":
                env.step(None)
            elif boundary == "closed":
                env.close()
            elif boundary == "accepted":
                rec.accept([1, 0])
            else:
                env.reset(mask=np.array([False, True]) if boundary == "partial" else None)
        assert exc.value.lanes == (1,) and exc.value.faults == {1: FAULT}
        if boundary == "terminated":
            only_clean(rec, "terminated")  # the scheduled save still ran
        if boundary != "closed":
            # The recorder raised before any reset. Acknowledgement suppresses
            # only the world's own boundary error; the user can now retry.
            assert env.world.physics_faults() == [(), FAULT]
            env.reset()
            assert env.world.physics_faults() == [(), ()]
    finally:
        env.close()
    only_clean(rec, "reset" if boundary == "partial" else boundary)


@pytest.mark.parametrize("policy", ["record", "discard", "manual"])
def test_fault_policy_and_acknowledgement(tmp_path, policy):
    opts = {"episode_decision": "manual"} if policy == "manual" else {"physics_faults": policy}
    env, rec = recording(tmp_path, **opts)
    with env:
        env.step(None)
        if policy == "manual":
            with pytest.raises(RuntimeError, match="undecided"):
                env.reset()
            rec.discard([1])
            assert env.world.physics_faults() == [(), FAULT]
            env.reset(mask=np.array([False, True]))
            rec.accept([0])
        elif policy == "discard":
            with pytest.warns(RuntimeWarning, match="mjwarp.overflow:NEFC"):
                env.reset()
        else:
            env.reset()
        assert env.world.physics_faults() == [(), ()]
    if policy == "record":
        clean, faulty = rec.episodes
        with Episode(clean) as a, Episode(faulty) as b:
            assert a.faults == () and b.faults == FAULT
    else:
        only_clean(rec, "accepted" if policy == "manual" else "reset")


def test_close_combines_recorder_and_unrecorded_world_faults(tmp_path):
    env, rec = recording(tmp_path, mask=[False, True])
    env.world.tensor("qpos")[0, 2] = .089
    env.step(None)
    with pytest.raises(PhysicsFaultError) as exc:
        env.close()
    assert exc.value.faults == {0: FAULT, 1: FAULT}
    assert {name: error.lanes for name, error in exc.value.sources} == {rec.name: (1,), None: (0,)}
    assert not rec.episodes
