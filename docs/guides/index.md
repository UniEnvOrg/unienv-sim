# Guides

Task-oriented pages with examples from the repository.

Examples that load MuJoCo Menagerie models read `MENAGERIE_DIR`; render headless with `MUJOCO_GL=egl`. `scripts/run_doc_examples.py` runs every example.

## Control and planning

| Guide | Use it to |
| --- | --- |
| [End-effector control](eef-control.md) | Command poses instead of joint targets |
| [Collision-aware motion planning](motion-planning.md) | Generate batched trajectories and MPC commands with optional CUDA cuRobo |
| [Workstation keep-outs](keep-outs.md) | Choose dual-arm parks around fixed fixtures and inspect reach conflicts |

## Recording and viewing

| Guide | Use it to |
| --- | --- |
| [Debug drawing and the viewer](debug-drawing-and-viewer.md) | Draw in camera images and watch environments in a browser |
| [Recording and replay](recording.md) | Record state with UniEnv's replay buffers and replay it on any backend |
| [Edit a recording in Blender](blender-recording-export.md) | Export a recorded episode to an editable `.blend` file |

## Performance and deployment

| Guide | Use it to |
| --- | --- |
| [Improving simulation performance](performance.md) | Choose batch, sensor and rendering settings and understand the trade-offs |
| [Native simulator options](native-options.md) | Set a simulator's own options from a scene |
| [Remote hosting](remote-hosting.md) | Pair simulators across Python environments and processes |

## Assets

| Guide | Use it to |
| --- | --- |
| [Hosted asset packages](hosted-assets.md) | Load manifests, warm simulator caches, and run parity |
| [Importing assets](importing-assets.md) | Load URDF and MJCF files and read their diagnostics |
| [Asset overrides](asset-overrides.md) | Patch masses, gains, materials and frames without editing files |
| [Exporting assets and scenes](exporting.md) | Write MJCF, URDF + GLB, USD, glTF or IR JSON, and whole scenes |

## For contributors

| Guide | Use it to |
| --- | --- |
| [Writing a backend plugin](writing-a-backend.md) | Add a simulator: the World, the spec, registration, the kit |
| [Running the conformance kit](running-conformance.md) | Check a backend and refresh the reports behind the support matrix |
| [Running the asset corpus](asset-corpus.md) | Regression-test importers and exporters on published assets |
