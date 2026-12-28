# UniEnv Sim Collection

Portable reference policies built on UniEnv's `FuncPolicy` and the XBArray compute interface.
A policy does not call the simulator or controller: it reads observed poses and returns an action
in the space's advertised controller convention.

```python
from unienv_sim_collection.policies import ObsMap, RefPolicy, goto

# Batched env with an EEF Box action and a world-frame TCP observation at "tcp".
policy = RefPolicy.from_env(env, goto((.4, 0, .3, 1, 0, 0, 0), max_lin=.15), ObsMap(tcp={"arm": "tcp"}))
context, obs, _ = env.reset()
policy.reset(context, obs)
for _ in range(250):  # or use the task's rollout horizon
    action = policy.get_action()
    obs, *_ = env.step(action)
    policy.observe_transition(action, obs, .02)  # pass the environment's actual control interval
```

Use `RefFuncPolicy.from_env` for explicit, JIT-compatible state. Supply full batches on masked
reset unless the graph supports packed reset observations (see grasp below). `Graph.then` chains
successful exits; `via=` rewires one phase, and `embed()`
namespaces reusable graphs. `Fn` and `Check` read observations and state, and must be pure and defined
on the full batch (even inactive rows). `Carry` stores the grasp transform at entry and follows a
world pose, observation, callback, or reset-initialized slot for the destination. Pose commands
are in world coordinates, xyz + wxyz. A base-frame action needs a world-frame base-pose observation;
`PoseObservation` also accepts the position/orientation pair emitted by `LinkPoseNode`.

A motion phase controls one TCP and holds all other TCPs at their last commands. Motion terminals
hold the last pose command. `repeat()` takes an entire action (broadcast across rows or already
batched). A repeat-only program keeps emitting its last action after success. When a motion graph
leaves a raw repeat, it resumes from the measured pose and gripper positions. Wrap independent
programs as `RefPolicy(Combined({"left": left, "right": right}))` to emit disjoint action keys.

For an optional diagnostic, pass `camera_pose`, `intrinsics=(fx, fy, cx, cy)`, and metric
`depth` to `RefPolicy.visualize_action(rgb, obs, action, ...)`. It projects the active target
and commanded TCP axes onto the frame without reading the simulator. This is not part of rollout.

## Tracking verification

Run `python -m pytest packages/unienv-sim-collection/tests` with the collection, MuJoCo, Torch CPU
and JAX CPU installed. The tracking test needs no downloaded robot assets by default. To use the
Menagerie FR3, pass `--fr3 /path/to/franka_fr3/fr3.xml`. In a backend's own environment, select
it with `--collection-backend=<name>` and run `test_goto.py` directly, in a fresh process.

## Tabletop scenes

```python
from unienv_sim import SceneSpec, make_world
from unienv_sim_collection.scenes import TabletopRecipe, hdri_lighting

world = make_world(SceneSpec(0.02), physics="mujoco")
recipe = TabletopRecipe(lighting=hdri_lighting(["/path/to/studio.hdr"], intensity=350, rotation=0))
handles = recipe.build(world, outputs={"rgb": "mujoco.filament", "depth": "mujoco.filament"})
spawn = handles.table.top.inset(0.1).pose_dist(z=0.04)
# Use spawn as ObjectSpec.pose before freezing the scene. Use
# handles.table.edge_pose("south", 0.1) for a robot base facing inwards.
```

The default table is a fixed compound of five named boxes. Its pose is at the centre of its base;
`TableHandle.top` is the tabletop surface. Region extents and insets are local to the
upright rectangle; position and relative yaw are continuous, independent samples.
The plane is flat at z=0 with a 12 m × 12 m authored extent. Backends choose
the collision realization (Newton uses a thin kinematic box under the surface).
Pass an embodiment and/or authored `ObjectSpec`s to the recipe to place them before the
cameras are contributed. Catalog-based clutter and tasks are separate build stages.

A ZED calibration selects `zed_mini`, `zed2i_wide` or `zed2i_narrow` and `HD2K`,
`HD1080`, `HD720` (default), or `WVGA`. A mounted camera pose is link-local and uses
OpenCV axes. Near/far clips are legacy rendering limits, not hardware depth masking.
`goal_marker(world, source, owner="goal")` draws only to a subscribed viewer or
`rgb_debug`; call it after enabling the debug output. It does not add a collider.

HDRIs use local `.hdr`/lat-long paths until the asset-package resolver is available.
The same sampled texture and rotation supply both the light and the visible dome.
Use a fixed rotation when a shared renderer sky is required. Renders may
use the backend's recorded lighting fallbacks; identical geometry is not a promise of
pixel or illumination equality.

Run the S1 acceptance with `python -m pytest packages/unienv-sim-collection/tests/test_scenes.py
--collection-backend=<name>` in that runtime's interpreter. It creates a small HDRI if
none is supplied. Pass `--scene-hdri=/path/to/studio.hdr --scene-frames=/path/to/output`
for RGB/depth evidence and optionally `--scene-renderer=genesis.nyx` (Nyx RGB with raster
metric depth and IDs) or `--scene-renderer=blender.cycles` (split rendering).

### Detailed fixed tables

Leave `archetype` unset for the original five boxes. Opting in builds a more
detailed visual mesh without changing the meaning of the support region:

```python
import numpy as np
from unienv_sim_collection.scenes import TableRecipe, sample_table_recipe, table

recipe = sample_table_recipe(np.random.default_rng(42), archetype="workbench",
                             height=.91, finish="maple")
support = table(world, "bench", recipe)
# Or use a specific size, finish and UV phase:
desk = TableRecipe(size=(1.4, .75, .74), archetype="office_desk", top=.027,
                   finish="oak", edge_profile="round", edge_radius=.004,
                   modesty_panel=True, uv_offset=(.26, .49))
```

`TableRecipe.size` is **width, depth, height** in metres; the sampler instead
accepts `size=(width, depth)` and `height` independently. Its caller-owned RNG
selects missing dimensions uniformly, a finish from the row, and an offset in
fractions of a repeat. With no sampler, defaults are the middle dimensions and
first finish below. A low table requires explicit `archetype="coffee"`.

| Archetype | Width × depth × height ranges (m) | Finishes | Support boxes below top |
|---|---|---|---|
| `office_desk` | 1.20–1.80 × .65–.85 × .70–.78 | laminate, oak, linoleum | trestle: two columns and two feet |
| `dining` | 1.40–2.20 × .78–1 × .72–.78 | walnut, oak, maple | four full-width proxies for turned legs |
| `kitchen_island` | 1.10–1.90 × .68–.98 × .86–.98 | quartz, butcher_block, granite | four square legs |
| `workbench` | 1.20–2 × .60–.86 × .82–1 | maple, butcher_block | four square legs |
| `lab_bench` | 1.20–2 × .68–.90 × .75–.97 | stainless, linoleum, melamine | four square proxies, including for round tubes |
| `coffee` | .82–1.34 × .48–.78 × .34–.48 | walnut, granite, oak | four angled boxes for splayed legs |
| `folding` | 1–1.80 × .55–.80 × .70–.76 | melamine, oak | four angled boxes in two X pairs |

`tuned_contact=True` applies to the support boxes as well as the top. It uses
`unienv_sim.physics.materials.MATERIALS` dry sliding estimates: 0.30 for the
plain table, wood, laminate (including melamine and linoleum), steel and
frames; 0.40 for quartz and granite (ceramic tile proxy). Explicit PBR or
texture overrides are visual only. MuJoCo uses the higher sliding friction
at equal priority, so a grippy object can still dominate. Torsional and
rolling friction retain their backend defaults.

MuJoCo contacts use `solref="0.004 1"` and `solimp="0.95 0.99 0.001 0.5 2"`.
With a default object this mixes to a 12 ms time constant; with a `0.2.0`
sweep prop the pair stays at 4 ms, subject to MuJoCo's two-step minimum.
Higher-priority compliant objects keep their own contact settings.
Set `tuned_contact=False` for the original backend defaults, including when
replaying a station layout via `build_room(..., table_recipes=...)`. A layout
without this flag uses the new defaults.

`build_room` also tunes furniture-mode workstations. It selects fixed colliders
whose tops are within 1 mm of the station height on each supporting piece,
including adjacent cabinets. Scene overrides use the reviewed sliding friction
without changing the package. Unclassified pieces keep their baked friction.
Native positive-format worktops use the same 4 ms setting. Portable restitution
(even zero) retains its direct `solref` and impedance: at equal priority MuJoCo
uses the minimum `solref` components when either contact is direct, not a 4 ms
average. `build_room(..., tuned_contact=False)` leaves furniture contacts alone
and disables tuning even on explicitly supplied workstation tables. This does
not revert a backend's restitution mapping.

Override `leg_style` with `square`, `turned`, `trestle`, `folding_x`,
`a_frame` (four inclined boxes) or `pedestal` (a foot box and column box).
`leg` controls section width. `top` controls thickness; `edge_profile` is
`square`, `bevel` or `round` with `edge_radius` in metres. The colliding top
**always** spans the entire rectangle, including eased corners, and ends at the
requested height. Aprons (`apron` in metres), drawers (`drawers` count), pulls,
modesty panels, storage shelves, braces, cable ports, the vise and the optional
`layer="cloth"` or `"placemat"` are **visual only**. No movement or fabric
simulation; don't rely on these details for contact or under-table clearance.
Use `layer_material="linen_oatmeal"` (default drape), `"linen_grey"` (default
placemat), `"linen_white"` or `"linen_blue"` for dyed woven linen. The cloth has
a contrasting hem on a two-sided drape. The rounded mat is 4 mm thick. The
scanned blue `rough_linen` is also available as an explicit material.

