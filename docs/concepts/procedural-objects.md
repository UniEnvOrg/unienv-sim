# Procedural objects

Install `unienv-sim-collection[procedural]` for pinned assets and convex hulls.

Use `unienv_sim_collection.objects.procedural` to generate inline objects for
[scene composition](scene-composition.md). A recipe describes a single object
in SI units. Building its asset resolves the pinned material packages. Sampling,
metadata and geometry queries need no download.

```python
import json
from unienv_sim import Pose
from unienv_sim_collection.objects.procedural import (
    Recipe, generate, procedural_info, procedural_metadata, procedural_object,
)

name, recipe = generate("sponge", count=1, seed=17, start=3)[0]
assert name == "sponge_3"
copy = Recipe.from_dict(json.loads(json.dumps(recipe.to_dict())))
info = procedural_info(copy)
spec = procedural_object(name, copy, pose=Pose((0., 0., .75)))
world.scene.add_object(spec, owner="base")
```

`generate(category, count, seed, *, start=1, **fixed)` assigns an independent
NumPy stream to each `(seed, category, index)`. Changing batch size or generating
another category does not shift any stream. Pass field values in `fixed` to pin
them, or call the category sampler with your own NumPy `Generator`.

The origin is at the centre of the underside, +Z up, +X front. Use
`procedural_asset(recipe, name=...)` for the inline asset alone. A free object
is the default; pass `fixed=True` to `procedural_object` to anchor it.
`procedural_info` reports the local AABB, collider count, mass, COM and
COM inertia in `(xx, yy, zz, xy, xz, yz)` order. `procedural_metadata(recipe)`
returns `info.metadata`: noun, graspability, mass, language annotations, tags,
collider notes and the versioned recipe. Save this separately to regenerate
the recipe later. Replay uses the inline IR, not the generator.

## Sponges

```python
from unienv_sim_collection.objects.procedural import SpongeRecipe

# Specify a pad directly, or pin only the requirements of a pinch gripper.
pad = SpongeRecipe(kind="cellulose", shape="rounded_box", scour=True,
                   color="yellow", scour_color="dark_green", scour_thickness=.006)
narrow = generate("sponge", count=8, seed=11, width=.045, thickness=.015)
```

`sample_sponge_recipe(rng, **fixed)` samples a dry kitchen sponge. Length
(+X) is 60–150 mm, width (+Y) 35–110 mm and at most 85% of length, and total
thickness 10–45 mm. About one in five unconditioned samples fits both
50 mm width and 18 mm thickness. `kind` selects coarse `cellulose` or fine
`polyurethane`; `color` selects `yellow`, `blue`, `pink`, `green`, `orange`,
`purple`, `natural_tan` or `grey`. The sampler adds a small HSV variation.

Half the sampled sponges have a nonwoven scour layer on +Z. It is 3–8 mm
thick, at most 40% of the sponge thickness, and always 3 mm for pads under
14 mm thick. Choose `dark_green`, `green`, `grey`, `blue` or `white` for
`scour_color`. `scour_face` names a frame at the centre of that surface.

**Contact approximation.** Each layer has a box collider, even on a
`rounded_box`. The visual has a plan radius of 2–8 mm and an edge roll of
1–3 mm (limited to 46% of the layer height). In plan the box corner protrudes
by at most 0.42 times the corner radius, at most 3.4 mm. Use the box for
contact planning. This gives four flat contact points on MuJoCo and MJWarp.
The body is rigid: compliance affects contacts, not the visual shape.

The mass, COM and inertia use the actual solids, including round-overs, and
foam and scour densities of 25–60 and 80–160 kg/m³ respectively. Sliding
friction is 0.6–1.0 for foam and 1.0 for scour. The sampled effective modulus
is 3,590–8,892 Pa. For a flat load, total stiffness is modulus × footprint
area / thickness; each point contributes one quarter. The default damping
ratio is 3. For the calibrated response use `options={"cone": "elliptic",
"timestep": .00025}` with `make_world`. The pyramidal cone changes effective
stiffness as a function of friction, and a different contact count changes
the total force.
