# Remote hosting

Use a remote backend when its Python or native dependencies conflict with the task's. Install the backend declaration (without the simulator extra) in the task environment. Install the backend with its simulator extra and the same UniEnv Sim revision in the host environment. The plugin declares its Python constraint, simulator extra, and optional default Docker image under `BackendSpec.hosting`.

```python
from unienv_sim import HostConfig, make_world

world = make_world(scene, physics="mjwarp", render="blender",
                   render_host=HostConfig(interpreter="/opt/blender-env/bin/python"))
```

| `HostConfig` | Runs where |
| --- | --- |
| `HostConfig()` | New process, current Python interpreter |
| `HostConfig(interpreter="/opt/blender-env/bin/python")` | New process, absolute interpreter path |
| `HostConfig(docker="my-backend:tag")` | New Docker container with Python and the backend installed; `docker=True` selects the plugin's declared image |
| `HostConfig(address="tcp://127.0.0.1:7400")` | Attach to a running host; a URL string is also accepted directly |

`make_env` enables UniEnv's batching of adjacent compatible remote component calls by default.
`remote_batching=False` disables that batching but does not change the simulator host's fused control-interval RPC.

Pass `physics_host=` to host the physics World instead. A fused backend uses one host, not two; conflicting host settings are an error. By default the task process owns generic nodes and transfers canonical physics state as needed. Native simulator handles are not exposed by the proxy. For a placement-aware component lookup use `resolve_component(world, kind)` from `unienv_sim.plugins`. MuJoCo Contact and BodyProperties run on the physics host through typed adapters; unsupported components are refused rather than given a local provider. The `device=` passed to a hosted physics world selects the **host** physics device; the task sees NumPy arrays on the CPU. For rendering, route camera outputs by backend and variant as usual. A hosted MJX world exposes this stateful contract; its pure `FuncWorld` and JIT rollouts stay in the host process.

For multiple renderer backends or to reuse configuration, put a table per backend in `unienv_sim.toml` in the task's working directory. Explicit arguments take precedence for the corresponding role. Placement is captured by `make_world`; changes to the file or working directory apply to new worlds only.

```toml
[hosting.blender]
interpreter = "/opt/blender-env/bin/python"
startup_timeout = 90.0
```

Renderer `render_options` are sent to the render host, which selects and validates graphics paths against its own hardware before loading the renderer. For example `render_options={"blender": {"device": {"cycles": "nvidia:optix"}}}` selects OptiX in the Blender environment, not in the task interpreter. Use matching client and host checkouts for the wire contract.

## Opt in to camera compression on a hosted environment

UniEnv can encode the ordered observations of a hosted `Env`. After
`make_env` has bound the camera nodes, use the selected node's lossless defaults:

```python
from unienv_interface.remote import RemoteClient, RemoteServer

# env was built with wrist_camera_node among its observation nodes.
with RemoteServer() as server:
    server.register("task", env)
    address = server.listen("tcp://127.0.0.1:0")
    offer = wrist_camera_node.stream_codec_options()
    with RemoteClient.connect(address, stream_codecs=offer) as client:
        context, observation, info = client.env("task").reset()
```

