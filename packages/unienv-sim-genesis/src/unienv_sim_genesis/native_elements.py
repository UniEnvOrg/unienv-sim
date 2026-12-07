"""Genesis 1.4 native sensor handlers (before Scene.build)."""

import numpy as np

from ._upstream import raycast_pattern


def sensor(context, element):
    import genesis as gs
    from genesis.utils.geom import quat_to_xyz
    from unienv_sim.nodes.sensors import normalized_sensor_pose
    from unienv_sim.scene import Pose

    data = element.data
    kind = data.get("type")
    if kind == "joint_torque":
        if set(data) != {"type", "entity", "joints"}:
            raise ValueError("expected entity and canonical joint names")
        from unienv_sim.nodes.generic import _match

        native, ir, names = context.world._loaded[data["entity"]]
        canonical = tuple(j.name for j in ir.movable_joints)
        selected = [canonical[i] for i in _match(canonical, data["joints"])]
        ids = tuple(int(native.get_joint(names.get(name, (name,))[0]).dofs_idx_local[0]) for name in selected)
        return context.builder.add_sensor(gs.sensors.JointTorque(entity_idx=native.idx, dofs_idx_local=ids))
    if kind == "contact_component":
        from ._asset_parity import PHYSICS_ADAPTER_RULES
        from .components import _body_indices

        if set(data) != {"type", "entity", "bodies"}:
            raise ValueError("expected entity and body selectors for Contact")
        native, ir, _ = context.world._loaded[data["entity"]]
        names = tuple(link.name for link in ir.links)
        selected = [names[i] for i in _body_indices(names, data["bodies"])]
        sensors = {}
        for name in selected:
            opts = dict(entity_idx=native.idx, link_idx_local=native.get_link(name).idx_local)
            sensors[name] = context.builder.add_sensor(gs.sensors.ContactForce(**opts))
        context.world._parity.add(PHYSICS_ADAPTER_RULES.decide("physics.genesis.contact_force", f"component/{element.name}",
                                 consumer="genesis:physics", role="physics"))
        return sensors
    extras = {"imu": set(), "range": {"directions", "max_range"}, "contact": set(), "contact_force": set(),
              "tactile": {"size", "shape", "depth"}}.get(kind)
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
    pose = normalized_sensor_pose(Pose(data.get("position", (0., 0., 0.)), data.get("quat", (1., 0., 0., 0.))))
    euler = quat_to_xyz(np.asarray(pose.quat), rpy=True, degrees=True)
    opts = {"entity_idx": native.idx, "link_idx_local": native.get_link(link).idx_local,
            "pos_offset": pose.position, "euler_offset": tuple(euler)}
    if kind == "imu":
        return context.builder.add_sensor(gs.sensors.IMU(**opts))
    if kind == "contact":
        return context.builder.add_sensor(gs.sensors.Contact(entity_idx=native.idx, link_idx_local=opts["link_idx_local"]))
    if kind == "contact_force":
        return context.builder.add_sensor(gs.sensors.ContactForce(entity_idx=native.idx, link_idx_local=opts["link_idx_local"]))
    if kind == "tactile":
        ny, nx = data["shape"]
        sx, sy = data["size"]
        x = (np.arange(nx) + .5) * sx / nx - sx / 2
        y = (np.arange(ny) + .5) * sy / ny - sy / 2
        xx, yy = np.meshgrid(x, y)
        positions = np.stack((xx, yy, np.zeros_like(xx)), axis=-1)
        from scipy.spatial.transform import Rotation

        # The 1.4.6 probe kernel uses link-local coordinates, not sensor offsets.
        local = Rotation.from_quat(pose.quat, scalar_first=True).apply(positions.reshape(-1, 3))
        local = (local + pose.position).reshape(ny, nx, 3)
        return context.builder.add_sensor(gs.sensors.KinematicTaxel(entity_idx=native.idx,
            link_idx_local=opts["link_idx_local"], probe_local_pos=local,
            probe_radius=data["depth"] / 2, shear_scalar=0., twist_scalar=0.))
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

    return context.builder.add_sensor(gs.sensors.Lidar(**opts, pattern=raycast_pattern(directions), max_range=far,
                                                           no_hit_value=float("inf"), return_points=False))
