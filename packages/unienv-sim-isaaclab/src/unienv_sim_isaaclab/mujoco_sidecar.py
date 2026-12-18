"""CPU MuJoCo query copies for local, replicated Newton rigid worlds."""
from copy import copy
from dataclasses import dataclass, fields
from operator import index
from typing import Literal
import warnings

import mujoco as mj
import numpy as np
import warp as wp
from unienv_sim.world.index import _native_binding_row

from . import _lab_api as lab
from ._identity import Identity, _entity, geom_identity, mjwarp_solver
from ._sidecar_bvh import BodyBvh
from ._visual_mirror import ENV0


@dataclass(frozen=True)
class Difference:
    what: str
    why: str
    effect: str
    affects_preview: bool = True


def _dynamic_inertia(solver, model):
    """Normalize CPU convergence by the template's moving DOFs only."""
    from newton import BodyFlags

    template = solver.mj_model
    bodies = solver.mjc_body_to_newton.numpy()[:, template.dof_bodyid]
    flags = model.body_flags.numpy()
    result = {}
    for row, ids in enumerate(bodies):
        locked = (ids >= 0) & ((flags[ids] & int(BodyFlags.KINEMATIC)) != 0)
        if locked.any() and not locked.all():
            result[row] = float(template.dof_M0[~locked].mean())
    return result


def _differences(world, solver):
    yield Difference('islands', 'MJWarp solves the whole world, not separate contact islands',
                     'CPU mjDSBL_ISLAND avoids premature convergence on kinematic supports', False)
    for name, bind in world._rigids.items():
        for _, drive, *_ in bind.explicit:
            yield Difference('explicit_actuator', f'{name}/{drive.name} is evaluated by the adapter',
                             'Preview holds the last applied force instead of recomputing it')
        for group, members in getattr(bind.native, 'actuators', {}).items():
            for i, actuator in enumerate(members if isinstance(members, tuple) else (members,)):
                if not getattr(actuator, 'is_implicit_model', False):
                    yield Difference('lab_actuator', f'{name}/{group}[{i}]: {type(actuator).__name__} runs outside MuJoCo',
                                     'Preview does not run this actuator model')
    if world._speed_clamp is not None:
        yield Difference('speed_clamp', 'DeviceClamp runs in Lab callbacks', 'Preview does not clamp joint speeds')
    if any(b.parked is not None for b in world._rigids.values()):
        yield Difference('parked_slots', 'Inactive bodies are parked by the adapter after each step',
                         'Preview does not re-pin these bodies')
    if not solver.mjw_model.opt.run_collision_detection:
        yield Difference('newton_contacts', 'Newton injects contacts instead of using MJWarp collision',
                         'CPU contacts and response may differ')
    if mj.mjtGeom.mjGEOM_MESH in solver.mj_model.geom_type:
        yield Difference('mesh_narrow_phase', 'CPU MuJoCo and MJWarp can disagree on mesh contact inclusion',
                         'Single-frame contact distances can differ by tenths of a mm; use contact_pairs() for solved pairs')
        yield Difference('mesh_size', 'Newton writes shape scale to geom_size on meshes',
                         'Use geom_aabb or mesh vertices for bounds, not geom_size', False)
    if np.any(solver.mjw_model.geom_gap.numpy() > 0):
        yield Difference('inactive_contacts', 'Positive gap extends detection beyond the force margin',
                         'Filter d.contact on efc_address >= 0 for active contacts', False)
    if any(link.visuals for entry in world._entries.values() for link in entry.ir.links):
        yield Difference('visual_geoms', 'SolverMuJoCo omits visual-only geometry',
                         'Ray queries cover physics geometry, not visual occlusion', False)


def _names(world, labels, mapping, attr):
    lookup = {}
    for i, (key, entry) in enumerate(world._entries.items()):
        for canonical, native in getattr(entry, attr).items():
            for name in (native,) if isinstance(native, str) else native:
                lookup[f'Entity{i}', name] = (_entity(world, key), canonical)
    for j in mapping.numpy()[0]:
        # The MuJoCo world body and synthetic free root joints have no IR counterpart.
        label = labels[j].removeprefix(ENV0 + '/') if j >= 0 else ''
        yield lookup.get((label.partition('/')[0], label.rpartition('/')[2]))


def _lookup(table, element):
    i = index(element)
    if not 0 <= i < len(table):
        raise IndexError(i)
    return table[i]


