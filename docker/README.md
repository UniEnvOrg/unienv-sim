# Local simulator host images

Run from the UniEnv Sim checkout, with the compatible `UniEnvPy` and `XBArray`
checkouts next to it. BuildKit uses those exact sources, not PyPI versions of
the core wire protocol. These builds do not publish images or modify the task
environment.

```sh
docker build -f docker/host.Dockerfile --build-context unienv=../UniEnvPy \
  --build-context xbarray=../XBArray --build-arg BACKEND=blender -t unienv-sim-blender:local .
docker build -f docker/host.Dockerfile --build-context unienv=../UniEnvPy \
  --build-context xbarray=../XBArray --build-arg BACKEND=mujoco --build-arg PYTHON_VERSION=3.12 \
  -t unienv-sim-mujoco:local .
```

The host builds default to MuJoCo 4.1.0. Pass `--build-arg MUJOCO_FAMILY=4.2.0`
to build at the other tested endpoint. One constraint sets the same version for
MuJoCo, MJWarp and MJX without installing unused engines.

Blender GPU rendering needs NVIDIA Container Toolkit on Linux. `HostConfig`
passes `--gpus` and enables the NVIDIA graphics libraries for EEVEE. MuJoCo's
physics here runs on CPU. Outside the built-in conformance fixtures, mount
verbatim assets and textures with `HostConfig.mounts` at the same absolute paths.

## Smoke tests

Run from the task environment using the same UniEnv Sim checkout as the images:

```sh
BLENDER_DOCKER_IMAGE=unienv-sim-blender:local BLENDER_DOCKER_GPUS=device=0 \
  python -m pytest packages/unienv-sim-blender/tests/test_remote_usd.py -k docker_blender_gpu_smoke
MUJOCO_DOCKER_IMAGE=unienv-sim-mujoco:local \
  python -m pytest packages/unienv-sim/tests/test_host_nodes.py -k docker_mujoco_host
```
