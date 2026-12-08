"""MuJoCo-family handlers for additions to an assembled MjSpec."""

from dataclasses import dataclass, replace

import numpy as np
from unienv_sim.components.contracts import contact_entity_kinds, contact_partner, select_contact_bodies, validate_contact_endpoints
from unienv_sim.nodes.generic import resolve_names
from unienv_sim.scene import AfterCompile

from .model import mj

_SITE_TYPES = {"accelerometer", "gyro", "framequat", "force", "torque", "touch", "rangefinder"}
_JOINT_TYPES = {"jointactuatorfrc", "jointpos", "jointvel"}


def fields(data, *, required, optional=()):
    if required - data.keys() or data.keys() - required - set(optional):
        raise ValueError(f"expected fields {sorted(required)} with optional {sorted(optional)}; got {sorted(data)}")


def reference(value):
    if not isinstance(value, list) or len(value) != 2 or any(not isinstance(s, str) or not s for s in value):
        raise ValueError(f"expected [entity, local name], got {value!r}")
    return value


def vector(value, size):
    result = np.asarray(value, dtype=float)
    if result.shape != (size,) or not np.all(np.isfinite(result)):
        raise ValueError(f"expected a finite length-{size} vector")
    return result


def part_for(context, entity):
    world = context.world
    part = world._ordinary.get(entity) or world._parts.get(entity)
    if part is None or part.slot or not part.present:
        raise ValueError(f"expected an ordinary built rigid entity, got {entity!r}")
    return part


@dataclass(frozen=True)
class SensorAddress:
    id: int
    address: int
    dimension: int

    @property
    def slice(self):
        return slice(self.address, self.address + self.dimension)


def _address(world, name):
    model = world.host_model
    index = model.sensor(name).id
    return SensorAddress(index, int(model.sensor_adr[index]), int(model.sensor_dim[index]))


def sensor(context, element):
    data, spec = element.data, context.builder
    kind = data.get("type")
    if kind == "partner_net_contact":
        fields(data, required={"type", "entity", "bodies", "partner"})
        entity = data["entity"]
        partner = contact_partner(entity, data["partner"])
        if partner is None:
            raise ValueError("partner_net_contact requires a partner selector")
        validate_contact_endpoints(context.backend, element.name, contact_entity_kinds(context.world.scene), entity, partner)
        observed = contact_body_names(part_for(context, entity), data["bodies"])
        partners = contact_body_names(part_for(context, partner[0]), partner[1])
        groups = add_partner_sensors(spec, element.name, observed, partners)
        return AfterCompile(lambda world: partner_reader(world.host_model, groups, world.backend, world.device,
                                                        world.batch_size))
    if kind == "body_net_contact" and context.backend == "mujoco":
        return _body_net_contact(context, element)
    if kind not in _SITE_TYPES | _JOINT_TYPES:
        raise ValueError(f"unsupported MuJoCo sensor type {kind!r}")
    enum = "JOINTACTFRC" if kind == "jointactuatorfrc" else kind.upper()
    if kind in _JOINT_TYPES:
        fields(data, required={"type", "joint"})
        entity, joint = reference(data["joint"])
        part = part_for(context, entity)
        name = part.prefix + part.joint_map.get(joint, joint)
        target = spec.joint(name)
        if target is None or target.type not in (mj.mjtJoint.mjJNT_HINGE, mj.mjtJoint.mjJNT_SLIDE):
            raise ValueError(f"joint {joint!r} of {entity!r} must be a built hinge or slide")
        objtype = mj.mjtObj.mjOBJ_JOINT
    else:
        if "site" in data:
            fields(data, required={"type", "site"})
            entity, site = reference(data["site"])
            name = part_for(context, entity).prefix + site
            if spec.site(name) is None:
                raise ValueError(f"no native site {site!r} on {entity!r}")
        else:
            fields(data, required={"type", "mount"}, optional={"position", "quat", "size"})
            entity, link = reference(data["mount"])
            parent = spec.body(part_for(context, entity).body_name(link))
            if parent is None:
                raise ValueError(f"no link {link!r} on {entity!r}")
            name = f"__unienv_sensor_site:{element.name}"
            quat = vector(data.get("quat", [1, 0, 0, 0]), 4)
            if not np.isclose(np.linalg.norm(quat), 1):
                raise ValueError("quat must be unit wxyz")
            size = vector(data.get("size", [.001, .001, .001]), 3)
            if np.any(size <= 0):
                raise ValueError("site half sizes must be positive")
            parent.add_site(name=name, pos=vector(data.get("position", [0, 0, 0]), 3), quat=quat,
                            type=mj.mjtGeom.mjGEOM_BOX, size=size, rgba=[0, 0, 0, 0])
        objtype = mj.mjtObj.mjOBJ_SITE
    name_in_model = f"__unienv_sensor:{element.name}"
    native = spec.add_sensor(name=name_in_model, type=getattr(mj.mjtSensor, "mjSENS_" + enum),
                             objtype=objtype, objname=name)
    if kind == "rangefinder":
        native.intprm[0] = 1 << int(mj.mjtRayDataField.mjRAYDATA_DIST)
        if context.backend == "mjx" and not len(spec.materials):
            # MJX 4.0.1 traces a material alpha lookup even when all geoms
            # are unmaterialed. Keep the table nonempty without editing geoms.
            spec.add_material(name="__unienv_mjx_ray_sentinel")
    return AfterCompile(lambda world: _address(world, name_in_model))


