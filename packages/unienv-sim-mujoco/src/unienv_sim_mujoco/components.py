"""MuJoCo component implementations, backed by the World's solver snapshots."""

import numpy as np
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE,
    DIRECT_RESTITUTION_STIFFNESS,
    direct_restitution_damping,
)
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.scene import NativeElement
from unienv_sim.world._runtime_writes import bind_property_writers, body_property_writer

from .assembly import iter_sampled_properties
from .model import mj

from .contacts import (
    FamilyBodyProperties,
    FamilyContact,
    declare_partner_sensor,
    body_contact_geoms,
    contact_geoms,
    read_restitution,
)


class Contact(FamilyContact):
    def __init__(self, world, name, entity, bodies=None, *, native_force=False, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        if self.partner is not None:
            self._channel = declare_partner_sensor(world, name, entity, self.bodies, self.partner)
            return
        self._channel = f"_contact_{name.encode().hex()}"
        if not native_force or world.scene_frozen or world.scene.deformables:
            return
        if not any(spec.name == entity for spec in (*world.scene.robots, *world.scene.objects)):
            return
        element = NativeElement(self._channel, "mujoco:physics", "sensor", {
            "type": "body_net_contact", "entity": entity,
            "bodies": None if self.bodies is None else list(self.bodies),
        })
        if world.scene.owners.get(self._channel) != name or element not in world.scene.native_elements:
            world.scene.add_native_element(element, owner=self)

    def after_reload(self, *, priority=-50, mask=None):
        if self.entity in self.world.split_slots:
            raise ValueError("mujoco: use an explicit slot choice for Contact on a split slot")
        if self.partner is not None:
            self._dense = self.world.native_element(self._channel)
        else:
            try:
                self._dense = self.world.native_element(self._channel)
            except KeyError:
                self._dense = None
        # Last-solve snapshots are needed only by the ragged component path,
        # not by cameras, tactile, wrench, or a dense contact channel.
        self.world._enable_contacts()
        if self._dense is None:
            self.world._checkpoint_ragged_contacts = True
        names = self.world.index[self.entity].body_names
        if self.bodies is None:
            self.bodies = names
        self._indices = [names.index(b) for b in self.bodies]
        xp = self.world.backend
        self.observation_space = DictSpace(xp, {"net_force": BoxSpace(xp, low=-np.inf, high=np.inf,
            shape=(self.world.batch_size, len(self.bodies), 3), dtype=xp.float32,
            metadata=metadata("contact_force", frame="world", units=["N"] * 3, body_names=list(self.bodies)))})

    def get_observation(self, mask=None):
        world = self.world
        rows = world.env_ids(mask)
        result = np.empty((len(rows), len(self._indices), 3), np.float32)
        if self._dense is not None:
            if self.partner is not None:
                result[:] = self._dense(lambda: world.sensor_field("sensordata"), rows)
            else:
                data = world.sensor_field("sensordata")[rows]
                result.fill(0)
                for j, sl in enumerate(self._dense):
                    if sl is not None:
                        result[:, j] = -data[:, sl]
            result[~world._contact_valid[rows]] = np.nan
            return {"net_force": result}
        for i, row in enumerate(rows):
            part = world._part_at(self.entity, row)
            if part is None:
                result[i] = 0.
                continue
            bids = [part.index.native_body_ids[j] for j in self._indices]
            forces = world._contact_forces(row) if part.present else None
            if forces is None:
                result[i] = np.nan
            else:
                result[i] = 0
                for j, bid in enumerate(bids):
                    if bid >= 0:
                        result[i, j] = forces[bid]
        return {"net_force": result}


class BodyProperties(FamilyBodyProperties):
    backend_label = "mujoco"

    def _parts(self, entity):
        if entity in self.world.split_slots:
            raise ValueError("mujoco: use an explicit slot choice for BodyProperties on a split slot")
        return self.world._entity_parts(entity)

    def _groups(self, entity, rows):
        parts = self._parts(entity)
        slot = self.world.slot_specs.get(entity)
        choices = self.world._choices[entity][rows] if len(parts) > 1 or (slot and slot.allow_empty) else None
        for i, part in enumerate(parts):
            take = np.flatnonzero(choices == i) if choices is not None else slice(None)
            selected = rows[take]
            if len(selected):
                if not part.present:
                    raise ValueError(f"mujoco: {part.key!r} is not built in the current reload")
                yield part.index.native_body_ids, take, selected

    def get(self, entity, prop, mask=None):
        parts = self._parts(entity)
        rows = self.world.env_ids(mask)
        slot = self.world.slot_specs.get(entity)
        allocate = np.zeros if slot and slot.allow_empty else np.empty
        values = allocate((len(rows), len(parts[0].ir.links)), np.float64)
        for bids, take, selected in self._groups(entity, rows):
            for j, bid in enumerate(bids):
                values[take, j] = _get(self.world, selected, bid, prop)
        return values

    @staticmethod
    def bind_writers(world):
        return bind_property_writers(world, BodyProperties(world, "__writer")._write_enabled, cheap=("friction", "restitution"), paid=("mass",))

    def set(self, entity, prop, values, mask=None):
        return body_property_writer(self.world, prop)(entity, values, mask)

    def _write_enabled(self, prop, entity, values, mask=None):
        world = self.world
        parts, rows = self._parts(entity), world.env_ids(mask)
        values = np.asarray(values, dtype=float)
        if values.shape != (len(rows), len(parts[0].ir.links)):
            raise ValueError("mujoco: BodyProperties values must be packed (selected envs, bodies)")
        groups = ((selected, bids, values[take]) for bids, take, selected in self._groups(entity, rows))
        _edit(world, prop, groups)


def _surface(world, rows, bid, prop):
    if prop not in ("friction", "restitution"):
        raise ValueError(f"mujoco: unknown BodyProperties property {prop!r}")
    base, sim = world._host, world._sim
    gids = contact_geoms(base, bid, prop, "mujoco", collision=world._base_collision,
                         solref=lambda gids: sim.model_values("geom_solref", rows, gids),
                         solimp=lambda gids: sim.model_values("geom_solimp", rows, gids))
    if prop == "restitution":
        return "geom_solref", (gids,)
    return "geom_friction", (gids, 0)


def _get(world, rows, bid, prop):
    if prop == "mass":
        return world._sim.model_values("body_mass", rows, bid) if bid >= 0 else 0.
    name, index = _surface(world, rows, bid, prop)
    values = world._sim.model_values(name, rows, *index)
    if prop == "restitution":
        values = read_restitution(values, world.world_subtimestep, np)
    if np.any(values != values[:, :1]):
        raise ValueError(f"mujoco: body {bid} has heterogeneous geom {prop}; no scalar body value")
    return values[:, 0]


def _edit(world, prop, groups):
    sim, writes = world._sim, []
    changed = np.zeros(world.batch_size, dtype=bool)
    # Validate every body and every selected row before the first write.
    for rows, bids, values in groups:
        if not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError(f"mujoco: invalid {prop}: expected finite nonnegative values")
        for bid, value in zip(bids, values.T):
            if prop == "mass":
                old = _get(world, rows, bid, prop)
                keep = value != old
                if np.any(keep & ((old <= 0) | (value <= 0))):
                    raise ValueError("mujoco: cannot add or remove inertial bodies with BodyProperties")
                selected = rows[keep]
                if len(selected):
                    inertia = sim.model_values("body_inertia", selected, bid)
                    writes.append(("body_inertia", selected, (bid,), inertia * (value[keep] / old[keep])[:, None]))
                    writes.append(("body_mass", selected, (bid,), value[keep]))
            else:
                name, index = _surface(world, rows, bid, prop)
                if prop == "restitution":
                    if np.any(value >= 1):
                        raise ValueError("mujoco: restitution must be less than 1")
                    damping = direct_restitution_damping(value, world.world_subtimestep)
                    solref = np.stack((np.full_like(damping, -DIRECT_RESTITUTION_STIFFNESS), damping), axis=-1)
                    writes.append(("geom_solref", rows, index, solref[:, None, :]))
                    writes.append(("geom_solimp", rows, index, np.asarray(DIRECT_RESTITUTION_IMPEDANCE)))
                    changed[rows] = True
                    continue
                keep = (sim.model_values(name, rows, *index) != value[:, None]).any(axis=1)
                selected = rows[keep]
                if len(selected):
                    writes.append((name, selected, index, value[keep, None]))
            changed[selected] = True
    for name, rows, index, values in writes:
        sim.set_model_field(name, rows, index, values)
    if prop == "mass":
        sim.set_const(np.flatnonzero(changed))
    world._contact_valid[changed] = False


def object_property(world, part, prop, values, rows):
    if not len(rows):
        return
    bids = np.asarray([bid for bid in part.index.native_body_ids if bid >= 0], dtype=np.intp)
    if prop == "mass":
        masses = world._sim.model_values("body_mass", rows, bids)
        total = masses.sum(axis=1)
        if np.any(total <= 0) or not np.isfinite(values).all() or np.any(values <= 0):
            raise ValueError(f"mujoco: positive mass and existing inertia required for {part.key!r}")
        values = masses * (values / total)[:, None]
    else:
        bids = tuple(bid for bid in bids if len(body_contact_geoms(world._host, bid, world._base_collision)))
        if not bids:
            raise ValueError(f"mujoco: no contact geoms on {part.key!r} for {prop}")
        values = np.broadcast_to(values[:, None], (len(rows), len(bids)))
    _edit(world, prop, ((rows, bids, values),))


def apply_fixed_properties(world, model, *, skip_slots=()):
    """Apply fixed ObjectSpec shorthands to the shared template before native batching."""
    mass_changed = False
    for part, prop, sampled in iter_sampled_properties(world, world.sampled_scene(), fields=world._dynamic_properties,
                                                       fixed=True):
        if part.slot in skip_slots:
            continue
        value = float(sampled[0])
        if not np.isfinite(value) or value < 0 or (prop == "restitution" and value >= 1):
            raise ValueError(f"{world.backend_name}: invalid {prop} on {part.key!r}")
        bids = [bid for bid in part.index.native_body_ids if bid >= 0]
        if prop == "mass":
            total = float(model.body_mass[bids].sum())
            if total <= 0 or value <= 0:
                raise ValueError(f"{world.backend_name}: {part.key!r} mass needs positive mass and native inertia")
            if total != value:
                model.body_mass[bids] *= value / total
                model.body_inertia[bids] *= value / total
                mass_changed = True
        else:
            bodies = [bid for bid in bids if len(body_contact_geoms(model, bid))]
            if not bodies:
                raise ValueError(f"{world.backend_name}: no contact geometry for {part.key!r}.{prop}")
            for bid in bodies:
                gids = contact_geoms(model, bid, prop, world.backend_name)
                if prop == "friction":
                    model.geom_friction[gids, 0] = value
                else:
                    model.geom_solref[gids] = -DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping(value, world.world_subtimestep)
                    model.geom_solimp[gids] = DIRECT_RESTITUTION_IMPEDANCE
    if mass_changed:
        mj.mj_setConst(model, mj.MjData(model))
