# Asset Overrides

`AssetOverrides` patches an imported asset with structured objects instead of edited files, like Genesis's surface objects. Every field left `None` keeps the imported value.

| Override | Addressed by | Fields |
| --- | --- | --- |
| `links={name: LinkOverride(...)}` | link name | `mass` (inertia scales with it unless `inertia` is given), `com`, `inertia`, `friction` and `restitution` (all collision geoms of the link), `material` (all visual geoms) |
| `geoms={"link/geom": GeomOverride(...)}` | `"link/geom"` | `geometry`, `origin`, `material`, `friction`, `restitution`, `groups`, `enabled` |
| `joints={name: JointOverride(...)}` | joint name | `limits`, `damping`, `friction`, `armature`, `default_position` |
| `actuators={joint: ActuatorOverride(...)}` | the **joint** name | `kind`, `kp`, `kd`, `effort_limit`, `velocity_limit`, `ctrl_range`; creates an actuator if the joint has none and `kind` is given |
| `add_frames=[Frame(...)]` | | Frames to add: TCPs, camera mounts |
| `collision_filter=CollisionFilter(...)` | | Merged into the imported filter |
| `scale` | | Uniform scale of the whole asset |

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

| Runtime override path | MuJoCo | MJWarp | Genesis | Reference (testing) |
| --- | --- | --- | --- | --- |
| `link.mass`, `link.com`, `link.inertia` | Yes | Yes | Yes | — |
| `link.friction` | Yes | Yes | Yes | — |
| `link.restitution`, `geom.friction`, `geom.restitution` | Yes | Yes | — | — |
| `joint.damping`, `joint.armature`, `joint.friction` | Yes | Yes | Yes | — |
| `joint.default_position` | Yes | Yes | Yes | Yes |
| `actuator.kp`, `actuator.kd` (servos) | Yes | Yes | Yes | — |
| `actuator.effort_limit`, `actuator.ctrl_range` | Yes | Yes | Yes | — |
| `actuator.velocity_limit` (velocity command clamp) | — | — | Yes | — |

Inertial edits require a native link with inertia. The MuJoCo-family adapters cannot edit contact
coefficients overridden by explicit native contact pairs; restitution uses the solver's positive
`solref` approximation and must be below one. Genesis has no rigid restitution coefficient and can
merge authored geoms during convexification, so only whole-link friction is declared; it cannot be
combined with a conflicting geom-specific friction patch on the same link. `joint.default_position`
changes initial joint coordinates, not the native reference frame; explicit `initial_joint_positions`
take precedence. Sampled drive clamps are enforced by the simulator; `ActuatorTargetNode`'s
space and optional normalization still describe the static command contract, not each row's
current clamp. Use physical commands through `world.set_actuator_targets` to bypass node clipping.
