"""One applied parity ledger per world build; no simulator objects in its JSON view."""

from copy import deepcopy
from dataclasses import replace

from ..assets.loss_policy import ASSET_RULES
from ..scene.parity import FallbackItem, ParityRule, ParityRules
from ..scene.spec import ClothGrid, ParticleBlock, Pose, Rod, VolumeGrid

REPORT_VERSION = 5  # package identity and licence provenance

SENSOR_RULES = ParityRules("sensor", (
    ParityRule("sensor.native", "sensor.implementation", "native", "read backend sensor"),
    ParityRule("sensor.derived", "sensor.implementation", "approximated", "derive from simulator state"),
    ParityRule("sensor.unsupported", "sensor.implementation", "refused", "reject unavailable sensor implementation"),
))
SLOT_RULES = ParityRules("slot", (
    ParityRule("slot.native", "slot.mode", "native", "select native scene variants"),
    ParityRule("slot.park", "slot.mode", "approximated", "park inactive variants"),
    ParityRule("slot.park.filtered", "slot.mode", "mapped", "park with per-row collision filtering"),
    ParityRule("slot.reload", "slot.mode", "exact", "rebuild for the selected batch-wide variant"),
    ParityRule("slot.unsupported", "slot.mode", "refused", "reject slot mode"),
))
OUTPUT_RULES = ParityRules("output", (
    ParityRule("output.camera.cubemap", "camera.lens", "approximated", "remap guarded pinhole faces"),
    ParityRule("output.segmentation.derive", "segmentation.level", "exact", "gather canonical labels"),
    ParityRule("output.segmentation.unsupported", "segmentation.level", "refused", "reject segmentation level"),
    ParityRule("output.splats.rigid_only", "splats.coverage", "dropped", "omit splat in mixed geometry pass"),
    ParityRule("output.splats.unsupported", "splats.coverage", "refused", "reject missing splat coverage"),
    ParityRule("output.camera.intrinsics.resample", "camera.intrinsics", "approximated", "resample a centered native image"),
    ParityRule("output.normals.depth", "output.normals", "approximated", "reconstruct normals from optical depth"),
    ParityRule("output.debug.overlay", "debug.overlay", "approximated", "draw depth-tested core overlay"),
    ParityRule("output.cloth_material.unsupported", "deformable.visual_material", "refused", "reject unsupported cloth material"),
    ParityRule("output.deformables.unsupported", "deformable.surface", "refused", "reject missing deformable surfaces"),
    ParityRule("output.instance.unsupported", "output.route", "refused", "reject unsupported renderer instance"),
    ParityRule("output.device.unsupported", "output.device", "refused", "reject unsupported output device"),
    ParityRule("output.batch.unsupported", "output.batch", "refused", "reject unsupported render batch"),
    ParityRule("output.overlay.unsupported", "debug.overlay", "refused", "reject invalid overlay inputs"),
    ParityRule("output.host.variants", "output.host", "refused", "require separate hosted renderer instances"),
    ParityRule("output.unsupported", "output.route", "refused", "reject output route"),
))
WORLD_RULES = ParityRules("world", (
    ParityRule("world.target_interpolation.native", "actuator.target_interpolation", "native",
               "interpolate joint position targets at world ticks"),
    ParityRule("world.target_interpolation.step_hold", "actuator.target_interpolation", "approximated",
               "hold each target from its release tick", requires_opt_in=True),
    ParityRule("world.target_interpolation.reject", "actuator.target_interpolation", "refused",
               "reject unavailable target interpolation"),
    ParityRule("world.command_latency.native", "actuator.command_latency", "native", "switch at a physics tick"),
    ParityRule("world.command_latency.step_quantized", "actuator.command_latency", "approximated",
               "round to the nearest control boundary", requires_opt_in=True),
    ParityRule("world.command_latency.reject", "actuator.command_latency", "refused", "reject unavailable tick scheduling"),
    ParityRule("world.suction.unsupported", "physics.suction", "refused", "reject unavailable suction constraints"),
    ParityRule("world.surface_velocity.unsupported", "physics.surface_velocity", "refused",
               "reject unavailable surface motion or moving carriers"),
    ParityRule("world.contact_partner.unsupported", "physics.contact_partner_filter", "refused", "reject unavailable partner filter"),
    ParityRule("world.contact_partner.slot", "physics.contact_partner_filter.slots", "refused",
               "reject a slot endpoint until the adapter can bind variants (T2)", refusal_code="adapter_refusal"),
    ParityRule("world.native.batch_checkpoint", "physics.native_batch_checkpoint", "refused", "require whole-batch checkpoint support"),
    ParityRule("world.native.state", "physics.native_state", "refused", "native state unavailable"),
    ParityRule("world.coupling_active", "physics.coupling_active", "refused", "Runtime joint coupling unavailable"),
    ParityRule("world.mujoco_sidecar", "physics.mujoco_sidecar", "refused", "CPU MuJoCo sidecar unavailable"),
    ParityRule("world.native.binding", "physics.native_binding", "refused", "native binding unavailable"),
    ParityRule("world.runtime_write.structural", "physics.runtime_write.structural", "refused",
               "require a full build for structural fields"),
    ParityRule("world.runtime_write.layout", "physics.runtime_write.layout", "refused",
               "require build-time native property storage"),
    ParityRule("world.runtime_write.lighting", "render.runtime_write.lighting", "refused",
               "require build-time opt-in for renderer-side lighting rebuilds"),
    ParityRule("world.reload.unsupported", "physics.masked_reload", "refused", "reject masked reload"),
    ParityRule("world.host.conflict", "world.host", "refused", "require one host for fused roles"),
    ParityRule("world.adapter.unsupported", "physics.adapter", "refused", "reject unavailable physics adapter"),
    ParityRule("world.timestep.unsupported", "physics.timestep", "refused", "reject incompatible timestep"),
    ParityRule("world.component.local_only", "component.placement", "refused", "require a hosted component provider"),
    ParityRule("world.stains.unsupported", "render.stains", "refused", "reject unsupported wipeable decals"),
    ParityRule("world.contact_pairs.unsupported", "physics.contact_pairs", "refused", "reject unsupported contact pairs"),
    ParityRule("world.batch.unsupported", "physics.batch", "refused", "reject unsupported physics batch"),
    ParityRule("world.device.unsupported", "physics.device", "refused", "reject unsupported physics device"),
    ParityRule("world.host.non_recordable", "native_element.hosting", "refused", "reject non-recordable native element"),
))
DEFORMABLE_RULES = ParityRules("deformable", (
    ParityRule("deformable.rest.procedural", "deformable.rest", "baked", "materialize procedural rest geometry"),
    ParityRule("deformable.calibration", "deformable.calibration", "approximated", "fit native parameters",
               requires_opt_in=True),
    ParityRule("deformable.rod.beam", "deformable.rod", "approximated", "sweep centreline into a solid FEM beam"),
    ParityRule("deformable.rod.axial", "deformable.axial_elasticity", "approximated", "map axial response to native edge equality"),
    ParityRule("deformable.attachment.vertex", "deformable.attachment", "mapped", "pin mesh vertices to the link"),
    ParityRule("deformable.attachment.pbd", "deformable.attachment", "mapped", "bind particle slots to a rigid link"),
    ParityRule("deformable.attachment.mpm", "deformable.attachment", "approximated", "bind particle slots with damped springs"),
    ParityRule("deformable.material.pbd", "deformable.material", "approximated", "map to PBD edge and bend compliance"),
    ParityRule("deformable.state.canonical", "deformable.state", "exact", "transfer canonical nodal state"),
    ParityRule("deformable.state.cable", "deformable.state", "approximated", "project segment poses and velocities onto canonical vertices"),
    ParityRule("deformable.material.cable", "deformable.material", "mapped", "map cable diameter, density and elastic moduli"),
    ParityRule("deformable.cable.friction", "deformable.friction", "approximated", "set the Newton default shape friction"),
    ParityRule("deformable.material.cable_damping", "deformable.damping", "mapped", "map damping to stretch, shear, bend and twist"),
    ParityRule("deformable.attachment.cable_pin", "deformable.attachments", "native", "pin specified cable vertices to static Xforms"),
    ParityRule("deformable.attachment.nodal_pin", "deformable.attachments", "mapped", "set kinematic targets for named vertices"),
    ParityRule("deformable.attachment.driven_nodal_pin", "deformable.attachments", "approximated", "follow driven links at outer tick boundaries without feedback"),
    ParityRule("deformable.self_collision.native", "deformable.self_collision", "native", "enable solver self-contact"),
    ParityRule("deformable.self_collision.physx_volume", "deformable.self_collision", "approximated", "retain gap-limited PhysX volume self-contact"),
    ParityRule("deformable.contact.physx_offsets", "deformable.radius", "mapped", "set PhysX mesh contact and rest offsets"),
    ParityRule("deformable.coupling.settings", "deformable.solver", "mapped", "record the effective coupled solver settings"),
    ParityRule("deformable.coupling.proxy", "deformable.rigid_coupling", "approximated", "use lagged rigid collider proxies with force feedback"),
    ParityRule("deformable.coupling.one_way", "deformable.rigid_coupling", "mapped", "disable proxy feedback in an initially clean scene"),
    ParityRule("deformable.rod.unsupported", "deformable.solver", "refused", "reject non-transferable rod representation"),
    ParityRule("deformable.material.lame", "deformable.material", "mapped", "convert E and nu to Lamé moduli"),
    ParityRule("deformable.material.membrane", "deformable.material", "mapped", "map integrated surface stiffness"),
    ParityRule("deformable.material.vbd_cloth", "deformable.material", "approximated", "substitute VBD membrane and area terms"),
    ParityRule("deformable.material.unsupported", "deformable.material", "refused", "reject unsupported material"),
    ParityRule("deformable.self_collision.unsupported", "deformable.self_collision", "refused", "reject unsupported self-contact"),
    ParityRule("deformable.attachment.unsupported", "deformable.attachments", "refused", "reject unsupported attachment"),
    ParityRule("deformable.topology.unsupported", "deformable.rest", "refused", "reject incompatible native topology"),
    ParityRule("deformable.clone_capacity.unsupported", "deformable.clone_capacity", "refused", "require a supported PhysX clone capacity"),
    ParityRule("deformable.clone_files.unsupported", "deformable.clone_files", "refused", "require a sufficient open-file limit"),
    ParityRule("deformable.clone_isolation.unsupported", "deformable.clone_isolation", "refused", "preserve the authored collision graph"),
    ParityRule("deformable.rigid_coupling.unsupported", "deformable.rigid_coupling", "refused", "reject unsupported solver coupling"),
    ParityRule("deformable.unsupported", "deformable.solver", "refused", "reject deformable"),
))
OVERRIDE_RULES = ParityRules("override", (
    ParityRule("override.native", "override.field", "native", "apply override"),
    ParityRule("override.unsupported", "override.field", "refused", "reject override"),
))

