"""Debug drawing, opt-in.

``world.viz`` calls are no-ops (and cost nothing) unless a consumer is enabled: the viewer, a camera's
``rgb_debug`` output, or a backend's own window. Primitives are in world coordinates, per environment
(``mask``), with a lifetime: one frame (default) or until ``clear``. They reach camera images natively
only through renderers with ``debug_draw_separate_pass``; otherwise the core overlay rasterizes them and
keeps the pixels nearer than the scene depth. They never appear in ``rgb``.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence, Tuple

Color = Tuple[float, float, float, float]


class Viz:
    @property
    def enabled(self) -> bool:
        raise NotImplementedError

    def arrow(self, start: Any, end: Any, *, color: Color = (1, 0, 0, 1), width: float = 0.005,
              mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def frame(self, pose: Any, *, scale: float = 0.1, mask: Any = None, persistent: bool = False,
              name: Optional[str] = None) -> None: ...
    def points(self, positions: Any, *, color: Color = (0, 1, 0, 1), size: float = 0.005,
               mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def lines(self, segments: Any, *, color: Color = (1, 1, 0, 1), width: float = 0.003,
              mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def sphere(self, center: Any, radius: float, *, color: Color = (0, 0, 1, 0.5),
               mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def mesh(self, vertices: Any, faces: Any, *, color: Color = (0.7, 0.7, 0.7, 1),
             mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def text(self, position: Any, text: str, *, color: Color = (1, 1, 1, 1),
             mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None: ...
    def clear(self, name: Optional[str] = None) -> None: ...
