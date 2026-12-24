"""Device-resident MJWarp weld switching, outside the folded solver graph."""

import warp as wp
from unienv_sim.components._suction import WarpSolution
from unienv_sim_mujoco.suction import WeldSuction


@wp.kernel
def _update(eq: wp.array(dtype=int), active: wp.array(dtype=int), target: wp.array2d(dtype=float),
            enabled: wp.array2d(dtype=bool), values: wp.array3d(dtype=float)):
    i, j = wp.tid()
    enabled[i, eq[j]] = active[i] == j
    if active[i] == j:
        for k in range(10):
            values[i, eq[j], k] = target[i, k]


class Suction(WeldSuction):
    def _bind_model(self, model):
        super()._bind_model(model)
        self._solution = WarpSolution(self, self._bodies, self._eq, self._dof)
        self._values = wp.from_torch(wp.to_torch(self.world._model.eq_data))

    def _publish(self):
        with self.world._cuda():
            wp.launch(_update, (self._n, len(self.keys)), inputs=[self._solution.eq, self._active, self._target,
                                                                 self.world._data.eq_active, self._values])

    def _before(self):
        w = self.world
        with w._cuda():
            self._solution.frames(w._data)
            for j, name in enumerate(self._slots):
                wp.to_torch(self._choices)[:, j] = w._choices[name]
            self._seal()

    def _after(self):
        with self.world._cuda():
            self._solution.measure(self.world._model, self.world._data)
