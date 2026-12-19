# Native elements

A `NativeElement` is a named, backend-specific contribution needed **before** a simulator compiles its scene. It is not an observation or an action: the node that adds it can also read or control the resulting object.

```python
--8<-- "examples/native_elements.py"
```

Output:

```text
native channels: 4
replay disposition: ignored
```

The `backend` selector uses override keys: backend name, declared backend family, `backend:physics` or `backend:render` (also for families), routed `backend.variant`, or `*`. A bare name, family or wildcard uses the physics role when it matches. A render-only selection must resolve to one routed variant, fused or split. Split renderers must declare a handler for the kind on their `RenderRole`; for example, [Blender exposes a scoped RGB compositor contribution](../backends/blender.md#native-rgb-compositing). A process-hosted renderer reports what it built but does not return a live handle to the client. If no consumer matches, the element is ignored, not validated as if it targeted the current simulator. An active kind with no handler is an error.

## Build handlers

A plugin registers an entry point under `unienv_sim.native_elements` named `backend.kind`. It implements `handler(context, element)`. `context` includes the backend and role, the open native `builder`, the owning world, the element's owner, and the render variant if applicable. The handler validates `element.data` and returns a handle, or an `AfterCompile` binder that turns its model-specific information into a final handle. Validators should name incorrect fields or targets; the composer adds the element name and owner to the error.

MuJoCo, MJWarp, and MJX handlers share an `MjSpec`; a `sensor` contribution can resolve an existing site `[entity, site]`, create a site at a mount `[entity, link]`, or attach a scalar joint sensor to `[entity, joint]`. Genesis adds the sensor to its `Scene` before `Scene.build()`. Consult the handlers for their accepted kinds and data fields; a plugin need not implement unrelated kinds. Use `world.native_element(name)` **after** build and get the handle again after a full reload. With [hosted physics](../guides/remote-hosting.md), the host receives the frozen scene and runs its handlers locally; the client receives the dispositions in `world.build_report()`, not live simulator handles.

## Pair-specific friction

Use `contact_pair` to change the grip between two rigid entities without changing how either contacts the rest of the scene. For example, a compliant sponge can grip the thumb more strongly than the table:

```python
from unienv_sim import NativeElement

grip = NativeElement("sponge_grip", "mujoco", "contact_pair", {
    "a": ["sponge_0", None],
    "b": ["robot", ["l_thumb_tip"]],
    "friction": [1.1],
})
# Include grip in SceneSpec(..., native_elements=[grip]).
```

Each endpoint is `[entity, links]`. Use canonical link names or `None` for all links. The entities must differ. Supply one to three nonnegative coefficients in order: sliding, torsional, rolling. Omitted coefficients inherit the normal contact mix. This does not raise the contact dimension: for example, a torsional coefficient only acts at `condim` 4 or 6.

The `mujoco` family selector applies to MuJoCo CPU, MJWarp and MJX. Other physics backends ignore the element; check `world.build_report()["native_elements"]["sponge_grip"]["status"]` for `"built"` or `"ignored"`. See [MuJoCo's explicit pair rules](../backends/mujoco.md#pair-specific-friction) for overlap, parking and property-write restrictions.

## Recording and the escape hatch

`data` is a plain JSON object (tuples such as `mount` are normalized to JSON arrays). `world.scene.to_dict()` records the authored elements plus provenance; `world.build_report()["native_elements"]` records which were built or ignored. Deserializing via `SceneSpec.from_dict` preserves the data and lets the new backend decide whether to apply it. For local prototyping, `NativeElement(..., callback=handler)` replaces the entry-point lookup with an in-process callable. Such an element is explicitly non-recordable; serializing a scene containing one raises rather than silently dropping it.

## Lazy native node variants

A node class can declare `backends = {"blender"}`. When composition may skip the node, pass a **factory**, not a constructed object:

```python
from unienv_sim import NativeNode, NodeVariants

look = NodeVariants(name="look", blender=StudioLook, default=BasicLook)
extras = NativeNode(OptionalBlenderCompositor, "composite", backends="blender", required=False)
env = make_env(world, [look, extras])
```

`NodeVariants` supplies `(world, name, **kwargs)` to the selected factory; a mapping argument handles backend names containing punctuation. If several match, physics wins, then the default renderer, then explicit camera routes already contributed. The chosen constructor can edit the open scene; rejected constructors are never invoked. A declaration without a matching variant and without a default errors unless `required=False`. Eager optional nodes that already contributed under their owner name are rejected rather than having their edits silently frozen.

`world.build_report()["native_nodes"]` records applied/skipped factories and whether any are native-required. A portable default does not make a task non-portable. These node factories run in the task process, not in a simulator host. For hosted Blender, a task-side node can contribute a declared JSON compositor element; it cannot read a hosted `bpy` object directly. To include a real task in the generated matrix, report `record_property("task_portability", {"task": task_name, **report})` from its conformance case; the matrix does not infer task portability from the simulator alone.
