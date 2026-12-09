"""Run with Newton 1.6.1: python docs/backends/upstream/repros/newton-equality-transient.py."""
import json

import newton


MJCF = '''<mujoco model="parallel_slides">
  <option gravity="0 0 0" integrator="implicitfast"/>
  <worldbody><body name="root">
    <body name="driver"><joint name="j0" type="slide" axis="1 0 0" armature=".005" damping=".1"/>
      <inertial pos="0 0 0" mass=".01" diaginertia=".00001 .00001 .00001"/>
      <geom type="box" size=".01 .01 .01" contype="0" conaffinity="0"/>
    </body>
    <body name="follower"><joint name="j1" type="slide" axis="1 0 0" armature=".003"/>
      <inertial pos="0 0 0" mass=".01" diaginertia=".00001 .00001 .00001"/>
      <geom type="box" size=".01 .01 .01" contype="0" conaffinity="0"/>
    </body>
  </body></worldbody>
  <actuator><position name="drive" joint="j0" kp="100" kv="10"/></actuator>
  {equality}
</mujoco>'''


def run(dt, kind, impedance):
    equality = ''
    if kind != 'none':
        tag = ('connect body1="driver" body2="follower" anchor="0 0 0"' if kind == 'point'
               else 'joint joint1="j0" joint2="j1"')
        equality = f'<equality><{tag} solref=".005 1" solimp="{impedance} {impedance} .001"/></equality>'
    builder = newton.ModelBuilder(gravity=(0., 0., 0.))
    builder.add_mjcf(MJCF.format(equality=equality), floating=False, convert_mjc_equality_constraints=False)
    model = builder.finalize(device='cpu')
    solver = newton.solvers.SolverMuJoCo(model, use_mujoco_cpu=True, integrator='implicitfast',
                                        disable_contacts=True, iterations=300, ls_iterations=100, tolerance=1e-10)
    start, end = model.state(), model.state()
    newton.eval_fk(model, model.joint_q, model.joint_qd, start)
    control = model.control()
    control.joint_target_q.assign([.005, 0.])
    solver.step(start, end, control, None, dt)
    velocity = end.joint_qd.numpy()
    mass = .015 if kind == 'none' else .028  # mass + armature, or the sum for the ideal hard loop
    expected = .5 * dt / (mass + 10.1 * dt)   # same generalized effort, with implicit joint/drive damping
    print(json.dumps(dict(dt=dt, equality=kind, impedance=impedance, native=velocity.tolist(),
                          force=solver.mj_data.qfrc_actuator.tolist(), ideal_driver=expected,
                          ratio=float(velocity[0] / expected))))


if __name__ == '__main__':
    print('Newton', newton.__version__)
    for dt in (.005, .002, .001):
        run(dt, 'none', .95)
        for kind in ('point', 'affine'):
            for impedance in (.95, .9999):
                run(dt, kind, impedance)
