"""Canonical state and scene packets shared by recording and host restart."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BoxSpace, DictSpace


class RecordingState:
    def physics_faults(self, mask=None) -> list[tuple[str, ...]]:
        """Sticky backend labels since reset, including acknowledged faults, in env_ids(mask) order."""
        return [()] * (self.batch_size if mask is None else len(self.env_ids(mask)))

    def acknowledge_physics_faults(self, mask=None) -> None:
        """Suppress reset/close reports for the selected lanes' current faults, without clearing them."""

    def recorded_scene(self, *, build_report=None):
        """Snapshot of the authored scene plus native settings observed at build."""
        from dataclasses import replace

        scene = self.scene.snapshot() if hasattr(self.scene, "snapshot") else self.scene
        report = self.build_report() if build_report is None else build_report
        physics = scene.physics
        if options := self.physics_plan.recorded_options:
            # A driven replay has no original make_world(options=...) call.
            # Record only the explicit overrides, not the observed defaults.
            key = f"{self.backend_name}:physics"
            section = dict(physics.backends.get(key, {}))
            for group, value in options.items():
                base = section.get(group, {})
                section[group] = ({**base, **value} if isinstance(base, Mapping) and isinstance(value, Mapping) else value)
            physics = replace(physics, backends={**physics.backends, key: section})
        return replace(scene, physics=physics, metadata={**scene.metadata, "native_options": report["native_options"]})

    def record_state(self, mask=None, *, level="L1", canonical=True, include_render=None):
        """Pack transferable physics state and, when controlled, runtime rendering values.

        Set ``include_render=True`` up front for a recording whose cameras or
        lights will be edited after the first frame. The backend's physics
        state schema is unchanged; this envelope is for recording and replay.
        """
        from ..state.compat import select

        if not canonical and level != "L2":
            raise ValueError("canonical=False requires recording level L2")
        out = {}
        if level == "L2":
            out["native"] = self.native_state(mask)
        if canonical:
            out["physics"] = select(self.state(mask=mask), "L1" if level == "L2" else level)
        render = self._record_render_state(mask, include_render)
        if render is not None:
            out["render"] = render
        return out

    def _record_render_state(self, mask, include_render):
        pipe = self.render_pipeline
        if pipe is None or not (pipe.has_runtime_render_state if include_render is None else include_render):
            return None

        def convert(tree):
            return {k: convert(v) if isinstance(v, Mapping) else
                    self.backend.asarray(v, dtype=self.backend.float64, device=self.device)
                    for k, v in tree.items() if not isinstance(v, Mapping) or v}

        return convert(pipe.render_state(mask))

    def record_state_space(self, *, level="L1", canonical=True, include_render=None):
        """Batched schema suitable for a UniEnv replay buffer (unbatch when recording one env)."""
        from ..state.compat import select

        xp, device = self.backend, self.device

        def spaces(tree):
            return DictSpace(xp, {k: spaces(v) if isinstance(v, Mapping) else BoxSpace(
                xp, low=-np.inf, high=np.inf, shape=v.shape, dtype=v.dtype, device=device)
                for k, v in tree.items()}, device=device)

        # A backend's schema defines the canonical fields. No native read or
        # full-batch transfer is necessary just to allocate recording storage.
        if not canonical and level != "L2":
            raise ValueError("canonical=False requires recording level L2")
        out = {}
        if level == "L2":
            out["native"] = self.native_state_space
        if canonical:
            source = self.state_space
            selected = select({entity: fields.spaces for entity, fields in source.spaces.items()},
                              "L1" if level == "L2" else level)
            out["physics"] = DictSpace(xp, {entity: DictSpace(xp, fields, device=device)
                                           for entity, fields in selected.items()}, device=device)
        render = self._record_render_state(None, include_render)
        if render is not None:
            out["render"] = spaces(render)
        return DictSpace(xp, out, device=device)

    def write_record_state(self, snapshot, mask=None):
        """Restore a recorded physics/render packet for state replay."""
        if "render" in snapshot:
            if self.render_pipeline is None:
                raise ValueError("Recording carries render state but this world has no render pipeline")
            self.render_pipeline.validate_render_state(snapshot["render"], mask=mask)
        if "native" in snapshot:
            self.write_native_state(snapshot["native"], mask=mask)
        else:
            self.write_state(snapshot["physics"], mask=mask)
        if "render" in snapshot:
            self.render_pipeline.write_render_state(snapshot["render"], mask=mask)
