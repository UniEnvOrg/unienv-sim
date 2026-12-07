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

The `backend` selector uses override keys: backend name, declared backend family, `backend:physics` or `backend:render` (also for families), routed `backend.variant`, or `*`. A bare name, family or wildcard uses the physics role when it matches. A render-only selection must resolve to one fused render variant; split renderer builders are not exposed through this API. A split renderer can own multiple variant-specific instances, potentially in different processes. Those instances have no shared pre-compile build phase or portable live handle to return. Use a renderer's documented options for render-specific configuration; do not use a native element as a post-processing hook. If no consumer matches, the element is ignored, not validated as if it targeted the current simulator. An active kind with no handler is an error.

## Build handlers

A plugin registers an entry point under `unienv_sim.native_elements` named `backend.kind`. It implements `handler(context, element)`. `context` includes the backend and role, the open native `builder`, the owning world, the element's owner, and the render variant if applicable. The handler validates `element.data` and returns a handle, or an `AfterCompile` binder that turns its model-specific information into a final handle. Validators should name incorrect fields or targets; the composer adds the element name and owner to the error.

MuJoCo, MJWarp, and MJX handlers share an `MjSpec`; a `sensor` contribution can resolve an existing site `[entity, site]`, create a site at a mount `[entity, link]`, or attach a scalar joint sensor to `[entity, joint]`. Genesis adds the sensor to its `Scene` before `Scene.build()`. Consult the handlers for their accepted kinds and data fields; a plugin need not implement unrelated kinds. Use `world.native_element(name)` **after** build and get the handle again after a full reload. With [hosted physics](../guides/remote-hosting.md), the host receives the frozen scene and runs its handlers locally; the client receives the dispositions in `world.build_report()`, not live simulator handles.

## Recording and the escape hatch

`data` is a plain JSON object (tuples such as `mount` are normalized to JSON arrays). `world.scene.to_dict()` records the authored elements plus provenance; `world.build_report()["native_elements"]` records which were built or ignored. Deserializing via `SceneSpec.from_dict` preserves the data and lets the new backend decide whether to apply it. For local prototyping, `NativeElement(..., callback=handler)` replaces the entry-point lookup with an in-process callable. Such an element is explicitly non-recordable; serializing a scene containing one raises rather than silently dropping it.
