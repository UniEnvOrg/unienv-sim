"""A minimal physics backend: position targets are reached in one step. No contacts, no rendering.

The same shape as the core's reference backend (unienv_sim/_reference), cut to the required hooks.
In a real plugin, the spec lives in its own light module and is registered by an entry point.
"""

import numpy as np

from unienv_interface.space import DictSpace
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole, register
from unienv_sim.state import entity_state_space, fields as f, joint_slices
from unienv_sim.world import EntityIndex, SimWorld

# ---------------------------------------------------------------- the spec (imports nothing heavy)
BACKEND = BackendSpec(
    name="teleport",
    contracts={"World": ">=1,<2"},
    physics=PhysicsRole(
        world=f"{__name__}:TeleportWorld",              # "module:attr", imported only by make_world
        capabilities=PhysicsCapabilities(parallel_envs="batched", devices=("cpu",), seeding="none",
                                         deterministic="bitwise"),
        asset_targets=(),                                # works from the IR; exports nothing
    ),
    hosting=Hosting(extras=None),
)


# ---------------------------------------------------------------- the World: the handler of the simulator
class TeleportWorld(SimWorld):
    capabilities = BACKEND.physics.capabilities

    def __init__(self, scene, *, num_envs, device=None, seed=None, options=None):
        super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        if self.options:                                 # unknown backend options must raise
            raise ValueError(f"teleport: unknown options {sorted(self.options)}")
        self.world_timestep = scene.control_dt            # must divide the control period

    # Called on every full reload with build-time samples; don't compile yet.
    def build(self, scene, sample, physics_assets, visual_assets, roles):
        if scene.slots or scene.deformables:
            raise ValueError("teleport: object slots and deformables are not supported")
        self.roles = roles
        self._irs = {e.name: physics_assets[e.name].ir for e in (*scene.robots, *scene.objects)}

    # After compile, state_space and index are final.
    def compile(self):
        n, xp = self.batch_size, self.backend
        spaces = {name: entity_state_space(ir, n, backend=xp, dtype=xp.float32) for name, ir in self._irs.items()}
        self._space = DictSpace(xp, spaces)
        self._fields = {name: {key: np.zeros(space[key].shape, space[key].dtype) for key in space.keys()}
                        for name, space in spaces.items()}
        self._index = {}
        for name, ir in self._irs.items():
            joints = tuple(j.name for j in ir.movable_joints)
            links = tuple(link.name for link in ir.links)
            self._index[name] = EntityIndex(joints, links, tuple(range(len(joints))), tuple(range(len(links))))

    @property
    def state_space(self):
        return self._space

    @property
    def index(self):
        return self._index

    @property
    def native(self):
        return self._fields                               # what native nodes would receive

    def state(self, mask=None):
        rows = self.env_ids(mask)
        return {name: {key: value[rows] for key, value in fields.items()} for name, fields in self._fields.items()}

    def write_state(self, fields, mask=None):
        rows = self.env_ids(mask)
        for name, values in fields.items():
            for key, value in values.items():
                if key in self._fields[name]:            # derived fields (body_pose) are recomputed
                    self._fields[name][key][rows] = np.asarray(value)

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        if kind != "position":
            raise ValueError("teleport: only position targets are supported")
        ir = self._irs[entity]
        ids = [i for i, a in enumerate(ir.actuators) if a.kind == kind] if actuator_ids is None else list(actuator_ids)
        self._fields[entity][f.ACTUATOR_TARGET_POS][np.ix_(self.env_ids(mask), ids)] = np.asarray(values)

    def step(self):
        for name, ir in self._irs.items():
            fields, slices = self._fields[name], joint_slices(ir)
            for i, actuator in enumerate(ir.actuators):
                q, width, v, _ = slices[actuator.joint]
                if actuator.kind == "position" and width == 1:
                    target = fields[f.ACTUATOR_TARGET_POS][:, i]
                    fields[f.JOINT_VEL][:, v] = (target - fields[f.JOINT_POS][:, q]) / self.world_timestep
                    fields[f.JOINT_POS][:, q] = target
        return self.world_timestep


def pytest_configure(config):
    """Lets `pytest -p teleport_backend` register the backend before the conformance kit runs."""
    register(BACKEND)