def contact_body_names(part, names):
    authored = tuple(link.name for link in part.ir.links)
    return tuple(part.body_name(name) for name in select_contact_bodies(part.entity, authored, names))


def add_partner_sensors(spec, prefix, observed, partners):
    # `body1` is the counterpart and `body2` the measured side. The engine
    # matches in both geom orders and returns the force on body2 in world axes.
    mask = 1 << int(mj.mjtConDataField.mjCONDATA_FORCE)
    paired = {g for p in spec.pairs for g in (p.geomname1, p.geomname2)}

    def collidable(name):
        body = spec.body(name)
        return body is not None and any(g.contype or g.conaffinity or g.name in paired for g in body.geoms)
    partners = tuple(dict.fromkeys(name for name in partners if collidable(name)))
    result = []
    for i, body in enumerate(observed):
        sensors = []
        if collidable(body):
            for j, partner in enumerate(partners):
                if partner == body:
                    continue  # Both forces act on the very same body and cancel.
                name = f"__unienv_sensor:{prefix}:{i}:{j}"
                spec.add_sensor(name=name, type=mj.mjtSensor.mjSENS_CONTACT,
                                objtype=mj.mjtObj.mjOBJ_BODY, objname=partner,
                                reftype=mj.mjtObj.mjOBJ_BODY, refname=body, intprm=[mask, 3, 1])
                sensors.append(name)
        result.append(tuple(sensors))
    return tuple(result)


def partner_reader(model, groups, xp, device, batch_size):
    width = max(map(len, groups), default=0)
    indices = np.full((len(groups), width, 3), -1, dtype=np.int32)
    for i, names in enumerate(groups):
        for j, name in enumerate(names):
            indices[i, j] = int(model.sensor_adr[model.sensor(name).id]) + np.arange(3)
    columns = xp.asarray(np.maximum(indices, 0), device=device)
    valid = xp.asarray(indices >= 0, device=device)

    def read(data, rows):
        all_rows = isinstance(rows, slice)
        if not width:
            return xp.zeros((batch_size if all_rows else len(rows), len(groups), 3), dtype=xp.float32, device=device)
        force = data()[rows, columns] if all_rows else data()[rows[:, None, None, None], columns]
        return xp.sum(xp.where(valid, force, 0.), axis=2)

    return read


