# Adapter API

These are the supported boundaries for the in-tree adapters and plugin authors.
The adapter contracts are pre-release; use matching client, host, and plugin
revisions. Do not read another package's underscore-prefixed objects.

## From authored scene to native build

1. `SimWorld.adopt(plan: PhysicsPlan, *, check_timestep=False)` accepts the
   resolved physics plan. The same contract is used locally and on the host.
2. `Renderer.configure(plan: RenderPlan)` accepts declared renderer inputs
   before `build`. A fused world also implements the render input contract.
   Later composer stages replace the current plan, not its individual
   attributes. `render_plan.routes` is a mapping (`{}` means no routes).
   Direct Blender renderers additionally accept `None` for unrouted draws. `lighting(variant)` returns that variant's `ResolvedLighting` and
   raises `KeyError` when the variant isn't routed. The plan's collections are
   borrowed, not copies; adapters must not mutate them. `native_inputs.report`
   is the exception: it is where native contribution hooks record status.
   `native_changes()` scopes native edits made by hosted nodes. After binding
   local render contributions, publish their handles with `publish_native_objects`;
   `native_objects` is the read-only mapping for the current build.
3. The backend's build, prepare and compile hooks bind resources. After a
   node's `after_reload`, `JointStateNode.binding()`, `LinkPoseNode.binding()`
   and `ActuatorTargetNode.binding()` return read-only layout snapshots.
   Before initial binding they raise `nodes.bindings.NotBoundError`.
   A snapshot does not follow a changed node or a replaced functional world;
   ask for a fresh snapshot after either change. A failed actuator-node reload
   leaves the last complete layout intact (or leaves the node unbound). `physical_target(action,
   read_state)` consumes a caller-supplied reader of the current state; it
   does not reach back into the original node.
   Native readers can reuse the device-bound layout via
   `read_joint_observations(read_field)` or `observe_link_poses(body_poses,
   read_base_pose)` without constructing a whole-world state dictionary.
4. `world.native_binding(entity, env_id=0)` exposes the local native model and
   `EntityIndex` without copying the model. Re-query after rebuilding; the
   backend determines whether its model is live or detached. An invalid row
   raises `ValueError`; an uncompiled, hosted, or unknown entity raises
   `UnsupportedError` with `world.native.binding` evidence.

## State and rendering conventions

- `state.kinematics.cross(a, b, backend)`, `rotate(q, v, backend)` and
  `quaternion_product(a, b, backend)` return broadcast arrays without
  converting devices. Quaternions are unit wxyz for rotation.
  `joint_motion` and `compose_pose` use the same convention. `backend` means
  an array `ComputeBackend`; a runtime plugin string is `backend_name`.
- `state.layout.quaternion_slices(ir)` gives canonical quaternion coordinates;
  `resolve_actuator_ids(ir, entity, kind, ids, backend_name)` rejects duplicate
  columns, wrong kinds and out-of-range IDs with `ValueError`. The canonical
  kind-to-state mapping is `state.fields.ACTUATOR_TARGET_FIELDS`.
  `state.layout.split_asset_key(key)` separates a slot from its native choice.
  `state.slots` works on already packed rows; it does not select or reorder
  environments. `validate_slot_rows` checks packed shape and integer/boolean
  dtype before coercion, without a device sync. Keep range reductions, false-mask
  checks and reload-only checks in the adapter's validation stage, so CUDA
  validation can share a fence.
  `world.env_ids(mask)` returns ascending global row indices; `slot_specs`
  and `sensor_selections` expose the selected authored and sensor inputs.
  Builds publish realized geometry and scales with `record_built_assets` or
  update one realized IR with `record_built_asset_ir`. `built_asset_scales`
  reports realized scalar overrides keyed by asset. Treat these borrowed
  mappings as read-only. Hosted split renderers can declare `render_sync_fields`
  to restrict the canonical state leaves sent to `sync`.
  `overlay_controller_space` and `overlay_controller_state` append portable
  controller replay data outside native caches. `stage_controller_write`
  validates and separates those fields; run its commit callback only after
  writing the remaining native fields successfully. `slot_parking_pose`
  supplies inactive-variant poses, and `convert_initial_state_array` converts
  reset values to the adapter's device and required dtype.
  `routed_variants(backend_name)`, `renderer_for_route((backend_name, variant))`,
  and `camera_world_poses(camera, ids)` expose route and camera information
  without access to pipeline storage. Native sensors can declare channels
  with `declare_native_sensor_channel` and use `sensor_mount_config`,
  `validate_sensor_scene`, `mount_link_pose`, `sensor_world_pose`,
  `cast_sensor_reading` and `imu_observation` for portable mount and output rules.
  A world implements only the readers its sensor capabilities need:
  `read_mount_motion(entity, link)` returns the world-frame link pose, linear
  velocity at the link origin, and angular velocity, in that order;
  `bind_joint_effort_reader`, `bind_mount_wrench_reader` and `bind_tactile_reader`
  return callbacks for the declared mount or joint selection. An automatic
  native override can opt back into the portable sensor with
  `prefer_portable_sensor(world, **kwargs)`; an explicitly selected provider
  is unaffected. `independent_render_outputs` is an opt-in only for renderers
  whose output buffers are disjoint across draws and never mutated. The
  pipeline still checks actual buffer ownership before adopting an image.
