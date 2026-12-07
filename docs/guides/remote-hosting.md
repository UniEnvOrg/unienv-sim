# Remote hosting

Use a remote backend when its Python or native dependencies conflict with the task's. Install the backend declaration (without the simulator extra) in the task environment. Install the backend with its simulator extra and the same UniEnv Sim revision in the host environment. The plugin declares its Python constraint, simulator extra, and optional default Docker image under `BackendSpec.hosting`.

```python
from unienv_sim import HostConfig, make_world

world = make_world(scene, physics="mjwarp", render="blender",
                   render_host=HostConfig(env="unienv-sim-blender"))
```

| `HostConfig` | Runs where |
| --- | --- |
| `HostConfig()` | New process, current Python interpreter |
| `HostConfig(env="unienv-sim-blender")` | New process, `micromamba run -n …` |
| `HostConfig(interpreter="/opt/blender-env/bin/python")` | New process, absolute interpreter path |
| `HostConfig(docker="my-backend:tag")` | New Docker container with Python and the backend installed; `docker=True` selects the plugin's declared image |
| `HostConfig(address="tcp://127.0.0.1:7400")` | Attach to a running host; a URL string is also accepted directly |

Pass `physics_host=` to host the physics World instead. A fused backend uses one host, not two; conflicting host settings are an error. By default the task process owns generic nodes and transfers canonical physics state as needed. Native simulator handles are not exposed by the proxy. For a placement-aware component lookup use `resolve_component(world, kind)` from `unienv_sim.plugins`. MuJoCo Contact and BodyProperties run on the physics host through typed adapters; unsupported components are refused rather than given a local provider. The `device=` passed to a hosted physics world selects the **host** physics device; the task sees NumPy arrays on the CPU. For rendering, route camera outputs by backend and variant as usual. A hosted MJX world exposes this stateful contract; its pure `FuncWorld` and JIT rollouts stay in the host process.

For multiple renderer backends or to reuse configuration, put a table per backend in `unienv_sim.toml` in the task's working directory. Explicit arguments take precedence for the corresponding role.

```toml
[hosting.blender]
env = "unienv-sim-blender"
startup_timeout = 90.0
```

Renderer `render_options` are sent to the render host, which selects and validates graphics paths against its own hardware before loading the renderer. For example `render_options={"blender": {"device": {"cycles": "nvidia:optix"}}}` selects OptiX in the Blender environment, not in the task interpreter. Use matching client and host checkouts for the wire contract.

## Attach, assets and shutdown

Start a host in its own environment:

```sh
python -m unienv_sim host blender --address tcp://127.0.0.1:7400
```

One host serves one simulator lease at a time. Call `world.close()` (or close its composed environment) to release it. For an owned process, close also joins that process. The attach endpoint uses the UniEnv RPC protocol; it is **not authenticated**, so use trusted peers and keep it on a private Unix socket or a loopback port (optionally with an authenticated tunnel). Exported asset files, native source files selected verbatim, and lighting textures are referenced by path. For an attached host they must be visible at the same absolute paths. Launching with Docker mounts the core export cache at the same path read-only. Include other shared absolute directories with `mounts=("/path/to/assets",)` and add runtime flags such as `docker_args=("--gpus", "device=0")` if required by the image.

For NVIDIA Docker hosts, `HostConfig(docker="my-backend:tag", gpus="device=0")`
selects the requested GPU using Docker's `--gpus`. Blender also requests `graphics`
(NVIDIA Vulkan for EEVEE), `compute`, and `utility`. Supply your own image with the
matching UniEnv Sim revision, bpy and host graphics dependencies. To smoke-test it,
set `BLENDER_DOCKER_IMAGE` to that locally available image and run
`packages/unienv-sim-blender/tests/test_remote_usd.py -k docker_blender_gpu_smoke` with pytest.

Owned hosts have a 120-second default RPC response timeout and a 15-second stalled-send timeout.
Set `call_timeout` explicitly to suit an offline workload (or `None` to wait indefinitely for a response).
A lost reply raises `HostCallUncertain`: the native operation might have committed. A failed lease is
not reused and writes are never retried automatically. To replace an **owned** physics lease, use a
known full-batch `world.record_state(level="L1")` from the same build and call
`world.restart_from_checkpoint(checkpoint)`. This restores portable state, not solver RNG, private
history or mutable component parameters absent from the checkpoint. An owned split-renderer lease can
be rebuilt with `world.render_pipeline.restart_renderer(backend, variant=None)`; it syncs current physics
on the next render. Use external supervision and a fresh lease for attached hosts.

Ranked asset sources use the same backend, role, and variant keys as local rendering.
The composer resolves each choice against the canonical asset and sends the host only
file references and selection metadata. If variants of one backend select different
representations, UniEnv launches separate renderer instances. One attached address
cannot serve multiple instances; use a launching `HostConfig` in that case.

Split renderers receive only rows selected by the intersection of `render_mask` and the request mask, when a camera is due. Returned arrays follow mask order. UniEnv's socket wire sends large contiguous arrays as binary buffers, not pickle or per-pixel JSON. GPU data crosses via host memory; there is no cross-process CUDA IPC in this transport. Asset IR is loaded from a core-exported bundle in the cache, never passed as a Python object.

The host validates the exact lighting option and capability recipe selected by the task process; it does not rerank the options. Runtime camera, light, and dome edits use the same pipeline API as local rendering. The pipeline sends dirty edits before the next relevant render; `render_state()` and `write_render_state()` read and restore the task process’s canonical render state.

For conformance on a backend with a one-world-per-process restriction, add `--drift-anchor mujoco --anchor-subprocess` to the normal pytest invocation. This hosts only the anchor, using the interpreter of the test process. Add
`--anchor-python /path/to/anchor-env/bin/python` when the anchor and candidate
need conflicting simulator versions.

See the [runnable Blender example](../backends/blender.md#example) for an end-to-end pairing.

### Sensor nodes

Declare sensor nodes on the client before freezing the world, just as with an in-process build. Their selected registered implementations bind and read on the physics host. At the final physics tick of an environment step, one response carries the completed state and all sensor readings. `world.state()` and the sensor observations reuse that response; there is no per-sensor call. Reset, reload and explicit state writes update or invalidate the cached readings. The host must have the selected sensor providers installed.
