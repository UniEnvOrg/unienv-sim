"""The Getting Started scene on Genesis: only the backend name and the device change.

Needs unienv-sim-genesis[sim] and a CUDA GPU (or device="cpu"). The first run compiles
Genesis kernels, which can take minutes; later runs use the cache.
"""

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, Uniform, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode, RootPoseNode, TaskNode, TaskSignals

from _paths import ASSETS, MENAGERIE

scene = SceneSpec(
    control_dt=0.02,
    robots=[RobotSpec("fr3", Asset.load(MENAGERIE / "franka_fr3" / "fr3.xml"))],
    objects=[
        ObjectSpec("floor", Asset.load(ASSETS / "floor.xml"), fixed=True),
        ObjectSpec("cube", Asset.load(ASSETS / "cube.urdf"),
                   pose=Uniform(low=(0.4, -0.2, 0.3, 1, 0, 0, 0), high=(0.6, 0.2, 0.3, 1, 0, 0, 0))),
    ],
    cameras=[CameraSpec("front", resolution=(320, 240), intrinsics=Intrinsics(250, 250, 160, 120),
                        pose=Pose((1.8, 0.0, 0.6), (0.5, -0.5, -0.5, 0.5)),
                        # The default variant is genesis.raster; name one per output to mix.
                        outputs={"rgb": "genesis.raster", "depth": "genesis.raster", "seg": "genesis.raster"})],
)


class CubeOnFloor(TaskNode):
    def evaluate(self, state):
        xp, cube = self.backend, state["cube"]
        resting = (cube["root_pose"][:, 2] < 0.03) & (xp.linalg.vector_norm(cube["root_twist"], axis=1) < 0.05)
        return TaskSignals(reward=xp.astype(resting, xp.default_floating_dtype),
                           terminated=xp.zeros_like(resting), success=resting)


# logging_level="error" hides Genesis warnings (its own asset checks print to stdout).
world = make_world(scene, physics="genesis", device="cuda", num_envs=2, seed=0, options={"logging_level": "error"})
env = make_env(world, [
    JointStateNode(world, "fr3_state", entity="fr3"),
    RootPoseNode(world, "cube_pose", entity="cube"),
    ActuatorTargetNode(world, "fr3_targets", entity="fr3", mode="delta"),
    CameraNode(world, "front_cam", camera="front"),
    CubeOnFloor(world, success_terminates=False, max_episode_steps=200),
])

context, obs, info = env.reset(seed=0)
xp = world.backend                                        # Genesis returns PyTorch tensors on its device
print(type(obs["cube_pose"]["pose"]).__name__, obs["cube_pose"]["pose"].device)
print("cube start:", obs["cube_pose"]["pose"][:, :3].cpu().numpy().round(3))   # same seed, same draws as MuJoCo
zeros = xp.zeros(env.action_space.shape, dtype=env.action_space.dtype, device=world.device)
for _ in range(50):
    obs, reward, terminated, truncated, info = env.step(zeros)
print("cube end:  ", obs["cube_pose"]["pose"][:, :3].cpu().numpy().round(3))
print("success:   ", info["success"].cpu().numpy())
print(obs["front_cam"]["rgb"].shape, env.observation_space["front_cam"]["rgb"].metadata["renderer"])
env.close()