The offer selects the camera's exact source name. It uses `rgb-delta` for RGB
and `depth-xor` for metric depth (both bit-exact with `unienv[lossless]`);
segmentation and other cameras stay stateless. To share an option across several
cameras, list their names in `sources`. For lossy video or depth quantisation,
see the [UniEnv remote codec guide](https://unienvorg.github.io/UniEnv/guides/remote-execution/).
This requires a UniEnv client with source-scoped negotiation. Older clients
that support only kind-based selection reject `sources` with `ValueError`.
An older server declines the whole ordered codec offer rather than enabling a
codec on other cameras. Omit the option to keep all cameras stateless.
`HostConfig`'s split physics/render RPCs, standalone `render()`, and latest-wins
subscriptions do not use ordered stream codecs.

## Attach, assets and shutdown

Start a host in its own environment:

```sh
python -m unienv_sim host blender --address tcp://127.0.0.1:7400
```

One host serves one simulator lease at a time. Call `world.close()` (or close its composed environment) to release it. For an owned process, close also joins that process. The attach endpoint uses the UniEnv RPC protocol; it is **not authenticated**, so use trusted peers and keep it on a private Unix socket or a loopback port (optionally with an authenticated tunnel). Exported asset files, native source files selected verbatim, and lighting textures are referenced by path. For an attached host they must be visible at the same absolute paths. Launching with Docker mounts the core export cache at the same path read-only. Include other shared absolute directories with `mounts=("/path/to/assets",)` and use `docker_args` for additional image-specific options.

For NVIDIA Docker hosts, `HostConfig(docker="my-backend:tag", gpus="device=0")`
selects the requested GPU using Docker's `--gpus`. Blender also requests `graphics`
(NVIDIA Vulkan for EEVEE), `compute`, and `utility`. Supply your own image with the
matching UniEnv Sim revision, bpy and host graphics dependencies. To smoke-test it,
set `BLENDER_DOCKER_IMAGE` to that locally available image and run
`packages/unienv-sim-blender/tests/test_remote_usd.py -k docker_blender_gpu_smoke` with pytest.

Owned hosts have a 120-second default RPC response timeout and a 15-second stalled-send timeout.
Set `call_timeout` explicitly to suit an offline workload (or `None` to wait indefinitely for a response). A hosted environment's control RPC can carry all solver ticks in one update interval. The deadline is for that whole RPC (including host hooks and returned observations), not a separate allowance for each solver tick.
A lost reply raises `HostCallUncertain`: the native operation might have committed. A failed lease is
not reused and writes are never retried automatically. To replace an **owned** physics lease, use a
known full-batch `world.record_state(level="L1")` from the same build and call
`world.restart_from_checkpoint(checkpoint)`. This restores portable state, not solver RNG, private
history or mutable component parameters absent from the checkpoint. An owned split-renderer lease can
be rebuilt with `world.render_pipeline.restart_renderer(backend, variant=None)`; it syncs current physics
on the next render. Use external supervision and a fresh lease for attached hosts.

Hosted physics runs the same initial-state writes as local physics, using the
retained build sample, compiled state space and effective asset scales. It
completes those writes before reporting build decisions. For park-mode slots,
the host returns the simulator's off-scene poses once; subsequent client resets
use those poses rather than a generic park height. This requires wire version 20
on both client and host.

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

### Run configured nodes on the host

`HostNode(provider, name, config)` places an action or observation node next
to the hosted physics World. Existing nodes passed to `make_env` still run in
 the task process, as do task rewards and termination. For example:

```python
from unienv_sim import HostConfig, HostNode, make_env, make_world

world = make_world(scene, physics="mujoco", physics_host=HostConfig())
env = make_env(world, [
    HostNode("actuator_target", "targets", {"entity": "arm", "mode": "delta"}),
    HostNode("joint_state", "joints", {"entity": "arm"}),
    HostNode("link_pose", "tip", {"entity": "arm", "links": ["tool"]}),
], direct_return=False)
```

The built-in IDs `joint_state`, `link_pose`, `root_pose`, `actuator_target`,
`point_cloud` and `deformable_keypoints` use the corresponding generic node
contracts. The host returns the final spaces on build, accepts selected node
actions with the first tick of the control interval, and returns their
observations with its final tick. Client observers can still request the full
portable state. The priority order is honored *within* each process; do not
rely on cross-process ordering between nodes that write the same actuator or
otherwise share side effects.

A `NodeVariants` entry can contain a `HostNode` declaration instead of a Python
factory. The named backend must be hosted. For example, the Blender `render`
provider below runs on the real `bpy.types.Scene`, on the host's main thread:

```python
from unienv_sim import HostNode, NodeVariants

look = NodeVariants(name="grade", blender=HostNode(
    "studio_exposure", role="render", config={"variant": "cycles", "exposure_ev": 0.5},
))
```

This rebuilds a compositor subgroup with each scene and affects only the RGB
pass of that variant. A native renderer node needs exactly one matching split
host. Native handles cannot be sent to the task process. For hosted MuJoCo,
`NodeVariants(name="clock", mujoco=HostNode("solver_time"))` reads the native
solver clock for each row.

Additional host providers are installed on the **host**. Register a factory as
`<backend>.<role>.<provider>` in the `unienv_sim.host_nodes` entry-point group,
or declare it in the backend role's `host_nodes` mapping. Factories receive
`(world_or_renderer, name, **config)`. Physics providers return a `WorldNode`
with action and/or observation spaces; render providers implement
`after_build()` and optionally `before_render(requests, mask=...)`. The wire
sends a provider ID and JSON data; it cannot send an import path, function,
class, or serialized code. Providers must be trusted locally installed code.
They cannot change the frozen canonical scene. Their private state is not
restored by L1 checkpoint or physics-free episode replay.

## Stream camera observations over Wi-Fi or WAN

If a task environment is served over [UniEnv `RemoteEnv`](https://github.com/UniEnvOrg/UniEnv/blob/2912819/docs/guides/remote-execution.md#ordered-sensor-stream-codecs-opt-in), negotiate codecs on `RemoteClient`, **not** on `HostConfig`. Ordered `step()`, `reset()` and `reload()` replies can use `stream_codecs`; direct `render()` calls and latest-wins subscriptions cannot.

```python
from unienv_interface.remote import RemoteClient

with RemoteClient.connect(
    address,
    stream_codecs={
        "image": {"codec": "h264", "encoder": "auto", "qp": 20, "sources": ["wrist"]},
        "depth": {"codec": "depth-mm", "sources": ["wrist"]},
    },
) as client:
    print(client.negotiated_stream_codecs)
```

`sources` matches `CameraNode` camera names exactly, with one codec per sensor kind. H.264 is lossy; `encoder="auto"` tries NVENC and falls back to libx264 (`"cpu"` skips the GPU probe). Each batched camera leaf uses **one mosaic**, not one encoder per environment. Install `unienv[stream-video]` (Python 3.12+) for H.264 and `unienv[lossless]` for the Zstandard codecs on both peers. For stateless lossy RGB, use `compress={"image": "jpeg:90"}`. This can also encode eligible RGB leaves not handled by an ordered codec, including on fallback; leave it off if those leaves must stay exact.

| Link | Starting settings |
| --- | --- |
| Wired LAN | Keep raw/adaptive stateless lossless defaults. Add a temporal codec only if it helps a measured bottleneck. |
| Wi-Fi | Try H.264 for RGB, or bit-exact `rgb-delta` when color must be preserved. Try bit-exact `depth-xor` on a mostly static depth camera; compare with stateless lossless for a moving camera. |
| Constrained WAN | Request only the cameras and passes the client needs; cut resolution or cadence before adding more streams. Use H.264 and, if acceptable, `depth-mm` (stateless) or `depth-mm-delta` (fewer bytes on some traces). Keep segmentation stateless. |

The `depth-mm` codecs encode float32 metres as uint16 millimetres, with up to 0.5 mm rounding plus float32 rounding. They preserve positive infinity and fall back rather than clip invalid or out-of-range depth (finite range 0–65.534 m). Budget for bigger reset and key frames as well as network round-trip time; compression does not reduce RTT.

**Measured example.** Replaying the MuJoCo FR3 codec audit traces through UniEnv `2912819` over TCP loopback, one camera leaf per reply. These are mean reply sizes and median client decode times (including reply reconstruction), not network latency. The loopback could not be shaped without privileges. The single-camera frames are 640×480; the mosaic contains sixteen 128×128 frames.

| Camera / codec | KiB/reply | Decode p50 (ms) |
| --- | ---: | ---: |
| Wrist RGB / stateless Zstandard | 50.7 | 1.20 |
| Wrist RGB / JPEG 90 | 17.5 | 2.54 |
| Wrist RGB / `rgb-delta` | 21.5 | 0.74 |
| Wrist RGB / H.264 libx264 | 1.7 | 1.58 |
| Batched wrist RGB / H.264 libx264 mosaic | 3.1 | 3.40 |
| Fixed depth / stateless Zstandard → `depth-xor` | 160.0 → 30.3 | 2.15 → 6.46 |
| Wrist depth / `depth-xor` → `depth-mm` | 460.8 → 24.9 | 8.25 → 2.69 |

At 20 Mbit/s, the wrist depth payloads alone take about 189 ms versus 10 ms to send, before decode or RTT. In the separate codec audit, NVENC used 0.6–1.7 KiB of RGB payload per step across these traces at roughly JPEG-90 fidelity; that excludes framing and uses different quality settings. See the [upstream benchmark](https://github.com/UniEnvOrg/UniEnv/blob/2912819/docs/guides/remote-execution.md#choosing-a-codec-by-link-and-sensor) for modeled link-rate comparisons.

## Measured control-step overhead

One MuJoCo 4.0.1 CPU world in a local host process on an Intel Xeon Gold 6154, four solver workers (one
for the single row), one 20 ms physics tick per control step. The same delta
actuator action, joint-state and link-pose nodes ran either in the task process
or in the host. Median wall time over three warmed trials of 80 steps:

| Environments | Task-side nodes | Host-side nodes | RPCs per step |
| ---: | ---: | ---: | --- |
| 1 | 2.87 ms | 1.55 ms | 3 → 1 |
| 1024 | 9.28 ms | 6.62 ms | 3 → 1 |

The task-side path already shares one state read between observation nodes;
this comparison does not assume one state round trip per observation. Re-run
with `python scripts/benchmark_host_nodes.py` in a MuJoCo task environment.
