"""Native disabled welds; the target is supplied at seal, not inferred by setConst."""

import numpy as np
from unienv_sim.components._suction import FamilySuction

from .model import mj


class WeldSuction(FamilySuction):
    def _add_welds(self):
        self._prepare()
        w = self.world
        tool = w._parts[self.entity].body_name(self.body)
        self._names = []
        for i, key in enumerate(self.keys):
            name = f"suction:{self.name}:{i}"
            w._spec.add_equality(name=name, type=mj.mjtEq.mjEQ_WELD, objtype=mj.mjtObj.mjOBJ_BODY,
                                 name1=tool, name2=w._parts[key].wrapper, active=False,
                                 data=[0.] * 6 + [1., 0., 0., 0., 1., 0.])
            self._names.append(name)

    def _bind_model(self, model):
        self._eq = np.array([model.equality(name).id for name in self._names])
        # model assembly cancels the authored top-level placement, so
        # the single canonical link and the free wrapper share their frame.
        self._bodies = np.r_[model.eq_obj2id[self._eq], model.eq_obj1id[self._eq[0]]]
        self._dof = np.array([self.world._parts[key].vroot for key in self.keys])


class Suction(WeldSuction):
    def _publish(self):
        sim = self.world._sim
        active = self._arrays['active']
        sim.set_data_field(np.arange(self._n), 'eq_active', (self._eq,), active[:, None] == np.arange(len(self.keys)))
        for j, eid in enumerate(self._eq):
            rows = np.flatnonzero(active == j)
            sim.set_model_field('eq_data', rows, (eid, slice(10)), self._arrays['target'][rows])

    def _frames(self, i, d):
        poses = self._poses.numpy()
        poses[i, :, :3] = d.xpos[self._bodies]
        poses[i, :, 3:] = d.xquat[self._bodies]

    def _before(self):
        if not self._arrays['on'].any() and not (self._arrays['active'] >= 0).any():
            return
        for i in range(self._n):
            self._frames(i, self.world._sim.kinematic_snapshot(i))
        for j, slot in enumerate(self._slots):
            self._choices.numpy()[:, j] = self.world._choices[slot]
        self._seal()

    def _after(self):
        if not (self._arrays['active'] >= 0).any():
            self._arrays['load'].fill(0.)
            return
        sim = self.world._sim
        for i, j in enumerate(self._arrays['active']):
            if j < 0:
                continue
            d = sim.snapshot(i)
            self._frames(i, d)
            weld = (d.efc_type == mj.mjtConstraint.mjCNSTR_EQUALITY) & (d.efc_id == self._eq[j])
            h = np.empty(self.world._host.nv)
            mj.mj_mulJacTVec(self.world._host, d, h, np.where(weld, d.efc_force, 0.))
            self._generalized.numpy()[i] = h[self._dof[j]:self._dof[j] + 6]
        self._measure()
