# Pilot asset library (A6)

This directory defines **unpublished** `0.1.0` assets. Use `package.toml` for
source selection, interfaces, pairing recipes and attribution, and
`package.lock.json` for exact file digests and assembly dependency pins. The
pinned GitHub inputs are fetched read-only by `stage` and are not packed into
release archives. Large modified meshes and gated inputs are not in Git. The
[simple drawer](fixtures/ours/simple_drawer_1/package.toml) is original, not a
derivative of RoboCasa.

The [environment maps](hdri/README.md) and [tabletop textures](texture/README.md)
are non-physics packages. They reference checksum-locked Poly Haven originals
rather than packing upstream images. The [migration audit](legacy-media-migration.md)
names the legacy textures that were replaced instead of redistributed. The
asset-card studio renderer keeps its existing 2K HDRI URL.
See [the SimReady guide](objects/simready/README.md) for source, collider and
staging conventions.
See [the S5 room pilot](layouts/README.md) for pinned shell and fixture recipes.
See [the FR3 mechanical mount audit](robots/assembled/FR3-mount-audit.md) for
the corrected hand interfaces, adapter parts and clearance evidence. The
[FR3 × Robotiq release specs](robots/assembled/fr3__robotiq_2f85/README.md)
use a separate public intake and pin the already-published FR3.

## Reproduce the local preflight

Run with `unienv-sim-assets`, the core canonical importers, and the collection
stagers installed, from the repository root. The public intake takes the FR3
part from the Menagerie/E3 stage. To create that input, run
`python -m unienv_sim_collection.stage_allegro "$MENAGERIE_GIT" "$FR3_STAGE"`
with a local Git object store containing the commit named in the FR3 spec.
Only the locked FR3 files are read from that stage. For NC, run
`python -m unienv_sim_collection.stage_marvin_ccs_696 "$MARVIN_CCS_696_STAGE" --legacy "$LEGACY_ROBOTS"`
with the verified E4 source closure. Do not use the old assembled response
readback in place of the corrected E4 gains. The E4 stand remains historical.
For stand 0.2.0, set `UNIENV_GENESIS` to a unienv-genesis checkout at
`2ae1d753f04a53b6b9867f210f81ae2e6acae458`. Run the generator with `bpy`
5.3.0, NumPy 2.5.5 and Pillow 13.0.0. Of the stand files, only the licence
notice still comes from E4.

```sh
python scripts/prepare_a6_intake.py "$WORK/public-intake" --repo public \
  --fr3-library "$FR3_STAGE"
python "$UNIENV_GENESIS/scripts/blender/make_tianji_stand.py" --out "$WORK/stand"
python scripts/prepare_a6_intake.py "$WORK/nc-intake" --repo nc \
  --marvin-ccs-696-library "$MARVIN_CCS_696_STAGE" --stand-dir "$WORK/stand"

assets=unienv-sim-assets
$assets stage --repo public --out "$WORK/public-stage" --intake "$WORK/public-intake" \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc" \
  robots/parts/arms/fr3 robots/parts/eefs/franka_hand robots/assembled/fr3__franka_hand \
  objects/ycb/cracker_box objects/ycb/hammer objects/ycb/power_drill \
  objects/gso/geometric_peg_board fixtures/ours/simple_drawer_1
$assets stage --repo nc --out "$WORK/nc-stage" --intake "$WORK/nc-intake" \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public" \
  robots/parts/arms/marvin_ccs_696_left robots/parts/arms/marvin_ccs_696_right \
  robots/parts/mounts/marvin_ccs_696_base robots/parts/mounts/marvin_ccs_696_stand robots/assembled/marvin_ccs_696_dual

$assets verify "$WORK/public-stage" --repo public --backends none \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc"
$assets verify "$WORK/nc-stage" --repo nc --backends none \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public"
```

`prepare_a6_intake.py` checks the original material inputs as well as the resulting
locked bytes; it never modifies either source stage. Use fresh staging paths.
G7 is **deferred** for these packages. A successful
preflight is not permission to publish. G7/renderer and found-variant acceptance
are separate; the upstream Franka Hand MJX candidate does not preserve the
E1 two-actuator state layout and is not selected by this pilot.

## Fixed Marvin pedestal (NC)

`marvin_ccs_696_pedestal` is an alternative to the cart stand, not part of the
bare dual robot. It uses the same mounting frame and 1.240 m height. Only the
76 mm radius column extends above the foot, whose top is at z = −1.220 m.
The two collision cylinders are authored separately from the visual mesh.

For this independent intake, use unienv-genesis at
`0f6b9e3e8fdf6dde8d166fbe5f2656f3ad062470` with `bpy` 5.3.0. Only the gated
licence notice is read from the E4 stand directory. No cart build is needed.

```sh
python "$UNIENV_GENESIS/scripts/blender/make_tianji_pedestal.py" --out "$WORK/pedestal"
python scripts/prepare_a6_intake.py "$WORK/pedestal-intake" --repo nc \
  --marvin-ccs-696-library "$MARVIN_CCS_696_STAGE" --pedestal-dir "$WORK/pedestal"
unienv-sim-assets stage --repo nc --out "$WORK/pedestal-stage" --intake "$WORK/pedestal-intake" \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public" \
  robots/parts/mounts/marvin_ccs_696_pedestal
```

