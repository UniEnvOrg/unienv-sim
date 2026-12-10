# Native Simulator Options

Set simulator-specific solver or renderer settings without changing a backend
adapter. Put physics settings in `PhysicsSpec.backends` and native renderer
settings in `RenderSpec.backends`:

```python
from unienv_sim import PhysicsSpec, RenderSpec, SceneSpec

scene = SceneSpec(
    control_dt=0.02,
    physics=PhysicsSpec(backends={
        "mujoco": {"option": {"solver": "newton", "noslip_iterations": 3}},
        "mjwarp": {"option": {"iterations": 20}},
        "genesis": {"rigid": {"noslip_iterations": 5}},
        "isaaclab": {"physx": {"solver_type": "TGS"}},
        "isaaclab-newton": {"solver": {"iterations": 30}},
    }),
    render=RenderSpec(backends={
        "blender": {"cycles": {"samples": 16}},
        "blender.eevee": {"eevee": {"taa_render_samples": 32}},
    }),
)
```

Matching sections use asset source key precedence: renderer variant, backend
with role, backend, family with role, family, then role wildcard or wildcard.
The most specific value wins **per field**. A matching family field that the
active member does not consume is an error; for example, `mjx` rejects
`mujoco.option.noslip_iterations`. Sections for other backends do not apply.

Gravity belongs in `PhysicsSpec.gravity` and the control period in
`SceneSpec.control_dt`. Put adapter settings such as `timestep`, `substeps`, or
`nyx_spp` in an `adapter` group under the active physics backend. For example,
`PhysicsSpec(backends={"mujoco": {"adapter": {"timestep": 0.002}}})` sets MuJoCo's
adapter timestep. Adapter settings do not apply by family or wildcard.
`make_world(options=...)` is a constructor shorthand with highest precedence:
native group objects stay grouped and flat adapter options are normalized to
`adapter`. Recorded scenes always use groups. Drawing path,
graphics hardware and device selection still use `make_world(render_options=...)`,
not the native `RenderSpec`. Blender's `view` changes the display transform of
RGB (not depth or other data passes), and uses Blender's own OpenColorIO path.
View/look identifiers can depend on the installed OpenColorIO configuration;
Blender validates those dynamic enums at build.

Validation runs at scene freeze, before loading the simulator. The installed
backend checks the requested settings again against its native objects at
build and warns if the simulator version differs from the schema. Settings are
build-time, not per-environment or a runtime tuning API. A hosted backend uses
the same plain-data settings and publishes its own effective native values.

`world.build_report()["native_options"]` shows effective values (including
native defaults and core-managed settings) by physics backend and renderer
variant, plus which authored sections applied. Use `world.recorded_scene()`
to save the frozen scene with that evidence in its metadata. Observations are
not applied as overrides on replay: the authored options select a backend's
behavior, while the report makes changes in native defaults auditable.

## Limits

MuJoCo covers the full `mjOption` surface except core-owned gravity and
scheduling. MJWarp and MJX reject fields or enum choices their translated
solver does not consume. For example, MJWarp does not consume MuJoCo's contact
override fields and MJX's JAX solver does not implement the no-slip pass.
Genesis uses its existing `LegacyCouplerOptions`; the adapter does not switch
coupling implementations. Isaac Newton uses its existing `MJWarpSolverCfg`;
selecting a different Newton solver or CPU engine would change the backend
and is not an option passthrough. Kit rejects PhysX CCD because Isaac Lab
turns it off on GPU. Blender does not expose read-only RNA or nested RNA
objects (for example, a curve-mapping object); scalar settings are listed in
the schema. The other plugins keep their existing graphics-path API; no
additional renderer-native groups are declared for them.

## Generated references

- [MuJoCo](../backends/native-options/mujoco.md)
- [MuJoCo Warp](../backends/native-options/mjwarp.md)
- [MJX](../backends/native-options/mjx.md)
- [Genesis](../backends/native-options/genesis.md)
- [Isaac Lab with Kit](../backends/native-options/isaaclab.md)
- [Isaac Lab with Newton](../backends/native-options/isaaclab-newton.md)
- [Blender](../backends/native-options/blender.md)

