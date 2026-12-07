"""Genesis additions to the portable build and renderer reports."""
import math

from unienv_sim.world import Renderer

from ._asset_parity import PHYSICS_ADAPTER_RULES


class WorldReports:
    """Extend SimWorld/Renderer reports with the host's compiled observations.

    Requires the native scene, soft/rigid bindings and loaded IRs, native
    substep count, sensor choices, and the camera router and render routes.
    """

    def build_report(self):
        report = super().build_report()
        if self._soft:
            grids = {}
            for model in sorted({bind.model for bind in self._soft.values()} & {"pbd", "sph"}):
                solver = getattr(self._scene.sim, f"{model}_solver")
                cells = tuple(int(n) for n in solver.hash_grid_res)
                grids[model] = dict(hash_grid_cells=list(cells), hash_grid_cell_size_m=float(solver.hash_grid_cell_size),
                                    hash_grid_slots=math.prod(cells),
                                    source="option" if "hash_grid_res" in self.options.get(model, {}) else "auto")
            if grids:
                report["genesis_hash_grids"] = grids
        return report

    def _deformable_report(self):
        from unienv_sim.world._build_report import DEFORMABLE_RULES

        report = super()._deformable_report()
        for name, bind in self._soft.items():
            row = report[name]
            row.update(solver=bind.model, topology="exact", rest_geometry=bind.rest.signature,
                       coupler="legacy", coupling="two_way")
            if bind.model == "pbd" and bind.mesh:
                item = DEFORMABLE_RULES.decide("deformable.material.pbd", f"deformable/{name}", subject=name,
                    consumer=f"{self.backend_name}:physics", role="physics",
                    detail="No independent membrane shear; rigid contact is normal-only under the legacy coupler")
                row["fallbacks"].append(item.to_metadata())
        return report

    def _physics_adapter_decisions(self):
        consumer = f"{self.backend_name}:physics"
        def decision(rule, subject, detail):
            return PHYSICS_ADAPTER_RULES.decide(f"physics.genesis.{rule}", subject, detail=detail,
                                                  consumer=consumer, role="physics")

        for key, (_, ir, _) in self._loaded.items():
            for link in ir.links:
                for geom in link.collisions:
                    if geom.contact.restitution:
                        yield decision("restitution", f"entity/{key}/{link.name}/{geom.name}",
                                       "Damping-ratio mapping with a substep stability floor; rebound also depends on the other collider")
            if self._substeps > 1 and key in self._rigids and self._rigids[key].force_drives:
                yield decision("feedback", f"entity/{key}", f"adapter feedback evaluated once per {self._substeps} substeps")
        for name, sensor in self._sensor_choices.items():
            if sensor["kind"] == "ForceTorque" and sensor["computed"] == "derived":
                entity, link = sensor["config"]["mount"]
                yield decision("wrench", f"sensor/{name}", f"{entity}/{link}: post-step sample excludes unreported "
                               "applied forces and moments, including rigid-soft coupling")

    def _parity_render_decisions(self, sample, variants):
        from unienv_sim.world._build_report import OUTPUT_RULES, output_id

        rows = Renderer._parity_render_decisions(self, sample, variants)
        if self._cameras is None:
            return rows
        for camera, routes in self._render_routes.items():
            for variant in variants:
                outputs = [out for out, v in routes if v == variant]
                args = dict(subject=camera, consumer=f"genesis.{variant}", role="render")
                if outputs and self._cameras.resampled(camera, variant):
                    item = OUTPUT_RULES.decide("output.camera.intrinsics.resample", f"camera/{camera}",
                        detail="at most half a native pixel of ray displacement per axis", **args)
                    rows.append({**item.to_metadata(), "outputs": [output_id(camera, out) for out in sorted(outputs)]})
                if "normals" in outputs:
                    subject = output_id(camera, "normals")
                    item = OUTPUT_RULES.decide("output.normals.depth", subject,
                        detail="planar interiors are exact up to depth precision; boundaries may mix triangles", **args)
                    rows.append({**item.to_metadata(), "outputs": [subject]})
        return rows
