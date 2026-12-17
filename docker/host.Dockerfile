# syntax=docker/dockerfile:1
# Build with the UniEnv and XBArray checkouts as named contexts. See docker/README.md.
ARG PYTHON_VERSION=3.13
FROM python:${PYTHON_VERSION}-slim-bookworm
ARG BACKEND=blender
ARG MUJOCO_FAMILY=4.1.0
RUN apt-get update && apt-get install -y --no-install-recommends \
      libegl1 libgl1 libglib2.0-0 libgomp1 libopengl0 libsm6 libvulkan1 \
      libx11-6 libxcursor1 libxi6 libxinerama1 libxkbcommon0 libxrandr2 libxxf86vm1 \
    && rm -rf /var/lib/apt/lists/*
# Bind build inputs so source checkouts and wheel build caches are not shipped.
RUN --mount=type=bind,from=xbarray,target=/src/xbarray,rw \
    --mount=type=bind,from=unienv,target=/src/unienv,rw \
    --mount=type=bind,source=packages,target=/src/packages,rw \
    --mount=type=bind,source=docker/mujoco-constraints.txt,target=/src/mujoco-constraints.txt \
    --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -c /src/mujoco-constraints.txt /src/xbarray '/src/unienv[network]' '/src/packages/unienv-sim[mesh,mjcf]' \
      "/src/packages/unienv-sim-${BACKEND}[sim]" mujoco
ENTRYPOINT ["python", "-m", "unienv_sim"]
