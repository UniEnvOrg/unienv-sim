# Isaac Lab 3


For native settings, see the generated [PhysX / Kit](native-options/isaaclab.md) and [Newton](native-options/isaaclab-newton.md) option reference.
`unienv-sim-isaaclab` registers two stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `isaaclab` | PhysX | `isaaclab.rtx` | Isaac Sim / Omniverse Kit |
| `isaaclab-newton` | Newton with MuJoCo Warp | `isaaclab-newton.warp` | Kit-less |

Install Isaac Lab 3 in its own Python 3.12 environment. The Kit wheel and
its dependency resolver options differ from the kit-less install; see the
package's README for commands, NVIDIA's EULA setting and pinned versions.

### Physics and rendering

- Physics and render assets use role-specific USD. The core can export USD
  from canonical URDF, MJCF and other supported sources. Fixed supports and
  fixed-base robots can be moved per environment; collisions and attached
  links follow. Uniform object scaling is baked into the USD export.
- The backends support `Contact`, `BodyProperties`, and the Isaac Lab
  differential IK override for `EEFPoseController`. Object slots use `park`
  or `reload`; native masked topology switching is not advertised.
- Cameras produce RGB, optical-axis depth and all four core segmentation
  levels. Warp also supplies geometric camera-space normals. RTX uses native
  UsdLux lights; Warp supports distant lights and uniform dome illumination.
  Camera poses can vary by environment at runtime; lights and domes are shared
  across the batch.
- Only one Isaac Lab world can be live per process. Split rendering works
  with local compatible physics or with [remote hosting](../guides/remote-hosting.md)
  to separate the Isaac and CPU MuJoCo runtimes. PhysX does not bind internal
  planar joints; Newton does. None of these
  variants binds internal free joints; floating entity roots are supported.

The package's `VALIDATION.md` records startup times, robot and contract
checks, drift against CPU MuJoCo, and measured rollout and camera rates.