For v3 table stations pass `build_room(world, layout, table_recipes={t.name:
TableRecipe(t.size, t.top, t.leg, archetype="workbench")})` where `t` is the
station's `surface`. The name, dimensions and top thickness must match the
baked support. The station, mount and region coordinates stay unchanged.

Use `build_room(world, layout, table_finish="sampled")` to keep the original
five boxes but swap in published CC0 table finishes. Explicit `table_recipes`
win. Kitchen tables favour laminate, stone and butcher-block stock (walnut
without separate staves); offices favour laminate, oak and walnut; other
rooms favour wood. Frames use powder coat or brushed steel. Each choice is
seeded by the baked layout digest, table name and `table_finish_v1`, not the
placement RNG. The chosen finish sets sliding friction unless `tuned_contact`
is disabled. Park keys stay unchanged. The default `None` keeps the original
materials and contacts.

For a furniture desk used as a workstation surface, opt in separately with
`build_room(world, layout, desk_finish="sampled")`. Only the reviewed slab
visual of `objects/simready/desk_a01@0.2.1` changes. The frame, black inset,
package contact class (laminate), station and park keys stay unchanged.
`None` keeps the package appearance. The layout digest, reservation name
and `desk_finish_v1` seed the choice of white laminate, oak or white maple
(weights 3:3:1). Oak and maple follow the slab's long-axis U coordinates;
the published walnut runs across these UVs and is excluded.

For undressed recordings, `room_visual_layer(layout, scene, version="v3")`
adds this finish to desks that still have the original slab material. It
includes V2's room and default-table replacements. Live dressing alone
does not opt in to either furniture finish.

`dressing="v4"` keeps V3's lighting and avoids coincident shell and
visual trim faces. `build_room` still defaults to no dressing. Replay with
`room_visual_layer(..., version="v4")` or pass the recorded version (e.g.
`"v3"` for the previous trim). Omitting the version here still means V1.

For a recorded undressed room with default box tables, apply the same look
without changing the recorded physics or rerunning placement:

```python
from dataclasses import replace
from unienv_sim.recording import EpisodeRenderer
from unienv_sim_collection.scenes import room_visual_layer, table_visual_materials

scene = episode.scene()
layer = room_visual_layer(layout, scene)
layer = replace(layer, visual_materials=table_visual_materials(layout, scene))
with EpisodeRenderer(episode, 'mujoco.gl', visual_layer=layer) as renderer:
    frame = renderer.seek(0)
```

`VisualLayer.visual_materials` maps entity names to `{visual_name: PBRMaterial}`.
An exact visual name beats `"*"`. The helper skips nondefault finishes and
furniture. The renderer checks the original recording before applying any
replacements; output `visual_layer` metadata includes `visual_materials_digest`
when replacements are present.

Use the optional `assets` extra for `material/` finishes. `top_material`,
`frame_material`, `edge_material` and `layer_material` accept package refs
or `PBRMaterial` (a one-metre repeat for direct maps). To skip package
resolution entirely, supply `top_material`, `frame_material` and, for a layer,
`layer_material` directly. Explicit recipes repeat exactly; sample once per
instance for different grain. Material metadata sets the real-world repeat;
wood runs along the longer top dimension. UV seams are split at tile boundaries
and the inline mesh is limited to 20,000 triangles. No mesh cache is needed.
MuJoCo GL shows diffuse textures and classic highlights; OVRTX additionally
uses the PBR normal and roughness/metallic maps.

The CC0 Poly Haven sets are `oak_veneer_03`, `walnut_veneer`,
`white_maple_veneer` and `rough_linen`. Their package recipes carry the
authors, URLs and map hashes. The wooden tops default to 2–4 mm round-overs,
with a separate end-grain projection. `butcher_block` cuts maple (workbench)
or walnut (other tables) into staves roughly 29 or 36 mm wide, varying the grain
phase and stain and inserting thin flush glue lines. Explicit top or edge
materials replace the automatic wood treatment.

`white_laminate`, `melamine`, `powder_coat`, `linoleum`, `brushed_stainless`,
`quartz`, `granite`, `woven_linen` and `wood_end_grain` are original CC0 UniEnv materials.
`scripts/generate_table_finishes.py` regenerates their diffuse, OpenGL normal
and packed ORM maps from the parameters recorded in each recipe (512², or
1024² for brushed steel at 0.215 mm per texel).
No product photographs or logos are included.

### Sweep goals: dustpan and tray

```python
import numpy as np
from unienv_sim import Pose
from unienv_sim_collection.scenes import (
    TrayRecipe, dustpan, sample_dustpan_recipe, table, tray,
)

support = table(world, 'support')
h = support.top.pose.position[2]
pan = dustpan(world, 'pan', sample_dustpan_recipe(np.random.default_rng(42)),
              Pose((-.20, 0., h)))
dish = tray(world, 'dish', TrayRecipe(finish='stainless'), Pose((.20, 0., h)))
# A conservative goal region for the centre of a 20 mm cube:
goal = pan.floor.inset(.01)
```

Each builder adds one rigid object with one `base` link. The upright pose is
at the centre of the underside, excluding the dustpan handle. Place it **at**
table height, not half a thickness above. Sweep along local +Y, from the -Y
lip toward the +Y handle. Both default to fixed goals; pass `fixed=False` to
let a pusher move the receptacle too. `ReceptacleHandle.entity` is its state
key. `floor` is an inset `Region` at the physical floor height in the **initial**
world pose, not a live pose for a moving goal. It excludes the mouth, ribs,
rounded corners and rear fillet. The normal scene `owner` keyword is supported.

Choose `DustpanRecipe(size=(.25, .18), height=.047, mass=.22, color='teal')`
or `TrayRecipe(size=(.30, .21), rim=.020, mass=.28, finish='wood')`. Size is
outside width and depth in metres; mass is kg. `sample_dustpan_recipe(rng)`
and `sample_tray_recipe(rng)` use a caller-owned NumPy generator. Tray finishes:
`wood` (oak), `plastic` and `stainless`. Plastic shells use teal, cobalt, coral
or ivory tints over the public CC0 melamine maps, with a satin finish to suggest
moulded plastic. Supply `material=PBRMaterial(...)` to bypass the optional
`assets` extra and package lookups. Finishes do not set contact friction.

**Dustpan: eight box colliders.** The lower leading corner of `lip` touches the
table. Its upper face starts **0.4 mm** up and ramps over 32 mm to meet the
2.4 mm plate (`floor`) without a second step. This is one thin inclined box,
not a solid wedge. The 12 mm rubber edge is visual, not flexible. Each 3.5 mm
side uses a lower front box (`left_front`, `right_front`) over 35% of its
length at 40% of rear height, then a full-height box (`left`, `right`). The
3.5 mm `back` closes the full width. `handle` is one 32 × 116 × 16 mm box
inclined 0.28 rad upward. The hanger hole, thumb grip, brush teeth, ribs and
rear fillet are visual only. Inertia comes from the boxes scaled to the requested
mass; the hollow handle has a third the sheet's effective density. The fixed
pan was tested with a 20 mm cube, a kinematic blade moving at 0.14 m/s and a
2 ms physics step; faster sweeps or much smaller debris may need smaller steps.

**Tray: five box colliders.** A full `floor` carries full-width `front` and
`back` rails and two side rails (`left`, `right`) fitted between them. Floor
and rail thicknesses in mm: wood 5/7, plastic 3/4, stainless 2/3. Rails extend
15–25 mm above the floor. Contact corners are square; the rounded profile and
rolled rim are visual only. Inertia uses uniform box density scaled to `mass`.

### Fixed table choices at reset

```python
from unienv_sim_collection.scenes import TableRecipe, TableSet

support = TableSet(world, "table", [TableRecipe((0.9, 0.7, 0.75)), TableRecipe()])
# After build/reset: world.state()[support.entity]["choice"] gives each row's index.
# support.variants[index].top and .footprint describe that variant.
```

`TableSet` prebuilds each fixed compound and uses one park slot. Choices are
uniform by default (`p=` sets probabilities), and masked resets choose only
for the selected rows. The core parks and hides all inactive variants. No
recompile is needed on reset. The variants share a base pose and support
height; width, depth, thickness, leg width, and material can differ. Choose a
common placement area for other entities that do not follow the slot choice.
For a different height or a backend without park slots (such as MJX), build
a fresh world with one recipe using `table(world, "table", recipe)` instead.
An unsupported park slot is reported as `slot.unsupported`, not silently
changed to a single batch-wide choice.

### Material provenance

By default the procedural S1/S2 table and floor use original UniEnv scalar
PBR finishes, with no texture or third-party asset. The tabletop represents satin-finished
wood (metallic `0`, roughness `.62`), the legs powder-coated steel (`0`, `.53`),
and the floor matte concrete (`0`, `.81`). They use the same `PBRMaterial`
definitions in every backend; callers can still provide their own materials.

With the optional `assets` extra, pass a `texture/` package ref to
`tabletop_material` for `TableRecipe(material=...)`, or an `hdri/` package ref
to `hdri_lighting`. These resolve the canonical image, not a geometry asset:

