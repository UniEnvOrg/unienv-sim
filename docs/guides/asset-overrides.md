# Asset Overrides

`AssetOverrides` patches an imported asset with structured objects instead of edited files, like Genesis's surface objects. Every field left `None` keeps the imported value.

| Override | Addressed by | Fields |
| --- | --- | --- |
| `links={name: LinkOverride(...)}` | link name | `mass` (inertia scales with it unless `inertia` is given), `com`, `inertia`, `friction` and `restitution` (all collision geoms of the link), `material` (all visual geoms) |
| `geoms={"link/geom": GeomOverride(...)}` | `"link/geom"` | `geometry`, `origin`, `material`, `friction`, `restitution`, `groups`, `enabled` |
| `joints={name: JointOverride(...)}` | joint name | `limits`, `damping`, `friction`, `armature`, `default_position`, `fixed` |
| `actuators={joint: ActuatorOverride(...)}` | the **joint** name | `kind`, `kp`, `kd`, `effort_limit`, `velocity_limit`, `ctrl_range`; creates an actuator if the joint has none and `kind` is given |
| `add_frames=[Frame(...)]` | | Frames to add: TCPs, camera mounts |
| `collision_filter=CollisionFilter(...)` | | Merged into the imported filter |
| `scale` | | Uniform scale of the whole asset |

Setting both bounds of `JointOverride.limits` to finite values converts a
`continuous` hinge to `revolute` in the patched IR, before export. One-sided
or unbounded limits leave the joint continuous.

`MaterialOverride` patches a `PBRMaterial`: base color, metallic, roughness, emissive, and any texture path.

Any key may be a regular expression with the `re:` prefix (`"re:finger_.*"`). A key that matches nothing is a warning diagnostic (`OVERRIDE_NO_MATCH`), since it is most likely a typo.

## Applying overrides

Overrides can be attached in two places:

- `asset.with_overrides(overrides)` returns a new `Asset` sharing the same sources; its `ir` is patched.
- `RobotSpec(..., overrides=...)` and `ObjectSpec(..., overrides=...)` attach them in the scene, and they serialize with it.

Exports and generated backend files include build-time overrides. A backend that loads a **supplied** file verbatim must apply `handle.overrides` itself.

## Example

```python
--8<-- "examples/asset_overrides.py"
```

Output:

```text
[4.096000000000001, 0.8, 0.3]
{'elbow': 56.0, 'shoulder': 80.0}
['tcp', 'camera_mount']
['OVERRIDE_NO_MATCH']
masses at build: [0.263 0.369 0.249]
masked reset:    [0.279 0.369 0.249]
{"links": {"upper": {"mass": 0.8, "com": null, "inertia": null, "friction": null, "restitution": null, "material": null, ...
```

The elbow's `kp` reads 56 N·m/rad: the MJCF actuator has `kp=14` and `gear=2`, and the IR states gains physically, at the joint.

`Joint.friction` is an absolute Coulomb effort (N for a slide, N·m for a
hinge), the same quantity as MJCF `frictionloss`. For scalar joints the USD
exporter writes matching `staticFrictionEffort` and `dynamicFrictionEffort`
under `PhysxJointAxisAPI:linear` or `PhysxJointAxisAPI:angular`. Import converts
stage mass and length units to SI. Different static and dynamic efforts and
the older dimensionless `physxJoint:jointFriction` cannot be mapped to that
one IR value; the importer records a loss instead of guessing.

## Freeze passive joints at build time

Use `JointOverride(fixed=True)` to remove a passive hinge or slide from the model, not just
limit its travel. Supply a constant `default_position` in radians or metres to choose the
pose. Otherwise the asset's default keyframe (`home` if none is named) or joint reference
position is used. The weld preserves the joint origin, pivot and link geometry. Joint limits,
springs, damping, friction and armature no longer apply.

```python
from unienv_sim import RobotSpec
from unienv_sim.assets import AssetOverrides, JointOverride

fixture = RobotSpec("cabinet", cabinet_asset, fixed_base=True, overrides=AssetOverrides(
    joints={"door": JointOverride(fixed=True, default_position=0.4)},
))
```

The same patch works on `ObjectSpec.overrides`. **Rebuild the world to change a weld.**
Remove those joints from `initial_joint_positions`, state writes and observation selectors:
`joint_pos` and `joint_vel` shrink in canonical order and disappear entirely when empty.
`root_pose` and link poses remain available. `world.asset_ir(name).frozen_joints` records
names and coordinates; the patched asset's diagnostics also list them.

Only revolute, continuous and prismatic joints are supported. Actuated joints, fixed tendon
terms, constant equalities and joints on a loop closure are refused. Freeze both ends of a
mimic/coupling together or neither. A fully frozen fixed-base `RobotSpec` is supported on
MuJoCo, MJWarp, Isaac Lab Newton and Kit. On OvPhysX, keep at least one joint live; the
Lab 3.0 empty joint buffer cannot be pinned.

