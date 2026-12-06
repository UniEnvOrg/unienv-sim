"""CPU import shim for the MuJoCo-family scene composer."""

import os

os.environ.setdefault("MUJOCO_GL", "egl")  # before importing MuJoCo's renderer

from unienv_sim._mujoco_scene import (
    Part, attach_entities, attach_physics, attach_visual, mj, native_id, native_spec, validate_scale,
)
