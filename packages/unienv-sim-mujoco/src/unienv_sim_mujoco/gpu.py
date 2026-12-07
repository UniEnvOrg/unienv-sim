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
from weakref import ref


_EGL = Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json")
_VK = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
_LOCK = RLock()
_egl_choice = None


def nvidia_pci_selector(device_id):
    """Convert NVML's packed device ID to a Vulkan vendor:device selector."""
    code = int(device_id, 16)
    return f"{code & 0xffff:04x}:{code >> 16:04x}"


def nvidia_vulkan_available():
    return _VK.is_file()


def nvidia_vulkan_environment(pci):
    """Return Linux loader overrides for an available NVIDIA ICD."""
    vendor, device = pci.split(":")
    return {"VK_DRIVER_FILES": str(_VK), "VK_ICD_FILENAMES": str(_VK),
            "MESA_VK_DEVICE_SELECT": pci + "!", "VK_LOADER_DEVICE_SELECT": f"0x{vendor}:0x{device}"}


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
            devices[int(i)] = (name, nvidia_pci_selector(ident))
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
    # MuJoCo's EGL loader orders devices by CUDA_VISIBLE_DEVICES and interprets
    # MUJOCO_EGL_DEVICE_ID in that visible order. Never use a host nvidia-smi
    # index as the EGL ordinal under remapping. Let EGL choose for nonnumeric
    # UUID/MIG lists that the loader alone can interpret.
    visible = os.environ.get("CUDA_VISIBLE_DEVICES") if variant == "gl" else None
    order = None
    if visible is not None:
        try:
            order = [int(token.strip()) for token in visible.split(",")]
            if any(i < 0 for i in order):
                order = None
        except ValueError:
            order = None
        if order is None:
            if explicit:
                raise ValueError("mujoco.gl: explicit render_gpu needs numeric CUDA_VISIBLE_DEVICES; use 'system' otherwise")
            return {}, None
        if explicit and value not in order:
            raise ValueError(f"mujoco.gl: NVIDIA render_gpu={value} is not in CUDA_VISIBLE_DEVICES")
    devices = _nvidia()
    requested = value if explicit else order[0] if order else 0
    if not explicit and requested not in devices:
        return {}, None
    if not possible or requested not in devices:
        raise ValueError(f"mujoco.{variant}: NVIDIA render_gpu={requested} needs the Linux NVIDIA graphics driver")
    name, pci = devices[requested]
    if variant == "gl":
        environ = {"__EGL_VENDOR_LIBRARY_FILENAMES": str(_EGL), "MUJOCO_EGL_DEVICE_ID": str(requested if order is None else order.index(requested))}
    else:
        environ = nvidia_vulkan_environment(pci)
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


def make_classic(model, width, height, max_geom, gpu, api, surface=None):
    from .model import mj
    from unienv_sim.world._gl_loader import gl_driver_metadata

    global _egl_choice
    settings, wanted = _selection(gpu, "gl") if api == "opengl-egl" else ({}, None)
    with _LOCK, _environment(settings):
        if wanted and _egl_choice is not None and _egl_choice != wanted[0]:
            raise ValueError("mujoco.gl: EGL device is process-wide; select a different GPU in another process")
        renderer = None
        created = False
        try:
            if api == "opengl-egl":
                from mujoco.egl import GLContext
                from .egl import EglRenderer

                if surface is None:
                    surface = GLContext(width, height)
                    created = True
                renderer = EglRenderer(model, max_geom, surface)
                renderer.resize(width, height)
                with surface.as_current():
                    metadata = gl_driver_metadata(api, wanted[0] if wanted else None)
            else:
                renderer = mj.Renderer(model, width=width, height=height, max_geom=max_geom)
                metadata = gl_driver_metadata(api, None)
            if wanted:
                if wanted[1] not in metadata.get("render_hardware", ""):
                    raise RuntimeError(f"mujoco.gl: requested {wanted[1]}, EGL selected {metadata.get('render_hardware')!r}; "
                                       "select the EGL device before creating other GL contexts")
                _egl_choice = wanted[0]
            return renderer, metadata, surface
        except BaseException:
            if renderer is not None:
                renderer.close()
            if created:
                surface.free()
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


