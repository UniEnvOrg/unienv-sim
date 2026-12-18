"""Scene helpers shared by the three public FR3 × Robotiq demonstrations."""

from dataclasses import replace
from pathlib import Path

from _rollout import Demo, recorder
from unienv_sim import (
    Asset,
    CameraSpec,
    Intrinsics,
    Pose,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state.arrays import to_numpy
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_assets import load
from unienv_sim_assets.licenses import LicensePolicy
from unienv_sim_collection.embodiments import Embodiment
from unienv_sim_collection.policies import ActionMap, ObsMap, PoseObservation, RefPolicy
from unienv_sim_collection.stage_robotiq import CONTACT_OPTIONS

ASSETS = Path(__file__).with_name('assets')
FR3_ROBOTIQ = ('hf://UniEnvOrg/unienv-sim-assets/robots/assembled/fr3__robotiq_2f85@0.2.1'
               '#sha256:a5200f3f88b630880659efb9d9530042188c22755859ebdaeeaf4c803d87c955')
PUBLIC = LicensePolicy(public_only=True)
CAM = 'overview'
INTRINSICS = (480., 480., 320., 240.)
ROUTES = {'mujoco': 'mujoco.filament', 'mjwarp': 'mjwarp.raytrace', 'mjx': 'mujoco.filament',
          'genesis': 'genesis.raster', 'isaaclab': 'isaaclab.rtx', 'isaaclab-newton': 'isaaclab-newton.warp',
          'ovphysx': 'ovphysx.ovrtx'}


def world(backend, seed, num_envs, preview):
    adapter = {'timestep': .002}
    settings = {'adapter': adapter}
    if backend == 'mjx':
        adapter.update(impl='warp', naconmax=192, njmax=768)
    if backend == 'mjwarp':
        adapter.update(nconmax=192, nccdmax=192, njmax=768, deterministic=True)
    if backend in {'mujoco', 'mjwarp', 'mjx'}:
        settings['option'] = CONTACT_OPTIONS
    if backend == 'isaaclab-newton':
        settings['solver'] = {'nconmax': 192, 'njmax': 768, 'cone': 'elliptic', 'impratio': 10.}
    cameras = ([CameraSpec(CAM, (640, 480), Intrinsics(*INTRINSICS), Pose((.50, 0., 1.35), (0., 1., 0., 0.)),
                           outputs=dict.fromkeys(('rgb', 'depth'), ROUTES[backend]))] if preview else [])
    scene = SceneSpec(.02, cameras=cameras, physics=PhysicsSpec(backends={backend: settings}))
    return make_world(scene, physics=backend, seed=seed, num_envs=num_envs,
                      device='cpu' if backend == 'mujoco' else 'cuda:0',
                      render_options={'mujoco': {'device': 'cpu'}} if preview and backend in {'mujoco', 'mjx'} else None)


def home_frames(embodiment):
    ir = embodiment.asset.ir
    links = link_pose_map(ir, ir.keyframes['home'])
    return {f.name: matrix(links[f.link]) @ matrix(f.origin) for f in ir.frames}


def tool_profile(embodiment):
    """GraspCache needs axes in the exported TCP, not the vendor mount frame."""
    assembly = embodiment.asset.composition
    mount, = (m for m in assembly.mounts if assembly.parts[m.child].interface.role == 'eef')
    hand = assembly.parts[mount.child]
    _, metadata = read_local_package(hand.manifest.path.parent)
    frames = home_frames(embodiment)
    tcp = frames[embodiment.frames['arm']]
    to_tcp = tcp[:3, :3].T @ frames[mount.prefix + 'mount'][:3, :3]

    def axis(key):
        sign, direction = metadata['frame'][key]
        return tuple(to_tcp[:, 'xyz'.index(direction)] * {'+': 1, '-': -1}[sign])

    return replace(embodiment.eefs['arm'].gripper, approach_axis=axis('approach'), open_axis=axis('open'))


def mounted(world, ref):
    embodiment = Embodiment.from_assembled(load(ref, policy=PUBLIC))
    eef = replace(embodiment.eefs['arm'], gripper=tool_profile(embodiment))
    embodiment = replace(embodiment, eefs={'arm': eef})
    return embodiment.attach(world, disable_gravity=True)


def make_demo(world, robot, nodes, build_graph, *, name, directory, slots=None):
    record = recorder(world, directory, name)
    control = robot.nodes(frame='world', observe=('tcp',), solver='portable')
    env = make_env(world, [*control, *nodes, *([record] if record else [])], render_mode=None, direct_return=False)

    def bind(env):
        obs = ObsMap(tcp={'arm': PoseObservation(f'{robot.entity}_tcp', index=0)}, slots=slots or {})
        act = ActionMap({f'{robot.entity}_arm': ('arm',)}, {f'{robot.entity}_gripper': 'arm'})
        return RefPolicy.from_env(env, build_graph(env), obs, act)

    return Demo(env, bind, record)


def sample_asset(name):
    return Asset.load(ASSETS / name)


def snapshot(path, env, policy, observation, action):
    from PIL import Image

    pipe = env.world.render_pipeline
    frames = pipe.render((CAM,))[CAM]
    output = policy.visualize_action(frames['rgb'], observation, action, depth=frames['depth'],
                                     camera_pose=pipe.camera_pose(CAM), intrinsics=INTRINSICS)
    Image.fromarray(to_numpy(output[0])).save(path)
