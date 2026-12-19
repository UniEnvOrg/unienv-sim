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
