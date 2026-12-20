# Offline room generation

Install this package with `[settle]` in a CPU MuJoCo environment with the
matching UniEnv Sim packages. Save an immutable copy of the public dataset's
`index.json`. From a primed asset cache:

```sh
unienv-sim-procgen room kitchen --index index.json --cache ./catalog --seed 7 --out layout.json
```

Other programs: `bedroom`, `dining`, `living_room`, `office`. `--fetch` allows paced downloads;
`--ids subset.json` selects an explicit JSON list of placement package IDs
instead of the default working set. That set, index contents and catalogue
schema identify the JSON cache. Missing metadata normally excludes a placement.
Explicit placement annotations apply to package IDs in the `^0.1.0` series
(`>=0.1.0,<0.2.0`). A selected annotated fixture must be present by exact
digest and match its annotation, including on cache hits. An incompatible or
skipped fixture, like missing package bytes, is an error.
Use the same catalogue, generator and MuJoCo versions
to reproduce a bake. The bake records the actual settled poses, not a recipe
for resampling or settling on load.

```python
import json
from unienv_sim_collection.scenes import build_room

with open('layout.json') as f:
    room = build_room(world, json.load(f))  # before reload; no procgen dependency
```

Alternatively stage `layout.json` as a normal `layouts/...` package and pass
its reference. All lengths are metres; the origin is at the floor centre.
In v2, `shell.door` is `[width, height]` and `shell.window` is
`[width, height, sill]`. Optional `door_wall` and `window_wall` are `north`,
`south`, `west` or `east`. The door sits in an interior wall with an
optional enclosed transverse hall (`hallway_depth`); only the remaining walls
can have an exterior window. `door_offset` and `window_offset` measure from
the wall midpoint towards +X on north/south and +Y on east/west. Omit these
fields for the original centred south door and east window.
When the public prehung THOR doors are in the catalogue, the opening fits
the casing. The west-hinged assembly rotates with the wall and opens inward.
`RoomProgram.door_ajar_deg` sets the initial angle (32° by default); the
baked fixture stores `initial_open` as the fraction from the fully open lower
stop to the closed upper stop. The handle is independent. Full travel is
reserved even for a closed initial pose. A catalogue without door fixtures
still gives an open passage.

`RoomProgram.max_ceiling_items` defaults to one (zero disables placement).
Fixed `ceiling_mounted` objects need `metadata.mount.surface="ceiling"`,
`normal="+z"` and a local `position_m` on the top face. The mount goes over
one dining table, coffee table or bed per item, or the room centre if none
is present. The underside must clear a dining tabletop by 0.75 m. Everywhere
else, including over coffee tables and beds, it must clear the floor by 2 m.
An item that conflicts with walls, door sweeps or other placements is skipped.
Up to two `wall_light` sconces are optional
by default (set the furniture quota to zero to disable). Their `-x` mount
is 1.75 m high with the same 2 mm wall gap as art. Mounted objects do not
replace the light rig. To run the strict-pinned offline check for the
pendant, flush mount and sconce, prime `objects/abo/{b071hsmwgb,b07dbhkfzp,b075hr1xb1}@0.1.0`
and set `UNIENV_TEST_ABO_LIGHTS=1` when running `tests/test_room.py`.

Consecutive ten-seed batches sample independent shuffled width and depth
bands within each program. A failed placement retries openings, poses and
catalogue choices at the same footprint. `variable_decor` quotas may vary
by one, never reducing a nonzero quota to zero. Style and colour variants
are separate catalogue entries, not modifications to furniture materials.

The kitchen uses matched THOR 120 cm corners, 60 cm bases, drawers and wall
cabinets and an 80 cm sink. The program specifies the L kit. Straight runs
and narrow-room galleys omit the corner; a U adds a corner and a base and
snaps the depth to the exact 4.456 m span only within 10 cm and in range.
The fridge ends the run on its swing side. Upper cabinets align over adjacent
bases at 1.45 m. Two level modules support the microwave; the sink is excluded
from tabletop scatter.

In `bedroom`, the headboard and both nightstands share a wall. A fixed ABO
rug lies at the foot of the bed. The nightstands support lamps; the dresser
and the sliding wardrobe face into the room. The `dining` program centres a
six-place THOR set. It pairs `dining_table_203_1` with `chair_203_1` or
`dining_table_204_1` with `chair_203_3`. Only these audited 0.1.0 pairs allow
14 cm of seat under the top, clear of aprons and legs. Each plate lines up
with a chair. In `living_room`, the sofa faces the opposite wall, with a
TV stand on its centreline and a wall-backed shelf where space permits.

