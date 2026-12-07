# Blender

!!! warning "In progress"
    `unienv-sim-blender` is planned and not on `main`. Nothing on this page is available yet.

Blender will be the first **render-only** backend: Cycles and EEVEE, driven by link poses from any physics world, for offline renders, figures and re-rendering recorded episodes.

- It loads the render-role exports (glTF / GLB or USD) with full PBR (Principled BSDF) and world HDRI lighting.
- Its `bpy` module needs Python 3.13, so it is expected to run as a remote renderer through UniEnv's remote execution (`render_host=`, which raises `NotImplementedError` on `main`). A recorded episode can be re-rendered by [state replay](../guides/recording.md).

Until then, any physics backend can be paired with another local renderer; see [Worlds and Renderers](../concepts/worlds-and-renderers.md#fused-and-paired). See the [design document](../design/index.md#backends).
