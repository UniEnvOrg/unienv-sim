"""Real CPU MuJoCo checks for simulated showcase trajectories."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _showcase_motion import simulate


def gripper(tmp_path):
    from unienv_sim import Asset

    path = tmp_path/'gripper.xml'
    path.write_text('''<mujoco model="opposed slide test">
      <worldbody><body name="base">
        <body name="left" pos="-.07 0 0"><joint name="open_left" type="slide" axis="1 0 0" range="0 .07" damping="2"/>
          <geom type="box" size=".025 .025 .025" mass=".15"/></body>
        <body name="right" pos=".07 0 0"><joint name="open_right" type="slide" axis="-1 0 0" range="0 .07" damping="2"/>
          <geom type="box" size=".025 .025 .025" mass=".15"/></body>
      </body></worldbody>
      <actuator><position name="drive_left" joint="open_left" kp="150" kv="4"/>
        <position name="drive_right" joint="open_right" kp="150" kv="4"/></actuator>
      </mujoco>''')
    return Asset.load(path)


def test_fingers_stop_at_self_contact_instead_of_forced_keys(tmp_path):
    pytest.importorskip('mujoco')
    asset = gripper(tmp_path)
    home = np.zeros(2)
    names = ('open_left', 'open_right')
    keys = [('close', np.full(2, .07), names), ('reopen', home, names)]
    q, record = simulate(asset, home, keys, fps=24, duration=1.6, passive_object=False)
    assert record['self_collision'] and record['segments'][0]['self_contacts'] == [['left', 'right']]
    assert all(r['distance'] > .015 for r in record['segments'][0]['remaining'])
    assert .04 < q.max() < .05
    assert np.max(np.abs(q[-1]-home)) < .001
    again, evidence = simulate(asset, home, keys, fps=24, duration=1.6, passive_object=False)
    np.testing.assert_array_equal(q, again)
    assert record == evidence


def test_passive_object_uses_showcase_force_not_an_authored_actuator(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset

    path=tmp_path/'drawer.xml'
    path.write_text('''<mujoco><worldbody><body name="base"><body name="tray">
      <joint name="slide" type="slide" axis="1 0 0" range="0 .25" damping="1"/>
      <geom type="box" size=".05 .05 .05" mass=".2"/>
      </body></body></worldbody></mujoco>''')
    asset = Asset.load(path)
    home = np.zeros(1)
    keys = [('open', np.array([.25]), ('slide',)), ('close', home, ('slide',))]
    q, record = simulate(asset, home, keys, fps=24, duration=1.6, passive_object=True)
    assert len(asset.ir.actuators) == 0 and record['external_pull'] == ['slide']
    assert q.max() > .24 and np.abs(q[-1,0]) < .002
    unpushed, report = simulate(asset, home, keys, fps=24, duration=1.6, passive_object=False)
    assert report['undriven'] == ['slide'] and np.all(unpushed == 0)