def _ids(table, name):
    return tuple(i for i, value in enumerate(table) if value == name)


_STATE = ('time', 'qpos', 'qvel', 'act', 'ctrl', 'history', 'userdata', 'mocap_pos', 'mocap_quat',
          'eq_active', 'qacc_warmstart', 'qfrc_applied', 'xfrc_applied')


def _model_fields(model):
    # MJWarp's dataclass array metadata marks broadcastable world axes with
    # '*'. Testing size alone would e.g. mistake nbody == nworld for batching.
    for prefix, block in (('', model), ('opt', model.opt), ('stat', getattr(model, 'stat', None))):
        if block is None:
            continue
        for field in fields(block):
            if getattr(field.type, 'shape', ())[:1] == ('*',):
                yield prefix, field.name, getattr(block, field.name)


class _Transfer:
    """Reuse one pinned row; enqueue all copies before a single synchronization."""

    def __init__(self, source, block, name):
        self.source, self.block, self.name = source, block, name
        self.host = wp.empty(source.shape[1:] or (1,), dtype=source.dtype, device='cpu', pinned=True)
        self.values = self.host.numpy()

    def enqueue(self, i):
        offset = (i % self.source.shape[0]) * self.host.size
        wp.copy(self.host, self.source, src_offset=offset, count=self.host.size)

    def apply(self, target):
        if self.name == 'impratio_invsqrt':
            target.impratio = float(self.values.item()) ** -2
        else:
            value = getattr(target, self.name)
            if isinstance(value, np.ndarray):
                value[...] = self.values.reshape(value.shape)
            else:
                setattr(target, self.name, self.values.item())