Regenerate a snapshot with `python scripts/generate_native_options.py BACKEND`
under that backend's interpreter with checkout sources on `PYTHONPATH` (for
MJWarp and MJX, include the shared MuJoCo plugin source). Review
changes in field availability, types, defaults and native versions before
committing the generated JSON.

## Joint velocity-limit fallbacks

For a backend that implements this policy, a native physical joint speed limit
always wins. `fallback_policy` only orders **non-native** implementations. For
example, allow the default device approximation on the wildcard route but require
native support on Newton:

```python
world = make_world(scene, physics="isaaclab-newton", fallback_policy={
    "*": {"joint.velocity_limit": ["device_substep_clamp", "reject"]},
    "isaaclab-newton": {"joint.velocity_limit": ["reject"]},
})
```

Use the exact registry ID (`isaaclab-newton`) or its `:physics` alias
(`isaaclab-newton:physics`), but not both in one policy. Unknown or malformed
selectors are errors, never wildcard fallbacks. Stock optional IDs are recognized
without installing their simulator; third-party IDs must be installed as entry
point metadata or registered where the scene is read. A backend rule replaces the
wildcard rule for that capability. The default non-native list is `device_substep_clamp`, then `reject`. `make_env` accepts the
same table before freeze and replaces an explicitly supplied world policy. The
scene records the policy for hosted builds and replay. There is no implicit host
fallback; `host_substep_clamp` is a reserved explicit choice, not an implemented
adapter. Exhausting the list without an available implementation refuses the
feature. Native cannot be listed or disabled.

The first adapter using this policy is rigid Isaac Lab Newton with its validated
CUDA MJWarp runtime (Isaac Lab 3.0.0, Newton 1.6.1, MuJoCo Warp 3.12.0, Warp 1.17.0).
For finite scalar limits from the canonical IR, it clips signed
physical DOF velocities before every solver substep and after the final one,
with link twists refreshed for the published state. This is an `approximated`
`device_substep_clamp` build decision, not a constraint in the solver: a strong
load or contact can exceed the cap *during* integration, affecting that
substep's displacement, forces and contacts. It does not clamp acceleration,
actuator commands, or arbitrary writes before the next physics step. It does
not support coupled or tendon-driven joints, loop closures, deformable scenes,
or unbound velocity opinions in supplied USD. Kit and OvPhysX retain their
native scalar DOF caps independently of the fallback order.

CPU MuJoCo supports `device_substep_clamp` for supported scalar coordinates:
its physics state already resides on the CPU. This is not host staging of
GPU state. It shares the boundary/overshoot contract above; no native MJCF
constraint is implied. Capped joints with ambiguous or coupled coordinates,
and scenes with deformables or unsupported native constraints, refuse instead.
The CPU clamp also refuses native plugins and guarded forward callbacks;
see the [MuJoCo notes](../backends/mujoco.md#physical-joint-speed-limits) for
telemetry timing and process-global callback limits.
Standalone MJWarp, MJX (both implementations), and Genesis still refuse
physical caps. An explicit `host_substep_clamp` choice does not make a host
staging path available. On refusal, the build
report records `physics.<backend>.speed.unsupported` with the entity, joint,
and authored limit. Absent or `+inf` limits, planning-only bounds, actuator
command bounds, and render-only playback are unchanged. A successful export
or a clamped velocity target is not proof that the simulator capped actual
joint speed. Engine-specific USD opinions not represented in the portable IR
are a separate source-transport question.

No prior G7 verdict is changed by a new adapter capability. If a capped input
is refused, an approved, exact-digest MuJoCo `unsupported_physics` disposition
still needs a measured admissible OvPhysX pass and the exact OVRTX still.
Newton remains outside the default measured set, as are standalone MJWarp,
MJX, and Genesis. Stock reuse rechecks the affected backend inputs, including
its upstream ledger; a historical receipt does not establish a new build. The [MuJoCo compatibility notes](../backends/mujoco.md#physical-joint-speed-limits)
record the versioned impact inventory.
