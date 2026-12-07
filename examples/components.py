"""Components: per-backend features behind versioned contracts (here MuJoCo's Contact and BodyProperties)."""

import numpy as np

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.plugins import resolve_component

from _paths import ASSETS

scene = SceneSpec(0.02, objects=[ObjectSpec("floor", Asset.load(ASSETS / "floor.xml"), fixed=True),
                                 ObjectSpec("cube", Asset.load(ASSETS / "cube.urdf"), pose=Pose((0, 0, 0.1)))])
world = make_world(scene, physics="mujoco", num_envs=2)

Contact = resolve_component("mujoco", "Contact")              # imports only the selected class
BodyProperties = resolve_component("mujoco", "BodyProperties")
print(Contact.kind, Contact.contract_version)

contact = Contact(world, "cube_contact", entity="cube")
properties = BodyProperties(world, "props")
env = make_env(world, [contact, properties])
_, obs, _ = env.reset(seed=0)        # BodyProperties has no observation: obs is the Contact's
print("after reset:", obs["net_force"][0])   # NaN until the first physics step
for _ in range(25):
    obs, *_ = env.step(None)
print("resting:    ", obs["net_force"][0].round(2))   # about m * g = 1.96 N up

print("mass:", properties.get("cube", "mass").ravel())             # (num_envs, bodies)
properties.set("cube", "mass", np.array([[0.5]]), mask=np.array([False, True]))   # env 1 only
print("mass:", properties.get("cube", "mass").ravel())

# A backend without a component says so, and lists who provides it.
try:
    resolve_component("reference", "Contact")
except ValueError as error:
    print("ValueError:", str(error).split("; installed providers:", 1)[0])
env.close()