For a room, `build_room` consumes the layout's initial positions for the selected fixtures.
Use a collection of fixture names, or `"all"` minus `keep_live`. Unknown names raise an error.
The room keeps its entity names and link-mounted receptacles.

```python
from unienv_sim_collection.scenes import build_room

room = build_room(world, layout_ref, freeze_fixtures="all", keep_live=("drawer",))
```

## Distributions in overrides

Use a distribution on a path declared in the physics backend's `PhysicsCapabilities.per_env_overrides`.
For example, `LinkOverride(mass=Uniform(0.8, 1.2))` draws one mass per environment and applies each
value to the model. A masked reset redraws only selected rows when the owning `ObjectSpec` or
`RobotSpec` uses `resample_on="reset"`. `"build"` and `"reload"` draws are retained on reset.
`make_world` rejects distributions on unlisted paths, naming the backend, path and entity.
Plain values still patch the asset at build time; geometry, materials, frames and joint limits are
not runtime override paths on the shipped adapters.

Paths are generated from the override dataclasses and available as `unienv_sim.assets.OverridePath`
constants (e.g. `OverridePath.LINK_MASS` is `"link.mass"`). Regexes are applied in lexical order before
exact names; geometry rules take precedence over link-wide contact rules. The effective distributions
are also visible in `world.sampled_scene().values[entity]["overrides"]`.

| Runtime override path | MuJoCo / MJWarp / MJX | Genesis | Reference (testing) |
| --- | --- | --- | --- |
| `link.mass`, `link.com`, `link.inertia` | Yes | Yes | — |
| `link.friction` | Yes | Yes | — |
| `geom.friction` | Yes | Yes | — |
| `link.restitution`, `geom.restitution` | Yes | — | — |
| `joint.damping`, `joint.armature`, `joint.friction` | Yes | Yes | — |
| `joint.default_position` | Yes | Yes | Yes |
| `actuator.kp`, `actuator.kd` (servos) | Yes | Yes | — |
| `actuator.effort_limit`, `actuator.ctrl_range` | Yes | Yes | — |
| `actuator.velocity_limit` (velocity command clamp) | — | Yes | — |

Inertial edits require a native link with inertia. The MuJoCo-family adapters cannot edit contact
coefficients overridden by explicit native contact pairs. MuJoCo, MJWarp and
MJX use direct `solref` at the physics substep with stiff `solimp`; restitution
must be below one. MJX-JAX float32 is sensitive to stiff contact solves (see
[precision notes](../backends/mjx.md)). Genesis supports static restitution as an approximation through native contact damping,
but cannot sample it per environment. Genesis keeps independently sampled collision sources separated
through convex cooking. A per-geom override takes precedence over a link-wide draw for that
collision source. `joint.default_position`
changes initial joint coordinates, not the native reference frame; explicit `initial_joint_positions`
take precedence. Sampled drive clamps are enforced by the simulator; `ActuatorTargetNode`'s
space and optional normalization still describe the static command contract, not each row's
current clamp. Use physical commands through `world.set_actuator_targets` to bypass node clipping.

## Ranked materials

Use a complete `PBRMaterial` or `Alternatives[PBRMaterial]` as the `material`
value of a `LinkOverride` or `GeomOverride`. A complete option replaces, rather
than merges with, the original material (including maps embedded in a mesh).
Plain `MaterialOverride` remains a field-by-field patch.

```python
from unienv_sim import Alternative, Alternatives
from unienv_sim.assets import AssetOverrides, GeomOverride, PBRMaterial

finish = AssetOverrides(geoms={
    "body/shell": GeomOverride(material=Alternatives(
        Alternative(100, PBRMaterial(base_color=(.7, .2, .1, 1), metallic=.8), "painted-metal"),
        Alternative(0, PBRMaterial(base_color=(.7, .2, .1, 1)), "flat"),
    )),
})
```

Each renderer variant declares `material_channels` (IR field names such as
`base_color_texture`, `metallic`, `normal_texture`, and `alpha_mode`). The
matrix's `pbr` label summarizes that set. See the [materials rule table](../design/index.md#materials-rule-table)
for the channel conversions: for example, exact ORM packing when sizes match,
occlusion baked into base color, and metallic/roughness mapped to MuJoCo classic
shading. Set `bake={"emissive": True}` on an option to allow its unsupported
emission to be baked into albedo. The build reports a ladder rung for each
non-native channel; exact encodings are reported without counting against the
option. Use `fallback="strict"` to reject non-exact conversions, or pin a specific
option with the usual `backend.variant` overrides.
Relative texture paths use the source asset's directory. Native MDL belongs in
asset-source alternatives, not in a `PBRMaterial`.

Choices and fallback items appear under `world.asset_report()["materials"]`
by renderer, entity, and `link/geom`. Output metadata includes the entries for
its own renderer. Backend-independent export uses the highest ranked option
(or the `"*"` pin) and reports the target exporter's ordinary losses. Ranked
choices are build-time decisions. A per-environment `Choice` inside or around
a complete material is rejected explicitly; supported sampled fields of
traditional partial material patches are unchanged.
