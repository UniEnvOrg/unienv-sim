"""Genesis additions to the portable build and renderer reports."""
import math

from unienv_sim.world import Renderer

from unienv_sim.scene.parity import ParityRule, ParityRules

from ._asset_parity import PHYSICS_ADAPTER_RULES
from ._logging import AMD_PHYSICS_DETAIL

_SOFT_RULES = ParityRules("deformable", (
    ParityRule("deformable.genesis.sap_self_contact", "deformable.volume.self_collision", "native",
               "use scene-wide SAP tetrahedral self-contact", requires_opt_in=True),
))

_NYX_RULES = ParityRules("render", (
    ParityRule("render.nyx.gpu_backends", "render.nyx.gpu_backends", "native", "draw using upstream Nyx Vulkan interop"),
))


class WorldReports:
    """Extend SimWorld/Renderer reports with the host's compiled observations.

    Requires the native scene, soft/rigid bindings and loaded IRs, native
    substep count, sensor choices, and the camera router and render routes.
    """

    def build_report(self):
        report = super().build_report()
        if report["status"] == "built" and self._soft:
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

    def deformable_build_evidence(self, entity):
        from unienv_sim.world.build_report import DEFORMABLE_RULES

        bind = self._soft.get(entity)
        if bind is None:
            return {}, ()
        row = dict(solver=bind.model, topology="exact", rest_geometry=bind.rest.signature,
                   coupler="legacy", coupling="two_way")
        items = []
        args = dict(subject=entity, consumer=f"{self.backend_name}:physics", role="physics")
        subject = f"deformable/{entity}"
        if bind.spec.representation == "volume" and bind.spec.self_collision and self.options.get("sap_self_contact"):
            row.update(coupler="sap", self_collision="native")
            items.append(_SOFT_RULES.decide("deformable.genesis.sap_self_contact", subject,
                detail="Implicit FEM, rigid+volume scene only, scene-wide opt-in; fp32 supported",
                accepted=("deformable.genesis.sap_self_contact",), **args))
        if bind.beam:
            row.update(topology="approximated", vertex_map=bind.beam.record())
        if bind.spec.attachments:
            rule = "mpm" if bind.model == "mpm" else "pbd" if not bind.mesh else "vertex"
            detail = ("Critically damped spring; offset lags a moving link" if rule == "mpm"
                      else "Native pinned points retain their link-local offset")
            items.append(DEFORMABLE_RULES.decide(f"deformable.attachment.{rule}", subject, detail=detail, **args))
        if bind.model == "pbd" and bind.mesh:
            items.append(DEFORMABLE_RULES.decide("deformable.material.pbd", subject,
                detail="No independent membrane shear; rigid contact is normal-only under the legacy coupler", **args))
        return row, tuple(items)

    def physics_adapter_decisions(self):
        consumer = f"{self.backend_name}:physics"
        def decision(rule, subject, detail):
            return PHYSICS_ADAPTER_RULES.decide(f"physics.genesis.{rule}", subject, detail=detail,
                                                  consumer=consumer, role="physics")

        if self.device.type == "cuda":
            import torch

            if torch.version.hip:
                yield decision("amdgpu", "physics/amdgpu", AMD_PHYSICS_DETAIL)
        for key, (_, ir, _) in self._loaded.items():
            if key in self._rigids:
                for name, mode in self._rigids[key].spring_modes.items():
                    yield decision(f"joint_spring.{mode}", f"entity/{key}/{name}",
                                   "Static assignment at build, with no adapter commands on the step path")
            for link in ir.links:
                for geom in link.collisions:
                    if geom.contact.restitution:
                        yield decision("restitution", f"entity/{key}/{link.name}/{geom.name}",
                                       "Damping-ratio mapping with a substep stability floor; rebound also depends on the other collider")
            if self._substeps > 1 and key in self._rigids and self._rigids[key].force_drives:
                yield decision("feedback", f"entity/{key}", f"adapter feedback evaluated once per {self._substeps} substeps")
        for name, sensor in self.sensor_selections.items():
            if sensor["kind"] == "ForceTorque" and sensor["computed"] == "derived":
                entity, link = sensor["config"]["mount"]
                yield decision("wrench", f"sensor/{name}", f"{entity}/{link}: post-step sample excludes unreported "
                               "applied forces and moments, including rigid-soft coupling")

    def render_adapter_decisions(self, sample, variants):
        from unienv_sim.world.build_report import OUTPUT_RULES, output_id

        rows = Renderer.render_adapter_decisions(self, sample, variants)
        if self._cameras is None:
            return rows
        for camera, routes in self.render_plan.routes.items():
            for variant in variants:
                outputs = [out for out, v in routes if v == variant]
                args = dict(subject=camera, consumer=f"genesis.{variant}", role="render")
                if outputs and variant == "nyx" and self.graphics_paths[variant][1] == "amd:hip":
                    item = _NYX_RULES.decide("render.nyx.gpu_backends", f"camera/{camera}",
                        detail="AMD ROCm/HIP via Vulkan: documented upstream, unverified here", **args)
                    rows.append({**item.to_metadata(), "outputs": [output_id(camera, out) for out in sorted(outputs)]})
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
