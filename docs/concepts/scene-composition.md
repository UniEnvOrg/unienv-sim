# Scene composition

`make_world` opens a private copy of a base `SceneSpec`. While it is open, nodes can contribute parts of a task: preload an object, install a wrist camera or sensor, replace the light rig, or change physics settings. Construct the nodes before calling `make_env`.

```python
--8<-- "examples/scene_composition.py"
```

Output:

```text
camera: (1, 12, 16, 3)
owner: task_camera
```

`world.scene.add(spec, owner=self)` accepts any named scene element. There are also typed methods, such as `add_object`, `add_camera`, and `add_native_element`. The namespace is shared across element types. Adding the same name twice is an error even if both specs are identical: the error names both owners. Use `remove(name, owner=self)` or `replace(spec, owner=self)` to change that name deliberately. Use `set_lighting` and `set_physics` to replace the corresponding settings. `owner` can also be a string; everything in the input `SceneSpec` defaults to `"base"`.

## Freeze and build

`make_env`, the first `world.reload()`, or an explicit `world.freeze_scene()` freezes the scene. Freeze checks the completed scene against backend capabilities, camera routing, option and override rules, slot modes, and name rules. Explicit freeze does not compile the simulator. `make_env` also builds the simulator and the node spaces before it returns. Accessing scene-derived spaces while the scene is still open raises an error rather than returning an incomplete schema.

A frozen world can't accept structural edits, including across reloads. To change structure again, make a new world using `world.scene.snapshot()` as a base. Use the methods to edit a scene: spec values read through `world.scene` are detached snapshots, not live references. The same rules apply to MJX: the composer freezes the scene before the adapter compiles the MjSpec and constructs its functional world. The pure initial state and later JIT-compiled steps use that complete topology.

## Recorded provenance

`world.scene.to_dict()` serializes the completed `SceneSpec`, including its `owners` mapping. The entries `_lighting` and `_physics` identify the settings' owners. `slot/choice` entries inherit the containing slot's owner. This is the scene to record; the base `SceneSpec` does not have the nodes' contributions. Save the build report with it when recording [native elements](native-elements.md) or [sensor nodes](sensors.md).

## Wipeable stains

Add a stain to an upright, fixed support before `make_env`. This example assumes
`world` already contains a movable object named `sponge` centred on its pad.

```python
from unienv_sim_collection.scenes import StainRecipe, Wiper, stain, table

bench = table(world, "bench")
spot = stain(world, "spot", bench.top, StainRecipe("coffee_ring", (.12, .12), seed=7),
             xy=(.12, 0.), yaw=.35)
wiper = Wiper(world, spot, "sponge", (.08, .05), "bench", min_force=.5)
# Include wiper in the node list passed to make_env.
```

`sample_stain_recipe(rng, kind=None)` samples a `coffee_ring`, `sauce_smear`
or `water_spill`. Use recipe `strength` to scale opacity (0.25–2; try 1.8 for
water on wood, 0.8 on quartz). Sizes round up to 5 mm cells (max 40 cm per
axis). `xy` is the centre in the support frame; `yaw` is in radians. The decal
has no collision shapes. On MuJoCo and standalone MJWarp, `Wiper` registers
union contact forces and clears the projected convex hull of the pad's previous
and current rectangles only when contact with the bench meets `min_force` (N).

For manual edits, `spot.wipe(world, polygon, lanes=...)` accepts convex vertices
in support coordinates, shared or per selected lane. `spot.clear(world, cells)`
takes a boolean grid. `spot.mask(world)` returns `(N, H, W)` uint8 on the world
device (255 present, 0 cleared). Cell `(i, j)` is at `spot.origin` plus
`((j + .5), (i + .5)) * spot.cell_size` rotated by `spot.yaw`. The origin is
the low-X, low-Y grid corner. `spot.removed_fraction(world)` counts only
`spot.stain_cells`, the static alpha footprint. Reset restores selected lanes.

Recordings include `render["spot"]["mask"]` by default even without a camera.
MuJoCo classic GL and split `ovphysx.ovrtx` and `isaaclab-newton.ovrtx` render
these masks; other renderers refuse stains. Wipe edges use deterministic noisy
2.5 mm subcells, not extra recorded state. Water is faint on GL, which lacks the
wet specular response of RTX. Export the original CC0 textures for inspection
with `python -m unienv_sim.scene.stains DIRECTORY` (an existing directory).

## Procedural objects

See [Procedural objects](procedural-objects.md) for generating objects to place on a support.

## Sweep props

The CC0 sweep objects are single rigid bodies with their origin at the support
surface. Add them with `ObjectSpec` at the tabletop height. Each size is a
separate asset, for example `hf://unienv-sim-assets/objects/props/coin_0@0.2.0`.
The index orders variants by nominal size within a family:

| Family under `objects/props/` | `_0` | `_1` | `_2` |
| --- | --- | --- | --- |
| `coin` | Copper, 18 mm | Nickel, 24 mm | Brass, 28 mm |
| `bottle_cap` | Steel crown, 26 mm seat | Blue screw, 28 mm | Green screw, 38 mm |
| `washer` | M8 | M12 | M20 |
| `cracker` | Square, 32 mm | Round, 36 mm | |
| `toy_brick` | Red, 2 × 2 | Yellow, 2 × 4 | |

The other IDs are `nut_0`, `receipt_0`, `crisp_0`, `pen_cap_0`, `eraser_0`
and `sticky_notes_0`. Each package records the visual bounds in `metadata.size_mm`
(X, Y, Z), natural-language descriptions, and collider approximations. For example,
the curled receipt is 0.36 mm thick but has a 1.10 mm collision plate for stability.

Version `0.2.0` matches the procedural table's 4 ms MuJoCo contact time
constant and 0.95–0.99 impedance. This limits impact penetration without
changing the prop's friction. Discrete detection still allows about one
step of travel before contact is resolved: at 0.6 m/s and a 2 ms physics
step, that's 1.2 mm, nearly the thickness of the smallest coin. For fast
impacts on thin debris use **1 ms or shorter physics steps**. For the old
physics use `0.1.0` with `TableRecipe(tuned_contact=False)`.

A rigid 70 × 100 × 25 mm, 20 g pad at 0.10 m/s can ride over `washer_2`
on a top with sliding friction μ = 0.40. In the same 55 mm sweep, the
washer moved with the pad at 0.05 m/s, or with the compliant sponge model
at either speed.

Run `python scripts/measure_sweep_margin.py coin_0 pen_cap_0` for the CPU MuJoCo
tilt checks. They separate sliding on a pad using the prop's own friction from
rolling or tipping on a high-friction pad. A table with a higher friction value
can increase the sliding threshold under MuJoCo's default mixing rule.
