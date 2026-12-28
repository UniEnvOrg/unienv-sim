# Isaac Lab: OvPhysX physics

Installation, native settings and contact behaviour for `physics="ovphysx"`. See the [Isaac Lab overview](../isaac-lab.md) for the choice between Newton and OvPhysX.

## OvPhysX

```python
world = make_world(scene, physics="ovphysx")  # OvPhysX + OVRTX
```

Install `unienv-sim-isaaclab[ovphysx]` in a separate Python 3.12 environment
with `--extra-index-url https://pypi.nvidia.com` and a supported RTX driver.
The extra uses Isaac Lab 3.1.0's `ovphysx` and `ovrtx` extras and their pinned
wheels (`ovphysx==0.8.1.45833638316`, `ovrtx==0.7.0.1794596436`,
`ovstage==0.4.0.1794520352`). These packages carry the
[NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and [Product Specific Terms for Omniverse](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-omniverse/). No renderer silently takes OVRTX's place.

Set `physics.backends.ovphysx.ovphysx` to override native `OvPhysxCfg`
settings. For example, `{"solver_type": "PGS"}` chooses PGS (0) instead
of TGS (1). Omit `solver_type` or use `None` to preserve the stage setting.
The adapter builds a native USD scene, including portable collisions and drives. Rigid assets use native
clone replication; deformables load all authored clone meshes. OVRTX's
intrinsics, RGB, metric depth and label formats are the same as on Newton.
The normal pass derives camera-space geometric normals from depth.

The [Lab 3.1.0 OvPhysX concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/physics-backends/ovphysx.html),
[renderer concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
and [release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.1.0)
cover the standalone runtime, OVRTX, cloning, sensor and deformable paths. The
installed `isaaclab_ov.physics.OvPhysxManager` publishes rigid poses and
cloth/volume points through its scene-data provider. The adapter uses the
Isaac Lab `setup_deformable_body` path for pretriangulated or
tetrahedralized meshes and checks the native rest mesh before exporting state.

In the OvPhysX volume self-contact probe (2 mm radius, 0.25 m/s approach),
4 and 8 mm start gaps produced the same interpenetration with contact on
and off. At 10 mm contact reduced but did not prevent penetration; at 12
and 16 mm the minimum face-to-face gap was +2.44 mm. Six radii was the
smallest tested start gap that stayed clear, not a universal threshold.

**OvPhysX sharp bits.** The portable `BodyProperties` mass path remains available.
Friction and restitution can be authored in USD or sampled during scene setup and
reset. Explicit per-row runtime material reads/writes are disabled by default.
`options={"runtime_materials_on_cpu": True}` opts into synchronous transfers of
shape buffers, indices, values, and results; do not use it in a control loop.
The build report records the opt-in.

OvPhysX shares identical static physics materials from exported colliders
outside the replicated environment roots. This preserves collision geometry
names and bindings by shape. Runtime edits use copy-on-write: editing one
shape does not change siblings or other environments. Distinct edited values
can still exhaust the PhysX 64K material table. Prefer one value per link or
environment over per-shape randomisation, or reduce the number of environments.
A failed write can be partially applied; reset or rewrite before continuing.

Large park slots can trigger a PhysX patch-buffer warning during Lab warm-up,
before the first placement separates inactive choices. With 16 YCB choices
in 1,024 environments, the first 100 steps after placement matched a run with
`gpu_max_rigid_patch_count=2097152` (identical poses, velocities and contact
presence). Overflow **during stepping** is different: increase the buffer and
check the rollout again.

For recordable native range sensors, an
explicit rigid USD mesh target follows its body's transforms, including indexed
moves; world-static meshes are cached. This does not claim the portable Range
contract for arbitrary live collision geometry. Fixed deformable attachment
mounts on OvPhysX keep their authored bind pose, including across reset.

## PhysX: contact distance for loose convex props

`ovphysx` keeps native contact offsets unless you set a floor. The floor
defaults to **0 (off)**. The floor applies to free rigid bodies
whose enabled colliders are all `convexHull` meshes, boxes, spheres,
capsules or cylinders. This lets PhysX generate contacts earlier. It never
lowers a native offset or changes the rest offset. The whole view is skipped
if any collider authors a contact offset, any enabled shape is unsupported,
or the native count differs from the total number of collision prims.
Disabled colliders may occupy native slots; these get the same floor but
remain disabled. USD order need not be cooked shape order. Fixed bodies,
articulations and Newton are unaffected.

Set `options={"convex_contact_offset_floor": 0}` to keep native offsets,
or supply a nonnegative distance in metres. To opt in on OvPhysX, set
`options={"convex_contact_offset_floor": 0.002}`. The effective setting is in
`world.build_report()["native_options"]["physics"]["effective"]`. In that
same section `convex_contact_offset_coverage` reports `applied_count`,
`applied` (names) and `skipped` (name → first reason), counting each free
rigid body once across all clones. `disabled` indicates a zero floor;
`already_at_floor` means no write was needed. OvPhysX applies the
floor once, after initialization and before stepping.

More candidate contacts can cost throughput. At N=16 and 5 ms across 15
rooms, the largest slowdown with a 2 mm floor was `office_2@0.5.0`
in OvPhysX (77.4 to 69.4 steps/s, −10.4%).

With native offsets at 5 ms, dropping the A01 mug 120 mm in `kitchen_0@0.4.0`
produced the first contact at 5.72 mm penetration. The mug slid 78 mm
in OvPhysX. With a 2 mm floor, contact starts at 2.01 mm
separation; the mug finishes upright within 0.03 mm of its original height
and 0.12 mm horizontally.

The same 2 mm floor can worsen rest drift. In `dining_2@0.3.0` at 5 ms
(N=16), `bowl_1` on a fixed-base articulated dresser crept up to 12.54 mm
in OvPhysX and was still moving in every clone at 20 s. With native offsets
it settled within 2.25 mm. This is why OvPhysX keeps native offsets by default.

**This is not continuous collision detection.**
For drop-heavy tasks try `options={"timestep": 0.0025}` and verify
representative drops. For a 5 ms control period, take two physics steps if
calling `world.step()` directly.

### Passive park slots on OvPhysX

For shared-layout slots of free, single-body objects, OvPhysX batches state
reads and switches. It parks inactive choices at separate offstage poses with
zero velocity and gravity disabled. Activation restores each body's authored
gravity setting. L0 restores and resets use the same switch path. Split,
fixed, jointed or driven choices keep individual writes, as do scenes with
native elements or deformable attachments. For direct forces or native
edits, first obtain `world.native_assets`: this restores the authored flags
and switches back to per-tick parking until the next build. In debug mode,
a full reset warns if a parked body moved and switches that slot back to
individual writes.
