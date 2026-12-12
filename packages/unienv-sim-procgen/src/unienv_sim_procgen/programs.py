"""Data-only starter room programs. Lengths and clearances are in metres."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RoomProgram:
    name: str
    width: tuple[float, float]
    depth: tuple[float, float]
    height: tuple[float, float]
    furniture: tuple[tuple[str, int], ...]
    scatter: tuple[tuple[str, int], ...]
    floors: tuple[str, ...]
    walls: tuple[str, ...] = ('white_plaster_02',)
    ceilings: tuple[str, ...] = ('white_plaster_02',)
    sky: tuple[str, ...] = ('school_quad',)
    temperature: int = 3500
    lux: int = 280
    exposure: float = 7.25
    walkway: float = 0.48
    door: bool = True
    window: bool = True


PROGRAMS = {
    'kitchen': RoomProgram(
        'kitchen',
        (4.6, 5.2),
        (3.9, 4.6),
        (2.7, 3.0),
        (('refrigerator', 1), ('cabinet', 3), ('wall_art', 1)),
        (('microwave', 1), ('toaster', 1), ('planter', 2), ('vase', 1)),
        ('interior_tiles',),
        temperature=4000,
        lux=360,
    ),
    'living_room': RoomProgram(
        'living_room',
        (4.3, 5.0),
        (3.9, 4.6),
        (2.7, 3.0),
        (('sofa', 1), ('coffee_tables', 1), ('end_tables', 1), ('chair', 1), ('wall_art', 2)),
        (('vase', 1), ('paper_product', 1), ('planter', 1)),
        ('oak_wood_planks',),
        temperature=3550,
        lux=210,
        exposure=6.75,
    ),
    'office': RoomProgram(
        'office',
        (3.9, 4.6),
        (3.6, 4.2),
        (2.65, 2.9),
        (('desk', 1), ('chair', 1), ('cabinet', 1), ('wall_art', 2)),
        (('monitor', 1), ('paper_product', 2), ('planter', 1), ('vase', 1)),
        ('oak_wood_planks',),
        temperature=4200,
        lux=340,
    ),
}
