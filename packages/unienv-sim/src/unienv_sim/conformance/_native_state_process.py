"""The two independent processes used by the native checkpoint conformance probe."""
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from unienv_sim import ObjectSlot, ObjectSpec, Pose, make_env, make_world
from unienv_sim.nodes import IMUNode
from unienv_sim.plugins import resolve_component
from unienv_sim.state import fields as f

from .helpers import CASES, sensor_case
from .scenes import arm_scene, asset, host


def _flatten(tree, stem=()):
    for key, value in tree.items():
        path = (*stem, key)
        if isinstance(value, dict):
            yield from _flatten(value, path)
        else:
            yield "/".join(path), host(value)


def _unflatten(columns):
    tree = {}
    for key, value in columns:
        node = tree
        *parents, leaf = key.split("/")
        for name in parents:
            node = node.setdefault(name, {})
        node[leaf] = value
    return tree


def fill_from_space(tree, spec):
    for key, space in spec.spaces.items():
        if hasattr(space, "spaces"):
            fill_from_space(tree.setdefault(key, {}), space)


def main(mode, backend, path):
    tactile_scene, tactile_params = sensor_case("Tactile", backend)
    box = asset("box.urdf")
    choices = [ObjectSpec("low", box, pose=Pose((2., 0., .4))),
               ObjectSpec("high", box, pose=Pose((2., 0., .8)))]
    # MJX supports only reload slots. Warp supports park but not the per-row
    # distinct topology of reload for this test's moving object.
    park = backend != "mjx"
    slot = ObjectSlot("fixture_slot", choices, p=[1, 0], mode="park" if park else "reload")
    scene = replace(tactile_scene, robots=arm_scene().robots, slots=[slot])
    size = 2 if mode == "capture" else 3
    world = make_world(scene, physics=backend, num_envs=size)
    imu = IMUNode(world, "imu", mount=("box", "box"))
    touch = resolve_component(backend, "Contact")(world, "touch", "box")
    tactile = CASES["Tactile"](world, "pad", impl="generic", **tactile_params)
    wrench = CASES["ForceTorque"](world, "wrench", impl="generic", mount=("arm", "lower"))
    env = make_env(world, [imu, touch, tactile, wrench])
    try:
        env.reset()
        xp, dev = world.backend, world.device
        # A core controller buffer is intentionally independent of the native
        # actuator command, so reconstructing it cannot pass by reading ctrl.
        template = world.state_space["arm"][f.ACTUATOR_TARGET_POS]
        draw = (np.arange(size, dtype=np.float32)[:, None] + .125)
        value = xp.asarray(np.broadcast_to(draw, template.shape).copy(), dtype=template.dtype, device=dev)
        world._controller_state.register("arm", "fixture", template, value)
        if mode == "capture":
            props = resolve_component(backend, "BodyProperties")(world, "properties")
            props.set("box", "mass", [[1.75], [2.5]])
            if park:
                world.write_state({"fixture_slot": {f.SLOT_CHOICE: [1]}}, mask=[True, False])
            world.set_actuator_targets("arm", "position", [[.8], [-.6]], actuator_ids=[1])
            for _ in range(65):
                world.step()
            truth = touch.get_observation()["net_force"]
            assert np.all(host(truth)[:, 0, 2] > 0.)
            assert np.max(host(tactile.get_observation()["pressure"])) > 0
            record = {"native": world.native_state(), "portable": world.state(), "imu": imu.get_observation(),
                      "contact": touch.get_observation(), "tactile": tactile.get_observation(), "wrench": wrench.get_observation()}
            np.savez(path, **dict(_flatten(record)))
        else:
            mask = np.array([True, False, True])
            with np.load(path, allow_pickle=False) as file:
                expected = _unflatten(file.items())
            # NPZ omits empty groups. Restore those from the already validated
            # scene schema (other leaves must be present in the recording).
            fill_from_space(expected["native"], world.native_state_space)
            untouched = dict(_flatten(world.state(~mask)))
            world.write_native_state(expected["native"], mask)
            actual = {"portable": world.state(mask), "contact": touch.get_observation(mask)}
            for name, sensor in (("imu", imu), ("tactile", tactile), ("wrench", wrench)):
                actual[name] = {k: v[mask] for k, v in sensor.get_observation().items()}
            want = dict(_flatten({k: expected[k] for k in actual}))
            assert dict(_flatten(actual)).keys() == want.keys()
            for key, value in _flatten(actual):
                canonical = want[key]
                np.testing.assert_array_equal(value.view(np.uint8), np.ascontiguousarray(canonical).view(np.uint8), err_msg=key)
            for key, value in _flatten(world.state(~mask)):
                np.testing.assert_array_equal(value, untouched[key], err_msg=key)
    finally:
        env.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
