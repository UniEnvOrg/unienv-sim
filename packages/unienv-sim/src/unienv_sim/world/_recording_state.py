"""Canonical state and scene packets shared by recording and host restart."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BoxSpace, DictSpace

from . import _stains


class RecordingState:
    def recorded_scene(self, *, build_report=None):
        """Snapshot of the authored scene plus native settings observed at build."""
        from dataclasses import replace

        # Replay resolves the same alias pins. Do not bake in their size/mass twice.
        scene = getattr(self, "_before_aliases", self.scene)
        if hasattr(scene, "snapshot"):
            scene = scene.snapshot()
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
            if self.scene.stains and include_render is not False:
                return _stains.snapshot(self, self.env_ids(mask))
            return None

        def convert(tree):
            if isinstance(tree, Mapping):
                return {k: convert(v) for k, v in tree.items() if not isinstance(v, Mapping) or v}
            # Camera and light values use float64; preserve compact integral render leaves.
            integral = tree.dtype.kind in "iu" if isinstance(tree, np.ndarray) else self.backend.isdtype(tree.dtype, "integral")
            return self.backend.asarray(tree, dtype=None if integral else self.backend.float64, device=self.device)

        return convert(pipe.render_state(mask))

    def record_state_space(self, *, level="L1", canonical=True, include_render=None):
        """Batched schema suitable for a UniEnv replay buffer (unbatch when recording one env)."""
        from ..state.compat import select

        xp, device = self.backend, self.device

        def spaces(tree):
            if isinstance(tree, Mapping):
                return DictSpace(xp, {k: spaces(v) for k, v in tree.items()}, device=device)
            info = xp.iinfo(tree.dtype) if xp.isdtype(tree.dtype, "integral") else None
            return BoxSpace(xp, low=info.min if info else -np.inf, high=info.max if info else np.inf,
                            shape=tree.shape, dtype=tree.dtype, device=device)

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

    def _record_masks(self, packet, mask):
        if not self.scene.stains:
            raise ValueError("Recording carries render state but this world has no render pipeline")
        return _stains.prepare_masks(self, packet, self.env_ids(mask))

    def write_record_state(self, snapshot, mask=None):
        """Restore a recorded physics/render packet for state replay."""
        if "render" in snapshot:
            if self.render_pipeline is None:
                updates = self._record_masks(snapshot["render"], mask)
            else:
                self.render_pipeline.validate_render_state(snapshot["render"], mask=mask)
        if "native" in snapshot:
            self.write_native_state(snapshot["native"], mask=mask)
        else:
            physics = snapshot["physics"]
            if self.capabilities.coupling_active:
                # Older recordings and fixed-coupling sources imply all True.
                # Only a packet restore supplies defaults; write_state is a patch.
                from ..state import fields as f

                physics = dict(physics)
                space = self.state_space
                for entity, values in physics.items():
                    if f.COUPLING_ACTIVE not in values and f.COUPLING_ACTIVE in space[entity].keys():
                        count = space[entity][f.COUPLING_ACTIVE].shape[1]
                        flags = np.ones((len(self._row_ids(mask)), count), dtype=bool)
                        physics[entity] = {**values, f.COUPLING_ACTIVE: flags}
            self.write_state(physics, mask=mask)
        if "render" in snapshot:
            if self.render_pipeline is None:
                _stains.restore_masks(self, updates, self.env_ids(mask))
            else:
                self.render_pipeline.write_render_state(snapshot["render"], mask=mask)
