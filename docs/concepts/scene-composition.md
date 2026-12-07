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