def deformable_adapter_decisions(capabilities, representation, subject_id, **scope):
    """Yield declared decisions for a representation in author-declared order."""
    for kind, feature, rule_id, detail in capabilities.adapter_rules:
        if kind == "deformable" and feature == representation and not rule_id.startswith("refuse:"):
            yield DEFORMABLE_RULES.decide(rule_id, subject_id, detail=detail, **scope)


def sensor_decision(name, kind, computed, consumer):
    return SENSOR_RULES.decide(f"sensor.{computed}", f"sensor/{name}", subject=name, detail=kind,
                               consumer=consumer, role="physics")


def slot_decision(capabilities, backend_name, name, mode):
    """Report the declared way a backend implements one slot mode."""
    rule_id, detail = next(((rule, note) for kind, feature, rule, note in capabilities.adapter_rules
                            if kind == "slot" and feature == mode), (f"slot.{mode}", mode))
    return SLOT_RULES.decide(rule_id, f"slot/{name}", subject=name, detail=detail,
                             consumer=f"{backend_name}:physics", role="physics")


def output_id(camera: str, output: str) -> str:
    """Stable report subject for a routed camera output."""
    return f"camera/{camera}/{output}"


class BuildReport:
    def __init__(self):
        self.status = "open"
        self.failure = None
        self._items = {}
        self._deformable = None
        self.deformable_provenance = {}
        self._section_providers = {}

    def begin(self):
        self.status = "building"
        self.failure = None
        self._items.clear()
        self.deformable_provenance.clear()

    def add(self, item, *, scope=None, outputs=()):
        """Add one decision; optional scopes let outputs share rather than resynthesize records."""
        if scope:
            item = replace(item, subject_id=f"{scope}/{item.subject_id}")
        key = (item.consumer, item.role, item.rule_id, item.subject_id, item.category)
        if key in self._items:
            self._items[key][1].update(outputs)
        else:
            self._items[key] = item, set(outputs)

    def add_asset(self, entity, selections, *, consumer=None):
        for report in selections:
            for item in report.selection.fallbacks:
                if consumer is not None:
                    item = replace(item, consumer=consumer, role="render")
                self.add(item, scope=f"entity/{entity}")

    def discard_domain(self, domain):
        self._items = {key: value for key, value in self._items.items()
                       if not value[0].rule_id.startswith(domain + ".")}

    def fail(self, stage, error):
        self.status = "failed"
        self.failure = {"stage": stage, "type": type(error).__name__, "message": str(error)}
        for item in getattr(error, "items", ()):
            if isinstance(item, FallbackItem):
                self.add(item)

    def plan_deformables(self, rows, items):
        self._deformable = rows, tuple(items)

    def deformable_rows(self):
        return self._deformable[0] if self._deformable is not None else {}

    def deformable_wire_rows(self):
        return {name: {**row, **self.deformable_provenance.get(name, {})}
                for name, row in self.deformable_rows().items()}

    def record_deformable_provenance(self, rows):
        planned = self.deformable_rows()
        for name, row in rows.items():
            base = planned.get(name, {})
            extra = {key: value for key, value in row.items() if key not in base or base[key] != value}
            if extra:
                self.deformable_provenance[name] = extra

    def deformable_plan(self, subject_id=None):
        items = self._deformable[1] if self._deformable is not None else ()
        return items if subject_id is None else tuple(item for item in items if item.subject_id == subject_id)

    def add_section_provider(self, provider):
        self._section_providers[provider] = None

    def records(self, *, role=None, subject_id=None, fallbacks_only=False):
        return [{**item.to_metadata(), "outputs": sorted(outputs)}
                for item, outputs in self._items.values()
                if (role is None or item.role == role)
                and (subject_id is None or item.subject_id == subject_id)
                and (not fallbacks_only or item.is_fallback)]

    def counted_fallbacks(self):
        return tuple(item for item, _ in self._items.values() if item.counted)

    def fallbacks_by_consumer(self, role):
        grouped = {}
        for row in self.records(role=role, fallbacks_only=True):
            grouped.setdefault(row["consumer"], []).append(row)
        return grouped

    def output_fallbacks(self, subject, *, consumers=(), appearance=True, physics_subject=None):
        data = []
        for item, outputs in self._items.values():
            if not item.is_fallback:
                continue
            if (physics_subject is not None and item.role == "physics" and
                    (item.subject_id == physics_subject or item.subject_id.startswith(physics_subject + "/"))):
                data.append({**item.to_metadata(), "outputs": sorted(outputs)})
            elif subject in outputs or (not outputs and item.consumer in consumers and item.role == "render"
                                      and (appearance or not _appearance_only(item))):
                data.append({**item.to_metadata(), "outputs": sorted(outputs)})
        return data

    def snapshot(self, **reports):
        decisions, fallbacks = [], []
        for item, outputs in self._items.values():
            row = {**item.to_metadata(), "outputs": sorted(outputs)}
            decisions.append(row)
            if item.is_fallback:
                fallbacks.append(row)
        report = deepcopy({"version": REPORT_VERSION, "status": self.status, "failure": self.failure,
                           "decisions": decisions, "fallbacks": fallbacks, **reports})
        for provider in self._section_providers:
            sections = provider(report)
            if overlap := report.keys() & sections.keys():
                raise ValueError(f"Build report section names already in use: {sorted(overlap)}")
            report.update(deepcopy(sections))
        return report



