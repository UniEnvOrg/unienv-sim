# Draft issue: implicit step leaves a large normal velocity on an equality

**Not filed.** Reproduced on Newton 1.6.1 using its public
`ModelBuilder.add_mjcf` and `SolverMuJoCo(use_mujoco_cpu=True)` APIs. The CPU
repro has no Isaac Lab or UniEnv dependency. Run
`python docs/backends/upstream/repros/newton-equality-transient.py` in the
Newton environment. No contacts, zero gravity, zero initial position and
velocity, 300 iterations, 100 line-search iterations, `1e-10` tolerance.
The control changes one target to 0.005 m; the solved actuator force is
0.49999999 N in every case.

The equality is either a point constraint joining two parallel slides or a
1:1 linear joint equality. With no equality the measured driver velocity
agrees with the implicit-damping calculation. With a hard equality the
canonical response has equal slide velocities: at 5 ms both should be
0.031847 m/s. At impedance 0.95 the point case measures (0.020753, 0.087746)
m/s; the affine case measures (0.021333, 0.084821) m/s. At impedance 0.9999
both measure about (0.02045, 0.08928) m/s. Thus increasing impedance does not
bring the integrated step onto the tangent. The driven ratio to the ideal is:

| dt | No equality | Point (.95) | Affine (.95) |
| --- | ---: | ---: | ---: |
| 5 ms | 1.000 | 0.652 | 0.670 |
| 2 ms | 1.000 | 0.745 | 0.765 |
| 1 ms | 1.000 | 0.825 | 0.848 |

A question for upstream: does the implicit actuator damping update project
its correction through the equality Jacobian, or is the post-integration
normal velocity expected? Is there a documented way to get a constrained
implicit response without switching integrator or reducing the timestep?

The related Isaac Lab 3.0 / Newton 1.6.1 Robotiq G7 probe used the same pose
and 5 ms command in all controls. The actuator delivered 0.4999995 N·m for a
0.5 N·m request; the driver response was 0.553× the ideal with the four-bar
and affine equality, 0.605× without the point loops, and 1.000× without
both types of equality. 300 iterations and 100 line-search iterations did
not change it. This isolates the class of transient to native integration
of the equality, not control scaling. It does **not** qualify the Robotiq
100 ms hold: the measured point gaps are 151–170 μm (G7 limit 10 μm), with
an affine residual of 0.00060–0.00061 rad (limit 0.00001 rad). Those are
separate blocking results, as are any other unexplained observed differences.
