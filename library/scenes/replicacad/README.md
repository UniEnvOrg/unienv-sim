# ReplicaCAD legacy port (non-commercial)

**Routing:** `UniEnvOrg/unienv-sim-assets-nc` only. The official
[LICENSE.txt](https://huggingface.co/datasets/ai-habitat/ReplicaCAD_dataset/blob/3e8c7fe5759f64bfcbc3882f9cdf6de97f82a06d/LICENSE.txt)
says CC BY-NC 4.0; it grants redistribution under its terms and explicitly
states “You may not use the material for commercial purposes.” Use that text,
not the dataset card's license label. Copyright (c) Facebook, Inc. and its
affiliates. The original GLBs and license for each physical package are
fetched at the exact official revision and checked against its lock, not
packed into UniEnv release archives or copied into Git.

## Inventory and port scope

| Kind | Ports | Source |
| --- | --- | --- |
| Articulated fixture | `cabinet`, `chest_of_drawers_01`, `door1`, `door2`, `door3`, `doubledoor`, `fridge`, `kitchen_counter`, `kitchen_cupboard_01` | Nine canonical URDFs and 24 referenced GLBs |
| Physical shell | `frl_apartment_stage`, `stage_v3_sc0_staging`–`stage_v3_sc3_staging` | Five unchanged stage GLBs |
| Room layout | `layouts/replicacad_apt_0` | One used legacy baked arrangement: original shell and three authored placements |

The earlier estimate of 11 does not match the pinned physical inventory:
there are **14** separate physical payloads (nine fixtures and five shells).
The legacy cache additionally contains **91** baked layouts and their matching
raw upstream scene instances. Those are recipes, not 91 additional physical
assets. This port includes the only arrangement explicitly selected by ID in
the legacy room-builder example and end-to-end test:
[`apt_0`](https://huggingface.co/datasets/UniEnvOrg/unienv_genesis_collection_assets/blob/2088b50c9fa89bfb5a0516745ea96ef39bb2ebd5/scenes/rooms/replicacad/arrangements/apt_0.json).
Its baked source SHA-256 is
`c1e9f30c4309b4a482115e9a48ad78f87ee8e046506f0641965f2b8e0343b124`.

The pinned [legacy builder](https://github.com/UniEnvOrg/unienv-genesis/blob/4ee0740246b2ec9d0e57250b0042da5465bbad24/unienv_genesis_collection/scenes/room_builder.py)
loads this shell, `fridge`, `cabinet` and `door2`. The portable recipe retains
those references and the root positions, yaw, standing quaternions and opening
fractions. The port is of this **baked** arrangement, not of the full upstream
`apt_0.scene_instance.json`: upstream includes 113 loose-clutter placements and
three additional articulated template IDs that the baked arrangement did not
include. No unported objects are backfilled or substituted.

### Held arrangements (90)

No specific runtime use by ID was found for these layouts in the pinned legacy
code; enumerating a cache in a schema/inventory test does not select a room.
They are not published implicitly with the physical payloads. Full upstream
scene instances with loose clutter would also require a separate dependency
and scope audit. The held IDs are:

```text
apt_1 apt_2 apt_3 apt_4 apt_5 empty_stage v3_sc0_staging_00 v3_sc0_staging_01
v3_sc0_staging_02 v3_sc0_staging_03 v3_sc0_staging_04 v3_sc0_staging_05 v3_sc0_staging_06
v3_sc0_staging_07 v3_sc0_staging_08 v3_sc0_staging_09 v3_sc0_staging_10 v3_sc0_staging_11
v3_sc0_staging_12 v3_sc0_staging_13 v3_sc0_staging_14 v3_sc0_staging_15 v3_sc0_staging_16
v3_sc0_staging_17 v3_sc0_staging_18 v3_sc0_staging_19 v3_sc0_staging_20 v3_sc1_staging_00
v3_sc1_staging_01 v3_sc1_staging_02 v3_sc1_staging_03 v3_sc1_staging_04 v3_sc1_staging_05
v3_sc1_staging_06 v3_sc1_staging_07 v3_sc1_staging_08 v3_sc1_staging_09 v3_sc1_staging_10
v3_sc1_staging_11 v3_sc1_staging_12 v3_sc1_staging_13 v3_sc1_staging_14 v3_sc1_staging_15
v3_sc1_staging_16 v3_sc1_staging_17 v3_sc1_staging_18 v3_sc1_staging_19 v3_sc1_staging_20
v3_sc2_staging_00 v3_sc2_staging_01 v3_sc2_staging_02 v3_sc2_staging_03 v3_sc2_staging_04
v3_sc2_staging_05 v3_sc2_staging_06 v3_sc2_staging_07 v3_sc2_staging_08 v3_sc2_staging_09
v3_sc2_staging_10 v3_sc2_staging_11 v3_sc2_staging_12 v3_sc2_staging_13 v3_sc2_staging_14
v3_sc2_staging_15 v3_sc2_staging_16 v3_sc2_staging_17 v3_sc2_staging_18 v3_sc2_staging_19
v3_sc2_staging_20 v3_sc3_staging_00 v3_sc3_staging_01 v3_sc3_staging_02 v3_sc3_staging_03
v3_sc3_staging_04 v3_sc3_staging_05 v3_sc3_staging_06 v3_sc3_staging_07 v3_sc3_staging_08
v3_sc3_staging_09 v3_sc3_staging_10 v3_sc3_staging_11 v3_sc3_staging_12 v3_sc3_staging_13
v3_sc3_staging_14 v3_sc3_staging_15 v3_sc3_staging_16 v3_sc3_staging_17 v3_sc3_staging_18
v3_sc3_staging_19 v3_sc3_staging_20
```

## Faithful input conversion and local CPU checks

All 29 original fixture/shell GLBs are unchanged; official blob hashes and
sizes agree with the pinned legacy cache. Eight legacy URDFs had
comma-separated numeric vectors normalized (the ninth, `fridge`, was already
valid). Stock `prepare_replicacad_intake.py` does that normalization directly
from the pinned official originals and adjusts only the nine URDFs' GLB visual
origins. Legacy treated these vertices in the URDF axes; the portable exporter
rotates glTF +Y to +Z, so a −90° X rotation at each affected visual origin
cancels that conversion. No joint frames, poses of primitive box colliders,
limits, material inputs or authored inertias are changed. Sha256 of each
unmodified input URDF is in its spec; the derivative hash is in its lock.

Seven fixtures keep a +Y root-up axis and two keep +Z. The layout composes
legacy yaw with the fixture's standing quaternion, without rebasing its root.
The shells preserve the source stage datum and normal standalone glTF axis
conversion. The original stage GLB supplies both the visuals and the exact
collision triangles. `static-shell.ir.json` retains the prior imported inertia
and names the collision representation explicitly (`mesh`). Use a fixed,
unarticulated shell, as `build_room` does. The shared Isaac USD loader refuses
triangle colliders on non-fixed or articulated bodies; the fixed route authors
public `UsdPhysics.MeshCollisionAPI` with approximation `none`.

OvPhysX source-triangle diagnostics used downward and horizontal section rays,
interior clearance rays, a native box hit and empty-space miss control, and a
falling 80 mm sphere. The five standalone shells and the pinned `apt_0` had no
unexpected or missing sampled shell hits. Maximum first-hit error was 0.021 mm;
all six spheres rested on their intended floors. The same diagnostics exposed
false interior hits with the GLB importer's default convex decomposition on all
five shells. A bounded FRL CoACD pilot produced 431 pieces before finishing
all source nodes; it exceeded the stock MuJoCo shape-correspondence budget
and altered sampled stair surfaces. Its pieces are not included.

MuJoCo collides mesh geoms as convex hulls and does not represent the static
triangle collider. The native build is not a shell collision pass. Genesis'
portable route requests `convexify=False` for the mesh; it is not a release
verification and may apply its own native mesh preprocessing.

```sh
python scripts/prepare_replicacad_intake.py "$WORK/replicacad-intake"
unienv-sim-assets stage --repo nc --out "$WORK/replicacad-stage" \
  --intake "$WORK/replicacad-intake" --target "dir://$WORK/empty-nc" \
  fixtures/replicacad/{cabinet,chest_of_drawers_01,door1,door2,door3,doubledoor,fridge,kitchen_counter,kitchen_cupboard_01} \
  scenes/replicacad/{frl_apartment_stage,stage_v3_sc0_staging,stage_v3_sc1_staging,stage_v3_sc2_staging,stage_v3_sc3_staging} \
  layouts/replicacad_apt_0
unienv-sim-assets verify "$WORK/replicacad-stage" --repo nc --backends none \
  --target "dir://$WORK/empty-nc"
```

The local stage is not a release. The 14 physical packages require fresh or
eligible stock G7 physics evidence and exact OVRTX stills before publishing;
the digest-pinned layout has no G7 physics of its own.