```python
from unienv_sim_collection.scenes import TableRecipe, hdri_lighting, tabletop_material

repo = "hf://UniEnvOrg/unienv-sim-assets"
recipe = TableRecipe(material=tabletop_material(f"{repo}/texture/wood_texture_1@0.1.0"))
lighting = hdri_lighting([f"{repo}/hdri/studio_small_09@0.1.0"], intensity=350)
```

Texture slots named like the old JPEGs are CC0 replacements, not the original
images. The default HDRI yaw comes from the package, in radians at runtime.
For multiple maps with different authored yaws, explicitly choose a common
rotation or distribution; texture and rotation choices are not coupled.

Locally staged robot parts record finish estimates in `attribution.materials`
along with the original base-colour source. Material values are visual
estimates, not measured optical constants. The generated MJCFs reference the
UniEnv `pbr-materials.xml` layer; generated recipes such as `fr3__dex3_right` inherit
finish and provenance from their parts. The local stagers still materialize
verified files to run offline. Where files match a public pinned Git blob,
`external` records mark the unchanged meshes as references rather than files
to include in a release. The latest visual stage needs a fresh output path.

## Screw-top jars

Use `JarLid` with local CPU MuJoCo or standalone MJWarp. The node checks for
release after physics, once per control interval, before recording. For manual
stepping call `lid.update()` yourself at the end of each interval instead.

```python
import numpy as np
from unienv_sim import SceneSpec, make_env, make_world
from unienv_sim_collection.scenes import JarLid, sample_jar_recipe, screw_top_jar

recipe = sample_jar_recipe(np.random.default_rng(17))
jar = screw_top_jar("jar", fixed=True, **recipe)
world = make_world(SceneSpec(.02, objects=[jar]), physics="mujoco", render=False,
                   num_envs=2, options={"timestep": .001})
lid = JarLid(world, "jar")
env = make_env(world, [lid])
try:
    env.reset()
    env.step(None)  # no external torque in this example
    removed = lid.lid_removed()  # (2,) bool: unthreaded, not necessarily raised
finally:
    env.close()
```

The recipe samples radius 30–60 mm, height 80–180 mm, lid height 14–24 mm,
pitch 3–5 mm/revolution and 1–1.5 turns to release. Dimensions passed to
`screw_top_jar` are in **metres**, with the base at local z=0 and the rim at
`height`. By default the jar can move: place it on a support and hold it while
turning the lid. `fixed=True` anchors the jar but not its lid.

* Three links: `jar` → `lid_carrier` → `lid`. The carrier takes 1 g of the
  lid mass, has positive inertia but no geometry, and separates the two joints.
  The `lid_turn` hinge has 0.28 N·m friction loss, 0.012 N·m·s/rad damping and
  limits `[0, 2π × turns + 0.04]` radians. The stop and coupling have solver
  compliance. While engaged, an affine joint equality constrains the `lid_lift`
  slide to `pitch × lid_turn / (2π)`.
* Reaching `2π × turns` at the control boundary disables the coupling for that
  lane. Reversing the turn does not re-engage it. The lid can then move freely
  **along the axis** from 0 to 150 mm; it is not a detached six-DOF object.
  The latch is the canonical `coupling_active` flag, so resetting selected lanes
  re-engages those lanes, and restoring state also restores the latch.
* The jar is hollow: a 4 mm cylinder floor and three rings of 20 overlapping
  boxes for wall, shoulder and neck. The cap uses a full-height cylinder. Jar
  and cap exclude each other from collision; threads, lip, lid ribs, safety
  button and optional plain paper `label` are visual only.
* Finishes: `glass`, `pet` or `amber` (amber glass), with `metal` or `plastic`
  `lid_finish`. The meshes carry optical transmission and IOR. MuJoCo GL and
  OVRTX via USD PreviewSurface use the exporters' tinted-alpha approximation,
  not real refraction. The thicker foot, lip and helical ridge have stronger tint.

## Object catalogue

`unienv-sim-collection[assets]` reads a collection's staged package metadata
under `objects/<collection>` in `UNIENV_SIM_ASSETS_LOCAL`. Tag filtering requires
all requested tags, uses sorted package IDs, and does not read meshes or talk to
the Hub. The default tier is `public`; explicitly select `tier="nc"` to list
non-commercial objects when not in public-only mode. `spec()` and `slot()`
carry refs and placement defaults only; scene build loads them through A2 and
reapplies the active licence policy.

```python
from unienv_sim import Pose
from unienv_sim_collection.objects import ObjectSet

objects = ObjectSet.from_catalog("ycb", tags=("tool", "box_gripper_graspable"))
world.scene.add_slot(objects.slot("tool", pose=Pose((0, 0, .5))))
# Or use objects.spec(0, "tool", mass=.2) for a single explicitly placed choice.
```

Staged metadata preserves ordered language annotations, tags, standing poses in
wxyz and the legacy graspability labels. The geometry fields describe native
metre units before per-scene scale: the legacy local AABB is stored as an OBB
with identity orientation, and radius is half its local XY diagonal. A `tool`
tag is not a functional frame; only authored named poses appear in `functional`.
When authored, public ABO packages expose a room `category` (such as
`floor_furniture`, `wall_mounted`, `tabletop_object`, `decor`, or `rug`), a
`material_class`, and signed `front` and `up` axes from the package frame.
`front="none"` means there is no useful or verified front. Material class is a
semantic hint, not a measured optical or friction property. `fixed=true`
marks an object intended to stay in place; `ObjectSet.spec()` carries it into
the scene unless the caller explicitly overrides it. Older entries without a
`fixed` declaration retain their dynamic default. Backend slot restrictions
still apply (e.g. MJX selects one choice for the whole batch in reload mode).

For fixed ABO objects with a `metadata.mount` declaration, `position_m` is a
point on the contact plane in the package's local frame, in metres before
scene scaling. The signed `normal` points **from the object into the mounting
surface**, opposite the surface's room-facing normal. A `wall_mounted` object
with front `+x` uses `surface="wall"`, `normal="-x"`; a `ceiling_mounted` object
uses `surface="ceiling"`, `normal="+z"`. Align the transformed point to the
wall or ceiling, not the object's base origin. This metadata does not create
a joint or imply that the room generator supports automatic placement.

To stage the local acceptance inputs without contacting the Hub, run the
following against the legacy `e8d0530` checkout:

```sh
python -m unienv_sim_collection.objects._stage /path/to/unienv-genesis /tmp/object-pkgs ycb cracker_box hammer power_drill
export UNIENV_SIM_ASSETS_LOCAL=/tmp/object-pkgs
```

The same staging utility supports available GSO and ABO objects by their
case-sensitive legacy IDs. YCB retains its MIT source licence, GSO models carry
CC BY 4.0 for the meshes/textures and MIT for the MJCF. This historical ABO
stager retains the local CC BY-NC hold for reproducing the monitor stand;
new ABO releases re-derived from the official CC BY 4.0 data use the public
repo, with MIT UniEnv simulation wrappers and per-package Amazon attribution.
Use the staged/installed public package trees in `UNIENV_SIM_ASSETS_LOCAL`
with `ObjectSet.from_catalog("abo")`; local filtering never contacts the Hub.
GSO staging keeps the legacy mass
table and measures bounds from the MJCF-referenced collision hulls. Generic
GSO and ABO stages preserve the scan's UVs and base-colour textures. UniEnv
records the finish rule in `attribution.materials`: the default is a dielectric
(metallic `0`, roughness `.72` for GSO and `.66` for ABO); explicit textile,
metal or glass categories use finish-specific scalars. A single scan material
is not split into guessed regions. The ABO OBJ references a separate authored
MTL layer so the original image and all mesh coordinates stay unchanged. No
third-party asset payload is included here.
Run `test_objects.py --collection-backend=<name>` with `UNIENV_SIM_LEGACY_GENESIS`
pointing to that checkout for the acceptance; it stages into its own scratch root.

### Reset-time clutter and visual props

Add the nodes before `make_env` freezes the scene. Both take an `ObjectSet` with
placement bounds and one or more upright `Region`s. The catalogue remains local
and its licence policy is enforced when the scene builds.

```python
from unienv_sim import make_env
from unienv_sim.scene import Choice, Fixed
from unienv_sim_collection.scenes import Clutter, VisualProps

clutter = Clutter(world, "clutter", objects, handles.table.top,
                  slots=3, count=Choice((0, 1, 2, 3)))
props = VisualProps(world, "prop", objects, handles.table.top, slots=2, count=Fixed(2))
env = make_env(world, [clutter, props])
```

Counts are sampled independently per environment. `Clutter` uses unique object
choices by default, puts each object's standing pose on the surface with a
sampled yaw, and rejects placements that violate bounds, `min_gap`, or an
`avoid` rectangle. If it cannot place an object within `max_tries`, the slot
stays empty. `VisualProps` uses prebuilt fixed, collision-free objects and samples
3-D rotations and heights; unused objects stay parked. Props with movable
joints are refused at build (`visual_props.articulated`). Each node issues one
placement write per nonempty reset, affecting only the selected rows.
`footprints(mask)` returns the last sampled `(x, y, half_x, half_y, yaw)`
rectangles on-device; it retains the full batch shape and zeros inactive or
unselected rows. It does not track object motion after placement.