def _appearance_only(item):
    from ..assets.loss_policy import APPEARANCE

    domain, _, feature = item.feature.partition(".")
    return domain in {"material", "light", "lighting", "dome", "background", "per_env"} or (
        domain == "asset" and feature in APPEARANCE or item.rule_id.startswith("lighting.")
        or item.rule_id == "backdrop.hdri")


def asset_report(self):
    """Ranked source provenance by consumer, then entity (including slot choices)."""
    physics = {name: handle.provenance for name, handle in self.physics_assets.items()
               if getattr(handle, "provenance", None) is not None}
    report = {f"{self.backend_name}:physics": physics} if physics else {}
    if self.render_pipeline is not None:
        report.update({key: items for key, items in self.render_pipeline.asset_report().items() if items})
        materials = {key: items for key, items in self.render_pipeline.material_report().items() if items}
        if materials:
            report["materials"] = materials
    return report


def _selected_parts(handle):
    # A supplied composite is loaded as one artifact: its recipe parts are
    # provenance, not selected physics/render files. Do not resolve new sources
    # while reporting a failed build.
    if getattr(handle, "provenance", None) is None:
        return {}
    composition = getattr(handle, "composition", None)
    return composition.parts if composition is not None and composition.realization != "supplied" else {}


def _selection_metadata(report, handle):
    row = report.to_metadata()
    selected = {name: _selection_metadata(part.provenance, part)
                for name, part in _selected_parts(handle).items() if part.provenance is not None}
    if selected:
        row["parts"] = selected
    return row


