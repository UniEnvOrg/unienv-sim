# Room layouts (S5)

`layouts/drawer_room@0.1.0` is the public pilot recipe. It pins the original UniEnv
three-wall room shell and [`fixtures/ours/simple_drawer_1@0.1.0`](../fixtures/ours/simple_drawer_1/package.toml)
by digest. Both declare +Z up, +X front and a base datum. The new drawer package
ID leaves the MJCF, placement, open fraction, link and joint names unchanged.
The layout contains no third-party asset bytes.

The legacy [`replicacad_apt_0`](replicacad_apt_0/layout.json) room and its
pinned parts are non-commercial only; see the [ReplicaCAD inventory and
license audit](../scenes/replicacad/README.md).

## Room recipe version 2

The public examples use three seeds (suffixes `_0`, `_1`, `_2`). Choose
[bedroom](bedroom_0/layout.json) and [dining](dining_0/layout.json) at
`0.3.0` or [kitchen](kitchen_0/layout.json), [living room](living_room_0/layout.json)
and [office](office_0/layout.json) at `0.5.0`. Pass e.g. `"layouts/kitchen_0@0.5.0"` to
`build_room` before reload. Each recipe pins furniture, objects, materials and
sky by digest, and contains the shell dimensions, physical lighting and settled
poses. Loading needs neither the [generator](../../packages/unienv-sim-procgen)
nor a settling step. All third-party content stays in its original package.
All five programs use inward-swinging doors with explicit joint positions.
These samples use the optional v2 wall and offset fields for doors and windows.
The kitchens show U, L and galley runs respectively; the living rooms have a
TV stand opposite the sofa. Older clients with fixed south/east openings can
still use bedroom and dining `0.1.0` or kitchen, living room and office `0.3.0`
by exact version.

These versions add a ceiling fixture and two wall sconces per room. The
carton on the dining-room sideboard, the kitchen kettle and the sliding
case on the office desk are free objects with passive joints. Read their
joint positions alongside the root pose in the object's world state.

### Backend notes for these versions

