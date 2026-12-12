"""Lifecycle, entity lookup and sensor hooks shared by the family worlds."""

from collections.abc import Sequence

from unienv_sim.scene.sample import SceneSample

from . import sensors
from .model import Part, mj


class FamilyWorldMixin:
    """Backend-side hooks shared by the MuJoCo family worlds."""

    read_mount_motion = sensors.motion
    bind_joint_effort_reader = sensors.joint_effort
    bind_joint_force_reader = sensors.joint_force

    def _joint_force_fields(self):
        return tuple(sorted({sensors.JOINT_FORCE_FIELDS[row["config"]["quantity"]]
                             for row in self.sensor_selections.values() if row["kind"] == "JointForce"}))

    @property
    def host_model(self) -> mj.MjModel:
        """The compiled host template, not a row's mutable runtime model."""
        return self._host

    def native_model(self, env_id):
        """MJX and MJWarp expose their compiled host topology for inspection."""
        return self.host_model

    def _entity_parts(self, name: str) -> Sequence[Part]:
        if name in self._parts:
            return (self._parts[name],)
        if name in self._slots:
            return self._slots[name]
        slot, choice = self._split_owner[name]
        return (self._slots[slot][choice],)

    def _record_built_assets(self) -> None:
        scales = {key: part.scale for key, part in self._parts.items() if part.scale != 1.}
        irs = {key: part.ir for key, part in self._parts.items() if part.scale != 1. or part.pinned_scene_base}
        self.record_built_assets(irs, scales)

    def reload_envs(self, sample: SceneSample, mask) -> None:
        # The masked sampler retains reload-mode choices and compiled scales.
        self.reset_envs(mask)
        self.apply_reset_sample(sample, mask)
