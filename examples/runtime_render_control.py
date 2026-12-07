"""Move a camera in one environment and change the sun without rebuilding physics."""

from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world

from _paths import ASSETS


scene = SceneSpec(
    .02,
    objects=[ObjectSpec("cube", str(ASSETS / "cube.urdf"), fixed=True)],
    cameras=[CameraSpec("top", (64, 64), Intrinsics(80, 80, 32, 32),
                        pose=Pose((0, 0, .5), (0, 1, 0, 0)), runtime_control=True,
                        outputs={"rgb": "mujoco.gl"})],
    lighting=Lighting(lights=[DistantLight("sun", illuminance=600.)], dome=None),
)
world = make_world(scene, physics="mujoco", num_envs=2, seed=0)
try:
    world.reload()
    world.reload_stage2()
    world.after_reload()
    pipe = world.render_pipeline
    before = pipe.render_state()
    pipe.set_camera_pose("top", Pose((.1, 0, .5), (0, 1, 0, 0)), mask=[False, True])
    pipe.set_light("sun", illuminance=1200.)  # lux; broadcast to both rows
    images = pipe.render(["top"])["top"]["rgb"]
    print("camera x:", pipe.camera_pose("top")[:, 0].tolist())
    print("sun lux:", pipe.light("sun")["illuminance"].tolist())
    print("RGB:", images.shape)
    pipe.write_render_state(before)
    print("restored camera x:", pipe.camera_pose("top")[:, 0].tolist())
finally:
    world.close()
