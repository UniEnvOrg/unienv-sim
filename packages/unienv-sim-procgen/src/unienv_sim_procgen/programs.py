"""Data-only starter room programs. Lengths and clearances are in metres."""

from dataclasses import dataclass

from .workstation import WorkstationSpec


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
    sky: tuple[str, ...] = ('kloofendal_48d_partly_cloudy',)
    temperature: int = 3500
    lux: int = 280
    exposure: float = 7.25
    walkway: float = 0.48
    door: bool = True
    door_hinge: str = 'west'
    door_ajar_deg: float = 32.0
    window: bool = True
    paints: tuple[tuple[float, float, float], ...] = (
        (0.48, 0.58, 0.51),
        (0.68, 0.54, 0.42),
        (0.42, 0.54, 0.66),
    )
    # Allow one fewer item than the quota, retaining at least one.
    variable_decor: tuple[str, ...] = ('wall_art', 'mug', 'bowl', 'paper_product')
    max_ceiling_items: int = 1
    workstation: WorkstationSpec | None = None


PROGRAMS = {
    'kitchen': RoomProgram(
        'kitchen',
        (4.6, 5.2),
        (3.9, 4.6),
        (2.7, 3.0),
        (
            ('corner_120', 1),
            ('base_60', 3),
            ('drawers_60', 2),
            ('sink_80', 1),
            ('wall_60', 4),
            ('refrigerator', 1),
            ('wall_art', 2),
        ),
        (
            ('microwave', 1),
            ('toaster', 1),
            ('kettle', 1),
            ('plate', 1),
            ('bowl', 1),
            ('mug', 2),
            ('planter', 1),
        ),
        ('interior_tiles', 'oak_wood_planks', 'kitchen_wood'),
        temperature=4600,
        lux=360,
    ),
    'bedroom': RoomProgram(
        'bedroom',
        (4.9, 5.4),
        (4.65, 5.1),
        (2.7, 3.0),
        (('bed', 1), ('nightstand', 2), ('wardrobe', 1), ('dresser', 1), ('rug', 1), ('wall_art', 2)),
        (('lamp', 2), ('planter', 1), ('book', 1), ('vase', 1)),
        ('oak_wood_planks', 'kitchen_wood'),
        temperature=3500,
        lux=240,
        exposure=6.75,
    ),
    'dining': RoomProgram(
        'dining',
        (4.7, 5.3),
        (4.6, 5.0),
        (2.7, 3.0),
        (('dining_table', 1), ('dining_chair', 6), ('dresser', 1), ('wall_art', 3)),
        (('plate', 6), ('vase', 1), ('planter', 1), ('bowl', 2)),
        ('kitchen_wood', 'oak_wood_planks'),
        temperature=3800,
        lux=300,
    ),
    'living_room': RoomProgram(
        'living_room',
        (4.3, 5.0),
        (3.9, 4.6),
        (2.7, 3.0),
        (
            ('sofa', 1),
            ('tv_stand', 1),
            ('coffee_tables', 1),
            ('armchair', 1),
            ('end_tables', 2),
            ('shelving_unit', 1),
            ('wall_art', 3),
        ),
        (('lamp', 1), ('book', 1), ('paper_product', 1), ('vase', 1), ('planter', 1), ('mug', 1)),
        ('oak_wood_planks', 'kitchen_wood'),
        temperature=4100,
        lux=280,
        exposure=6.75,
    ),
    'office': RoomProgram(
        'office',
        (3.9, 4.6),
        (3.6, 4.2),
        (2.65, 2.9),
        (('desk', 1), ('chair', 1), ('cabinet', 1), ('wall_art', 2)),
        (
            ('monitor', 1),
            ('keyboard', 1),
            ('lamp', 1),
            ('paper_product', 2),
            ('planter', 1),
            ('vase', 1),
            ('mug', 1),
        ),
        ('oak_wood_planks', 'kitchen_wood'),
        temperature=4200,
        lux=360,
    ),
}