`Clutter` requires heterogeneous slots with an empty choice, so MJX refuses it
with `slot.unsupported`; fixed `VisualProps` works on MJX without slots. Run
`test_clutter.py --collection-backend=<name>` for the B7 checks.

## Robot embodiments

```python
from unienv_sim import SceneSpec, make_env, make_world
from unienv_sim_collection.embodiments import assemble, fr3

# Use local part manifests (no resolver or downloads needed).
robot = assemble("/path/to/fr3/manifest.json", "/path/to/franka_hand/manifest.json")
# With unienv-sim-collection[assets] and the assembled package staged or published:
# robot = fr3()
world = make_world(SceneSpec(0.02), physics="mujoco", num_envs=2)
handle = robot.attach(world)  # starts at the authored "home" keyframe
with make_env(world, handle.nodes(frame="base"), direct_return=False) as env:
    context, observation, info = env.reset()
```

To ramp joint position targets over one control update, pass
`target_interpolation="linear"` to `robot.attach(world, ...)`,
`robot.robot_spec(...)` or `TabletopRecipe(robot=robot).build(world, ...)`.
This applies to the whole robot, including both arms of a bimanual embodiment.
Velocity and effort commands are unchanged. The default `None` keeps the
usual step-and-hold behaviour and omits the field from recorded scenes.

`Embodiment.from_assembled(...)` accepts a packaged composition by manifest
path or resolver reference. `assemble(...)` also accepts a body with named
side-specific flanges, or a mount with a `child` frame and position drives.
The asset still owns the geometry, gains, equality constraints and home.
For the FR3 example, `robot_arm` is an absolute xyz + wxyz base-frame target
and `robot_gripper` is `(N, 1)` with −1 open, 0 half open and +1 closed.
`rate_cap=True` opts into the FR3's 0.4 rad/s reference cap. `robot_tcp`
observes the TCP first and then its flange; `robot_joints` and `robot_pads`
respect the composition's joint and link names. `handle.footprint()` computes
the fixed base's XY envelope for an upright, concrete placement (`trimesh`
is needed for its geometry). No mounting or profile resolution occurs at step time.

Run `test_embodiment.py --collection-backend=<name>` in the target runtime with
`UNIENV_SIM_LEGACY_GENESIS_ROBOTS` set to the `e8d0530` checkout's collection
`assets/robots` directory. The test stages manifests for the legacy parts
without changing their MJCFs or meshes; it does not download or publish assets.
It checks the authored home, gripper widths and masked reset, and tracks the
25 mm TCP circle at 1 mm / 10 mrad maximum error (gravity off, 36 targets,
12 control ticks per target at 20 ms, no gain tuning).


### Hand digits and palm links

`HandProfile.digits` maps each digit name to the part-local link moved by its
last joint, not a welded tip or sensor. `assemble` and `from_assembled` bind
these names and populate `robot.hands` by side for hands with authored digits.
For example, `fr3("shadow_hand_right").hands["arm"].digits["pinky"]` exposes
`chain` from base to distal, `links` for the entire digit subtree (including
welded branches), and `collidable` for links with collision geometry.

For an unmounted part, call `hand_links(part.ir, part.ir.root, profile.digits)`
from `unienv_sim_collection.embodiments`. The returned `HandLinks.palm` includes
the root and all links outside the digit subtrees, including shared branches;
`palm_collidable` is its collision subset. Link groups follow IR order.

### FR3 mechanical mount audit

Use the digest-pinned publishing recipes under `library/robots/assembled` for
Allegro, ALOHA, Dex3, LEAP v1 and Wuji2. The older `stage_*` intake commands and
parity JSONs below describe the historical local fixtures; they are not evidence
for the new poses or pins. See [FR3 mount audit](../../library/robots/assembled/FR3-mount-audit.md)
for geometry, primary sources and measured clearance.

### FR3 × Robotiq 2F-85 from the audited Menagerie pin

Use the audited A6 Menagerie FR3 stage (see [`library/README.md`](../../library/README.md)),
a local Menagerie Git object store containing
`98a70c569c4c1b6da467a20012f766ee1f8dc521`, and the mesh and USD tools to stage
into a new library directory:

```sh
python -m unienv_sim_collection.stage_robotiq "$WORK/public-stage" /path/to/mujoco_menagerie /tmp/robotiq-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/robotiq-library
```

Load `Embodiment.from_assembled("local://robots/assembled/fr3__robotiq_2f85@0.1.0")`.
The original `robotiq_2f85` (not `robotiq_2f85_v4`) is designed by Robotiq and
redistributed under ROS-Industrial's BSD-2-Clause notice. The eight vendor
STLs are pinned external resources with per-file hashes. The assembly's USD
contains the Apache-2.0 FR3 geometry and retains both upstream notices. The
Robotiq visual materials retain the vendor base colours and add scalar PBR
estimates for the satin metal, matte black housing and elastomer pads. No
finer, redistributable visual source for this hardware revision was verified;
the v4 model is a different revision. No textures or physics geometry were
changed by the material pass. The stage
neither downloads nor publishes anything. Restage into a new library; do not
put a retired legacy stage on the same resolver path. The generated recipe
uses the bottom face of the pinned Menagerie coupling, 7 mm behind its link
origin. Loaded parity is kept outside the staged package, bound to each local
content digest (and to both part digests for the recipe). The first-publish
candidate remains `0.1.0`; its earlier hull-based rows are historical only.

The release recipe pins FR3 `0.1.1`. The older local E2
stager above remains the baseline, not the release candidate.

The assembly keeps both four-bar point closures and the 1:1 driver equality.
One action commands the tendon coordinate with the original 100/10 drive gains
and the vendor's 0–0.8 rad driver range. MuJoCo, MJWarp and MJX use the same
canonical MJCF and vendor meshes. Newton and OvPhysX still select the
supplied physics USD. The pinned
vendor knee preload is carried through the IR without adding actuators. Genesis
and OvPhysX bind dedicated native drives to the unactuated knees; Newton
uses its solver's passive-DoF attributes. Both previously stalled
backends now close within the B7 acceptance band (Genesis 8.63 mm,
OvPhysX 9.11 mm, versus MuJoCo 8.84 mm between pad centres; Newton measures
8.51 mm). B7 repeats the
travel, symmetry and loop-anchor checks after full and masked resets. OvPhysX
uses an explicit one-row mask: its rigid replicator refuses multiple copies of
the supplied USD's nested collision groups. The other backends reset one of
two rows and verify that the unselected row is unchanged.

