"""Patch an imported asset with structured overrides: masses, damping, gains, materials, frames."""

import json

from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, Uniform, make_world
from unienv_sim.assets import (ActuatorOverride, AssetOverrides, Frame, JointOverride, LinkOverride,
                               MaterialOverride)

from _paths import ASSETS

arm = Asset.load(ASSETS / "arm.xml")

overrides = AssetOverrides(
    links={
        "upper": LinkOverride(mass=0.8),                                   # inertia scales with mass
        "re:(upper|lower)": LinkOverride(material=MaterialOverride(base_color=(0.9, 0.5, 0.1, 1.0))),
    },
    joints={"elbow": JointOverride(damping=0.4)},
    actuators={"shoulder": ActuatorOverride(kp=80.0)},                     # addressed by joint name
    add_frames=[Frame("camera_mount", "lower", Pose((0.1, 0, 0.03)))],
)
tuned = arm.with_overrides(overrides)
print([link.inertial.mass for link in tuned.ir.links if link.inertial])  # the patched IR
print({a.joint: a.kp for a in tuned.ir.actuators})
print([f.name for f in tuned.ir.frames])

# A key that matches nothing is a warning diagnostic, never silent.
typo = arm.with_overrides(AssetOverrides(joints={"elbw": JointOverride(damping=1.0)}))
print([d.code for d in typo.diagnostics if d.severity == "warning"])

# Scalar physical properties may be distributions. The core samples them per environment
# at the spec's resample_on time and hands them to the backend in the scene sample.
# Applying them is the backend's job: neither the reference nor the MuJoCo backend
# applies per-env override draws yet (see the overrides guide).
scene = SceneSpec(0.02, robots=[RobotSpec(
    "arm", arm, overrides=AssetOverrides(links={"lower": LinkOverride(mass=Uniform(0.2, 0.4))}),
    resample_on="reset")])
world = make_world(scene, physics="reference", num_envs=3, seed=1)
print(world.sampler.sample("reset").values["arm"]["overrides"])

# Overrides are plain data and serialize with the scene.
print(json.dumps(overrides.to_dict())[:120], "...")
assert AssetOverrides.from_dict(overrides.to_dict()) == overrides
