# Pilot asset library (A6)

This directory defines **unpublished** `0.1.0` assets. Use `package.toml` for
source selection, interfaces, pairing recipes and attribution, and
`package.lock.json` for exact file digests and assembly dependency pins. The
pinned GitHub inputs are fetched read-only by `stage` and are not packed into
release archives. Large modified meshes, gated inputs and the HDR image are not
in Git. The pilot HDRI is the same pinned 2K **Studio Small 09** image used by the
asset-card renderer. The drawer is original, not a derivative of RoboCasa.

## Reproduce the local preflight

Run with `unienv-sim-assets`, the core canonical importers, and the collection
stagers installed, from the repository root. The public intake takes the FR3
part from the Menagerie/E3 stage. To create that input, run
`python -m unienv_sim_collection.stage_allegro "$MENAGERIE_GIT" "$FR3_STAGE"`
with a local Git object store containing the commit named in the FR3 spec.
Only the locked FR3 files are read from that stage. For NC, run
`python -m unienv_sim_collection.stage_marvin "$MARVIN_STAGE" --legacy "$LEGACY_ROBOTS"`
with the verified E4 source closure. Do not use the old assembled response
readback in place of the corrected E4 gains.

```sh
python scripts/prepare_a6_intake.py "$WORK/public-intake" --repo public \
  --fr3-library "$FR3_STAGE"
python scripts/prepare_a6_intake.py "$WORK/nc-intake" --repo nc \
  --marvin-library "$MARVIN_STAGE"

assets=unienv-sim-assets
$assets stage --repo public --out "$WORK/public-stage" --intake "$WORK/public-intake" \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc" \
  robots/parts/arms/fr3 robots/parts/eefs/franka_hand robots/assembled/fr3__franka_hand \
  objects/ycb/cracker_box objects/ycb/hammer objects/ycb/power_drill \
  objects/gso/geometric_peg_board hdri/studio_small_09 fixtures/drawer
$assets stage --repo nc --out "$WORK/nc-stage" --intake "$WORK/nc-intake" \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public" \
  robots/parts/arms/marvin_left robots/parts/arms/marvin_right \
  robots/parts/mounts/marvin_base robots/parts/mounts/tianji_stand robots/assembled/marvin_dual

$assets verify "$WORK/public-stage" --repo public --backends none \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc"
$assets verify "$WORK/nc-stage" --repo nc --backends none \
  --target "dir://$WORK/empty-nc" --peer-target "dir://$WORK/empty-public"
```

`prepare_a6_intake.py` checks the original material inputs as well as the resulting
locked bytes; it never modifies either source stage. Use fresh staging paths.
G7 is **deferred** for physics packages and **skipped** for the HDRI. A successful
preflight is not permission to publish. G7/renderer and found-variant acceptance
are separate; the upstream Franka Hand MJX candidate does not preserve the
E1 two-actuator state layout and is not selected by this pilot.

## Material provenance

Each model's `attribution.materials` records UniEnv's scalar assignments and
physical-finish rationale. They are estimates, not measured optical constants.
The three YCB wrappers bind the original UV textures to base colour. Their
metallic/roughness values treat cardboard, the shared hammer scan, and the
plastic-dominated drill separately; the hammer head and drill chuck do not have
independently authored material regions. No restricted props or material
values are used. Both assemblies inherit the part materials. The HDRI is a
light source, not a surface material.