def _asset_provenance(asset, handle=None, *, selected_part=False):
    from ..assets.manifest import license_labels

    manifest = asset.manifest if asset is not None else None
    package = (manifest.package or {}) if manifest is not None else getattr(asset, "_recorded_package", None) or {}
    local = (manifest.local_provenance or {}) if manifest is not None else {}
    row = {key: package.get(key) for key in ("ref", "id", "version", "digest", "tier")}
    if "alias_of" in package:
        row["alias_of"] = package["alias_of"]
    labels = set(license_labels(package.get("licenses"))) | set(local.get("licenses", ()))
    if manifest is not None:
        labels.update(manifest.resolved_licenses)
        labels.update(manifest.licenses.values())
        if manifest.resolved_digest is not None:
            row["digest"] = manifest.resolved_digest
    row["licenses"] = sorted(labels)
    row["attribution"] = local.get("attribution") or package.get("attribution", {})
    if local.get("tier") == "nc" or row["tier"] is None:
        row["tier"] = local.get("tier")
    if asset is not None and asset.composition is not None:
        selected = _selected_parts(handle)
        row["parts"] = {name: _asset_provenance(part, selected.get(name), selected_part=True)
                        for name, part in asset.composition.parts.items()}
    # Keep the original package-only row for canonical sources.
    if selected_part and (report := getattr(handle, "provenance", None)) is not None and report.source_key != "*":
        row["source_key"] = report.source_key
    return row


