"""One native prototype retains the scene wrapper's contact graph."""
import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices

from .scenes import host, initialize


@pytest.mark.parametrize('filtered', [False, True], ids=['free_box', 'filtered_slide'])
def test_static_scenery_and_free_base(sim_backend, create_world, tmp_path, filtered):
    if sim_backend not in ('mujoco', 'mjwarp', 'mjx', 'genesis', 'isaaclab', 'isaaclab-newton'):
        pytest.skip('MJCF scene-wrapper coverage is defined on the six rigid engines')
    pytest.importorskip('mujoco')
    path = tmp_path / 'floor_and_robot.xml'
    child = ('''<body name="child" pos=".4 0 0"><joint name="slider" type="slide" axis="0 0 1"/>
                <geom name="pass_through" size=".05" density="100" contype="4" conaffinity="0"/></body>''' if filtered else '')
    shape = 'type="sphere" size=".05"' if filtered else 'type="box" size=".05 .05 .05"'
    path.write_text(f'''<mujoco><worldbody>
      <geom name="floor" type="plane" size="0 0 .05" contype="0" conaffinity="2"/>
      <body name="base" pos="0 0 .3"><freejoint name="place"/>
        <geom name="bumper" {shape} contype="2" conaffinity="0"/>{child}
      </body></worldbody></mujoco>''')
    asset = Asset.load(path)
    ir = asset.ir
    assert ir.scene_base == 'place'
    world = initialize(create_world(SceneSpec(.005, robots=[RobotSpec('wrapper', asset)]), render=False))
    pose_start = host(world.state()['wrapper'][f.ROOT_POSE]).copy()
    coordinates = joint_slices(ir)
    free = coordinates['place'][0]
    for _ in range(200):
        world.step()
    state = world.state()['wrapper']
    q = host(state[f.JOINT_POS])[0]
    assert q[free + 2] + ir.scene_base_joint.origin.position[2] == pytest.approx(.05, abs=.012)
    assert host(state[f.ROOT_POSE]) == pytest.approx(pose_start, abs=1e-6)
    if filtered:
        # Compare the actual child height when exposed. Contact solvers
        # need not give the same fall distance, but a resting sphere cannot
        # be below the floor.
        if f.BODY_POSE in state:
            child_z = host(state[f.BODY_POSE])[0, 2, 2]
        else:
            child_z = q[free + 2] + .3 + q[coordinates['slider'][0]]
        assert child_z < -.15
    world.reset()
    assert host(world.state()['wrapper'][f.JOINT_POS])[0, free:free+3] == pytest.approx([0., 0., 0.], abs=1e-6)
