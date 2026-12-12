"""Check the mount epoch against a locally staged set of FR3 recipes.

Set UNIENV_SIM_FR3_MOUNT_RECIPES to a folder containing `<assembly>.path`
files (one path to the corresponding scratch manifest per file). No assets
are published or downloaded by this test.
"""
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset
from unienv_sim.assets._kinematics import matrix
from unienv_sim.state.kinematics import link_pose_map


@pytest.fixture
def load_mount_recipe():
    if not (root := os.environ.get('UNIENV_SIM_FR3_MOUNT_RECIPES')):
        pytest.skip('set UNIENV_SIM_FR3_MOUNT_RECIPES to the locally staged mount recipes')

    def load(name):
        return Asset.load((Path(root) / f'fr3__{name}.path').read_text().strip())
    return load


@pytest.mark.parametrize('name', ('allegro_right', 'aloha_gripper', 'leap_v1_right', 'wuji2_right', 'umi_gripper'))
def test_mount_datums(load_mount_recipe, name):
    asset = load_mount_recipe(name)
    ir = asset.ir
    poses = link_pose_map(ir, ir.keyframes['home'])
    frames = {f.name: matrix(poses[f.link]) @ matrix(f.origin) for f in ir.frames}
    mates = ([('g_mount_face', 'flange')] if name == 'wuji2_right' else
             [('a_parent', 'flange'), ('g_mount_face', 'a_child')])
    for a, b in mates:
        np.testing.assert_allclose(frames[a][:3, 3], frames[b][:3, 3], atol=1e-8)
        np.testing.assert_allclose(frames[a][:3, 2], frames[b][:3, 2], atol=1e-8)
    assert 'tcp' in frames
    if name == 'umi_gripper':
        relative = matrix(poses['fr3_link7'])[:3, :3].T @ matrix(poses['g_umi_gripper'])[:3, :3]
        np.testing.assert_allclose(relative[:, 0], [2**-.5, 2**-.5, 0], atol=1e-8)
    elif name == 'leap_v1_right':
        relative = frames['flange'][:3, :3].T @ matrix(poses['g_leap_palm'])[:3, :3]
        np.testing.assert_allclose(relative[:, 0], [0, 0, 1], atol=1e-8)
        np.testing.assert_allclose(-relative[:, 2], [1, 0, 0], atol=1e-8)
        np.testing.assert_allclose(relative[:, 1], [0, 1, 0], atol=1e-8)
    elif name == 'wuji2_right':
        assert 'a_parent' not in frames
        relative = frames['flange'][:3, :3].T @ matrix(poses['g_mount'])[:3, :3]
        np.testing.assert_allclose(-relative[:, 2], [0, 0, 1], atol=1e-8)
        # The diagonal OEM slots fit A50 at 90° steps: thumb has positive
        # flange Y with the 45° residual, pad direction likewise retains +X.
        np.testing.assert_allclose(relative[:, 0], [2**-.5, 2**-.5, 0], atol=1e-8)
        np.testing.assert_allclose(relative[:, 1], [2**-.5, -2**-.5, 0], atol=1e-8)


def test_umi_fingers_close_and_reopen(load_mount_recipe, tmp_path):
    mj = pytest.importorskip('mujoco')
    asset = load_mount_recipe('umi_gripper')
    model = mj.MjModel.from_xml_path(str(asset.export('mjcf', tmp_path, role='physics').path))
    data = mj.MjData(model)
    model.opt.gravity[:] = 0  # Isolate the gripper command from FR3 servo settings.
    mj.mj_resetDataKeyframe(model, data, model.key('home').id)
    mj.mj_forward(model, data)
    assert data.ncon == 0
    joints, actuators = [], []
    for side in ['left', 'right']:
        name = f'g_{side}_finger_joint'
        joints.append(model.joint(name).qposadr[0])
        actuators.append(model.actuator(name + '_actuator').id)
    np.testing.assert_allclose(data.qpos[joints], 0, atol=1e-8)
    for command in (0.032, 0):
        data.ctrl[actuators] = command
        for _ in range(1500):
            mj.mj_step(model, data)
        np.testing.assert_allclose(data.qpos[joints], command, atol=.001)
