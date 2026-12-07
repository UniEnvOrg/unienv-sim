# Blender renderer for UniEnv Sim

Cycles and EEVEE, local or hosted through UniEnv RPC. The `bpy` 5.3 pip module is Python 3.13 only. MuJoCo, MJWarp and MJX also support Python 3.13, so you can record, open the HDF5 episode and export with Blender in one environment and process. Use a separate host for a backend that pins a different Python version (such as Isaac Sim). A client that does not import `bpy` only needs Python 3.10+.

From the repository checkout, install the host dependencies with a Python 3.13
interpreter and the client dependencies with the Python interpreter that will
run your simulation. The client does not need `bpy`:

```sh
"$BLENDER_PYTHON" -m pip install -e ../UniEnvPy \
  -e 'packages/unienv-sim[mesh]' -e 'packages/unienv-sim-blender[sim]'
python -m pip install -e ../UniEnvPy \
  -e 'packages/unienv-sim[mesh,mjcf]' -e 'packages/unienv-sim-mujoco[sim]' \
  -e packages/unienv-sim-blender
BLENDER_PYTHON="$BLENDER_PYTHON" python examples/remote_blender.py
```

Set `BLENDER_PYTHON` to the absolute path of the host interpreter. For hosted
package tests, pass the same absolute path as `UNIENV_BLENDER_TEST_PYTHON`
and run `python -m pytest -m hosting packages/unienv-sim-blender/tests`.

The `sim` extra installs the pinned `bpy` wheel and OpenEXR. The renderer needs Blender's native runtime libraries and, for EEVEE, functioning headless graphics (EGL on Linux); CUDA Cycles needs a compatible NVIDIA driver. Use `render_options={"blender": {"device": {"cycles": "nvidia:optix"}}}` to select a path in the host. Cycles supports CPU, CUDA, OptiX, HIP, oneAPI and Metal; CPU, CUDA and OptiX are verified. The legacy `UNIENV_BLENDER_CYCLES_DEVICE` selects a Cycles path when no option is passed. EEVEE uses the GPU backend selected by `bpy` at process startup (Vulkan verified); an incompatible request errors. Both engines return NumPy arrays, and frame metadata identifies the drawing hardware. `UNIENV_BLENDER_CYCLES_SAMPLES` (default 8), `UNIENV_BLENDER_EEVEE_SAMPLES` (default 16) and `UNIENV_BLENDER_THREADS` tune the host. Cycles uses OpenImageDenoise. Large outputs are written as uncompressed compositor passes to private temporary storage (`/dev/shm` if available) because `bpy` does not expose these passes as in-memory arrays in a headless job.

### Recording export in the standalone Blender app

The Blender plugin includes HDF5 episode support by default. For Blender 5.3's
standalone app, use its bundled Python to install the plugin and OpenEXR:

```sh
"<blender>/<ver>/python/bin/python3.x" -m pip install unienv-sim-blender 'OpenEXR>=3.3,<4'
```

The app supplies `bpy`, so omit the `sim` extra in this case. Run the export
script inside Blender, for example with `blender --background --python export_recording.py`.

### Warm scene editing

Keep an attached renderer process for repeated previews. Pose, camera and light value edits do not rebuild the Blender scene. A split renderer host can apply those edits, synchronize the selected rows, and draw in one request. For faster interactive previews, route a camera explicitly to `blender.eevee`, request RGB only, and choose an appropriate resolution and sample count. Keep the original camera and its outputs for measurements or final images; the preview does not have the same pixels as Cycles.

Adding or removing an object still requires freezing a new scene and refreshing its labels. The warm Blender process reuses a bounded, private cache of native mesh libraries for generated static GLBs instead of importing unchanged GLBs again. The per-process LRU lives under `blender-meshes/` in `UNIENV_SIM_CACHE` (or the OS user cache). Set `UNIENV_BLENDER_MESH_CACHE_ENTRIES` (default 64) or `UNIENV_BLENDER_MESH_CACHE_MB` (default 128 MiB) in the Blender process to change its limit; `0` disables reuse and disk writes. The private process directory is removed on clean exit; the next cache open also reaps stale owned directories after an unclean shutdown. Each scene gets its own editable datablocks; no scene or host lease shares a mutable mesh with another. Authored glTF/USD files, splats, and deformable geometry use their normal build paths. Restart the client and host together when updating the versioned RPC protocol.

On GPU test runners, set `UNIENV_SIM_REQUIRE_GPU=1` when running
`pytest -m blender_gpu`. A missing hardware path or a failed EEVEE bootstrap
then fails the GPU gate instead of skipping or xfail-marking the pixel tests.