The daylight sky is Kloofendal. The sun stays aligned with the HDRI, so
direct lighting depends on window orientation. Object `mode` is `fixed` or
`dynamic`. Each surface records both dry friction coefficients (the portable sliding scalar
is dynamic friction); each collider and mass records source information.
Material packages use `[metadata] physical_class`, `tile_size_m` and
`[metadata.maps] base_color`, `normal`, `orm` (or `ao`, `roughness`,
`metallic`) and optional `height`. The current renderer uses glTF channels.

For a replay smoke test run one layout per fresh process in the appropriate
renderer environment with cached packages. The GL route also steps MuJoCo.
Use `filament` for MuJoCo Filament or `ovrtx` for Isaac Lab Newton.

```sh
UNIENV_TEST_BAKED_ROOM=layout.json UNIENV_TEST_ROOM_RENDERER=gl \
  UNIENV_TEST_ROOM_FRAME=room.png python -m pytest -q tests/test_replay.py
```

Optional `shell.paint` contains linear RGB triplets for `wall`, `ceiling`
and `baseboard`. A painted surface uses that pigment instead of the source
colour map, retaining physical tile scale, normal and roughness maps. With
no paint the original material is used. Counter units share an aisle; the
cabinet seam still has to clear the complete door and drawer sweeps. An
articulated appliance may be a fixed-base fixture, but pick-ups must be rigid.

To compare grey-card luminance, run the test under MuJoCo with a separate
Newton/OVRTX Python. The three processes use the same 18% grey room, 1 m²
panel and exposure. No asset cache or Hub connection is needed.

```sh
UNIENV_TEST_OVRTX_PYTHON=/path/to/newton/bin/python \
  python -m pytest -qs tests/test_room_photometry.py
```

## Opt-in robot workstation (layout v3)

For fixed obstacles such as the UCMA ZED rail, see the
[keep-out API and park report](../../docs/guides/keep-outs.md).
Dual factories re-search only with a non-empty `keep_out` tuple.

```python
from dataclasses import asdict, replace
from unienv_sim_procgen import PROGRAMS, room
from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
from unienv_sim_collection.scenes import build_room, workstation_stand

spec = marvin_ccs_696_workstation()
program = replace(PROGRAMS['office'], workstation=spec)
recipe = room(program, catalog, seed=7)
handle = build_room(world, recipe)
ws, = handle.workstations
workstation_stand(world, ws, name='pedestal')  # replaces the published stand
rig.attach(world, base_pose=ws.base.pose)     # before freeze; don't add another stand
```

`--workstation spec.json` accepts the JSON serialization of `asdict(spec)`.
Without a spec the same programs still produce v2; v1 and v2 replay with
`handle.workstations == ()`. Loading a baked v3 room does not require procgen.

The robot faces +X towards the worktop. `ws.top.edge` and `ws.top.free` are
world XY points at `ws.top.z`; `ws.base.pose` includes the room offset. Swept
and approach boxes on the handle have a world `pose` and full `size`.
`WorkVolume.x` and `.y` specify intervals along base axes. Each Z bound is
`(reference, offset_m)` relative to `floor`, `surface` or `base`. The Marvin
preset uses observed volumes with 50 mm padding, not a reach guarantee.
The datum sits 0.244 m back from the front edge and 0.286573 m above the
worktop. For the calibrated 0.968 m table that puts it at 1.254573 m above
the floor; the 76 mm-radius stand ends 15 mm below the datum.
`clip_wall` lets only the wall behind a supporting worktop curtail forward
reach, recorded in `clip`; the full boxes still exclude all other fixtures.

By default the Marvin, UR5e and xArm7 factories try a dedicated table first
with probability 0.25 per placement attempt. If it cannot fit, the generator
still tries furniture. If furniture is tried first and cannot fit, the generator
tries a table. Thus the realised table fraction depends on the room program.
Both paths sample `table_size_range=((1.00, 1.80), (0.60, 0.90))` for width and
depth, and `table_height_range=(0.65, 1.02)` for height, uniformly in metres,
rounded to the nearest mm. Pass `None` for a range to keep that dimension
calibrated. Dedicated tables must fit the stand, not the furniture height
range. `ws.random_table` marks a table-first choice or sampled dimensions.
For the original furniture-first search, fixed fallback and unchanged RNG
stream, pass `table_probability=0` (the default for a raw `WorkstationSpec`).

Furniture candidates default to a clear counter, desk or dining table. Marvin
also accepts e.g. `surface_kinds=('bed', 'coffee_table', 'desk')` in preference
order. A bed may be approached from the foot or either long side. On its free
patch, collision rays sample the surface at ≤5 cm pitch: height is p90;
misses, p90−p10 >4 cm or peaks >8 cm above p90 reject the patch. On bed rows,
`ws.surface_support_fraction` gives the share within 2 cm of that height;
`ws.surface_compliance` reports the contact model (catalogue mattresses can
be rigid). Intruding rugs can be removed, but not nightstands.

