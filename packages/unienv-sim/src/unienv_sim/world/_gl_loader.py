"""Shared Linux offscreen-GL setup; must run before importing native renderers."""
from ctypes.util import find_library
from functools import lru_cache
import os
import subprocess
import sys

from .graphics import GraphicsUnavailable


def software_gl(name):
    return any(word in name.lower() for word in ("llvmpipe", "softpipe", "swrast", "software rasterizer", "swiftshader"))


@lru_cache(maxsize=8)
def _probe(platform, egl_driver, egl_device):
    if not sys.platform.startswith("linux"):
        return f"{platform} is implemented only on Linux"
    library = "OSMesa" if platform == "osmesa" else "EGL"
    if not find_library(library):
        return f"lib{library} is not installed"
    root = "mujoco.osmesa" if platform == "osmesa" else "mujoco.egl"
    # Use a clean interpreter. Importing PyOpenGL binds its platform until exit,
    # and probing EGL in the caller could disturb a live renderer's display.
    command = (f"from {root} import GLContext; from OpenGL import GL; "
               "c = GLContext(16, 16); c.make_current(); "
               "print(GL.glGetString(GL.GL_RENDERER).decode()); c.free()")
    env = dict(os.environ, MUJOCO_GL=platform, PYOPENGL_PLATFORM=platform)
    if egl_driver is None:
        env.pop("__EGL_VENDOR_LIBRARY_FILENAMES", None)
    else:
        env["__EGL_VENDOR_LIBRARY_FILENAMES"] = egl_driver
    if egl_device is None:
        env.pop("MUJOCO_EGL_DEVICE_ID", None)
    else:
        env["MUJOCO_EGL_DEVICE_ID"] = egl_device
    try:
        result = subprocess.run([sys.executable, "-c", command], env=env, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"{platform} context probe failed: {exc}"
    if result.returncode:
        return f"{platform} context probe failed: " + (result.stderr.strip().splitlines() or [str(result.returncode)])[-1]
    if platform == "egl" and software_gl(result.stdout):
        return f"EGL found only software rendering ({result.stdout.strip()})"
    return None


def gl_unavailable(api, *, egl_device=None):
    platform = api.removeprefix("opengl-")
    return _probe(platform, os.environ.get("__EGL_VENDOR_LIBRARY_FILENAMES"), egl_device if egl_device is not None else os.environ.get("MUJOCO_EGL_DEVICE_ID"))


def set_gl_loader(backend, api):
    platform = api.removeprefix("opengl-")
    pygl = sys.modules.get("OpenGL.platform")
    if pygl is not None:
        loaded = type(pygl.PLATFORM).__module__.rsplit(".", 1)[-1]
        # Genesis can import PyOpenGL with GLX on a machine with a display; EGL
        # and OSMesa are deliberately selected here for headless UniEnv cameras.
        if loaded != platform:
            raise GraphicsUnavailable(f"{backend}: requested {api} but PyOpenGL already uses {loaded}; "
                                      f"available in this process: opengl-{loaded}. Use a fresh process to switch.")
    classic = sys.modules.get("mujoco.rendering.classic.gl_context")
    if classic is not None:
        context = getattr(classic, "GLContext", None)
        loaded = context.__module__.rsplit(".", 1)[-1] if context is not None else "disabled"
        if backend == "mujoco" and loaded != platform:
            raise GraphicsUnavailable(f"{backend}: requested {api} but MuJoCo already uses {loaded}; "
                                      f"available in this process: opengl-{loaded}. Use a fresh process to switch.")
    os.environ.update(MUJOCO_GL=platform, PYOPENGL_PLATFORM=platform)


def gl_driver_metadata(api, gpu=None):
    """Read actual driver identity with the caller's GL context current."""
    from OpenGL import GL

    result = {"render_api": api, "render_device": "cpu" if api == "opengl-osmesa" else "gpu:opengl", "render_gpu": gpu}
    for token, key in ((GL.GL_RENDERER, "render_hardware"), (GL.GL_VENDOR, "render_vendor")):
        if raw := GL.glGetString(token):
            result[key] = raw.decode(errors="replace")
    if api == "opengl-egl" and software_gl(result.get("render_hardware", "")):
        raise GraphicsUnavailable(f"{api}: selected software driver {result['render_hardware']!r}, not a GPU")
    return result
