"""Shared MuJoCo import-time policy; never imports a simulator or a GL loader."""
import os


def default_mujoco_gl() -> None:
    """Choose a headless default without overriding an explicit GL platform."""
    os.environ.setdefault("MUJOCO_GL", "egl")