## Marvin head camera (NC mount, public camera)

The measured PLA bracket sits in Marvin `base` coordinates. Its `seat` is
on the inclined inner face of the cradle, centred on the four rear M3 holes.
Mate `seat` to `zed_2i.rear_mount` without a flip. For composition via the
bottom thread, `camera_mount` to `zed_2i.mount` gives the same transform.
The optical frames use right/down/forward axes. The declared HD720 mode is
only the `collection.zed2i_wide.HD720` simulation preset, not unit calibration.

Use `bpy` 5.3.0 and unienv-genesis `5f1185b0e3476a834c1ed408ed71de1a72dfc463`.
Only the licence notice comes from E4. Keep the measured OBJ and generated
bracket outside Git. The independent public housing is original geometry;
`python tools/scripts/build_zed_2i_geometry.py` rebuilds its checked-in OBJs.

```sh
python "$UNIENV_GENESIS/scripts/blender/make_tianji_head_mount.py" --mesh "$HEAD_MOUNT_OBJ" --out "$WORK/bracket"
python scripts/prepare_a6_intake.py "$WORK/bracket-intake" --repo nc \
  --marvin-ccs-696-library "$MARVIN_CCS_696_STAGE" --head-mount-dir "$WORK/bracket"
unienv-sim-assets stage --repo nc --out "$WORK/bracket-stage" --intake "$WORK/bracket-intake" \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public" \
  robots/parts/mounts/marvin_ccs_696_head_mount
unienv-sim-assets stage --repo public --out "$WORK/camera-stage" \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc" \
  robots/parts/cameras/zed_2i
```

## Material provenance

Each model's `attribution.materials` records UniEnv's scalar assignments and
physical-finish rationale. They are estimates, not measured optical constants.
The three YCB wrappers bind the original UV textures to base colour. Their
metallic/roughness values treat cardboard, the shared hammer scan, and the
plastic-dominated drill separately; the hammer head and drill chuck do not have
independently authored material regions. No restricted props or material
values are used. Both assemblies inherit the part materials.

## Authored frame datums

The YCB wrappers translate their visual and collision geoms and COM together
so the collision AABB is centred in XY and starts at `z = 0`. The cracker box
stays upright. The Tianji Marvin CCS 696 arms use the legacy runtime home. `marvin_ccs_696_dual`
is rooted at the shared base mount, with the stand available as a
separate mount (1.240 m from floor to mounting plane in 0.2.0). Those mounting
origins are documented deviations, not floor-plane origins. The current locks
include the `[frame]` declarations. See the [Marvin finishes
and shoulder split](robots/assembled/marvin_ccs_696_dual/README.md) for the figure
materials, fixed shoulder ownership and collision evidence.

## Local preflight evidence

Use each package's `package.lock.json` for exact digests. Local preflight with
`--backends none` checks structure, licenses and content but leaves G7 deferred.
The pilot readback checked scan textures and numeric PBR factors in staged YCB
and GSO imports without changing collision, contact, inertia or joints. This
is interchange evidence, not GPU renderer acceptance.

**Alternate visual sources checked.** Franka's `franka_description` at
`7aeeddc449edf8d62b594f9e36a81da53e7796f9` offers permissive vendor DAE
visuals for all eight FR3 links and the white hand/fingers. After applying the
DAE node transforms, they have the same triangle counts and match the existing
link-local meshes within 0.9 µm bidirectional nearest-vertex distance; no
texture images are referenced. They are not a finer-mesh upgrade, so the
current Menagerie visuals remain. The CC-BY SimReady HF pin
`dd1221ce6cb796f5a62dc6534bf9e902c995bfb2` had no drawer-named asset in the
catalogue examined. The separately licensed RoboCasa drawer would be a different
fixture; its archive members and frame registration have not been verified.
The synthetic drawer therefore remains unchanged.

## PR smoke for stock packages

The **Stock asset CPU smoke** PR job finds changed packages under `library/`,
ignores the explicitly listed non-input README and mount-audit documents,
and restages changed packages (and any required unpublished pinned parts present in the
checkout) in a temporary copy, and compares the regenerated locks with the
committed locks. MuJoCo then loads the package headlessly on CPU and checks
its home pose, declared TCP and pad landmarks, and any declared pair of
mount datums against G13's 1 mm / 1° tolerances. Undeclared landmarks are not
inferred. This is a smoke test, not G7 loaded parity or a publication approval.

The job never writes to a registry or updates checkout locks. It has no local
intake; it can recover omitted inputs only from a public archive at the exact
committed version and digest. Packages requiring unavailable private intake and
packages with no physics source are explicitly reported as `UNSUPPORTED`.

At least one native `PASS` is required for the job to succeed. If there is no
native coverage, the script exits 3 and CI records a non-success with a
coverage notice, distinct from a staging or MuJoCo failure.

Package inputs such as `NOTICE.md` and `LICENSE.rst` are not excluded.
