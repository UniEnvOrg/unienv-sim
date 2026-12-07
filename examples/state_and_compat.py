"""The nested state dictionary, its space metadata, levels, masked writes and the compatibility rule."""

import numpy as np

from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.state import check_compatible, select

from _paths import ASSETS

scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))])


def build(physics):
    world = make_world(scene, physics=physics, num_envs=3, seed=0)
    world.reload()               # make_env's first reset runs these three for you
    world.reload_stage2()
    world.after_reload()
    return world


mujoco = build("mujoco")
state = mujoco.state()
for entity, fields in state.items():
    print(entity, {key: value.shape for key, value in fields.items()})

meta = mujoco.state_space["arm"]["joint_pos"].metadata
print(meta["joint_names"], meta["joint_slices"], meta["units"])
print(mujoco.state_space["arm"]["actuator_target_pos"].metadata["actuator_names"])

# L0 (kinematic) and L1 (L0 + actuation) are the levels that cross backends.
l0 = select(state, "L0")
print(sorted(l0["arm"]))

# Partial writes are subtrees; masks are boolean (num_envs,), values hold the selected rows.
mask = np.array([False, True, True])
mujoco.write_state({"arm": {"joint_pos": np.array([[0.4, -0.3], [0.2, 0.1]])}}, mask=mask)
print(mujoco.state()["arm"]["joint_pos"].round(3))
print(mujoco.state(mask=mask)["arm"]["joint_pos"].shape)   # (2, 2): selected rows in env order

# The compatibility rule: a space comparison before anything is written.
reference = build("reference")
report = check_compatible(reference.state_space, mujoco.state_space)
print("reference -> mujoco:", report.ok, [(m.key, m.kind) for m in report.mismatches][:3])
report = check_compatible(mujoco.state_space, reference.state_space)
print("mujoco -> reference:", report.ok)   # body_pose is optional: the target recomputes it

# So an L1 state recorded on MuJoCo can be written to the reference backend.
reference.write_state(select(mujoco.state(), "L1"))
print(np.allclose(reference.state()["arm"]["joint_pos"], mujoco.state()["arm"]["joint_pos"]))
mujoco.close()
reference.close()
