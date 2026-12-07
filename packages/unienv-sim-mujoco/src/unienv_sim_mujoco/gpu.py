"""Process-local loader selection and render-device provenance (Linux)."""

from contextlib import contextmanager
import ctypes as c
from ctypes.util import find_library
from functools import lru_cache
import os
import json
from pathlib import Path
import subprocess
import sys
from threading import RLock


_EGL = Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json")
_VK = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
_LOCK = RLock()
_egl_choice = None


@lru_cache(maxsize=1)
def _nvidia():
    if not sys.platform.startswith("linux"):
        return {}
    try:
        output = subprocess.run(["nvidia-smi", "--query-gpu=index,name,pci.device_id",
                                 "--format=csv,noheader"], check=True, capture_output=True, text=True, timeout=3).stdout
        devices = {}
        for line in output.splitlines():
            i, name, ident = (s.strip() for s in line.split(",", maxsplit=2))
            code = int(ident, 16)
            devices[int(i)] = (name, f"{code & 0xffff:04x}:{code >> 16:04x}")
        return devices
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def validate_gpu(value):
    if value not in (None, "auto", "system") and (type(value) is not int or value < 0):
        raise ValueError("mujoco: render_gpu must be an NVIDIA index, 'auto', or 'system'")
    return value


def _selection(value, variant):
    explicit = type(value) is int
    if variant == "gl":
        configured = any(k in os.environ for k in ("MUJOCO_EGL_DEVICE_ID", "__EGL_VENDOR_LIBRARY_FILENAMES"))
        using_egl = os.environ.get("MUJOCO_GL", "egl").lower() == "egl"
        possible = _EGL.exists() and using_egl
    else:
        configured = any(k in os.environ for k in ("VK_ICD_FILENAMES", "VK_DRIVER_FILES", "MESA_VK_DEVICE_SELECT",
                                                   "VK_LOADER_DEVICE_SELECT"))
        possible = _VK.exists()
    if not explicit and (value == "system" or configured or not possible):
        return {}, None
    devices = _nvidia()
    if not explicit and 0 not in devices:
        return {}, None
    requested = value if explicit else 0
    if not possible or requested not in devices:
        raise ValueError(f"mujoco.{variant}: NVIDIA render_gpu={requested} needs the Linux NVIDIA graphics driver")
    name, pci = devices[requested]
    if variant == "gl":
        environ = {"__EGL_VENDOR_LIBRARY_FILENAMES": str(_EGL), "MUJOCO_EGL_DEVICE_ID": str(requested)}
    else:
        vendor, device = pci.split(":")
        environ = {"VK_DRIVER_FILES": str(_VK), "VK_ICD_FILENAMES": str(_VK),
                   "MESA_VK_DEVICE_SELECT": pci + "!", "VK_LOADER_DEVICE_SELECT": f"0x{vendor}:0x{device}"}
    return environ, (requested, name, pci)


@contextmanager
def _environment(settings):
    before = {k: os.environ.get(k) for k in settings}
    try:
        os.environ.update(settings)
        yield
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def make_classic(model, width, height, max_geom, gpu):
    from .model import mj

    global _egl_choice
    settings, wanted = _selection(gpu, "gl")
    with _LOCK, _environment(settings):
        if wanted and _egl_choice is not None and _egl_choice != wanted[0]:
            raise ValueError("mujoco.gl: EGL device is process-wide; select a different GPU in another process")
        renderer = mj.Renderer(model, width=width, height=height, max_geom=max_geom)
        try:
            native = mj.MjrRendererInfo()
            mj.mjr_getRendererInfo(native)
            metadata = {"render_api": native.backend or "opengl"}
            if os.environ.get("MUJOCO_GL", "egl").lower() in {"egl", "glfw", "glx", "osmesa", "enable"}:
                from OpenGL import GL

                for token, field in ((GL.GL_RENDERER, "render_device"), (GL.GL_VENDOR, "render_vendor")):
                    val = GL.glGetString(token)
                    if val:
                        metadata[field] = val.decode(errors="replace")
            if wanted:
                if wanted[1] not in metadata.get("render_device", ""):
                    raise RuntimeError(f"mujoco.gl: requested {wanted[1]}, EGL selected {metadata.get('render_device')!r}; "
                                       "select the device before any other EGL context is created")
                _egl_choice = wanted[0]
                metadata["render_gpu"] = wanted[0]
            else:
                metadata.setdefault("render_device", "OpenGL driver did not report a device")
            return renderer, metadata
        except BaseException:
            renderer.close()
            raise