def _body_net_contact(context, element):
    """Public 4.0 contact sensor, matched to one rigid body (not its subtree)."""
    data, spec = element.data, context.builder
    fields(data, required={"type", "entity", "bodies"})
    part = part_for(context, data["entity"])
    authored = tuple(link.name for link in part.ir.links)
    requested = authored if data["bodies"] is None else tuple(data["bodies"])
    if any(link not in authored for link in requested):
        raise ValueError(f"unknown body on {data['entity']!r}: {requested!r}")
    # The public parser specifies the selector and reduction encoding; don't
    # duplicate internal enum values. Apply its intprm to the assembled spec.
    template = mj.MjSpec.from_string('<mujoco><worldbody><body name="box"/></worldbody>'
                                    '<sensor><contact body1="box" reduce="netforce" data="force"/>'
                                    '</sensor></mujoco>').sensors[0].intprm.copy()
    names = []
    for i, link in enumerate(requested):
        body = part.body_name(link)
        name = f"__unienv_sensor:{element.name}:{i}" if spec.body(body) is not None else None
        if name is not None:
            spec.add_sensor(name=name, type=mj.mjtSensor.mjSENS_CONTACT, objtype=mj.mjtObj.mjOBJ_BODY,
                            objname=body, intprm=template)
        names.append(name)
    def bind(world):
        model = world.host_model
        # A same-body explicit pair contributes equal-and-opposite forces to
        # Contact. The native body selector matches just one side instead.
        if model.nflex or np.any(model.geom_bodyid[model.pair_geom1] == model.geom_bodyid[model.pair_geom2]):
            return None
        return tuple(_address(world, name).slice if name is not None else None for name in names)

    return AfterCompile(bind)


def joint_effort(context, element):

    fields(element.data, required={"entity", "joints"})
    entity = element.data["entity"]
    names = tuple(j.name for j in part_for(context, entity).ir.movable_joints)
    channels = [sensor(context, replace(element, name=f"{element.name}:{i}",
                         data={"type": "jointactuatorfrc", "joint": [entity, names[i]]}))
                for i in resolve_names(names, element.data["joints"])]
    return AfterCompile(lambda world: tuple(channel.bind(world).address for channel in channels))


def collision_range(context, element):

    fields(element.data, required={"mount", "position", "quats"})
    # mj_ray skips invisible geoms but does not check collision masks. Validate
    # the compiled geometry (including explicit collision pairs) rather than
    # accepting inconsistent geometry or changing visibility for the renderer.
    channels = [sensor(context, replace(element, name=f"{element.name}:{i}",
                         data={"type": "rangefinder", "mount": element.data["mount"],
                               "position": element.data["position"], "quat": quat}))
                for i, quat in enumerate(element.data["quats"])]
    if not channels:
        raise ValueError("quats must contain at least one ray quaternion")

    def bind(world):
        model = world.host_model
        collidable = (model.geom_contype != 0) | (model.geom_conaffinity != 0)
        collidable[model.pair_geom1] = collidable[model.pair_geom2] = True
        geom_alpha = model.geom_rgba[:, 3].copy()
        # A material takes precedence over the geom color for ray visibility.
        material = model.geom_matid >= 0
        geom_alpha[material] = model.mat_rgba[model.geom_matid[material], 3]
        entity, link = element.data["mount"]
        mount = world._ordinary[entity].body_id(model, link)
        # MJWarp uses a transparent dummy geom when its renderer needs a BVH.
        invalid = np.flatnonzero(((geom_alpha != 0) != collidable) & (model.geom_bodyid != mount))
        if len(invalid):
            examples = [model.geom(int(i)).name for i in invalid[:3]]
            raise ValueError("native range requires visible collision geoms and invisible render-only geoms; "
                             f"incompatible geoms: {examples}; use impl='generic'")
        return tuple(channel.bind(world).address for channel in channels)

    return AfterCompile(bind)