- `scene.intrinsics.is_valid_pinhole_camera(spec)` tests the shared perspective
  requirements. `world.timing.physics_substep(control_period, target_period,
  rounding=...)` rejects invalid periods and returns an integral subdivision.
  `nearest` uses ties-to-even; `ceil` never exceeds the requested target.
  `state.restitution` implements the underdamped oscillator math; device
  clamping and special zero cases belong to the adapters.
- `assets.handles.AdapterAssetHandle` describes a local, hosted or derived
  artifact. Resolve `file(target)` before reading `native`; `supplied` only
  means that the composer selected an authored source, not that the adapter
  loads it verbatim. `joint_map` and `body_map` map canonical to native names.
- `nodes.fusion.fusion_policy(node)` reads opt-ins on the concrete node class.
  A subclass changing hooks must opt in again; an inherited class flag alone
  does not claim safety. Declare `interval_fusable` for deferred targets and
  `reads_state_after_step` when the fused response must include a snapshot.
- `SimWorld.compile_pure(function)` optionally compiles pure array operations
  on the chosen compute backend. `EEFPoseController.native_solver_factory`
  selects a native solver for `solver="native"`. A solver that declares
  `uses_gripper_command` receives the already clipped gripper positions (or
  `None`) as the `gripper_command` keyword of `solve`.

## Capability and report declarations

`RenderCapabilities.for_variant(variant)` resolves the effective variant table.
Use `splat_outputs` for exact output coverage (`None` for all outputs, empty
for none) and `tendon_kinds`/`loop_closure_kinds` for the supported kinds (`None`
for unrestricted, empty for unsupported). The old boolean constructor fields
are removed. This does not change scene or wire document formats.

Exposure mapping and slot/deformable decision tables come from capability
declarations. This does not replace the separate verbatim asset transport registry. Backend-specific rule tables can be declared
in `BackendSpec.parity_rule_tables`; `plugins.parity.parity_rule_catalog(
*backend_names)` (or `python -m unienv_sim parity-rules --backend NAME`) reads
those tables without importing simulator engines. Conflicting definitions
raise `ValueError`. Hooks `physics_adapter_decisions`,
`deformable_build_evidence`, and `render_adapter_decisions` supply typed or
wire-ready build evidence to the common ledger.

The previous `_render_routes`, `_requested_render_options`, `_lighting_plans`
and `_backdrop_geometry` attributes are no longer part of a `Renderer` subclass.
Read the equivalent `render_plan` fields. The local duck renderer path remains
supported: forwarding wrappers can expose `render_plan` and `configure`, and
older local duck renderers still receive the input fields they already accept. `HostConfig`
placement and old authored/recorded scene documents retain their migration
paths independently of the adapter API.

`physics_substep` requires a positive finite control period when choosing a
default. An explicitly supplied adapter timestep bypasses default selection;
`make_world` still validates the authored control period before construction.
