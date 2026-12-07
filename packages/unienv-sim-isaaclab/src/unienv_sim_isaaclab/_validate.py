"""Isaac physics preflight. This module does not import Isaac Lab, Kit or USD."""
from unienv_sim.scene.dist import Choice, Dist, Fixed, Uniform


NEWTON_RESTITUTION = "isaaclab-newton: the MuJoCo Warp solver does not consume rigid restitution"


def _always_zero(value):
    if isinstance(value, Fixed):
        return _always_zero(value.value)
    if isinstance(value, Choice):
        return bool(len(value.options)) and all(_always_zero(option) for option in value.options)
    if isinstance(value, Uniform):
        return _always_zero(value.low) and _always_zero(value.high)
    return not isinstance(value, Dist) and bool(value == 0.)


def kit_scene(scene, assets):
    pass


def newton_scene(scene, assets):
    specs = {obj.name: obj for obj in scene.objects}
    specs.update({f"{slot.name}/{obj.name}": obj for slot in scene.slots for obj in slot.choices})
    for name, obj in specs.items():
        if obj.restitution is not None and not _always_zero(obj.restitution):
            raise ValueError(f"{NEWTON_RESTITUTION}: {name!r}, ObjectSpec.restitution")
    for name, asset in assets.items():
        for link in asset.ir.links:
            for geom in link.collisions:
                if geom.contact.restitution not in (None, 0.):
                    raise ValueError(f"{NEWTON_RESTITUTION}: {name}/{link.name}/{geom.name}")
