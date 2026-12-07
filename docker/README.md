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

Blender GPU rendering needs NVIDIA Container Toolkit on Linux. `HostConfig`
passes `--gpus` and enables the NVIDIA graphics libraries for EEVEE. MuJoCo's
physics here runs on CPU. Outside the built-in conformance fixtures, mount
verbatim assets and textures with `HostConfig.mounts` at the same absolute paths.
