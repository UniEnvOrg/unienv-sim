"""Seal geometry and wrench convention shared by the three MuJoCo-family solvers."""

import math

import warp as wp

from ..nodes._raycast import RayScene, _quat
from ..state import fields as f
from ..state.layout import slot_asset_key, slot_entity
from .contracts import Suction


@wp.func
def _frame(poses: wp.array3d(dtype=float), i: int, j: int):
    return wp.transform(wp.vec3(poses[i, j, 0], poses[i, j, 1], poses[i, j, 2]), _quat(poses, i, j))


@wp.kernel
def _mount(poses: wp.array3d(dtype=float), local: wp.transform, sensor: wp.array2d(dtype=float)):
    i = wp.tid()
    cup = _frame(poses, i, poses.shape[1] - 1) * local
    p = wp.transform_get_translation(cup)
    q = wp.transform_get_rotation(cup)
    for j in range(3):
        sensor[i, j] = p[j]
        sensor[i, 4 + j] = q[j]
    sensor[i, 3] = q[3]


@wp.kernel
def _seal(poses: wp.array3d(dtype=float), local: wp.transform, on: wp.array(dtype=bool),
          active: wp.array(dtype=int), target: wp.array2d(dtype=float), distance: wp.array2d(dtype=float),
          hits: wp.array2d(dtype=int), normal: wp.array2d(dtype=wp.vec3), back: float, gap: float,
          overlap: float, standoff: float, cosine: float):
    i = wp.tid()
    if not on[i]:
        active[i] = -1
        return
    j = hits[i, 0]
    if active[i] >= 0 or j < 0:
        return
    tool = _frame(poses, i, poses.shape[1] - 1)
    cup = tool * local
    axis = wp.transform_vector(cup, wp.vec3(0., 0., 1.))
    nearest = gap
    for ray in range(9):
        d = distance[i, ray] - back
        if hits[i, ray] != j or d < -overlap or d > gap:
            return
        n = normal[i, ray]
        if -wp.dot(n, axis) < cosine or wp.dot(n, normal[i, 0]) < cosine:
            return
        nearest = wp.min(nearest, d)
    # MuJoCo stores the body-2 anchor first. Leave it at the measured point;
    # separate the faces by shifting only the tool-side weld target, not qpos.
    payload = _frame(poses, i, j)
    a = wp.transform_point(wp.transform_inverse(payload), wp.transform_get_translation(cup))
    b = wp.transform_point(local, wp.vec3(0., 0., wp.max(0., standoff - nearest)))
    q = wp.quat_inverse(wp.transform_get_rotation(tool)) * wp.transform_get_rotation(payload)
    for k in range(3):
        target[i, k] = a[k]
        target[i, k + 3] = b[k]
        target[i, k + 7] = q[k]
    target[i, 6] = q[3]
    active[i] = j


@wp.kernel
def _reaction(poses: wp.array3d(dtype=float), local: wp.transform, active: wp.array(dtype=int),
              generalized: wp.array2d(dtype=float), limits: wp.vec3, load: wp.array2d(dtype=float)):
    i = wp.tid()
    j = active[i]
    for k in range(3):
        load[i, k] = 0.
    if j < 0:
        return
    cup = _frame(poses, i, poses.shape[1] - 1) * local
    axis = wp.transform_vector(cup, wp.vec3(0., 0., 1.))
    payload = _frame(poses, i, j)
    # Free-joint J^T lambda: translation is world, rotation local about the root.
    force = wp.vec3(generalized[i, 0], generalized[i, 1], generalized[i, 2])
    moment = wp.vec3(generalized[i, 3], generalized[i, 4], generalized[i, 5])
    arm = wp.transform_get_translation(payload) - wp.transform_get_translation(cup)
    axial = wp.dot(axis, force)
    pull = wp.max(0., -axial)
    shear = wp.length(force - axial * axis)
    torque = wp.length(wp.transform_vector(payload, moment) + wp.cross(arm, force))
    if pull > limits[0] or shear > limits[1] or torque > limits[2]:
        active[i] = -1
        return
    load[i, 0] = pull
    load[i, 1] = shear
    load[i, 2] = torque


