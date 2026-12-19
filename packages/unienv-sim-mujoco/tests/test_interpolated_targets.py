"""Optimized CPU ctrl writes must be bit-identical to the stock setter."""
from contextlib import closing

import numpy as np
import pytest

from unienv_sim import RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state import fields as f
from unienv_sim.world.sim_world import SimWorld


@pytest.mark.parametrize('rows', [1, 3])
def test_cpu_ramp_matches_setter(tmp_path, rows):
    # Non-unit signed gears check that the float32 command rounds *before*
    # native ctrl scaling, including on the final tick.
    path = tmp_path / 'arm.xml'
    path.write_text('''<mujoco><worldbody>
      <body name="base"><body name="tip"><joint name="x" type="slide" axis="1 0 0"/>
        <joint name="y" type="slide" axis="0 1 0"/><geom size=".1"/></body></body>
      </worldbody><actuator>
        <position name="b" joint="y" gear="-2.3" kp="1"/>
        <position name="a" joint="x" gear="1.7" kp="1"/>
      </actuator></mujoco>''')
    scene = SceneSpec(.02, robots=[RobotSpec('arm', path, fixed_base=True, target_interpolation='linear')])

    def run(reference):
        trace = []
        rng = np.random.default_rng(779)
        with closing(make_world(scene, physics='mujoco', num_envs=rows, options={'timestep': .002})) as w:
            initialize(w)
            if reference:
                w._composed_world._make_position_ramp = SimWorld._make_position_ramp.__get__(w._composed_world)
            mask = np.arange(rows) == 0
            for period, release in enumerate((0, 7, 7, 2, 9, None, 0, (0, 3), (0, 3), 1)):
                if period == 4:
                    w.reset(mask=mask)
                if period == 5:
                    w.set_actuator_targets('arm', 'position', np.array([[.3]], np.float32), [1], mask=mask)
                values = rng.uniform(-.4, .4, (rows, 2)).astype(np.float32)
                k = rng.integers(0, 11, (rows, 2)) if release is None else np.full((rows, 2), release)
                with w.control_interval(10, .02):
                    w.stage_targets(('arm', 'position', [1, 0]), values, switch_tick=k)
                    for _ in range(10):
                        w.step()
                        cache = w.state()['arm'][f.ACTUATOR_TARGET_POS]
                        ctrl = np.stack([w.native_snapshot(i)[1].ctrl for i in range(rows)])
                        trace.append((cache.tobytes(), ctrl.tobytes()))
                if not reference and period == 1:
                    assert w._target_ramps['arm'].samples is not None
        return trace

    assert run(False) == run(True)


@pytest.mark.parametrize('rows', [1, 3])
def test_ramp_leaves_velocity_ctrl_untouched(tmp_path, rows):
    path = tmp_path / 'mixed.xml'
    path.write_text('''<mujoco><worldbody>
      <body name="base"><body name="tip"><joint name="x" type="slide" axis="1 0 0"/>
        <joint name="y" type="slide" axis="0 1 0"/><geom size=".1"/></body></body>
      </worldbody><actuator>
        <velocity name="speed" joint="x" kv="2"/>
        <position name="angle" joint="y" kp="1"/>
      </actuator></mujoco>''')
    scene = SceneSpec(.02, robots=[RobotSpec('arm', path, fixed_base=True, target_interpolation='linear')])
    with closing(make_world(scene, physics='mujoco', num_envs=rows, options={'timestep': .002})) as w:
        initialize(w)
        speed = np.arange(1, rows + 1, dtype=np.float32) / 8
        w.set_actuator_targets('arm', 'velocity', speed[:, None])
        with w.control_interval(10, .02):
            w.stage_targets(('arm', 'position', None), np.full((rows, 1), .5),
                            switch_tick=np.zeros((rows, 1), int))
            for tick in range(10):
                w.step()
                assert w._target_ramps['arm'].samples is None
                ctrl = np.stack([w.native_snapshot(i)[1].ctrl for i in range(rows)])
                np.testing.assert_array_equal(ctrl[:, 0], speed)
                np.testing.assert_allclose(ctrl[:, 1], .5 * (tick + 1) / 10, atol=1e-7)
