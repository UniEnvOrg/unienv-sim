"""Dynamic objects with implicit MJCF and explicit URDF world welds."""

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
from unienv_sim.plugins import get_backend

from .scenes import asset, host, initialize


def test_free_object_world_weld(sim_backend, physics, create_world, tmp_path, record_property):
    if get_backend(sim_backend).purpose == "testing":
        pytest.skip("requires contact dynamics")
    mjcf = tmp_path / "box.xml"
    mjcf.write_text('''<mujoco model="box"><worldbody><body name="box">
        <geom type="box" size=".05 .05 .05"/>
    </body></worldbody></mujoco>''')
    urdf = tmp_path / "box.urdf"
    urdf.write_text('''<robot name="box"><link name="world"/><link name="box">
        <collision><geometry><box size=".1 .1 .1"/></geometry></collision>
        <inertial><mass value="1"/><inertia ixx=".00166667" iyy=".00166667" izz=".00166667"
            ixy="0" ixz="0" iyz="0"/></inertial></link>
        <joint name="mount" type="fixed"><parent link="world"/><child link="box"/>
            <origin xyz="0 0 .02"/></joint></robot>''')
    floating = tmp_path / "floating.urdf"
    floating.write_text(urdf.read_text().replace('type="fixed"', 'type="floating"'))
    cabinet = tmp_path / "cabinet.xml"
    cabinet.write_text('''<mujoco model="cabinet"><worldbody><body name="base">
        <geom type="box" size=".08 .08 .05"/>
        <body name="drawer" pos="0 0 .08"><joint name="slide" type="slide" axis="1 0 0" range="0 .05"/>
            <geom type="box" size=".04 .04 .02"/></body>
    </body></worldbody></mujoco>''')
    scene = SceneSpec(.01, objects=[
        ObjectSpec("table", asset("floor.xml"), fixed=True),
        ObjectSpec("implicit", Asset.load(mjcf), pose=Pose((-.3, 0., .1))),
        ObjectSpec("explicit", Asset.load(urdf), pose=Pose((0., 0., .08))),
        ObjectSpec("floating", Asset.load(floating), pose=Pose((.6, 0., .08))),
        ObjectSpec("cabinet", Asset.load(cabinet), pose=Pose((.3, 0., .1))),
    ])
    world = initialize(create_world(scene, render=False))
    notes = [item for item in world.build_report()["decisions"] if item["rule_id"] == "asset.root_attachment.exact"]
    centers = {"implicit": -.3, "explicit": 0., "cabinet": .3, "floating": .6}
    assert {item["subject"] for item in notes} == centers.keys()
    assert "0.02" in next(item["detail"] for item in notes if item["subject"] == "explicit")
    initial = world.state()
    for name in centers:
        ir = world.asset_ir(name)
        assert ir.root == ("base" if name == "cabinet" else "box")
        assert [joint.name for joint in ir.joints] == (["slide"] if name == "cabinet" else [])
        np.testing.assert_allclose(host(initial[name]["root_pose"])[:, 2], .1, atol=1e-5)
    world.write_state({"cabinet": {"joint_pos": [[.02]]}})
    np.testing.assert_allclose(host(world.state()["cabinet"]["joint_pos"]), [[.02]], atol=1e-5)
    for _ in range(round(.75 / world.world_timestep)):
        world.step()
    state = world.state()
    # Same support face and contact tolerances as the uniform-scale probe.
    for name, x in centers.items():
        pose = host(state[name]["root_pose"])[0]
        record_property(f"{name}_settled_pose", pose.tolist())
        np.testing.assert_allclose(pose[:3], [x, 0., .05], atol=.018)
        np.testing.assert_allclose(np.abs(pose[3:]), [1., 0., 0., 0.], atol=.018)
        assert abs(host(state[name]["root_twist"])[0, 2]) < .07
