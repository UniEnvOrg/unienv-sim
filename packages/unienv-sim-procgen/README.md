# Offline room generation

Install this package with `[settle]` in a CPU MuJoCo environment with the
matching UniEnv Sim packages. Save an immutable copy of the public dataset's
`index.json`. From a primed asset cache:

```sh
unienv-sim-procgen room kitchen --index index.json --cache ./catalog --seed 7 --out layout.json
```

Other programs: `living_room`, `office`. `--fetch` allows paced downloads;
`--ids subset.json` selects an explicit JSON list of placement package IDs
instead of the default working set. That set, index contents and catalogue
schema identify the JSON cache. Missing metadata excludes a placement; missing
package bytes are an error. Use the same catalogue, generator and MuJoCo versions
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
The south door and east window are centred, specified as `[width, height]`
and `[width, height, sill]`. `shell.hallway_depth` optionally adds an enclosed
transverse hall outside the south wall, using the same finishes as the room.
The daylight sky is Kloofendal; the sun points into the east window from the
HDRI's measured sun position. Object `mode` is `fixed` or `dynamic`. Each
surface records both dry friction coefficients (the portable sliding scalar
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
