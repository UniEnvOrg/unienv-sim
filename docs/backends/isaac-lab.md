# Isaac Lab 3

For native settings, see the generated [PhysX / Kit](native-options/isaaclab.md) and [Newton](native-options/isaaclab-newton.md) option reference. The Newton adapter requires `solver.update_data_interval=1` so indexed state writes take effect on the next step. Leave `solver.disable_sensors=false` when using a native IMU or joint wrench; both need quantities computed by the solver.

`unienv-sim-isaaclab` registers two stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `isaaclab` | PhysX | `isaaclab.rtx` | Isaac Sim / Omniverse Kit |
| `isaaclab-newton` | Newton with MuJoCo Warp | `isaaclab-newton.warp` | Kit-less |

Install Isaac Lab 3 in its own Python 3.12 environment. The Kit wheel and
its dependency resolver options differ from the kit-less install; see the
package's README for commands, NVIDIA's EULA setting and pinned versions.

The [support matrix](support-matrix.md) is the source for capability and
verification status. Use [remote hosting](../guides/remote-hosting.md) when
pairing RTX with a physics runtime that cannot share the Kit process.

The package's [validation guide](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md)
shows how to reproduce the checks with a separate CPU MuJoCo drift anchor.
