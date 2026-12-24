"""Shared Linux offscreen-GL setup; must run before importing native renderers."""
import os
import subprocess
import sys
from ctypes.util import find_library
from functools import lru_cache

from .graphics import GraphicsUnavailable
_MAX_CONTEXT_PROBES = 8


def software_gl(name):
    return any(word in name.lower() for word in ("llvmpipe", "softpipe", "swrast", "software rasterizer", "swiftshader"))


@lru_cache(maxsize=_MAX_CONTEXT_PROBES)
def _probe(platform, egl_driver, egl_device, probe_command, environment, timeout):
    if not sys.platform.startswith("linux"):
        return f"{platform} is implemented only on Linux"
    library = "OSMesa" if platform == "osmesa" else "EGL"
    if not find_library(library):
        return f"lib{library} is not installed"
    # Use a clean interpreter. Importing PyOpenGL binds its platform until exit,
    # and probing EGL in the caller could disturb a live renderer's display.
    env = dict(os.environ, PYOPENGL_PLATFORM=platform)
    env.update(environment)
    if egl_driver is None:
        env.pop("__EGL_VENDOR_LIBRARY_FILENAMES", None)
    else:
        env["__EGL_VENDOR_LIBRARY_FILENAMES"] = egl_driver
    try:
        result = subprocess.run([sys.executable, "-c", probe_command, egl_device or ""],
                                env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        # A transient cold start must not poison the process-wide capability cache.
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        return f"{platform} context probe failed: {exc}"
    if result.returncode:
        return f"{platform} context probe failed: " + (result.stderr.strip().splitlines() or [str(result.returncode)])[-1]
    if platform == "egl" and software_gl(result.stdout):
        return f"EGL found only software rendering ({result.stdout.strip()})"
    return None


def gl_unavailable(api, probe_command, *, egl_device=None, environment=(), timeout=15):
    """Return the reason a clean process could not create the requested context."""
    platform = api.removeprefix("opengl-")
    try:
        return _probe(platform, os.environ.get("__EGL_VENDOR_LIBRARY_FILENAMES"),
                      egl_device, probe_command, tuple(environment), timeout)
    except subprocess.TimeoutExpired:
        return f"{platform} context probe timed out after {timeout} seconds"


def configure_gl_loader(backend_name, api, *, check_loaded=None, environment=None):
    """Select a PyOpenGL platform; optionally check a native adapter and set its environment."""
    platform = api.removeprefix("opengl-")
    pygl = sys.modules.get("OpenGL.platform")
    if pygl is not None:
        loaded = type(pygl.PLATFORM).__module__.rsplit(".", 1)[-1]
        # PyOpenGL 4 serves both EGL and GLX from one platform, chosen per context.
        usable = ("egl", "glx") if loaded == "linux" else (loaded,)
        if platform not in usable:
            raise GraphicsUnavailable(f"{backend_name}: requested {api} but PyOpenGL already uses {loaded}; "
                                      f"available in this process: {', '.join('opengl-' + p for p in usable)}. "
                                      "Use a fresh process to switch.")
    if check_loaded is not None:
        check_loaded(platform)
    os.environ["PYOPENGL_PLATFORM"] = platform
    if environment is not None:
        os.environ.update(environment(platform))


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
