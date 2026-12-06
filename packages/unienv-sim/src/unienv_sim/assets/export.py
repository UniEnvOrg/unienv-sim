"""Exporting whole scenes for other tools.

``export_scene`` writes a SceneSpec as one file a simulator or tool opens directly: every robot, object,
light and camera placed as sampled for one environment (``env_id``), e.g. a single MJCF to open in
MuJoCo's viewer, or a USD stage for Isaac Sim / Omniverse / Blender. Per-asset exports go through
``Asset.export``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional, Union

from ..scene.spec import SceneSpec
from .convert import ExportResult

SceneTarget = Literal["mjcf", "usd", "urdf+glb", "ir-json"]


def export_scene(scene: SceneSpec, target: SceneTarget, out_dir: Union[str, Path], *,
                 env_id: int = 0, seed: Optional[int] = None) -> ExportResult:
    """Write ``scene`` as ``target``, with distributions sampled for environment ``env_id`` under ``seed``.
    "urdf+glb" writes one URDF per robot / object plus a placement manifest (URDF has no scenes);
    "ir-json" writes the SceneSpec JSON with its assets' IR JSON, losslessly. The loss report lists what
    the target couldn't express (e.g. splats, deformables, environment maps in URDF)."""
    raise NotImplementedError
