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
