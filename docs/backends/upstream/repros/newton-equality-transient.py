"""Compare the isolated MuJoCo and Newton equality transients (no UniEnv imports)."""
import argparse
import json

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


def run(engine, integrator, dt, kind, impedance):
    equality = ''
    if kind != 'none':
        tag = ('connect body1="driver" body2="follower" anchor="0 0 0"' if kind == 'point'
               else 'joint joint1="j0" joint2="j1"')
        equality = f'<equality><{tag} solref=".005 1" solimp="{impedance} {impedance} .001"/></equality>'
    xml = MJCF.format(equality=equality)
    if engine == 'mujoco':
        import mujoco as mj

        model = mj.MjModel.from_xml_string(xml)
        model.opt.integrator = getattr(mj.mjtIntegrator, 'mjINT_' + integrator.upper())
        model.opt.timestep = dt
        model.opt.iterations, model.opt.ls_iterations, model.opt.tolerance = 300, 100, 1e-10
        data = mj.MjData(model)
        data.ctrl[:] = .005
        mj.mj_forward(model, data)
        initial_force = data.qfrc_actuator.tolist()
        mj.mj_step(model, data)
        return report(dt, kind, impedance, initial_force, data.qvel)

    import newton

    builder = newton.ModelBuilder(gravity=(0., 0., 0.))
    builder.add_mjcf(xml, floating=False, convert_mjc_equality_constraints=False)
    model = builder.finalize(device='cpu')
    solver = newton.solvers.SolverMuJoCo(model, use_mujoco_cpu=True, integrator=integrator,
                                        disable_contacts=True, iterations=300, ls_iterations=100, tolerance=1e-10)
    start, end = model.state(), model.state()
    newton.eval_fk(model, model.joint_q, model.joint_qd, start)
    control = model.control()
    control.joint_target_q.assign([.005, 0.])
    solver.step(start, end, control, None, dt)
    report(dt, kind, impedance, solver.mj_data.qfrc_actuator.tolist(), end.joint_qd.numpy())


def report(dt, kind, impedance, force, velocity):
    mass = .015 if kind == 'none' else .028  # mass + armature, or the sum for the ideal hard loop
    expected = .5 * dt / (mass + 10.1 * dt)   # same generalized effort, with implicit joint/drive damping
    print(json.dumps(dict(dt=dt, equality=kind, impedance=impedance, native=velocity.tolist(),
                          force=force, ideal_driver=expected,
                          ratio=float(velocity[0] / expected))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine', choices=('mujoco', 'newton'))
    parser.add_argument('--integrator', choices=('implicitfast', 'rk4'), default='implicitfast')
    args = parser.parse_args()
    mod = __import__(args.engine)
    print(args.engine, mod.__version__, args.integrator)
    for dt in (.005, .002, .001):
        run(args.engine, args.integrator, dt, 'none', .95)
        for kind in ('point', 'affine'):
            for impedance in (.95, .9999):
                run(args.engine, args.integrator, dt, kind, impedance)