class FamilySuction(Suction):
    def _prepare(self):
        w = self.world
        tool = w.physics_assets[self.entity].ir
        if not tool or self.body not in {link.name for link in tool.links}:
            raise ValueError(f"Unknown Suction tool link {self.entity!r}/{self.body!r}")
        ordinary = {o.name: o for o in w.scene.objects}
        self.keys, self._index, self._entities = [], [], []
        for i, name in enumerate(self.payloads):
            if name in ordinary:
                candidates = [(name, name, ordinary[name])]
            elif w.slot_modes.get(name) == 'park':
                candidates = [(slot_asset_key(name, o.name), slot_entity(name, o.name), o)
                              for o in w.slot_specs[name].choices]
            else:
                self._refuse(f"requires a free rigid object or park slot, not {name!r}")
            for key, entity, obj in candidates:
                ir = w.physics_assets[key].ir
                if obj.fixed or not ir or len(ir.links) != 1 or not ir.links[0].collisions:
                    self._refuse(f"requires free single-link payloads with collision geometry ({key!r})")
                self.keys.append(key)
                self._index.append(i)
                self._entities.append(entity)
        self._back = self.max_overlap + .005
        offsets = [(0., 0., -self._back)]
        for i in range(8):
            a = math.pi * i / 4
            offsets.append((self.radius * math.cos(a), self.radius * math.sin(a), -self._back))
        self._scene = RayScene(w, None, [(0., 0., 1.)] * 9, self._back + self.gap + 1e-6,
                               origins=offsets, bodies={key: i for i, key in enumerate(self.keys)})
        self._slots = tuple(slot.name for slot in w.scene.slots)
        self._n = n = w.batch_size
        self._device = str(w.device or 'cpu')
        self._local = wp.transform(wp.vec3(*self.pose.position), wp.quat(*self.pose.quat[1:], self.pose.quat[0]))

        def allocate(shape, dtype=wp.float32):
            return wp.zeros(shape, dtype=dtype, device=self._device)

        self._poses = allocate((n, len(self.keys) + 1, 7))  # tool last
        self._sensor = allocate((n, 7))
        self._generalized = allocate((n, 6))
        self._hits = (allocate((n, 9)), allocate((n, 9), wp.int32), allocate((n, 9), wp.vec3))
        self._choices = allocate((n, len(self._slots)), wp.int32) if self._slots else None
        self._on = allocate(n, wp.bool)
        self._active = allocate(n, wp.int32)
        self._active.fill_(-1)
        self._load = allocate((n, 3))
        self._target = allocate((n, 10))
        view = wp.to_torch if self._device != 'cpu' else wp.array.numpy
        self._arrays = {name: view(a) for name, a in [('on', self._on), ('active', self._active),
                                                       ('load', self._load), ('target', self._target)]}
        self._public = view(wp.array([*self._index, -1], dtype=wp.int32, device=self._device))

    def set(self, on, mask=None):
        rows = slice(None) if mask is None else self.world.env_ids(mask)
        self._arrays['on'][rows] = self.world.backend.asarray(on, device=self.world.device, dtype=self.world.backend.bool)

    @property
    def attached(self):
        return self._public[self._arrays['active']]

    @property
    def load(self):
        return self._arrays['load']

    def _reset(self, rows):
        self._arrays['on'][rows] = False
        self._release(rows)

    def _release(self, rows):
        self._arrays['active'][rows] = -1
        self.load[rows] = 0.
        self._publish()

    def _release_writes(self, fields, rows):
        def moved(name):
            values = fields.get(name, {})
            return f.ROOT_POSE in values or f.JOINT_POS in values

        if moved(self.entity):
            self._release(rows)
            return
        changed = None
        for i, entity in enumerate(self._entities):
            name = self.payloads[self._index[i]]
            if moved(name) or moved(entity) or f.SLOT_CHOICE in fields.get(name, {}):
                hit = self._arrays['active'][rows] == i
                changed = hit if changed is None else changed | hit
        if changed is not None:
            xp = self.world.backend
            active = self._arrays['active']
            active[rows] = xp.where(changed, -1, active[rows])
            self.load[rows] = xp.where(changed[:, None], 0., self.load[rows])
            self._publish()

    def _seal(self):
        wp.launch(_mount, self._n, inputs=[self._poses, self._local, self._sensor], device=self._device)
        self._scene.cast_hits(self._sensor, self._poses, self._choices, *self._hits)
        wp.launch(_seal, self._n, inputs=[self._poses, self._local, self._on, self._active, self._target,
                                         *self._hits, self._back, self.gap, self.max_overlap, self.standoff,
                                         self._cos], device=self._device)
        self._publish()

    def _measure(self):
        wp.launch(_reaction, self._n, inputs=[self._poses, self._local, self._active, self._generalized,
                                              wp.vec3(*self.limits), self._load], device=self._device)
        self._publish()