class _InstanceInfo(c.Structure):
    # VkInstanceCreateInfo, with no extensions or layers explicitly enabled.
    _fields_ = [("type", c.c_int), ("next", c.c_void_p), ("flags", c.c_uint32), ("app", c.c_void_p),
                ("layers", c.c_uint32), ("layer_names", c.c_void_p),
                ("extensions", c.c_uint32), ("extension_names", c.c_void_p)]


def _vulkan_devices():
    """Verify the driver's device filter. MuJoCo 4.0.1 does not expose VkPhysicalDevice."""
    lib = find_library("vulkan")
    if not lib:
        return []
    vk = c.CDLL(lib)
    instance = c.c_void_p()
    if vk.vkCreateInstance(c.byref(_InstanceInfo(1)), None, c.byref(instance)) != 0:
        return []
    try:
        count = c.c_uint32()
        if vk.vkEnumeratePhysicalDevices(instance, c.byref(count), None) != 0:
            return []
        devices = (c.c_void_p * count.value)()
        if vk.vkEnumeratePhysicalDevices(instance, c.byref(count), devices) != 0:
            return []
        result = []
        for device in devices:
            # VkPhysicalDeviceProperties starts with 5 uint32s followed by
            # deviceName[256]. Leave ample room for limits and sparse props.
            buf = (c.c_uint64 * 512)()
            vk.vkGetPhysicalDeviceProperties(c.c_void_p(device), c.byref(buf))
            data = bytes(buf)
            result.append(data[20:276].split(b"\0", 1)[0].decode(errors="replace"))
        return result
    finally:
        vk.vkDestroyInstance(instance, None)


# Filament contexts are shared for process lifetime. On NVIDIA, destroying a
# Vulkan Filament engine can terminate the EGL display of other live GL worlds.
_contexts = {}


def filament_context(gpu):
    from mujoco import mjrf

    settings, wanted = _selection(gpu, "filament")
    with _LOCK, _environment(settings):
        key = tuple(os.environ.get(k) for k in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "MESA_VK_DEVICE_SELECT",
                                                "VK_LOADER_DEVICE_SELECT", "VK_INSTANCE_LAYERS", "NODEVICE_SELECT"))
        if key not in _contexts:
            # NVIDIA's vkDestroyInstance from a probe can terminate the EGL
            # display of live classic worlds. Probe in an isolated process.
            try:
                probe = subprocess.run([sys.executable, "-c", "from unienv_sim_mujoco.gpu import _vulkan_devices; "
                                        "import json; print(json.dumps(_vulkan_devices()))"],
                                       check=True, capture_output=True, text=True, timeout=10)
                devices = json.loads(probe.stdout)
            except (OSError, ValueError, subprocess.SubprocessError):
                devices = []
            if wanted and devices != [wanted[1]]:
                raise RuntimeError(f"mujoco.filament: could not isolate {wanted[1]!r}; Vulkan sees {devices!r}. "
                                   "Check the NVIDIA ICD and the Mesa device-select layer.")
            metadata = {"render_api": "vulkan", "render_device": devices[0] if len(devices) == 1 else
                        "Vulkan driver selected (device identity not exposed by MuJoCo)"}
            if wanted:
                metadata.update(render_gpu=wanted[0], render_vendor="NVIDIA")
            try:
                context = mjrf.Context(mjrf.ContextConfig(graphics_api=mjrf.GraphicsApi.GRAPHICS_API_VULKAN))
            except RuntimeError as exc:
                raise RuntimeError("mujoco.filament requires a working headless Vulkan driver") from exc
            _contexts[key] = context, metadata
        return _contexts[key]
