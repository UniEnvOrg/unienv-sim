"""One applied parity ledger per world build; no simulator objects in its JSON view."""

from copy import deepcopy
from dataclasses import replace

from ..scene.parity import FallbackItem, ParityRule, ParityRules

REPORT_VERSION = 2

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
    ParityRule("output.segmentation.derive", "segmentation.level", "exact", "gather canonical labels"),
    ParityRule("output.segmentation.unsupported", "segmentation.level", "refused", "reject segmentation level"),
    ParityRule("output.splats.rigid_only", "splats.coverage", "dropped", "omit splat in mixed geometry pass"),
    ParityRule("output.splats.unsupported", "splats.coverage", "refused", "reject missing splat coverage"),
    ParityRule("output.camera.intrinsics.resample", "camera.intrinsics", "approximated", "resample a centered native image"),
    ParityRule("output.normals.depth", "output.normals", "approximated", "reconstruct normals from optical depth"),
    ParityRule("output.debug.overlay", "debug.overlay", "approximated", "draw depth-tested core overlay"),
    ParityRule("output.deformables.unsupported", "deformable.surface", "refused", "reject missing deformable surfaces"),
    ParityRule("output.instance.unsupported", "output.route", "refused", "reject unsupported renderer instance"),
    ParityRule("output.device.unsupported", "output.device", "refused", "reject unsupported output device"),
    ParityRule("output.batch.unsupported", "output.batch", "refused", "reject unsupported render batch"),
    ParityRule("output.overlay.unsupported", "debug.overlay", "refused", "reject invalid overlay inputs"),
    ParityRule("output.host.variants", "output.host", "refused", "require separate hosted renderer instances"),
    ParityRule("output.unsupported", "output.route", "refused", "reject output route"),
))
WORLD_RULES = ParityRules("world", (
    ParityRule("world.reload.unsupported", "physics.masked_reload", "refused", "reject masked reload"),
    ParityRule("world.host.conflict", "world.host", "refused", "require one host for fused roles"),
    ParityRule("world.adapter.unsupported", "physics.adapter", "refused", "reject unavailable physics adapter"),
    ParityRule("world.timestep.unsupported", "physics.timestep", "refused", "reject incompatible timestep"),
    ParityRule("world.component.local_only", "component.placement", "refused", "require a hosted component provider"),
    ParityRule("world.batch.unsupported", "physics.batch", "refused", "reject unsupported physics batch"),
    ParityRule("world.device.unsupported", "physics.device", "refused", "reject unsupported physics device"),
    ParityRule("world.host.non_recordable", "native_element.hosting", "refused", "reject non-recordable native element"),
))
DEFORMABLE_RULES = ParityRules("deformable", (
    ParityRule("deformable.rest.procedural", "deformable.rest", "baked", "materialize procedural rest geometry"),
    ParityRule("deformable.calibration", "deformable.calibration", "approximated", "fit native parameters",
               requires_opt_in=True),
    ParityRule("deformable.rod.axial", "deformable.axial_elasticity", "approximated", "preserve rest segment lengths"),
    ParityRule("deformable.material.pbd", "deformable.material", "approximated", "map to PBD edge and bend compliance"),
    ParityRule("deformable.unsupported", "deformable.solver", "refused", "reject deformable"),
))
OVERRIDE_RULES = ParityRules("override", (
    ParityRule("override.native", "override.field", "native", "apply override"),
    ParityRule("override.unsupported", "override.field", "refused", "reject override"),
))

_DEFORMABLE_ADAPTER_RULES = {}


def register_deformable_rule(backend, representation, rule_id, detail):
    if rule_id not in DEFORMABLE_RULES.rules:
        raise ValueError(f"Unknown deformable adapter rule {rule_id!r}")
    _DEFORMABLE_ADAPTER_RULES.setdefault((backend, representation), {})[rule_id] = detail


def deformable_adapter_decisions(backend, representation, subject_id, **scope):
    for rule_id, detail in _DEFORMABLE_ADAPTER_RULES.get((backend, representation), {}).items():
        yield DEFORMABLE_RULES.decide(rule_id, subject_id, detail=detail, **scope)


