"""Device-native packed checkpoints for the MuJoCo family."""

import json
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version

import numpy as np
from unienv_sim.world.native_checkpoint import NativeCheckpoint, native_layout_signature

from .model import mj


class Checkpoint(NativeCheckpoint):
    """Fingerprint the model before applying row-specific randomization."""

    def __init__(self, world, model, layout, *, capacities=None):
        backend = world.backend_name
        engine_versions = {"mujoco": mj.__version__}
        if backend != "mujoco":
            engines = {"mjwarp": ("mujoco-warp", "warp-lang"), "mjx": ("mujoco-mjx", "jax", "jaxlib")}[backend]
            engine_versions.update((engine, version(engine)) for engine in engines)

        # Model serialization is the public descriptor of the compiled graph.
        # The adapter schema and authored controls matter even if two graphs have
        # identical state widths (for instance actuator commands aliasing a DOF).
        buffer = np.zeros(mj.mj_sizeModel(model), dtype=np.uint8)
        mj.mj_saveModel(model, buffer=buffer)
        digest = sha256(buffer)
        digest.update(json.dumps({
            "format": 4, "backend": backend, "engines": engine_versions,
            "substeps": world._substeps, "capacities": capacities or {}, "slot_modes": sorted(world.slot_modes.items()),
            "parts": [(key, asdict(part.index) if part.present else None, [asdict(a) for a in part.ir.actuators])
                      for key, part in world._parts.items()],
            "schema": native_layout_signature(layout),
        }, sort_keys=True, separators=(",", ":")).encode())
        super().__init__(world, digest.digest(), engine_versions, format_version=4, immutable_arrays=backend == "mjx")