Pass `flush_neighbors=0.010` to a workstation helper to allow adjacent fixed
counter modules in the arm sweep and approach. The adjoining top must meet
the run at the seam, match its front within 20 mm and its height within the
specified tolerance (metres). No collision box in the swept XY footprint may
rise above that tolerance. Non-box or oblique colliders get no exemption.
`ws.flush_neighbors` lists these neighbors separately: they never enlarge
`top.free` or become supports. The default `None` keeps the legacy search,
layout and hash. The option does not affect arm park search or its cache.

`ws.surface` names the supporting
piece or contains the table parameters; `ws.supports` lists all modules
under a shared worktop. Treat `ws.blocked_articulations` on these modules
as unavailable, not as locked physics joints. Leave the stand approach and
free top for the caller. The `generator` block records `removed_furniture`,
`scatter_shortfall` by tag and `footprint_resamples`: after 96 tries per size
a required station may resample the room size up to eight times. This can
bias sizes upward. An optional station may be absent; a required one fails
explicitly if the retry budget runs out.

## Optional room dressing

Pass the same pinned, baked procedural layout to live construction or to a
renderer for a previously recorded, **undressed** room. No station rebuild or
re-recording is needed. `build_room` defaults to the original room (`None`).

```python
from unienv_sim.recording import EpisodeRenderer
from unienv_sim_collection.scenes import build_room, room_visual_layer
from unienv_sim_procgen import dress_room

handle = build_room(world, layout, dressing='v1')
manifest = dress_room(layout, version='v1').manifest

# Alternatively, for an existing undressed Episode:
layer = room_visual_layer(layout, episode.scene(), version='v1')
with EpisodeRenderer(episode, 'isaaclab-newton.ovrtx', visual_layer=layer) as reader:
    frame = reader.seek(0)
```

A live dressed recording already contains its mesh and lighting: replay it
without `visual_layer`. An overlay requires the recorded fixed `shell` object's
v3 replay hash and uses its recorded pose. Batched rows must share this pose
and hash. Camera edits and physics checks still apply. A renderer must support
mesh backdrops; an existing sky or splat can coexist where supported, but a
second mesh is rejected. Dressing pixels have the `room_dressing` label, not
the physical shell's. Per-output `visual_layer` metadata gives the name,
version and digest. Changing the dressing requires a new version after release.

V1 uses 1.5 mm offset skins, pigment-tinted paint, patterned papers,
painted or wood trim, and either beadboard or painted recessed panels.
Prime the pinned public materials in `dressing_palette.FINISHES` as well as
the room packages for offline use. `keep_out` is reserved for deeper
fixtures; wall finishes don't use it. V1 balances the lights (20% residual
mired shift toward 6504 K) and sets a fixed exposure from work-surface lux,
not from the camera image. The OVRTX 0.7 fit on 12 layouts per program gave
`EV100 = log2((direct_lux + daylight_lux) / 2.5) - 0.60`, with daylight terms
20.5 (kitchen), 20.2 (office), 18.2 (living room). Where the free work polygon
sees direct sun through the window, raise this EV by up to one stop to protect
a light (80% diffuse) surface. Both EVs are in the manifest. To check the
18% grey card and highlight protection (UCMA office seeds 2, 3 and 5)
on GPU, set `UNIENV_TEST_DRESSING_LAYOUTS` to a primed directory containing
`{kitchen,office,living_room}.{0..11}.json` and run
`pytest -m gpu tests/test_dressing_photometry.py` in this package.

V3 reuses the V2 room, keep-outs and table finish choices without
rerolling them. `room_visual_layer(..., version='v3')` also styles the original
slab material of reviewed workstation desks. The manifest's `desk_finishes`
lists the choices for the layout; absent desks and previously finished tops
are skipped on replay. For a live scene, opt in to furniture independently:
`build_room(world, layout, dressing='v3', desk_finish='sampled')`. The desk
finish is visual only, including in live builds.

V4 is the default for `dress_room(layout)`. It preserves V3's choices and
lighting but extends the visual trim 0.5 mm past the shell's exposed faces,
including sill tops and jamb sides. This avoids flickering segmentation
and shading without changing collisions. Select `dressing='v4'` in
`build_room` or `version='v4'` in `room_visual_layer` to use it there.
Live rooms remain undressed by default; the replay helper still defaults
to V1. Pass the saved manifest version on replay, e.g. `version='v3'`
to retain the previous trim geometry.

For sunlit work surfaces only, V3 adds a calibrated peak gain of 1.413 to
`room_lux + sun_lux` in the highlight calculation, retaining the +1 EV cap.
In `manifest['lighting']`, `finish_luminance` is the sampled candidate's
mean linear luminance, `highlight_albedo` is that value floored at 0.8
(also the fallback), and `sun_peak_gain` is the measured gain. These values
come from the layout, not camera pixels or live/replay overrides. Rooms without
direct sun retain V2 photometry unchanged.
