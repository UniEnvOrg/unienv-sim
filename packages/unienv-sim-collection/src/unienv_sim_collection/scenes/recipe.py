"""Progressive assembly of a tabletop scene, without a task or reset policy."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from math import cos, radians, sin
from typing import Any, Literal, Protocol

from unienv_sim.scene import CameraOutput, Lighting, ObjectSpec, Pose

from .sensors import ZedModel, ZedResolution, zed_camera
from .table import TableHandle, TableRecipe, plane, table


class _Embodiment(Protocol):
    def attach(self, world, *, base_pose: Pose, owner=None,
               target_interpolation: Literal["linear"] | None = None) -> Any: ...


@dataclass(frozen=True)
class TabletopHandles:
    floor: str
    table: TableHandle
    robot: Any
    objects: tuple[str, ...]
    cameras: tuple[str, ...]


@dataclass(frozen=True)
class TabletopRecipe:
    """Build floor, table, optional embodiment and authored objects, then ZED cameras.

    The returned handles are available before freeze, for task composition.
    Catalog selection, clutter and task/reset behaviour belong to later builders.
    """

    table: TableRecipe = field(default_factory=TableRecipe)
    robot: _Embodiment | None = None
    objects: Sequence[ObjectSpec] | None = None
    lighting: Lighting | None = None
    cameras: Sequence[ZedModel] = ("zed_mini",)

    def build(
        self, world, *, owner="base", resolution: ZedResolution = "HD720",
        outputs: Sequence[CameraOutput] | Mapping[CameraOutput, str | None] = ("rgb", "depth"),
        target_interpolation: Literal["linear"] | None = None,
    ) -> TabletopHandles:
        if self.lighting is not None:
            world.scene.set_lighting(self.lighting, owner=owner)
        floor = plane(world, owner=owner)
        support = table(world, "table", self.table, owner=owner)
        # Preserve the call signature for custom robots on the default path.
        options = {} if target_interpolation is None else {"target_interpolation": target_interpolation}
        robot = (None if self.robot is None else
                 self.robot.attach(world, base_pose=support.edge_pose("south", 0.10), owner=owner, **options))
        objects = self.objects or ()
        for obj in objects:
            world.scene.add_object(obj, owner=owner)
        names = []
        # OpenCV camera looks down and toward +Y, with +X on the right.
        tilt = radians(137) / 2
        h = self.table.size[2]
        span = max(self.table.size[:2])
        for model in self.cameras:
            spec = zed_camera(world, model, model, pose=Pose((0, -1.5 * span, h + 1.6 * span),
                                                            (cos(tilt), -sin(tilt), 0, 0)),
                              outputs=outputs, resolution=resolution, owner=owner)
            names.append(spec.name)
        return TabletopHandles(floor, support, robot, tuple(obj.name for obj in objects), tuple(names))
