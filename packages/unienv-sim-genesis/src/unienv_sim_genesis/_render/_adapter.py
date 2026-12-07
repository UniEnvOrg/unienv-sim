"""Native hooks used by the shared camera router."""

from abc import ABC, abstractmethod
from weakref import proxy

from unienv_sim.plugins.torch_cuda import cuda_metadata


class CameraAdapter(ABC):
    name: str
    needs_calibration = False
    rebuild_count = 0
    geometry_changed = None

    def __init__(self, cameras, scene, sample):
        self.cameras = proxy(cameras)
        self.native = {}

    def scene_renderer(self):
        """Override the Scene's default Rasterizer when the adapter requires it."""
        return None

    def prepare_scene(self, scene):
        """Set native resources that must exist before adding any cameras."""

    def fit_canvases(self, canvases):
        """Adjust this variant's name → (width, height, focal length) map."""

    def graphics_metadata(self, scene):
        world = self.cameras.world
        return cuda_metadata(world.graphics_paths[self.name][0], world.device)

    def finalize(self, scene):
        """Bind native resources after Scene.build, before segmentation setup."""

    def register(self, metadata):
        """Register shared resources after a successful build."""

    def release(self):
        """Unregister resources after the native scene is destroyed."""

    def invalidate_pose(self, name):
        """Drop a cached native pose, if held by this adapter."""

    @abstractmethod
    def add_camera(self, name, scene, options): ...

    @abstractmethod
    def apply_lighting(self, scene, rig): ...

    @abstractmethod
    def render(self, group, rows, data): ...
