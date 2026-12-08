"""Test the Genesis whole-batch codec in distinct Python processes."""
import sys
from dataclasses import replace

import numpy as np

from unienv_sim import NativeStateMismatch, PhysicsSpec, Pose, Uniform, make_env, make_world
from unienv_sim.errors import UnsupportedError
from unienv_sim.nodes import IMUNode
from unienv_sim.plugins import resolve_component
from unienv_sim.state import fields as f

from ._native_state_process import _flatten, _unflatten, fill_from_space
from .scenes import arm_scene, contact_scene, host


def main(mode, path, device):
    arm = replace(arm_scene().robots[0], base_pose=Uniform(Pose((0., 0., .5)), Pose((.09, 0., .5))))
    scene = replace(contact_scene(), robots=[arm])
    if mode == "different_model":
        scene = replace(scene, physics=PhysicsSpec(gravity=(0., 0., -8.)))
    if mode == "different_mount":
        scene = replace(scene, robots=[replace(scene.robots[0], fixed_base=False)])
    source = mode == "capture"
    size = 3 if mode == "different_batch" else 2
    world = make_world(scene, physics="genesis", device=device, num_envs=size, seed=41 if source else 19)
    imu = IMUNode(world, "imu", mount=("box", "box"))
    touch = resolve_component("genesis", "Contact")(world, "touch", "box", points=4)
    env = make_env(world, [imu, touch])

    def read():
        return {"portable": world.state(), "imu": imu.get_observation(), "touch": touch.get_observation()}

    def immutable(tree):
        return {k: v.copy() for k, v in _flatten(tree)}

    try:
        env.reset()
        space = world.state_space["arm"][f.ACTUATOR_TARGET_POS]
        controller = world.backend.asarray(np.full(space.shape, .125 if source else -.25), dtype=space.dtype, device=world.device)
        world._controller_state.register("arm", "fixture", space, controller)
        if source:
            props = resolve_component("genesis", "BodyProperties")(world, "props")
            props.set("box", "mass", [[1.75], [2.5]])
            world.set_actuator_targets("arm", "position", [[.8], [-.6]], actuator_ids=[1])
            for _ in range(80):
                world.step()
            assert (host(touch.get_observation()["net_force"])[:, 0, 2] > 0).all()
            assert np.isfinite(host(touch.get_observation()["points"])).any()
            assert abs(host(imu.get_observation()["specific_force"])[:, 2]).max() > 5
            record = immutable({"native": world.native_state(), "current": read()})
            record["fingerprint"] = np.asarray(world.native_state_space.metadata["fingerprint"])
            for i in range(8):
                world.step()
                record.update(immutable({f"step_{i}": read()}))
            np.savez(path, **record)
            return
        with np.load(path, allow_pickle=False) as file:
            data = _unflatten(file.items())
        before = immutable(world.state())
        spec = world.native_state_space
        assert spec.metadata["whole_batch"] and spec.metadata["batch_size"] == size
        fill_from_space(data["native"], spec)
        if mode != "restore":
            if mode == "different_batch":
                assert spec.metadata["fingerprint"] == data["fingerprint"].item()
            else:
                assert spec.metadata["fingerprint"] != data["fingerprint"].item()
            try:
                world.write_native_state(data["native"])
            except ValueError:
                assert all(v.tobytes() == before[k].tobytes() for k, v in _flatten(world.state()))
            else:
                raise AssertionError("Incompatible Genesis packet was accepted")
            return
        assert spec.metadata["fingerprint"] == data["fingerprint"].item()
        try:
            world.write_native_state(data["native"], [True, False])
        except UnsupportedError as exc:
            assert exc.items[0].rule_id == "world.native.batch_checkpoint"
        else:
            raise AssertionError("Genesis accepted a masked restore")
        assert all(v.tobytes() == before[k].tobytes() for k, v in _flatten(world.state()))
        token = data["native"][f.NATIVE]["genesis"]["layout"]
        token[0, 0] ^= 1
        try:
            world.write_native_state(data["native"])
        except ValueError as exc:
            assert "environment layout differs" in str(exc)
        else:
            raise AssertionError("Genesis accepted a foreign layout token")
        assert all(v.tobytes() == before[k].tobytes() for k, v in _flatten(world.state()))
        token[0, 0] ^= 1
        rigid = data["native"][f.NATIVE]["genesis"]["batch"]["scene"]["solvers"]["RigidSolver"]
        for field, corrupt in (("rigid_info.qpos", np.nan), ("dyn_info.links.inertial_mass", -1.)):
            leaf = rigid[field]
            old = leaf.flat[-1].copy()
            leaf.flat[-1] = corrupt
            try:
                world.write_native_state(data["native"])
            except NativeStateMismatch as exc:
                assert exc.reason == "values" and exc.path.endswith(field)
            else:
                raise AssertionError(f"Genesis accepted invalid {field}")
            assert all(v.tobytes() == before[k].tobytes() for k, v in _flatten(world.state()))
            leaf.flat[-1] = old
        world.write_native_state(data["native"])
        for label in ("current", *(f"step_{i}" for i in range(8))):
            want = dict(_flatten(data[label]))
            for k, v in _flatten(read()):
                np.testing.assert_array_equal(np.ascontiguousarray(v).view(np.uint8),
                                              np.ascontiguousarray(want[k]).view(np.uint8), err_msg=f"{label}/{k}")
            if label != "step_7":
                world.step()
    finally:
        env.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
