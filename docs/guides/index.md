# Guides

Task-oriented pages with examples from the repository.

| Guide | Use it to |
| --- | --- |
| [Importing Assets](importing-assets.md) | Load URDF and MJCF files and read their diagnostics |
| [Hosted Asset Packages](hosted-assets.md) | Load manifests, warm simulator caches, and run parity |
| [Asset Overrides](asset-overrides.md) | Patch masses, gains, materials and frames without editing files |
| [Exporting Assets and Scenes](exporting.md) | Write MJCF, URDF + GLB, USD, glTF or IR JSON, and whole scenes |
| [Running the Asset Corpus](asset-corpus.md) | Regression-test importers and exporters on published assets |
| [Writing a Backend Plugin](writing-a-backend.md) | Add a simulator: the World, the spec, registration, the kit |
| [Running the Conformance Kit](running-conformance.md) | Check a backend and refresh the reports behind the support matrix |
| [Debug Drawing and the Viewer](debug-drawing-and-viewer.md) | Draw in camera images and watch environments in a browser |
| [End-Effector Control](eef-control.md) | Command poses instead of joint targets |
| [Workstation Keep-Outs](keep-outs.md) | Choose dual-arm parks around fixed fixtures and inspect reach conflicts |
| [Collision-Aware Motion Planning](motion-planning.md) | Generate batched trajectories and MPC commands with optional CUDA cuRobo |
| [Recording and Replay](recording.md) | Record state with UniEnv's replay buffers and replay it on any backend |
| [Improving Simulation Performance](performance.md) | Choose batch, sensor and rendering settings and understand the trade-offs |
| [Remote Hosting](remote-hosting.md) | Pair simulators across Python environments and processes |

Examples that load MuJoCo Menagerie models read `MENAGERIE_DIR`; render headless with `MUJOCO_GL=egl`. `scripts/run_doc_examples.py` runs every example.
