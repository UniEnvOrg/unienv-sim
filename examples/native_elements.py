"""Add a native site sensor through JSON and retrieve its compiled address."""

import json

from unienv_sim import NativeElement, RobotSpec, SceneSpec, make_env, make_world
from _paths import ASSETS

scene = SceneSpec(.02, robots=[RobotSpec("arm", str(ASSETS / "arm.xml"))])
world = make_world(scene, physics="mujoco")
world.scene.add_native_element(
    NativeElement("tip_orientation", "mujoco", "sensor", {"type": "framequat", "site": ["arm", "tcp"]}),
    owner="instrumentation",
)
env = make_env(world, [])
try:
    env.reset()
    address = world.native_element("tip_orientation")
    print("native channels:", address.dimension)
    recording = json.loads(json.dumps(world.scene.to_dict(), allow_nan=False))
    replay = make_world(SceneSpec.from_dict(recording), physics="reference")
    replay.freeze_scene()
    print("replay disposition:", replay.build_report()["native_elements"]["tip_orientation"]["status"])
    replay.close()
finally:
    env.close()