def sensor_decision(name, kind, computed, consumer):
    return SENSOR_RULES.decide(f"sensor.{computed}", f"sensor/{name}", subject=name, detail=kind,
                               consumer=consumer, role="physics")


_SLOT_ADAPTER_RULES = {}


def register_slot_rule(backend, mode, rule_id, detail):
    if rule_id not in SLOT_RULES.rules:
        raise ValueError(f"Unknown slot adapter rule {rule_id!r}")
    _SLOT_ADAPTER_RULES[backend, mode] = rule_id, detail


def slot_decision(backend, name, mode):
    rule_id, detail = _SLOT_ADAPTER_RULES.get((backend, mode), (f"slot.{mode}", mode))
    return SLOT_RULES.decide(rule_id, f"slot/{name}", subject=name, detail=detail,
                             consumer=f"{backend}:physics", role="physics")


def output_id(camera, output):
    return f"camera/{camera}/{output}"


class BuildReport:
    def __init__(self):
        self.status = "open"
        self.failure = None
        self._items = {}
        self._deformable_plan = {}
        self._section_providers = {}

    def begin(self):
        self.status = "building"
        self.failure = None
        self._items.clear()

    def add(self, item, *, scope=None, outputs=()):
        """Add one decision; optional scopes let outputs share rather than resynthesize records."""
        if scope:
            item = replace(item, subject_id=f"{scope}/{item.subject_id}")
        key = (item.consumer, item.role, item.rule_id, item.subject_id, item.category)
        if key in self._items:
            self._items[key][1].update(outputs)
        else:
            self._items[key] = item, set(outputs)

    def discard_domain(self, domain):
        self._items = {key: value for key, value in self._items.items()
                       if not value[0].rule_id.startswith(domain + ".")}

    def fail(self, stage, error):
        self.status = "failed"
        self.failure = {"stage": stage, "type": type(error).__name__, "message": str(error)}
        for item in getattr(error, "items", ()):
            if isinstance(item, FallbackItem):
                self.add(item)

    def plan_deformable(self, item):
        self._deformable_plan.setdefault(item.subject_id, []).append(item)

    def deformable_plan(self, subject_id=None):
        if subject_id is not None:
            return tuple(self._deformable_plan.get(subject_id, ()))
        return tuple(item for items in self._deformable_plan.values() for item in items)

    def add_section_provider(self, provider):
        self._section_providers[provider] = None

    def records(self, *, role=None, subject_id=None, fallbacks_only=False):
        return [{**item.to_metadata(), "outputs": sorted(outputs)}
                for item, outputs in self._items.values()
                if (role is None or item.role == role)
                and (subject_id is None or item.subject_id == subject_id)
                and (not fallbacks_only or item.category != "native")]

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
            if item.category == "native":
                continue
            if (physics_subject is not None and item.role == "physics" and
                    (item.subject_id == physics_subject or item.subject_id.startswith(physics_subject + "/"))):
                data.append({**item.to_metadata(), "outputs": sorted(outputs)})
            elif subject in outputs or (not outputs and item.consumer in consumers and item.role == "render"
                                      and (appearance or not _appearance_only(item))):
                data.append({**item.to_metadata(), "outputs": sorted(outputs)})
        return data

    def snapshot(self, **reports):
        decisions = self.records()
        report = deepcopy({"version": REPORT_VERSION, "status": self.status, "failure": self.failure,
                           "decisions": decisions, "fallbacks": [p for p in decisions if p["category"] != "native"],
                           **reports})
        for provider in self._section_providers:
            sections = provider(report)
            if overlap := report.keys() & sections.keys():
                raise ValueError(f"Build report section names already in use: {sorted(overlap)}")
            report.update(deepcopy(sections))
        return report



def _appearance_only(item):
    from ..assets._loss_policy import APPEARANCE

    domain, _, feature = item.feature.partition(".")
    return domain in {"material", "light", "lighting", "dome", "background", "per_env"} or (
        domain == "asset" and feature in APPEARANCE or item.rule_id.startswith("lighting.")
        or item.rule_id == "backdrop.hdri")
