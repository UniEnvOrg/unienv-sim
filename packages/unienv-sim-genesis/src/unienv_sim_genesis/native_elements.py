"""Genesis 1.4 native sensor handlers (before Scene.build)."""

import numpy as np


def sensor(context, element):
    import genesis as gs
    from genesis.options.sensors.raycaster import RaycastPattern
    from genesis.utils.geom import quat_to_xyz
    from unienv_sim.nodes.sensors import _pose
    from unienv_sim.scene import Pose

    data = element.data
    kind = data.get("type")
    extras = {"imu": set(), "contact_force": set(), "range": {"directions", "max_range"}}.get(kind)
    if extras is None:
        raise ValueError(f"unsupported Genesis sensor type {kind!r}")
    required = {"type", "mount"} | extras
    if not required <= data.keys() <= (required | {"position", "quat"}):
        raise ValueError(f"expected {sorted(required)} plus optional position and quat; got {sorted(data)}")
    mount = data["mount"]
    if not isinstance(mount, list) or len(mount) != 2 or any(not isinstance(s, str) or not s for s in mount):
        raise ValueError("mount must be [entity, link]")
    entity, link = mount
    if entity not in context.world._loaded or not any(obj.name == entity for obj in (*context.world.scene.objects, *context.world.scene.robots)):
        raise ValueError(f"no ordinary rigid entity {entity!r}")
    native, ir, _ = context.world._loaded[entity]
    pose = _pose(Pose(data.get("position", (0., 0., 0.)), data.get("quat", (1., 0., 0., 0.))))
    euler = quat_to_xyz(np.asarray(pose.quat), rpy=True, degrees=True)
    opts = {"entity_idx": native.idx, "link_idx_local": native.get_link(link).idx_local,
            "pos_offset": pose.position, "euler_offset": tuple(euler)}
    if kind == "imu":
        return context.builder.add_sensor(gs.sensors.IMU(**opts))
    if kind == "contact_force":
        return context.builder.add_sensor(gs.sensors.ContactForce(**opts))
    if next(l for l in ir.links if l.name == link).collisions:
        raise ValueError("Genesis Raycaster cannot exclude the mounting link; use an empty mount link or impl='generic'")
    for other, _, _ in context.world._loaded.values():
        if getattr(other.material, "use_visual_raycasting", False):
            raise ValueError("Genesis Raycaster includes opted-in visual geometry; use impl='generic' for collision-only rays")
    directions = np.asarray(data["directions"], dtype=float)
    far = data["max_range"]
    if (directions.ndim != 2 or directions.shape[1] != 3 or not len(directions)
            or not np.allclose(np.linalg.norm(directions, axis=-1), 1) or not np.isfinite(far) or far <= 0):
        raise ValueError("expected unit directions with shape (R,3) and positive finite max_range")

    class Pattern(RaycastPattern):
        def _get_return_shape(self):
            return (len(directions),)

        def compute_ray_dirs(self):
            self._ray_dirs[:] = self._ray_dirs.new_tensor(directions)

    return context.builder.add_sensor(gs.sensors.Raycaster(**opts, pattern=Pattern(), max_range=far,
                                                           no_hit_value=float("inf"), return_points=False))
