"""Device-native packed checkpoints for the MuJoCo family."""

from importlib.metadata import version

from unienv_sim.world.native_checkpoint import NativeCheckpoint

from .model import mj


class Checkpoint(NativeCheckpoint):
    """Attach informational engine versions to the shared array schema."""

    def __init__(self, world):
        backend = world.backend_name
        engine_versions = {"mujoco": mj.__version__}
        if backend != "mujoco":
            engines = {"mjwarp": ("mujoco-warp", "warp-lang"), "mjx": ("mujoco-mjx", "jax", "jaxlib")}[backend]
            engine_versions.update((engine, version(engine)) for engine in engines)

        super().__init__(world, engine_versions)
