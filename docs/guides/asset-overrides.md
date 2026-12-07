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
{'links': {'lower': {'mass': array([0.2791619 , 0.31512287, 0.2745585 ])}}}
{"links": {"upper": {"mass": 0.8, "com": null, "inertia": null, "friction": null, "restitution": null, "material": null} ...
```

The elbow's `kp` reads 56 N·m/rad: the MJCF actuator has `kp=14` and `gear=2`, and the IR states gains physically, at the joint.

## Distributions in overrides

Scalar physical properties (`mass`, `friction`, `restitution`, `damping`, `kp`, materials' colors and textures, ...) may be [distributions](../concepts/scene-description.md#distributions). Structural overrides (geometry, frames, limits, scale) are build-time only.

The core samples override distributions per environment at the spec's `resample_on` time, under `sample.values[entity]["overrides"]`, keeping the field names and selectors (as the example prints). Applying those per-environment values is the backend's job, through components such as `BodyProperties`.

!!! warning "Not applied by the backends on `main` yet"
    Neither the reference nor the MuJoCo backend applies per-environment override draws yet: they are sampled and available in the scene sample, but the simulated model keeps the build-time value. For whole-object randomization on MuJoCo, use the `ObjectSpec` shorthands `mass`, `friction` and `restitution`; MuJoCo shares one `MjModel` across environments, so their values must be the same in every environment (a `resample_on="reset"` distribution with `num_envs > 1` raises). For explicit changes at run time, use the [`BodyProperties` component](../concepts/nodes-and-components.md#components).
