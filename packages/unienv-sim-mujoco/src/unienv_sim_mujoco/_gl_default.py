"""MuJoCo selects its classic GL loader on the first engine import."""

import os


def default_gl() -> None:
    os.environ.setdefault("MUJOCO_GL", "egl")