def _assets_provenance(world):
    consumers = [(f"{world.backend_name}:physics", world.physics_assets)]
    if world.render_pipeline is not None:
        consumers.extend(world.render_pipeline._routed_visual_assets())
    scales = getattr(world, "_alias_scales", {})
    return {consumer: {name: {**_asset_provenance(getattr(handle, "_asset", None), handle), **scales.get(name, {})}
                       for name, handle in assets.items()}
            for consumer, assets in consumers if assets}


def _plan_deformables(self):
    """Compute static rest and calibration evidence once per frozen scene."""
    if self._parity._deformable is not None:
        return
    rows, items = {}, []
    consumer = f"{self.backend_name}:physics"
    for spec in self.scene.deformables:
        row = rows[spec.name] = {"representation": spec.representation}
        subject = f"deformable/{spec.name}"
        args = dict(subject=spec.name, consumer=consumer, role="physics")
        if isinstance(spec.asset, (Rod, ClothGrid, VolumeGrid, ParticleBlock)):
            items.append(DEFORMABLE_RULES.decide("deformable.rest.procedural", subject, **args))
        for item in deformable_adapter_decisions(self.capabilities, spec.representation, subject, **args):
            items.append(item)
        if result := spec.material.calibration.get(self.backend_name):
            row["calibration"] = result
            detail = f"{result.get('reference')} reference; relative RMSE: {result.get('relative_rmse')}"
            if held_out := result.get("validation_channel_relative_rmse"):
                detail += f"; held-out per-channel relative RMSE: {held_out}"
            items.append(DEFORMABLE_RULES.decide(
                "deformable.calibration", subject, **args, accepted=("deformable.calibration",), detail=detail))
    self._parity.plan_deformables(rows, items)


def _physics_build_evidence(self, full):
    items = []
    if full:
        self._plan_deformables()
        # Keep authored and adapter evidence interleaved by subject as before.
        ledger = self._parity
        for name in ledger.deformable_rows():
            items.extend(ledger.deformable_plan(f"deformable/{name}"))
            provenance, decisions = self.deformable_build_evidence(name)
            if provenance:
                ledger.deformable_provenance[name] = dict(provenance)
            items.extend(decisions)
    return (*items, *self.physics_adapter_decisions())


def _record_asset_decisions(self):
    if self.render_pipeline is not None:
        self.render_pipeline._record_asset_decisions()
    def record(entity, handle):
        self._parity.add_asset(entity, getattr(handle, "selections", {}).values())
        for part, selected in _selected_parts(handle).items():
            record(f"{entity}/part/{part}", selected)

    for entity, handle in self.physics_assets.items():
        record(entity, handle)