class MujocoSidecar:
    """Use world.mujoco_sidecar() after compilation. Reacquire after rebuild."""

    def __init__(self, world):
        self._world = world
        self._solver = solver = mjwarp_solver(world)
        data = solver.mjw_data
        if data.nworld != world.batch_size or solver.enable_sleeping or lab.solver_interval(solver) != 1:
            raise RuntimeError('Sidecar requires one MJWarp world per row, no sleeping and update_data_interval=1')
        self._bvh = BodyBvh(solver.mj_model)
        self._envs = {}
        self._readbacks = {}
        identity = geom_identity(world)
        self._geoms = identity.geom_identity
        model = lab.newton_model(world)
        self._bodies = tuple(_names(world, model.body_label, solver.mjc_body_to_newton, 'bodies'))
        self._joints = tuple(_names(world, model.joint_label, solver.mjc_jnt_to_newton_jnt, 'joints'))
        self.differences = list(_differences(world, solver))
        self._inertia = _dynamic_inertia(solver, model)
        if not hasattr(solver.mjw_model, 'stat'):
            if not self._inertia:
                self.differences.append(Difference('meaninertia', 'No locked DOFs to exclude',
                                                   'CPU template unchanged; live n/a (MJWarp normalizes by the '
                                                   'mass-matrix trace)', False))
            for mean in sorted(set(self._inertia.values())):
                self.differences.append(Difference('meaninertia', 'Kinematic locking armature excluded',
                                                   f'CPU {mean:g} from dynamic template DOFs only; live n/a '
                                                   '(MJWarp normalizes by the mass-matrix trace)'))
        elif self._inertia:
            live = solver.mjw_model.stat.meaninertia.numpy()
            values = {(mean, float(live[i % len(live)])) for i, mean in self._inertia.items()}
            for mean, original in sorted(values):
                self.differences.append(Difference('meaninertia', 'Kinematic locking armature excluded',
                                                   f'CPU {mean:g} vs live {original:g} at build; solver scaling '
                                                   'uses dynamic template DOFs only'))
        for item in identity.unresolved:
            self.differences.append(Difference('unresolved_identity', str(item), 'No canonical geom name', False))
        self._transfers = []
        copied = []
        for block, name, source in _model_fields(solver.mjw_model):
            if not source.size:
                continue
            path = f'{block}.{name}' if block else name
            dest = getattr(solver.mj_model, block) if block else solver.mj_model
            value = getattr(dest, 'impratio' if name == 'impratio_invsqrt' else name, None)
            transfer = _Transfer(source, block, name)
            if (value is None or np.size(value) != transfer.values.size or not source.is_contiguous
                    or source.shape[0] not in (1, data.nworld)):
                self.differences.append(Difference('model_field', f'{path}: no compatible CPU layout',
                                                   'Uses the compiled template value, not per-world edits'))
                continue
            self._transfers.append(transfer)
            copied.append(path)
        self.copied_model_fields = tuple(copied)
        for name in _STATE:
            source = getattr(data, name)
            if source.size:
                self._transfers.append(_Transfer(source, 'data', name))
        self._warned = False
        self._check_preview()

    def _check_preview(self):
        w = self._world
        if (w._target_schedule is not None or getattr(w, '_command_latency', None)) and not any(
                d.what == 'scheduled_targets' for d in self.differences):
            self.differences.append(Difference('scheduled_targets', 'The adapter schedules or delays commands',
                                               'Preview holds ctrl constant instead of switching targets'))
        if not self._warned and any(d.affects_preview for d in self.differences):
            warnings.warn('Newton CPU MuJoCo preview omits runtime behavior; inspect sidecar.differences',
                          RuntimeWarning, stacklevel=3)
            self._warned = True

    def identity(self, geom_id: int) -> Identity:
        return _lookup(self._geoms, geom_id)

    def geom_ids(self, entity, link, geom):
        return _ids(self._geoms, (entity, link, geom))

    def body_identity(self, body_id):
        return _lookup(self._bodies, body_id)

    def body_ids(self, entity, link):
        return _ids(self._bodies, (entity, link))

    def joint_identity(self, joint_id):
        return _lookup(self._joints, joint_id)

    def joint_ids(self, entity, joint):
        return _ids(self._joints, (entity, joint))

    def _solver_options(self, i, model):
        # CPU island normalization includes Newton's locking armature and
        # can stop at zero iterations. Even the global live mean includes
        # the physical inertia of kinematic supports (e.g. a massive floor).
        model.opt.disableflags |= mj.mjtDisableBit.mjDSBL_ISLAND
        if i in self._inertia:
            model.stat.meaninertia = self._inertia[i]

    def env(self, i: int) -> tuple[mj.MjModel, mj.MjData]:
        """Return row i's independent, mutable CPU pair. Does not synchronize."""
        if self._world._sidecar is not self:
            raise RuntimeError('Sidecar invalidated by world close or rebuild')
        i = _native_binding_row(i, self._world.batch_size)
        if i not in self._envs:
            model = copy(self._solver.mj_model)
            # Newton diagonalizes inertia again after compilation. Its choice
            # of principal-axis signs can invalidate e.g. INERTIAROT on UR5e.
            # Use explicit transforms, never the template's frame shortcuts.
            for flags in (model.body_sameframe, model.geom_sameframe, model.site_sameframe):
                flags.fill(mj.mjtSameFrame.mjSAMEFRAME_NONE)
            self._solver_options(i, model)
            self._envs[i] = model, mj.MjData(model)
        return self._envs[i]

    def sync(self, i: int, forward: Literal['position', 'full'] | None = 'position') -> tuple[mj.MjModel, mj.MjData]:
        """Refresh a row, optionally run position or full forward, and return the CPU pair."""
        if forward not in ('position', 'full', None):
            raise ValueError("forward must be 'position', 'full' or None")
        m, d = self.env(i)
        i = index(i)
        self._check_preview()
        # The solver's arrays have stable addresses for a native build. Batch
        # the many small device-to-host copies separately from Lab's step graph.
        stream = wp.get_stream(self._solver.mjw_data.qpos.device)
        if i not in self._readbacks:
            with wp.ScopedCapture(stream=stream, force_module_load=False) as capture:
                for transfer in self._transfers:
                    transfer.enqueue(i)
            self._readbacks[i] = capture.graph
        wp.capture_launch(self._readbacks[i], stream=stream)
        wp.synchronize_stream(stream)
        blocks = {'': m, 'data': d, 'opt': m.opt, 'stat': m.stat}
        for transfer in self._transfers:
            transfer.apply(blocks[transfer.block])
        self._solver_options(i, m)
        self._bvh.refit(m)
        if not self._world._valid_contacts[i] or self._world._checkpoint_contact_rows[i]:
            from ._sidecar_state import written_state

            written_state(self._world, self._solver, i, m, d)
        if forward == 'position':
            mj.mj_fwdPosition(m, d)
        elif forward == 'full':
            mj.mj_forward(m, d)
        return m, d
