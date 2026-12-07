# Blender renderer for UniEnv Sim

Cycles and EEVEE, hosted through UniEnv RPC. The plugin spec imports on Python 3.10+; only the Blender host needs Python 3.13 and the `bpy` wheel.

Run from the `unienv-sim` checkout, with the compatible UniEnvPy checkout alongside it:

```sh
micromamba create -y -n unienv-sim-blender -c defaults python=3.13 pip
micromamba run -n unienv-sim-blender python -m pip install 'bpy==5.3.0'
micromamba run -n unienv-sim-blender python -m pip install -e ../UniEnvPy \
  -e 'packages/unienv-sim[mesh]' -e 'packages/unienv-sim-blender[sim]'

# Task environment: declare the plugin without installing bpy here.
micromamba run -n unienv-sim python -m pip install -e ../UniEnvPy \
  -e 'packages/unienv-sim[mesh,mjcf]' -e 'packages/unienv-sim-mujoco[sim]' \
  -e packages/unienv-sim-blender
CUDA_VISIBLE_DEVICES=0 micromamba run -n unienv-sim python examples/remote_blender.py
```

The `sim` extra installs the pinned `bpy` wheel and OpenEXR. The renderer needs Blender's native runtime libraries and, for EEVEE, functioning headless graphics (EGL on Linux); CUDA Cycles needs a compatible NVIDIA driver. `UNIENV_BLENDER_CYCLES_DEVICE` selects `AUTO` (CUDA if present, otherwise CPU), `CPU`, `CUDA` or `OPTIX`. EEVEE uses the GPU backend selected by `bpy` at process startup; the frame metadata records the actual API and GPU. `UNIENV_BLENDER_CYCLES_SAMPLES` (default 8), `UNIENV_BLENDER_EEVEE_SAMPLES` (default 16) and `UNIENV_BLENDER_THREADS` tune the host. Cycles uses OpenImageDenoise. Large outputs are written as uncompressed compositor passes to private temporary storage (`/dev/shm` if available) because `bpy` does not expose these passes as in-memory arrays in a headless job.
