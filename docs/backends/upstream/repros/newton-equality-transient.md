# Matched MuJoCo and Newton equality-transient control

Run `python docs/backends/upstream/repros/newton-equality-transient.py newton`
in the Newton 1.6.1 environment and rerun with `mujoco` and with
`mujoco --integrator rk4`. The repro imports no UniEnv or Isaac code. It uses
public `ModelBuilder.add_mjcf` and `SolverMuJoCo(use_mujoco_cpu=True)` for
Newton; both paths use the same zero-gravity, no-contact MJCF. The 0.005 m
step starts at rest and applies 0.5 N to one slide. Either a point or affine
equality joins the two parallel slides. A hard equality would give both
slides 0.03185 m/s at 5 ms.

| 5 ms, impedance 0.95 | No equality (driver/ideal) | Point (driver/ideal) | Affine (driver/ideal) |
| --- | ---: | ---: | ---: |
| Newton 1.6.1, implicitfast | 1.000 | 0.652 | 0.670 |
| MuJoCo 3.12.0 or 4.1.0, implicitfast | 1.000 | 0.680 | 0.680 |
| MuJoCo 3.12.0 or 4.1.0, RK4 | −1.595 | 1.021 | 1.021 |

The no-equality RK4 result is unstable at this timestep with these gains and
is not a fidelity control for the coupled model. With the equality present,
plain MuJoCo's RK4 point case measures (0.03251, 0.03166) m/s. Increasing
impedance to 0.9999 without switching the integrator gives effectively
identical results in Newton and plain MuJoCo (driver ratio 0.642). Increasing
iterations to 300, with 100 line-search iterations and `1e-10` tolerance,
does not restore the hard tangent. These are measurements of a shared
integration behavior, not evidence of a Newton bug.

On the loaded Robotiq, the Newton driver delivers 0.4999995 N·m for the
0.5 N·m request. At 5 ms the driver response was 0.553× its ideal with both
constraint types, 0.605× without point loops, and 1.000× without either
constraint type. The isolated control explains why the one-step finger
result cannot certify the hard tangent. Separate Robotiq failures (including
151–170 μm terminal point gaps against 10 μm, and 0.00060–0.00061 rad affine
error against 0.00001 rad) still block a G7 pass.
