# UniEnv Sim — MuJoCo CPU

Install `unienv-sim-mujoco[sim]` to run the backend. The spec alone can be
installed for discovery without importing MuJoCo. For headless rendering set
`MUJOCO_GL=egl` **before importing MuJoCo**. Select `mujoco.gl` for classic
OpenGL. Filament is a TODO; it uses a separate render/scene path and has not
been verified against depth, segmentation, and debug-pass contracts.

One model is shared across environments; steps run serially over one `MjData`
per row. No native random seed is needed for the supported features. Bitwise
replay is for the same binary, CPU and settings, from a clean reset with
identical inputs (not a guarantee for cross-platform or L0/L1 checkpoint replay).
The model is not thread-safe to mutate through the native handle while a call
is in flight. Per-env mass/friction/restitution overrides, non-unit scale,
deformables, and native or reload-mode slots are not supported. In park mode
explicit collision pairs involving parked entities are not supported.
