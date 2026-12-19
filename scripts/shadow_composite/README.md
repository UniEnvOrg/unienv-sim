# Experimental offline floor shadows

For a **plain, diffuse floor** in OVRTX, render the same recorded states twice:
first with `ObjectSpec(..., render_visibility="normal")` (the plate), then with
`render_visibility="hidden_from_camera"` on that floor alone. Use identical
lighting, frame order, camera, history resets and tile layout. Run two complete
sweeps rather than toggling the USD primvar per frame. This roughly doubles
render time, but avoids an expensive stage update on every frame.

For example, for an open `Episode` `ep` with a recorded camera `cam`, make a
playback view without editing the recording, once per visibility value:

```python
from dataclasses import replace
from types import SimpleNamespace
from unienv_sim.recording import EpisodeRenderer

scene = ep.scene()
scene = replace(scene, objects=[
    replace(o, render_visibility=visibility) if o.name == "floor" else o
    for o in scene.objects
])
view = SimpleNamespace(scene=lambda: scene, initial=ep.initial, metadata=ep.metadata,
                       frame=ep.frame, state_space=ep.state_space, buffer=ep.buffer)
outputs = {cam: dict.fromkeys(("rgb", "depth", "seg_link"))}
with EpisodeRenderer(view, "isaaclab-newton.ovrtx", outputs=outputs, local=True) as replay:
    labels = replay.world.render_pipeline.segmentation_labels(cam, "link")
    # Save replay.seek(i)[cam] for each i as described below.
```

Save one numeric NPZ per episode per sweep: `frames` (T,) frame indices, `rgb`
(T,H,W,3) uint8, `depth` (T,H,W) axial depth in metres and `seg` (T,H,W)
integer link IDs from `seg_link`. Find the floor ID(s) in `labels`. The two
passes must have identical frame indices, depths and labels. With NumPy and
`opencv-python-headless` installed:

```sh
python scripts/shadow_composite/composite.py plate.npz hidden.npz output.npz \
    --floor-ids 59 --quantile .75 --power 1.65 --fade 2.8 3.8
```

The output preserves the hidden archive and modifies only floor RGB. This is a
display-space approximation, not a physical shadow or HDRI ground projection.
Defaults are **scene-dependent**: at 640×360, samples within two pixels of a
silhouette are excluded. `--quantile` estimates the lit floor level per frame;
`--power` boosts contrast. `--fade START_M END_M` gradually removes attenuation
at distance to avoid dark seams at the finite plate boundary. Tune for each
camera and light rig. Textured, reflective or mostly shadowed floors, changing
exposure and small visible areas may give false shadows or flicker. The dome
still has no parallax. Do not use native `isMatteObject` for these passes.