The [seed-0 G7 evidence](https://github.com/UniEnvOrg/unienv-sim/blob/8ca4f7c42ac37c904797b12c022144cb11a0fe56/packages/unienv-sim-collection/src/unienv_sim_collection/robotiq-parity.json) uses
native 2 ms steps (the effective MJCF step) and a 10 ms control interval on
each backend. It separates the strict one-step full-DOF probe from the
100 ms sustained spring, command travel and closure checks. CPU MuJoCo used
an independent MuJoCo 4.1.0 reference; the same reference also covers MJWarp
and MJX with `implicitfast`. The hard-tangent comparison remains a diagnostic
on these rows.

| Backend | Loaded G7 (hand / assembly) | 100 ms point gap, μm (hand / assembly) | Details |
| --- | --- | ---: | --- |
| MuJoCo | Pass / Pass | 5.40 / 5.56 | Absolute spring preload, full-DOF command response and equality parameters match the independent reference. |
| MJWarp | Pass / Pass | 5.39 / 5.53 | Same canonical collision source as MuJoCo. |
| MJX | Pass / Pass | 5.19 / 5.80 | MJX-JAX uses the unchanged canonical source, not a hull variant. Both seed-0 rows completed serially in 345 s total (7.48 GiB peak RSS, 822 MiB GPU). |
| Genesis | Failed / Failed | 5.47 / 5.65 | Affine drift is 42.20 / 41.31 μrad (limit 10 μrad); the hand also fails the preload probe. Both misses match the [native Genesis 1.5 control](../../docs/backends/upstream/repros/genesis-robotiq-equality-drift.md). |
| Newton | Pass / Pass | 5.44 / 5.52 | `SolverMuJoCo` matches an independent MuJoCo 3.12.0 solve at 2 ms. The older 5 ms failures remain in the ledger as history. |
| OvPhysX | Incomplete / Incomplete | 0.44 / 0.50 | Sustained and one-step checks pass; loaded link poses, cooked hulls and per-pair filters are not exposed. |

The G7 gate admits these six rows for each local content digest: four genuine
passes, one upstream failure with a native reference for each failing item,
and one coverage-limited row. Each supplied Isaac assembly USD also passes
the realization check. This does not certify the other release gates or a
future published digest.

The separate B7 closure, symmetry and reset fixtures still pass. Genesis and
Newton apply the authored equality parameters without changing the supplied
USD on disk; PhysX reports the unsupported native parameters as a loss.

The E2 MuJoCo contact settings (`implicitfast`, elliptic cone,
`impratio=10`) are scene-owned: pass `CONTACT_OPTIONS` from `stage_robotiq` as
`PhysicsSpec.backends[backend]["option"]` to reproduce the loaded-grasp fixture.

Set `UNIENV_SIM_E2_STAGED_LIBRARY=/tmp/robotiq-library` and run
`test_robotiq.py --collection-backend=<name>` for closed-chain travel, symmetry,
and the loaded MuJoCo-family grasp. The collection matrix records the measured
routes and coverage limits separately from the standard seed-0 G7 reports.

## Task state and success

Declare a task's inputs with `Task.leaves()`: for example,
`{"elbow": Leaf("arm", "joint_pos", ("elbow",))}`. `evaluate(state)` receives
those keys and returns batched `TaskSignals(reward, terminated, success)`;
it can use the pure XBArray helpers in `tasks.predicates`. To expose the same
state to a policy, give `PrivilegedStateNode` the task and policy requests
combined with `merge_leaves`. Names resolve at build time. Whole leaves come
from the simulator's state snapshot; named subsets use one device gather in
the requested order. Backends without body poses use the core FK fallback.

Declare numeric or pose distributions in `Task.params`. Device values are
available in `Task.parameters` and recorded as `task.params` in the observation;
if present, `goal` is also published as `task.goal`. The initial draw uses the
scene build stream, and resets use the scene reset stream only for selected
rows. `success_hold` requires consecutive successful control steps per row;
reading signals does not advance it, and a reset clears it only for the reset
rows. Success, early termination and episode-step truncation are separate.

### Selecting FR3 hands

Pass the full hand name to `fr3()`. Right-only options are `allegro_right`,
`dex3_right`, `leap_v1_right` and `leap_v2_adv_right`. For `sharpa_wave`,
`shadow_hand`, `tetheria_aero_hand_open`, `wuji2` and `wuji2_3`, append
`_left` or `_right`.
For example, `fr3("sharpa_wave_right")` loads `fr3__sharpa_wave_right`.
The symmetric `fr3("shadow_dexee")` uses `shadow_dexee_pd` rather than
replacing the standalone PID hand. `fr3("leap_v2_adv_right")` loads the
assembly and hand from the gated non-commercial `UniEnvOrg/unienv-sim-assets-nc`
repo. See the [mount audit](../../library/robots/assembled/FR3-mount-audit.md)
for simulation-only placements and hardware-fit limitations.

For `marvin_ccs_696()`, keep using family names such as `"dex3"` or
`"sharpa_wave"`. The helper selects the left and right parts by station;
matched pairs use the gated `0.4.0` or compatible recipes for these two
families, and `0.3.0` or compatible for the Franka Hand.

### Hand drive migration

The hand package defines the drive on every supported seat. The updated
assemblies no longer inject hand gains or damping. Low-level controls are:

| Part | Position command | Drive model |
| --- | --- | --- |
| `franka_hand@0.3.0` | 0–0.04 m per jaw | ±70 N per jaw, 50 mm/s nominal free speed |
| `sharpa_wave_{left,right}@0.2.0` | radians, joint-specific ranges | fixed position gains, joint damping instead of inertia-dependent actuator damping |
| `dex3_{left,right}@0.5.0` | radians, clamped to signed joint limits | position PD, provisional ideal torque caps ±1.498 N·m at the thumb base and ±0.76 N·m elsewhere |

The Franka Hand uses a position servo, not a force-controlled grasp. With
zero targets a centered object thinner than about 7 mm sees less than
70 N per jaw (about 49–50 N for a 5 mm plate). A full-speed closure on a
stiff 40 mm fixture peaked at 104.5 N per jaw during impact; this is not a
rating or a safety limit. The fitted 5 kg slide armature represents drive
inertia, not link mass. A near-hard equality couples the jaws to model
the rigid linkage. Use the `0.2.0` Marvin recipe for legacy gains.

Dex3 `0.5.0` scales passive damping with the torque caps to preserve the
provisional free-closing envelope of `0.4.0`. On the six
non-base axes we measured a peak of 8.7 rad/s during unloaded closure
(URDF limit: 12 rad/s). Lower joint damping led to intermittent unloading
against a stiff block in mounted MJWarp tests at 2 ms.

**Breaking:** `dex3_right@0.1.1` took motor torque, not position. Keep that
exact part for a raw torque policy. To reproduce mounted behaviour, load the
old **assembly** by exact pin, not old parts on a new dynamic seat. For
example, the Marvin sweep recipes were `0.3.0` for Dex3/Wave.
Their gains were not hardware calibrations. Regenerate drive
descriptors and requalify grasp banks before migrating.

### FR3 × right Allegro from the audited Menagerie pin

The `fr3__allegro_right` recipe uses the right Wonik Allegro. Stage the packages from
an existing Menagerie Git object store that contains
`98a70c569c4c1b6da467a20012f766ee1f8dc521` and its `franka_fr3` and
`wonik_allegro` blobs. The staging command does not fetch or publish:

```sh
python -m unienv_sim_collection.stage_allegro /path/to/mujoco_menagerie /tmp/allegro-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/allegro-library
```

Use `Embodiment.from_assembled("local://robots/assembled/fr3__allegro_right@0.1.0")`.
The part packages carry the original Apache-2.0 (FR3) and BSD-2-Clause (Allegro)
licences, attribution and hashes for the exact staged resource closures. The
assembled recipe preserves the legacy flange/palm transform and thumb home,
maps the twelve contact pads, and sets the legacy `Kp=3`, `Kd=0.1` on the
sixteen hand joints. No legacy mesh bytes are used in these packages.

Run `test_allegro.py --collection-backend=<name>` with
`UNIENV_SIM_E3_ALLEGRO_LIBRARY` pointing to the staged library, or set
`UNIENV_SIM_E3_MENAGERIE` to stage from the local Git objects inside the test.
The collection matrix records the native FK against two legacy goldens;
separate G7 rows in `allegro-parity.json` preserve the raw audit statuses and
explicit coverage limitations.

### FR3 × right Unitree Dex3-1 (legacy staging)

Stage `fr3__dex3_right` from a staged audited Menagerie FR3 arm package, a local
Unitree `unitree_ros` Git object store containing
`de7f712acbe0b9dde77ca4e1c35183396c2a9b82`, and the local legacy UniEnv checkout:

```sh
python -m unienv_sim_collection.stage_dex3 /tmp/allegro-library /path/to/unitree_ros /path/to/unienv-genesis /tmp/dex3-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/dex3-library
```

Load `Embodiment.from_assembled("local://robots/assembled/fr3__dex3_right@0.1.0")`.
Staging checks every right-hand mesh and the upstream BSD-3-Clause notice
against the pinned Git tree, and preserves the separate Apache-2.0
LICENSE/NOTICE for the audited UniEnv MJCF conversion. The FR3 comes from
Menagerie, not the legacy FR3 cache. The assembly preserves the legacy mount
and palm frame, all three distal pads and the seven position-drive gains. It
does not use the Tianji wrapper. Nothing is fetched or published by staging.

Point `UNIENV_SIM_E3_DEX3_LIBRARY` at the stage to run
`test_dex3.py --collection-backend=<name>` against the legacy FK goldens.

### Reach and object relocation

```python
from unienv_sim import Pose, make_env
from unienv_sim.scene import Fixed
from unienv_sim_collection.tasks import ObjectRelocateTask, ReachTask

# robot is an EmbodimentHandle attached to world. Use one task per environment.
task = ReachTask(world, robot, Fixed(Pose((0.45, 0.0, 0.55))), success_hold=2)
# Or, for a scene containing a rigid object named "block":
# task = ObjectRelocateTask(world, robot, "block", Fixed(Pose((0.5, 0.1, 0.5))))
env = make_env(world, [*robot.nodes(), task])
```

Both tasks accept a world-frame `Region` or pose distribution. For an
embodiment with several end effectors, specify `side=`. Reach records `target`
in `task.params` and uses the named TCP. The default position tolerance is
20 mm; setting `rot_tol` also requires the shortest rotation angle to be below
that tolerance (in radians) and subtracts the angle from the reward. Without
it, the reward is negative position error.

Relocate records `goal` in `task.params` and `task.goal`. It requires the
object root to be within 30 mm of the goal and its linear and angular speeds
to be below `linear_tol=0.02` m/s and `angular_tol=0.1` rad/s. With
`require_release=True` (the default), no EEF pad may be gripping the object.
A pad's net force against that object alone counts as a grasp above
`min_force=0.1` N. Reward is negative position error plus `grasp_bonus=0.05`
while grasping. Goal orientation is recorded but does not affect relocation.
Both tasks evaluate these conditions at the end of each control step.

The B7 fixtures in `tests/test_tabletop_tasks.py` use the FR3 and Franka Hand
sources selected via `UNIENV_SIM_LEGACY_GENESIS_ROBOTS` and a local public
block catalogue. They test the task signals, not controller performance.

### Opening a fixture joint

```python
from unienv_sim.scene import Uniform
from unienv_sim_collection.tasks import OpenArticulatedJointTask

# drawer is an existing named fixture; pull can be an IR frame or link.
task = OpenArticulatedJointTask(world, robot, "drawer", "slide", "pull",
                                initial=Uniform(0.05, 0.2), target=Uniform(0.6, 0.9),
                                success_hold=2)
```

The joint must be a hinge or slide with finite limits. The lower limit is
closed unless `open_direction=-1` selects the upper limit. Omitting `handle`
uses the joint's child link. `task.params` records the sampled `initial` and
`target` fractions; `open_fraction` and `handle_pose` show the current opening
and world-frame handle pose. The task's reset write leaves unselected rows
bit-for-bit unchanged. Other DOFs of selected rows are preserved subject to
backend normalization (MuJoCo may renormalize ball/free-joint quaternions;
observed change was at most one float32 ULP). After each control step, reward
is the current fraction, and success requires reaching `target - tol` for
`success_hold` consecutive steps. Custom C3 distributions must always draw
scalar fractions in `[0, 1]`; only the build draw and declared support are
checked. Keep `initial` below the success band if opening motion is required.

### Shelf, drill board, and sweep tasks

Create these tasks before freezing the scene, passing a `TableHandle` from
`table(...)`. The nominal layout uses the legacy robot-base XY coordinates
in world space; the handle supplies the tabletop height. Use the regular
`make_env(world, [..., task])` lifecycle and choose one task per environment.

- `HammerOnShelfTask(world, support)` adds the hammer and shelf. Success
  requires the hammer to rest upright on the deck.
- `DrillBoardTask(world, support)` generates the board with nine visual
  holes and a solid collider. Its recorded `active_hole_index` selects a
  target; success is tip proximity within 18 mm, not insertion.
- `SweepTrashTask(world, support, brush=..., dustpan=..., paper=[...])` adds
  caller-supplied props. It succeeds when every paper piece is inside the
  upright pan and at rest. Seeded layout jitter is enabled by default.

Use the local staged YCB packages for the first two tasks (default URIs are
`local://objects/ycb/hammer@0.1.0` and `local://objects/ycb/power_drill@0.1.0`).
Mesh bounds require `unienv-sim[mesh]`. Supply Tianji-derived sweep props
only via the gated NC collection; the sweep task ships none. All three
support legacy dense shaping with `reward_type="dense"`; for hammer and
drill pass `robot=` as an attached embodiment (right TCP by default when
present), or select `side=`. The default sparse reward is 1 on success.

Run `tests/test_tianji_tabletop_tasks.py` with the staged YCB root in
`UNIENV_SIM_ASSETS_LOCAL`. The B7 tests script canonical states rather than
run a policy, and use original primitive stand-ins for the NC sweep props.

### FR3 × ALOHA right ViperX gripper

Stage a new local library from the audited FR3 stage above, a Menagerie Git
object store containing the same pin, and the legacy UniEnv Genesis checkout:

```sh
python -m unienv_sim_collection.stage_aloha /tmp/allegro-library /path/to/mujoco_menagerie /path/to/unienv-genesis /tmp/aloha-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/aloha-library
```

Use `Embodiment.from_assembled("local://robots/assembled/fr3__aloha_gripper@0.1.0")`.
Staging the MJX variant needs the core mesh tooling (`numpy`, `scipy` and
`trimesh`). This stages the right gripper only. The six original meshes and
the upstream terms on the derived MJCF are BSD-3-Clause (`LICENSE-Trossen`);
UniEnv's changes and recipe are Apache-2.0 (`LICENSE-UniEnv`, `NOTICE`).
Staging verifies the exact cached mesh blobs and the supplier FR3 manifest.
It does not download or publish anything.

The legacy base and finger collision hulls overlap and bind the slides. The
staged MJCF added base↔finger exclusions (not present upstream at
`98a70c569c4c1b6da467a20012f766ee1f8dc521`); see the `E3_aloha_gripper`
baseline in `docs/backends/data/collection-matrix.json`. Finger-to-finger
and external contacts remain enabled, and both legacy 2000/124 position
drives and their 1:1 coupling remain authored. The action commands 74 mm at −1 and 4 mm at +1 (sum of the
two slide targets); the pads touch before the 4 mm commanded end, so this
is not the measured gap between the pads. MJX selects a `strict=false`
collision-only variant: the two finger meshes use reduced convex hulls to
prevent a pad-to-hull contact from pinning the fingers closed on reopening.
The visible meshes, pad spheres, exclusions, inertia, coupling and gains are
unchanged.

Set `UNIENV_SIM_E3_ALOHA_LIBRARY=/tmp/aloha-library` and run
`test_aloha_gripper.py --collection-backend=<name>` for the B7 acceptance.
The collection matrix records baseline and corrected loaded evidence.
OvPhysX passes the FK and finger sweep, and the collider-free palm reads back the
[shared Isaac inertial floor](../../docs/backends/isaac-lab.md#massless-fixed-links-in-physx).
Cooked collision readback remains a separate G7 coverage gap.

### FR3 × right LEAP Hand v1

Stage into a new local library from the audited FR3 stage, a local Menagerie
Git object store containing `98a70c569c4c1b6da467a20012f766ee1f8dc521`, and the
legacy UniEnv Genesis checkout:

```sh
python -m unienv_sim_collection.stage_leap_v1 /tmp/allegro-library /path/to/mujoco_menagerie /path/to/unienv-genesis /tmp/leap-v1-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/leap-v1-library
```

Use `Embodiment.from_assembled("local://robots/assembled/fr3__leap_v1_right@0.1.0")`.
The ten mesh files are verbatim MIT-licensed Menagerie bytes (`LICENSE-Agarwal`),
with pinned external references and per-file hashes. The authored MJCF supplies
materials for the OBJs whose `mtllib` files are absent at the pin. UniEnv's
adaptation and recipe are Apache-2.0 (`LICENSE-UniEnv`, `NOTICE`). The command
does not download or publish. This package does not use the LEAP Hand v2.

The local staging command above reproduces the legacy mount fixture. The
release recipe pins FR3 `0.1.1` and LEAP v1 `0.1.1`, preserving the stock
simulated dorsal-lid mount from the [FR3 mount audit](../../library/robots/assembled/FR3-mount-audit.md).
LEAP `0.1.1` changes only package metadata:
its canonical MJCF, meshes and other backend routes are unchanged from `0.1.0`.

Both recipes retain the palm TCP, four distal pads, zero hand home and 16
independent position drives with legacy controller gains 3/0.1.
Set `UNIENV_SIM_E3_LEAP_V1_LIBRARY=/tmp/leap-v1-library` and run
`test_leap_v1.py --collection-backend=<name>` for the B7 FK/home/pads/gains
acceptance. The matrix reports standard G7 separately from supplementary
contact-free measurements. Seed-0 rows affected by
[self-contact in the probe configuration](../../docs/guides/running-conformance.md#probe-configurations-in-self-contact)
are incomplete, not passes. The loaded Isaac palm is checked against the
[shared massless-link floor](../../docs/backends/isaac-lab.md#massless-fixed-links-in-physx).

### FR3 × Wuji Hand 2.2 and 2.3

Use the full sided name, e.g. `fr3("wuji2_glove_left")` for Hand 2.2 or
`fr3("wuji2_3_cover_right")` for Hand 2.3. Each row has both `_left` and
`_right` parts and matching FR3 assemblies. The [vendor variants](https://github.com/wuji-technology/wuji-description/tree/21af8a041ede95e8e8c9993db85a2dd7c4646e72/hand2)
are physical models, not colour presets. Masses include the mount.

| Appearance | Hand 2.2 stem | Mass (g) | Hand 2.3 stem | Mass (g) |
| --- | --- | ---: | --- | ---: |
| Bare: silver fingers, black palm | `wuji2` | 692.3284 | `wuji2_3` | 687.4 |
| Cover: black covers over silver hardware | `wuji2_cover` | 788.1284 | `wuji2_3_cover` | 783.2 |
| Glove: black hardware | `wuji2_glove` | 788.1284 | `wuji2_3_glove` | 783.2 |

Both generations have 20 controls with the same joint limits, five contact
pads and an IMU frame, without vendor telemetry. Cover and Glove add 21
bodies. Hand 2.3 has a revised wrist, palm-side mount and distal meshes.
Its four radial slots still fit the same FR3 flange at the same clocking;
the TCP follows the palm. The fingertip and IMU sites move. The contact
patch radii increase from 6.51 to 7.74 mm (fingers) and 8.22 to 9.21 mm
(thumb). Cover and Glove have graphite nail caps on 2.3; the 2.2 Glove
has silver caps.

The 2.2 update takes the v2026.12.21 masses, inertias and armatures but
retains the firmer Bare tool-hold drives and torque limits. All 2.3 hands
use the vendor drives, as do the 2.2 Cover and Glove. For example, Bare
thumb CMC flexion has kp/kv 2/0.05 on 2.2 versus 0.408/0.0209 on 2.3.
Check tracking and grip before transferring a policy. In a fixed-wrist
MuJoCo test (2 ms step), both Bare hands held a 300 g, Ø50 mm cylinder
for 2 s with fingers down. With gravity along the cylinder axis, 2.3 Bare
lost it after about 0.5 s on both sides. The firmer 2.2 Bare held it for
2 s but slipped about 46 mm. This is one grasp, not a payload rating.

#### Fabric appearance on Hand 2.2

Two visual variants use the padded 2.2 Glove hand at 0.3.0, including its
788.1284 g mass, joint drives and contact shapes. Neither models fabric mass
or contact. Both have left and right parts and FR3 assemblies at 0.1.0.

* For **large-scale training**, use `fr3("wuji2_fabric_right")` or
  `fr3("wuji2_fabric_left")`. A knit material covers the rigid hand without
  adding a glove mesh. Gaps between links remain visible.
* For **images**, use `fr3("wuji2_fabric_glove_right")` or
  `fr3("wuji2_fabric_glove_left")`. Rigid overlapping pieces form the glove
  over a knit underlayer. Seams show when bent, especially at the thumb and
  knuckles. In thumb opposition the palm and thumb can differ from the
  contact shape by up to 13 mm.

The [intake notes](../../library/robots/parts/eefs/wuji2-fabric.md) cover
SuperDex attribution, reproducible geometry and texture costs.

#### Legacy local Bare staging

Stage both bare 2.2 hands and the right-hand FR3 assembly into a new local
library. Use an existing audited FR3 stage, a local Wuji vendor Git object
store containing `4feaeb69bac8e06325b090abfbb3d784a5a9194a`, and the legacy
UniEnv Genesis checkout:

```sh
python -m unienv_sim_collection.stage_wuji2 /tmp/allegro-library /path/to/wuji-description /path/to/unienv-genesis /tmp/wuji2-library
export UNIENV_SIM_ASSETS_LOCAL=/tmp/wuji2-library
```

Use `fr3("wuji2_right")`, or load the exact local stage with
`Embodiment.from_assembled("local://robots/assembled/fr3__wuji2_right@0.1.0")`.
`fr3__wuji2_right` uses `robots/parts/eefs/wuji2_right`; side-specific assemblies
can use `wuji2_left` and `wuji2_right`, both exposing `mount` (wrist mount)
and `tcp` (the physical palm frame), with identity attachment offsets.
The white vendor `l_mount`/`r_mount` is the actual mounting link, with an
active collider using its pinned STL. Its 69 g mass and inertia come from the
matching `inertial` element in the pinned vendor MJCF, not a mesh density fit.
The legacy TCP bases are mirrored: relative to the wrist mount, the right TCP
is rotated 180° about z from the left. The joint and pad names agree. The home,
20 legacy controller gains and the vendor position/effort limits are authored
in the staged MJCFs. Visuals use metallic–roughness PBR for satin aluminium,
matte black and white plastics, and elastomer sensor pads. Scalar finishes
and their provenance are recorded in the part metadata; there are no textures
or collision changes in this material pass.

The 54 mesh paths point to verbatim MIT-licensed 2.2 STL bytes (`LICENSE-Wuji`),
with pinned external references and per-file hashes. UniEnv's adaptations
and recipe are Apache-2.0 (`LICENSE-UniEnv`, `NOTICE`). The stage does not
use first-generation Wuji data, cover/glove assets or folded derivatives.
It does not download or publish anything.

Set `UNIENV_SIM_E3_WUJI2_LIBRARY=/tmp/wuji2-library` and run
`test_wuji2.py --collection-backend=<name>` for B7 legacy FK, home, pad,
mount, gains and limit acceptance. The collection matrix records the right
FR3 assembly and the bare left hand. `wuji2-parity.json` records standard
seed-0 loaded parity for all three packages. MJX-JAX passes native FK
acceptance. Both bare hands passed loaded parity; the left needed the longer
3600 s deadline for compile-heavy MJX audits. The assembly hit the standard
900 s deadline, and its retry was stopped before the 24 GB RSS ceiling.
Both raw attempts are recorded under `gave_up`; no collision variant is
shipped for compilation time alone.

## Grasp candidates and ranked reset rows

Install the `grasps` extra for the host geometry provider. `GeometryGraspProvider` generates
object-local antipodal grasps from the canonical collision geometry, using the catalogue's
`graspable` flag, authored box, and standing orientation when supplied. `GraspCache` keys
immutable candidates by asset content, scale, gripper profile and provider configuration.
It bounds the host LRU and keeps a separate content-addressed disk tier. Warm hits skip
asset loading and hashing while the identity is resident; the build's catalogue-selector
memo holds up to 256 entries. Re-resolve an edited local package: a preloaded package
`Asset` retains the digest it was loaded with.

Prepare a `GraspTable` once at build time with `cache.table(assets, xp=xp, device=device)`.
At reset, call `rank_grasps(xp, table, asset_idx, object_pose, tcp_pose, k=...)` on the packed
rows. It returns ordered object-local candidate indices (`-1` for empty or unavailable ranks).
`world_grasps` projects candidates at the object's current pose; `ReachScorer` adds bounded
batched IK from the recorded base pose and joint positions. Ranking does not call the simulator,
regenerate candidates, or transfer values to the host.

### Grasp and pick-place reference graphs

Use `grasp(object_pose_path, table, gripper=profile, pad_force=pad_force_path, …)`
for a standalone grasp, or `pick_place(…, goal=Obs(goal_path), grasp_options={…})`
for lift, transfer, lower, release and retreat. Bind each graph with `RefPolicy.from_env`
and an `ActionMap` for the EEF and normalized gripper actions. With
`ObjectRelocateTask(..., observe_contact=True)`, `('task', 'pad_force')` gives the
forces on the pads **from the target object**, and `('task', 'goal')` gives the
sampled world pose. Use the task's `info['success']` to measure placement; the
policy's `status()['success']` only reports that the graph finished.

Reset ranks only selected rows, including when `Env.reset(mask=...)` returns
packed observations. Provide `asset_choice` for a table indexing an object slot,
and optionally `reach=ReachScorer.from_embodiment(...)` and `joint_pos` when
ranking should reject poses outside the arm's reach. Pregrasp, approach and close
from object-local candidates track the object's live pose. On a failed grasp
check, the default advances the saved rank on device. Use `retry_home=True`
(in `grasp_options` for `pick_place`) to reopen, retreat upward by the
pregrasp distance, and unwind the arm to its authored home joints before the
next ranked pregrasp. Bind the arm with `robot.nodes(..., home_joint_speed=…)`
and expose the named, canonical `joint_pos` observation. The recovery phase
waits for the measured arm joints to reach home, not just the TCP pose. The
nominal path does not visit the waypoint; the retry adds no IK ranking or host
synchronization. `rerank_on_retry=True`
can reconsider the pose while excluding attempted candidates; its eager `any()`
gate synchronizes on **every** CUDA control step when enabled, even without a
retry. `visualize_action` additionally draws the selected grasp's axes on the
explicit debug overlay.

### Opening and sweeping reference policies

`open_joint(joint, world_axis, handle_grasps, gripper=…, pad_force=…)` builds
an observation-driven graph for `OpenArticulatedJointTask`. The axis is the
fixture's positive joint direction in world coordinates. Set `open_direction`
to the same sign as the task. The graph grasps at the task's handle pose and
pulls the measured remaining distance; it refuses a hinge rather than using
an invalid straight approximation. Bind it with `RefPolicy.from_env`.

`sweep(env, …)` binds two parallel-jaw reference graphs under nested `left`
and `right` action groups. Supply each arm's `ObsMap` and `ActionMap`, a P2
grasp table in each tool's frame, partner-specific pad forces, and measured
world poses for the brush, pan and paper (plus the paper's twists). The right
arm grips and tilts the pan; the left grips the brush and plans per-row
waypoints from the measured lip and pieces still outside it. It raises the
brush after each stroke, checks that the paper is inside and at rest, and
tries again up to `max_strokes`. Pass caller-supplied prop refs to
`SweepTrashTask`; policy construction never loads props or accesses a
simulator. These policies do not supply a multi-finger hand synergy.

Run the contact-driven B7 tests with
`pytest tests/test_fixture_policies.py --collection-backend=<name>` from this
package (MuJoCo by default). The drawer uses the staged E2 FR3 × Robotiq
0.1.0 package (`UNIENV_SIM_E2_STAGED_LIBRARY`); the sweep uses two copies of
the staged public FR3 and Franka Hand 0.1.0 parts (`UNIENV_SIM_ASSETS_LOCAL`)
and original test-only primitives. A no-op must fail, and the task's
`info['success']` and policy completion must both pass. `P4_drawer` and
`P4_sweep` in the [collection matrix](../../docs/backends/data/collection-matrix.json)
record the per-backend results and tuning on those pinned fixtures, not
release verification for a newer robot package.


For the FR3 acceptance fixture, set `UNIENV_SIM_LEGACY_GENESIS_ROBOTS` for
Franka Hand and stage the public Menagerie FR3 × Robotiq as above for
`UNIENV_SIM_E2_STAGED_LIBRARY`. Run
`tests/test_pick_place.py --collection-backend=<name>`. The
[collection matrix](../../docs/backends/data/collection-matrix.json) reports
nominal placement and both induced misses separately, with the same physical
recovery gate for seeds 0 and 1 on every backend. Measurements on the
retired local Robotiq are historical evidence, not results for the public asset.

## Runnable examples and action replay

See [the recording examples](examples/README.md) for cluttered-table lifting,
pick and place, opening a drawer in a room, and tracking rigid keypoints. Each
can make a local episode and verify its deterministic reset, masked reset,
action replay and no-op control. Asset licences are carried in the recording.

## Rigid keypoint tracking

Install `unienv-sim-collection[keypoints]`. Route `depth` and `seg_link` on a
camera for pixel proposals. Include the tracker in `make_env`, then seed or
inspect it after the environment is built:

```python
from unienv_sim import make_env
from unienv_sim_collection.sensors.keypoints import KeypointBindings, KeypointTrackerNode

tracks = KeypointTrackerNode(world, "tracks", "wrist", max_points=64,
                             entities=("target", "object_slot"), visibility="none")
with make_env(world, [tracks], render_mode=None) as env:
    _, obs, _ = env.reset()                    # one depth + seg_link draw
    obs, *_ = env.step(None)                   # no camera scheduling or reads
    tracks.propose(points=~obs["valid"])        # refill just the invalid slots
    snapshot = tracks.bindings.to_dict()       # JSON-compatible names + anchors
    tracks.load_bindings(KeypointBindings.from_dict(snapshot))
```

All modes return `points_world` (N × P × 3 metres), `link_ids` (N × P int32)
and `valid` (N × P bool) from device-resident rigid poses. Valid means bound to
an active entity or slot choice, **not** visible. Inactive points keep their ID
and anchor but return zero XYZ. `tracks.catalog.keys[id]` gives the canonical
`entity/link` or `slot:choice/link` name. ID 0 (empty name) means unbound.
IDs follow scene and canonical link order within the selected entities, including
links without visuals and all slot choices. They are not segmentation IDs.

- `seed="camera"` (default) proposes once on build and once per subsequent reset
  for reset rows. Call `propose(mask=None, points=None, proposer=None)` to redraw
  mid-episode. Each selected row has its own sampler stream.
- `seed="anchors"` restores the last **explicit** `set_anchors` values for reset
  rows, initially all unbound. Neither `propose` nor `load_bindings` changes
  this template. For unseen surfaces, use `camera=None, seed="anchors"` without
  any scene cameras or renderer, then e.g.
  `tracks.set_anchors("target/base", [0., 0., .01])`. Links (names or IDs) and
  link-local XYZ broadcast to (N,P) and (N,P,3). Use ID 0 to clear a point.
- `seed="none"` clears reset rows. All three manual seeding methods accept
  `mask=` (N bool) and `points=` (N × P bool); only their intersection changes.
  `tracks.bindings` is an independent snapshot; loading remaps IDs by name.
- `visibility="seg_depth"` (default) also returns `points_2d` (N × P × 2 xy)
  and `visibility` (N × P bool), checking both link and depth each step.
  `"depth"` needs only optical depth after proposal and uses the legacy test:
  round xy to nearest pixel (ties to even), check bounds, require both z values
  positive and `abs(rendered_z - projected_z) < depth_tolerance` (default .02 m).
  `"none"` (implicit without a camera) omits both fields and does not request
  frames on steps. Fixed and link-mounted cameras support reset-sampled offsets;
  do not edit offsets mid-episode. Runtime-controlled cameras are refused.

Custom proposers receive `(depth, seg_link, eligible, uniform, *, max_points,
backend)` for packed rows and may additionally accept `context=`. Use
`context.seg_lookup[seg_link]` for catalogue IDs, `context.catalog.keys` for
names, `context.intrinsics`, `context.env_ids` and the optional packed point
mask `context.points`. Return flattened pixel indices (rows × P, -1 for unused).
The default samples uniformly without replacement.

### Deferred visibility

See [keypoint_replay.py](examples/keypoint_replay.py) for a runnable MuJoCo L0
recording with a binding change and fresh depth rendered by `EpisodeRenderer`.
Save a snapshot per frame or whenever bindings change. During replay, use
`LinkCatalog.from_world(replay.world, entities)` and restore the applicable
`b = KeypointBindings.from_dict(snapshot, catalog)` for the replay batch.
After `frame = replay.seek(index)`, call
`xyz, valid = update_keypoints(b, *catalog.pose_table(world, world.state()))`
where `world = replay.world`. Alternatively, supply saved XYZ and validity
directly; projection needs neither an episode nor a live renderer:

```python
from unienv_sim_collection.sensors.keypoints import project_keypoints

xy, visible = project_keypoints(xyz, camera_pose, camera.intrinsics, valid=valid,
                                 depth=depth, near=camera.near, far=camera.far,
                                 tolerance=.02, mode="depth")
```

Use OpenCV axes (+x right, +y down, +z forward), optical z in metres (N,H,W),
and (N,7) **world-from-camera** xyz/wxyz poses. For mounted cameras use
`world.render_pipeline.camera_world_poses(camera, world.env_ids(None))`, not
the mount-local offset. For `mode="seg_depth"` also supply `link_ids=b.link`,
`seg_link` and `seg_lookup=catalog.seg_lookup(world.render_pipeline.segmentation_labels(camera.name, "link"))`.
That mode keeps the original near/far clipping, half-up rounding and inclusive
tolerance. `valid=` is required in every mode.

## Tianji Marvin CCS 696 dual arm (NC)

`marvin_ccs_696_dual` combines both arms on their metal base mount. Its origin is
the mounting datum, not the floor: the base extends 15 mm below it. The frame
audit reports this as an authored deviation for both the bare and hand-equipped
Marvin. The recipe exports `flange_left` and
`flange_right` and preserves the legacy shoulder placements, home angles
and position gains. The illustrative `marvin_ccs_696_stand` is a separate mount;
its top is at its origin and its feet are 0.87 m below it.

```python
from unienv_sim_collection.embodiments import assemble, marvin_ccs_696

from unienv_sim import ObjectSpec

bare = marvin_ccs_696(left=None, right=None)
# Optional: add the stand at the same mounting pose as the fixed-base robot.
world.scene.add_object(ObjectSpec("marvin_ccs_696_stand",
    "local://robots/parts/mounts/marvin_ccs_696_stand@0.1.0", fixed=True))
# The right flange remains independently controllable with no tool attached.
with_gripper = marvin_ccs_696(left="aloha_gripper", right=None)
# Expert placement: eef_poses are relative to the corresponding body flanges.
custom = assemble(bare.asset, {"left": with_gripper.asset.composition.parts["eef_left"]})
```

The standard pairings keep the aluminium flanges and expose Cartesian-control
frames `left_tcp` / `left_palm` and `right_tcp` / `right_palm`. The generic part
TCP is still available as `left_g_tcp` / `right_g_tcp`. The frozen standard
recipes pin the exact dual body and hand versions.

**Wuji 2.2:** the gated `robots/assembled/marvin_ccs_696_dual__wuji2@0.5.0`
recipe mounts the bare `wuji2_left` and `wuji2_right` 0.4.0 parts directly
on the aluminium flanges, with both palms down at zero arm joint angles.
Compared with 0.1.1, the left tool rotates −90° and the right +90° about
Link7 +Y. The mounting position stays at (0, −95, 0) mm in Link7; revisit
absolute TCP orientation targets and recorded joint trajectories. One-sided
and mixed-hand assemblies use the same clocking.

**Dex3, Sharpa Wave and Shadow Hand:** the 0.2.0 Marvin recipes likewise
put both palms down. The complete mounts rotate −45° left / +45° right
about Link7 +Y from the previous 0.1.x recipes, including the off-axis
Sharpa origin. Their meshes do not model matching flange holes; these are
simulation poses, not verified mechanical interfaces. The Franka gripper
keeps its 0.1.1 clocking: a 45° turn would misalign its two bolt holes.

```python
from unienv_sim_collection.embodiments import marvin_ccs_696

franka = marvin_ccs_696("franka_hand", "franka_hand", name="tianji")
wave = marvin_ccs_696("sharpa_wave", "sharpa_wave", name="tianji")
dex3 = marvin_ccs_696("dex3", "dex3", name="tianji")
wuji2 = marvin_ccs_696("wuji2", "wuji2", name="tianji")
shadow = marvin_ccs_696("shadow_hand", "shadow_hand", name="tianji")
one_tool = marvin_ccs_696(left=None, right="dex3", name="tianji")

# Before world.build():
handle = franka.attach(world)
nodes = handle.nodes(action="eef_abs")
```

`left=None` or `right=None` leaves a bare flange on the same two-arm body;
it does not remove the arm. The action nodes are `tianji_left_arm` and
`tianji_right_arm` (7 joints each, or Cartesian commands at the TCPs). The
Franka `tianji_{left,right}_gripper` nodes accept one command, −1 fully open and
+1 fully closed, and preserve the finger equality. The other
`tianji_{left,right}_hand` nodes accept joint-position targets in the order
listed by `rig.eefs[side].hand.joints`: 22 Wave, 7 Dex3-1, 20 Wuji 2.2 and 18
Shadow, in radians. The Shadow command list excludes each finger's coupled
DIP follower. `rate_cap=True` enables the 0.2 rad/s arm target rate limit;
it does not reproduce UCMA’s legacy per-step minimum correction. This is the
full five-finger E3M5 with the palm mounted on the
Marvin, not a Shadow forearm, a movable Shadow wrist or the custom Shadow-4F.

To stage the NC assets locally, use the simulator's `mesh` extra and pass
the audited legacy robot assets root:

```sh
python -m unienv_sim_collection.stage_marvin_ccs_696 /tmp/marvin-ccs-696-library \
  --legacy "$UNIENV_SIM_LEGACY_GENESIS_ROBOTS"
```

Set `UNIENV_SIM_ASSETS_LOCAL=/tmp/marvin-ccs-696-library` and `HF_HUB_OFFLINE=1` to
resolve the staged packages through `marvin_ccs_696`. The stage checks each file in
the enumerated source closure against SHA-256 before using it. It does not recurse through
arbitrary vendor directories or upload anything. Tianji Marvin CCS 696 uses
`LicenseRef-Tianji-Marvin` and is intended for the gated non-commercial
collection; public-only resolution refuses it. This legacy intake helper is for the body and stand; it does not stage the
new pin-based hand recipes, or the optional legacy textured Sharpa variant. The Genesis-only base
physics source uses the authored single convex collider rather than the
static mesh cooker's decomposition; its render source stays unchanged.

B7: set `UNIENV_SIM_MARVIN_CCS_696_LIBRARY` to the staged library, with the audited
`robots/parts/eefs/aloha_gripper@0.1.0` available locally for the nested
station fixture, and run `tests/test_marvin_ccs_696.py --collection-backend=<name>`.
