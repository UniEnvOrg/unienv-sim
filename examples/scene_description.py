"""Distributions, resample_on, object slots and the JSON form of a SceneSpec."""

import json

import numpy as np

from unienv_sim import (Asset, Choice, Normal, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSampler, SceneSpec,
                        Uniform)
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, VisualGeom

from _paths import ASSETS


def block(name, size):
    """A one-link rigid object authored as IR."""
    shape = Box(size)
    return Asset(AssetIR(name, name, (Link(name, Inertial(0.1, inertia=(1e-4, 1e-4, 1e-4, 0, 0, 0)),
                                           (VisualGeom("v", shape),), (CollisionGeom("c", shape),)),)))


scene = SceneSpec(
    control_dt=0.05,
    objects=[
        ObjectSpec("floor", Asset.load(ASSETS / "floor.xml"), fixed=True),
        # Drawn once per (re)build: the same mass in every episode of an env.
        ObjectSpec("weight", block("weight", (0.1, 0.1, 0.1)), pose=Pose((0, 0.5, 0.05)),
                   mass=Normal(1.0, 0.1, low=0.5), resample_on="build"),
    ],
    slots=[
        # One of three objects per env, redrawn at every reset; inactive choices are parked.
        ObjectSlot("target", choices=[ObjectSpec("cube", block("cube", (0.05, 0.05, 0.05))),
                                      ObjectSpec("plate", block("plate", (0.12, 0.12, 0.01))),
                                      ObjectSpec("bar", block("bar", (0.2, 0.03, 0.03)))],
                   p=[0.5, 0.25, 0.25],
                   pose=Uniform((-0.1, -0.1, 0.05, 1, 0, 0, 0), (0.1, 0.1, 0.05, 1, 0, 0, 0)),
                   mode="park"),
    ],
)
print(scene.entity_names())                    # ('floor', 'weight', 'target')

# The core samples every distribution from counter-based per-env streams: the same seed
# gives the same scene on every backend, whichever envs reset together.
sampler = SceneSampler(scene, num_envs=4, seed=7)
build = sampler.sample("build")
print(build.values["weight"]["mass"])         # (4,) masses, one per env
print(build.values["target"]["choice"])       # (4,) slot choice indices
reset = sampler.sample("reset", mask=np.array([True, False, True, False]))
print(reset.env_ids, sorted(reset.values))   # only reset-time fields of envs 0 and 2

again = SceneSampler(scene, num_envs=4, seed=7).sample("build")
assert np.array_equal(again.values["target"]["choice"], build.values["target"]["choice"])

# A SceneSpec is plain data. Assets loaded from files are stored by reference
# (their source paths); authored IR is embedded.
data = scene.to_dict()
text = json.dumps(data)
restored = SceneSpec.from_dict(json.loads(text))
print(len(text), "bytes of JSON;", restored.slots[0].mode, restored.objects[1].mass)