- **Isaac Lab / Newton, support contacts:** at the default 5 ms step,
  `bedroom_1` and `bedroom_2` reached 3.88 and 3.47 mm of book overlap at
  N=16. In `office_0` and `office_2`, peak contact depths reached 6.40 and
  10.63 mm and paper drift reached 5.20 and 9.58 mm. All four passed at
  N=1 and N=16 with the opt-in [2.5 ms physics step](../../docs/backends/isaac-lab.md#newton-timestep-limitation-for-small-props),
  at about twice the cost per simulated second.
- **Isaac Lab / Newton, kettle switch:** in all three `0.5.0` kitchens the loose kettle stays
  on the counter, but its power switch can oscillate beyond the 0.05 rad
  hold limit. A shorter step is not a reliable fix. Peak-to-peak excursions
  over one second (rad, N=1 / N=16):

  | Kitchen | 5 ms (default) | 2.5 ms | 1.25 ms |
  |---|---|---|---|
  | `kitchen_0` | 0.059 / 0.089 | 0.061 / 0.136 | 0.060 / 0.123 |
  | `kitchen_1` | 0.063 / 0.106 | 0.041 / 0.127 | 0.062 / 0.087 |
  | `kitchen_2` | 0.048 / 0.103 | 0.059 / 0.090 | 0.027 / 0.052 |

- **MJX (JAX):** compared with the `0.4.2` kitchens, the failure modes for
  seeds 0 and 1 switched. `kitchen_0` and `kitchen_2` now raise
  `physics.mjx.model.unsupported` (mesh cooker: no edge face normals).
  `kitchen_1` built in 73 / 112 s on CUDA (N=1 / N=16), but neither run
  completed the first step within a 360 s process budget. See the
  [room-scale limitations](../../docs/backends/mjx.md#mjx-at-room-scale).

## Room recipe version 1

A layout ships only `layout.json`, generated `manifest.json` and `package.json`,
and root-level licence or notice files listed in `attribution.notices`. Notices
are inert UTF-8 text (at most 64 KiB per file) and may use Markdown, but their
first non-whitespace character cannot be `<`. The room builder reads only
`layout.json` from the resolved layout; it loads geometry and physics only
from the referenced shell and fixture packages. Additional
payloads and external files are not allowed. Layout metadata has a closed
schema, and local resolution takes the staged `tree`, not the authoring directory
or staging envelope. The JSON `version` is the recipe schema (`1`), separate
from the package's SemVer. See the
[pilot recipe](drawer_room/layout.json) for a complete example.

| Field | Meaning |
|---|---|
| `shell` | One placement, with a `scene` package `ref`; entity name is `shell`. |
| `fixtures` | Named placements of `fixture` packages, with fixed bases. |
| Placement `pose` | Room-local `position` in metres and unit WXYZ `quat` (identity when omitted). |
| Placement `yaw` | Optional heading in radians. It rotates the local orientation about room +Z, without rotating the position. |
| Fixture `initial_open` | Named bounded scalar joints mapped to fractions in `[0, 1]`. `0` is the lower stop, `1` is the upper stop. |
| `receptacles` | Named oriented boxes (`entity`, optional `link`, optional `pose`, `size` in metres). A pose is relative to the indicated canonical link or the entity root. |

`stage` resolves the selectors to exact package and content digests. Those refs
are embedded in the staged recipe and carried in the `parts` lock, so a layout
cannot omit a dependency or publish before (or separately from) its parts.
The licence tier accounts for the referenced packages. `verify` checks the
recipe and referenced fixtures but skips G7 for layouts, which have no native
physics source. The shell and drawer still require their own G7 evidence for
publication.

## Build a room

Once the layout and its parts are available to the asset resolver:

```python
import numpy as np
from unienv_sim import Pose, SceneSpec, make_env, make_world
from unienv_sim_collection.scenes.rooms import build_room

world = make_world(SceneSpec(0.02), physics="mujoco", num_envs=3)
room = build_room(world, "layouts/drawer_room@0.1.0", offset=Pose())
with make_env(world, [], render_mode=None) as env:
    env.reset()
    tray = room.receptacle_pose("drawer_tray")  # (3, 7) on the world device
    env.reset(mask=np.array([False, True, False]))  # only row 1 changes
```

Build before freezing the scene. The offset applies to the whole room.
Receptacle world poses track the cached canonical link mapping and current
articulation. The drawer resets to 36% open (`q = 0.09 m`), with zero joint
velocity. The builder does not step or install a separate reset hook.

## Local staging and legacy bake

```sh
unienv-sim-assets stage --out "$WORK/staged" --target "dir://$WORK/empty" \
  layouts/drawer_room scenes/room_shell fixtures/ours/simple_drawer_1
unienv-sim-assets verify "$WORK/staged" --backends none --frame-sheets \
  --target "dir://$WORK/empty"
python -m pytest -q packages/unienv-sim-collection/tests/test_rooms.py
```

The acceptance test installs the exact staged pilot in an isolated offline
cache. It needs no Hub access. `--collection-backend` chooses a B7 runtime;
keep different GPU backends in separate processes.

`python tools/scripts/bake_room_layouts.py LEGACY.json MAP.json NEW/layout.json`
converts the old runtime's baked `shell_id`, `furniture`, poses, radians and
initial open fractions into the versioned layout. `MAP.json` maps legacy IDs
explicitly to package refs, optionally supplying standing quaternions:

```json
{"shells": {"procedural": "scenes/room_shell@0.1.0"},
 "fixtures": {"procedural/drawer": "fixtures/ours/simple_drawer_1@0.1.0"}}
```

Use `--receptacles` to provide an authored receptacle table. The tool does not
infer a shell from old dimensions or bundle legacy assets. ReplicaCAD remains
non-commercial; RoboCasa still needs dependency-closure verification. Neither
is part of this pilot.

## B7 acceptance

The original staged layout passed masked reset and link-receptacle checks at
**1, 2 and 3 environments on all seven backends**. The test first writes
non-reset joint positions and velocities, then verifies restoration of the
initial fraction on the selected row and exact preservation of other rows.
The drawer rename leaves the mechanical inputs unchanged. The
repinned pilot was rerun at 1, 2 and 3 environments on MuJoCo CPU.

One fresh process per cell on Linux x86-64 with MuJoCo on CPU and the other
backends on one Blackwell GPU. All triples are in **1 / 2 / 3** environment
order. Build time includes resolver reads, scene construction and runtime
startup; compilation and warm caches differ between trials. Memory is the
sampled peak of the test process tree, not incremental memory per environment.

| Backend | Build (s) | Peak host RSS (GB) | Peak GPU (GB) |
|---|---:|---:|---:|
| MuJoCo | 0.208 / 0.217 / 0.211 | 0.108 / 0.112 / 0.109 | 0 / 0 / 0 |
| MJWarp | 41.758 / 4.898 / 5.139 | 2.083 / 1.609 / 1.609 | 0.751 / 0.751 / 0.751 |
| MJX | 5.615 / 6.352 / 6.341 | 1.729 / 1.718 / 1.663 | 1.023 / 0.954 / 0.954 |
| Genesis | 76.316 / 99.576 / 14.340 | 2.342 / 2.539 / 1.968 | 2.011 / 2.011 / 2.011 |
| Isaac Lab | 21.435 / 14.751 / 14.547 | 8.624 / 8.643 / 8.719 | 5.918 / 5.824 / 5.992 |
| Isaac Lab–Newton | 14.555 / 8.251 / 7.137 | 1.981 / 1.848 / 1.826 | 0.744 / 0.744 / 0.744 |
| OVPhysX | 12.322 / 7.244 / 6.611 | 3.027 / 2.756 / 2.852 | 2.909 / 2.909 / 2.909 |