def _record_build_decisions(self, *, full=True):
    consumer = f"{self.backend_name}:physics"
    self._record_asset_decisions()
    for name, edge in self.physics_plan.root_attachments.items():
        detail = (f"root world weld dropped for dynamic object {name}" if edge.type == "fixed" else
                  f"floating joint {edge.name!r} used as the free root of dynamic object {name}")
        if edge.origin != Pose():
            detail += f"; folded local offset {edge.origin} into the initial root pose"
        self._parity.add(ASSET_RULES.decide("asset.root_attachment.exact", f"entity/{name}", subject=name,
                                           detail=detail, consumer=consumer, role="physics"))
    for name, sensor in self._sensor_choices.items():
        self._parity.add(sensor_decision(name, sensor["kind"], sensor["computed"], consumer),
                         outputs=(f"sensor/{name}",))
    for name, mode in self.slot_modes.items():
        self._parity.add(slot_decision(self.capabilities, self.backend_name, name, mode))
    for entity, bindings in self.physics_plan.override_bindings.items():
        for binding in bindings:
            target = f"{binding.scope}/{binding.target}/{binding.field}"
            self._parity.add(OVERRIDE_RULES.decide("override.native", f"entity/{entity}/override/{target}",
                                                  subject=entity, detail=target, consumer=consumer, role="physics"))
    items = self._physics_build_evidence(full)
    sensor_outputs = {f"sensor/{name}" for name in self._sensor_choices}
    for item in items:
        outputs = (item.subject_id,) if item.subject_id in sensor_outputs else ()
        self._parity.add(item, outputs=outputs)
    if self.render_pipeline is not None:
        self.render_pipeline._record_output_decisions()
    return items


def build_report(self):
    """Versioned applied decisions and provenance for the most recent build attempt."""
    from ..plugins.upstream import version_warnings
    from .native_options import build_evidence

    if self._parity.status == "failed":
        self._record_asset_decisions()
    pipeline = self.render_pipeline
    # The failed operation can have lost its host or left native readback
    # unavailable. In either case, preserve the original failure.
    if self._parity.status == "failed":
        options = {"unavailable": "build did not complete"}
    else:
        try:
            options = build_evidence(self)
        except (ConnectionError, TimeoutError, OSError) as error:
            options = {"unavailable": str(error)}
    assets = self.asset_report()
    materials = assets.pop("materials", {})
    self._plan_deformables()
    ledger = self._parity
    planned = ledger.status in {"frozen", "building"}
    deformables = {}
    for name, row in ledger.deformable_rows().items():
        subject = f"deformable/{name}"
        fallbacks = ([item.to_metadata() for item in ledger.deformable_plan(subject)] if planned
                     else ledger.records(role="physics", subject_id=subject, fallbacks_only=True))
        deformables[name] = {**row, **ledger.deformable_provenance.get(name, {}), "fallbacks": fallbacks}
    handles = {f"{self.backend_name}:physics": self.physics_assets}
    if pipeline is not None:
        handles.update(pipeline._routed_visual_assets())
    latency = {k: node.report() for k, node in getattr(self, '_latency_nodes', {}).items()
               if hasattr(node, 'delay_ticks')}
    return self._parity.snapshot(
        debug=self.debug,
        **({'command_latency': latency} if latency else {}),
        native_elements=self.native_inputs.report, sensors=self._sensor_choices, native_options=options,
        native_nodes=getattr(self, "_native_node_report", {}), host_nodes=getattr(self, "_host_node_report", {}),
        upstream_versions=self._upstream_versions, warnings=version_warnings(self._upstream_versions),
        deformables=deformables,
        slots={name: {"mode": mode, "fallbacks": ledger.records(
                   role="physics", subject_id=f"slot/{name}", fallbacks_only=True)}
               for name, mode in self.slot_modes.items()},
        **({"lens_limits": pipeline.lens_limits} if pipeline is not None and pipeline.lens_limits else {}),
        render_fallbacks=pipeline.render_fallback_report() if pipeline is not None else {},
        lighting={consumer: {k: v for k, v in selected.to_metadata().items() if k != "fallbacks"}
                  for consumer, selected in pipeline.lighting_report().items()}
        if pipeline is not None else {},
        assets={consumer: {entity: _selection_metadata(selection, handles.get(consumer, {}).get(entity))
                           for entity, selection in rows.items()}
                for consumer, rows in assets.items()}, materials=materials,
        assets_provenance=_assets_provenance(self),
        backdrop=pipeline.backdrop_report() if pipeline is not None else {},
    )