@lru_cache(maxsize=1)
def lavapipe():
    """Find an installed Mesa software ICD without depending on a distro suffix."""
    roots = [Path("/usr/share/vulkan/icd.d"), Path("/etc/vulkan/icd.d")]
    if prefix := os.environ.get("CONDA_PREFIX"):
        roots.insert(0, Path(prefix) / "share/vulkan/icd.d")
    return next((p for root in roots for p in sorted(root.glob("lvp_icd*.json"))), None)


def _vulkan_settings(device, gpu):
    if device == "cpu":
        if not (icd := lavapipe()):
            raise ValueError("mujoco.filament: Mesa lavapipe ICD is not installed")
        return {"VK_DRIVER_FILES": str(icd), "VK_ICD_FILENAMES": str(icd), "NODEVICE_SELECT": "1"}, None
    return _selection(gpu, "filament")


@lru_cache(maxsize=16)
def _probe_vulkan(loader):
    env = dict(os.environ)
    env.update({k: v for k, v in loader if v is not None})
    try:
        probe = subprocess.run([sys.executable, "-c", "from unienv_sim_mujoco.gpu import _vulkan_devices; "
                                "import json; print(json.dumps(_vulkan_devices()))"], env=env,
                               check=True, capture_output=True, text=True, timeout=10)
        return json.loads(probe.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


_VK_ENV = ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "MESA_VK_DEVICE_SELECT", "VK_LOADER_DEVICE_SELECT",
           "VK_INSTANCE_LAYERS", "NODEVICE_SELECT")


def _vulkan_probe(device, gpu):
    from unienv_sim.world._gl_loader import software_gl

    settings, wanted = _vulkan_settings(device, gpu)
    loader = tuple((k, settings.get(k, os.environ.get(k))) for k in _VK_ENV)
    devices = _probe_vulkan(loader)
    if wanted and devices != [wanted[1]]:
        return settings, wanted, devices, f"could not isolate {wanted[1]!r}; Vulkan sees {devices!r}"
    if not devices or not all(software_gl(d) == (device == "cpu") for d in devices):
        # Don't let Filament silently pick a CPU from a mixed list. Vulkan does
        # not expose Filament's actual selected device through the Python API.
        return settings, wanted, devices, f"driver did not isolate the requested device family; Vulkan sees {devices!r}"
    return settings, wanted, devices, None


def vulkan_unavailable(device, gpu):
    try:
        return _vulkan_probe(device, gpu)[-1]
    except ValueError as exc:
        return str(exc)


def filament_context(owner, gpu, device="gpu:vulkan"):
    from mujoco import mjrf

    from unienv_sim.world.graphics import GraphicsUnavailable

    settings, wanted, devices, error = _vulkan_probe(device, gpu)
    if error:
        raise GraphicsUnavailable(f"mujoco.filament: vulkan/{device} unavailable: {error}")
    with _LOCK, _environment(settings):
        key = tuple(os.environ.get(k) for k in _VK_ENV)
        pool = _contexts.setdefault(key, [])
        for i, (lease, context, metadata) in enumerate(pool):
            if lease() is None:
                pool[i] = ref(owner), context, metadata
                return context, metadata
        # MuJoCo 4.0.1 cannot render two live sets of ModelResources on the
        # same Context. Lease one engine per live world, then reuse idle ones.
        metadata = {"render_api": "vulkan", "render_device": device,
                    "render_gpu": wanted[0] if wanted else None}
        if len(devices) == 1:
            metadata["render_hardware"] = devices[0]
        if wanted:
            metadata["render_vendor"] = "NVIDIA"
        try:
            context = mjrf.Context(mjrf.ContextConfig(graphics_api=mjrf.GraphicsApi.GRAPHICS_API_VULKAN))
        except RuntimeError as exc:
            raise GraphicsUnavailable(f"mujoco.filament: unable to create vulkan/{device} context ({devices})") from exc
        pool.append((ref(owner), context, metadata))
        return context, metadata
