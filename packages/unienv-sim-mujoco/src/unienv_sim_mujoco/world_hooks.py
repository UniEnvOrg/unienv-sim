"""Lifecycle, entity lookup and sensor hooks shared by the family worlds."""

from collections.abc import Sequence

from unienv_sim.scene.sample import SceneSample

from . import sensors
from .model import Part, mj


class FamilyWorldMixin:
    """Backend-side hooks shared by the MuJoCo family worlds."""

    def _init_render_inputs(self) -> None:
        # Declared locally until core Renderer owns the composer inputs.
        self._backdrop_geometry = {}
        self._lighting_plans = {}
        self._render_routes = {}
        self._requested_render_options = {}

    _sensor_motion = sensors.motion
    _sensor_joint_effort = sensors.joint_effort

    @property
    def host_model(self) -> mj.MjModel:
        """The compiled host template, not a row's mutable runtime model."""
        return self._host

    def _entity_parts(self, name: str) -> Sequence[Part]:
        if name in self._parts:
            return (self._parts[name],)
        if name in self._slots:
            return self._slots[name]
        slot, choice = self._split_owner[name]
        return (self._slots[slot][choice],)

    def _record_built_assets(self) -> None:
        self._built_asset_scales = {key: part.scale for key, part in self._parts.items() if part.scale != 1.}
        self._built_asset_irs = {key: self._parts[key].ir for key in self._built_asset_scales}

    def reload_envs(self, sample: SceneSample, mask) -> None:
        # The masked sampler retains reload-mode choices and compiled scales.
        self.reset_envs(mask)
        self.apply_reset_sample(sample, mask)

