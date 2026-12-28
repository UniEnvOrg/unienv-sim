"""Generate backends/support-matrix.md at build time (mkdocs-gen-files).

Columns come from the BackendSpecs this repository's packages register (the
``unienv_sim.backends`` entry points in packages/*/pyproject.toml), loaded through the
same light spec modules ``python -m unienv_sim backends`` reads; no simulator is imported.
Conformance columns come from the reports committed in docs/backends/reports/, written by
scripts/nightly.py. Upstream limitation tables come from docs/backends/upstream/*.yaml.
"""

from __future__ import annotations

import ast
from functools import partial
from importlib import import_module
from pathlib import Path
import sys

import mkdocs_gen_files
import yaml
from packaging.version import Version

from unienv_sim.assets.loss_policy import transport_rules, verbatim_asset
from unienv_sim.assets.source_selection import loss_fallbacks
from unienv_sim.assets.convert import LossEntry, LossReport
from unienv_sim.assets.ir import AssetIR, Link, PBRMaterial
from unienv_sim.assets.materials import MaterialResolver
from unienv_sim.conformance.published_reports import load_published_reports
from unienv_sim.conformance.parity_evidence import checkout_dependencies, checkout_fingerprints, complete_report, current_report, verified_claims
from unienv_sim.scene.spec import (Background, DiskLight, DistantLight, DomeLight, Gradient, Lighting,
                                   ObjectSlot, PointLight, RectLight, SceneSpec, SpotLight)
from unienv_sim.world.build_report import deformable_adapter_decisions, sensor_decision, slot_decision
from unienv_sim.world.capabilities import resolve_slot_modes
from unienv_sim.world.lighting import evaluate
from unienv_sim.world.segmentation import segmentation_sources

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from _repo import backend_entries
finally:
    sys.path.pop(0)

REPORTS = Path("docs/backends/reports")
UPSTREAM = Path("docs/backends/upstream")
OUT = Path("backends/support-matrix.md")
PAGE_NAMES = {"reference-camera": "reference", "mjwarp": "mujoco-warp",
              "isaaclab-newton": "isaac-lab", "ovphysx": "isaac-lab"}
PARITY_ORDER = ("native", "exact", "mapped", "baked", "approximated", "dropped", "refused")
SENSOR_KINDS = {"IMU", "ForceTorque", "JointTorque", "Range", "Tactile"}

PHYSICS_ROWS = {
    "parallel_envs": "Parallel environments",
    "devices": "Devices",
    "seeding": "Simulator seeding",
    "deterministic": "Determinism",
    "body_pose_in_state": "Link poses in state",
    "slot_modes": "Object slot modes",
    "per_env_overrides": "Per-env asset overrides",
    "masked_reload": "Masked reload",
    "per_env_collision_toggle": "Per-env collision toggle",
    "loop_closure_kinds": "Loop closures",
    "tendon_kinds": "Tendons",
    "actuator_kinds": "Actuator command kinds",
    "tick_scheduled_targets": "Tick-scheduled actuator targets",
    "native_checkpoint": "Native masked checkpoint",
    "native_batch_checkpoint": "Native whole-batch checkpoint",
    "mujoco_sidecar": "CPU MuJoCo query sidecar",
    "fixed_tendon_features": "Fixed tendon features",
    "unsupported_internal_joints": "Unsupported internal joints",
    "deformables": "Deformables",
    "deformable_attachments": "Deformable attachments",
    "deformable_fixed_attachment_motion": "Attachments on teleported fixed mounts",
    "deformable_self_collision": "Deformable self-collision",
    "deformable_one_way": "One-way deformable coupling",
    "particles": "Particles",
    "body_properties_per_env": "Per-env body properties",
    "contact_partner_filter": "Contact partner filtering (ordinary rigid entities)",
    "coupling_active": "Per-lane joint coupling activation (local)",
    "contact_pairs": "Solved geom pairs (local; Newton: rigid CUDA MJWarp contacts)",
    "derived_sensors": "Derived sensor nodes",
}
RENDER_ROWS = {
    "outputs": "Camera outputs",
    "depth_normals": "Geometric normals derived from depth",
    "seg_levels": "Segmentation levels",
    "batched": "Batched cameras",
    "pbr": "PBR materials (summary)",
    "material_channels": "Material channels",
    "splat_outputs": "Gaussian splat passes",
    "deformable_surfaces": "Deformable surfaces",
    "deformable_outputs": "Deformable surface outputs by representation",
    "particle_surfaces": "Particle rendering",
    "debug_draw_separate_pass": "Separate debug pass",
    "output_devices": "Outputs on",
    "graphics": "Draws with",
}

LIGHTING_ROWS = {
    "lights": "Direct light types",
    "max_lights": "Direct light limit",
    "shadows": "Direct-light shadows",
    "shadow_lights": "Direct light types with shadows",
    "soft_shadows": "Light size for soft shadows",
    "soft_shadow_lights": "Emitter types with soft shadows",
    "screen_space_dome_shadows": "Screen-space dome occlusion",
    "dome": "Dome lighting",
    "texture_dome_shadows": "Textured-dome occlusion",
    "dome_background_coupled": "Dome coupled to visible sky",
    "native_dome_background": "Native dome sky with independent override",
    "background": "Independent background",
    "per_env": "Per-environment lighting",
}


def page_for(name):
    return PAGE_NAMES.get(name, name) + ".md"


def registered_specs():
    """Load light specs from the checkout's backend entry-point declarations."""
    specs = {}
    entries = list(backend_entries())
    sources = list(dict.fromkeys(str(package / "src") for _, _, package, _ in entries))
    # An editable install may point at a different checkout. Load the specs
    # next to the YAML being validated, even if PYTHONPATH omits a backend.
    sys.path[:] = sources + [path for path in sys.path if path not in sources]
    for name, target, package, distribution in entries:
        module, _, attr = target.partition(":")
        spec = getattr(import_module(module), attr)
        if spec.name != name:
            raise ValueError(f"{package / 'pyproject.toml'}: entry point {name!r} exports spec {spec.name!r}")
        specs[name] = (distribution, spec)
    if not specs:
        raise RuntimeError("No backend specs found: is unienv-sim importable?")
    return specs


def cell(value):
    if value is True:
        return "✅ yes"
    if value is False:
        return "❌ no"
    if value is None:
        return "—"
    if isinstance(value, (list, tuple, set, frozenset)):
        return ", ".join(f"`{v}`" for v in sorted(value)) if value else "none"
    return f"`{value}`"


def render_cell(caps, key, consumer, graphics_evidence):
    if key == "splat_outputs":
        return "all declared outputs" if caps.splat_outputs is None else cell(caps.splat_outputs)
    if key == "deformable_outputs":
        if not caps.deformable_surfaces:
            return "—"
        suffix = " (fused only)" if not caps.split_deformable_surfaces else ""
        if caps.split_deformable_surfaces and caps.split_deformable_kinds is not None:
            suffix = f" (split: {cell(caps.split_deformable_kinds)} only)"
        return ("; ".join(f"{kind}: {cell(outputs)}" for kind, outputs in sorted(caps.deformable_outputs.items()))
                if caps.deformable_outputs else "All declared outputs") + suffix
    if key != "graphics":
        return cell(getattr(caps, key))
    return "<br>".join(f"`{g.api}`: " + ", ".join(f"`{d}`" + graphics_evidence.get((consumer, g.api, d), "")
                                               for d in g.devices) for g in caps.graphics) or "—"


def lighting_cell(caps, key):
    value = getattr(caps, key)
    if key == "max_lights" and value is None:
        return "No fixed limit declared"
    if key == "shadow_lights":
        return cell((caps.lights if value is None else value) if caps.shadows else ())
    if key == "texture_dome_shadows" and "texture" not in caps.dome:
        return "—"
    return cell(value)


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


_FIELDS = {"feature", "rung", "fallback", "reason", "checked_with", "recheck_when", "probe"}
_FALLBACKS = frozenset(PARITY_ORDER)
_CONFORMANCE = Path("packages/unienv-sim/src/unienv_sim/conformance")


def validate_probe(probe, where):
    """Resolve a registry test node ID without importing or collecting tests."""
    if probe is not None:
        if not isinstance(probe, str):
            raise ValueError(f"{where}: probe must be a test node id or null")
        file, _, test = probe.partition("::")
        # Shared conformance tests first, then backend package tests (backend-specific limitations).
        candidates = [_CONFORMANCE / file, *sorted(Path("packages").glob(f"*/tests/{file}"))]
        if Path(file).name != file or not file.startswith("test_") or not any(
                fixture.is_file() and any(isinstance(node, ast.FunctionDef) and node.name == test
                                          for node in ast.parse(fixture.read_text(encoding="utf-8")).body)
                for fixture in candidates):
            raise ValueError(f"{where}: unknown conformance probe {probe!r}")


def limitation_rows(path, spec):
    """Check registry structure, tracked packages and concrete probe references at docs build time."""
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"{path}: expected a list of upstream limitations")
    seen = set()
    rows = []
    for n, row in enumerate(entries, 1):
        where = f"{path}, entry {n}"
        if not isinstance(row, dict) or not _FIELDS <= row.keys() <= _FIELDS | {"coverage_checks"}:
            raise ValueError(f"{where}: expected fields {sorted(_FIELDS)}, plus optional coverage_checks")
        for key in _FIELDS - {"checked_with", "probe"}:
            if not isinstance(row[key], str) or not row[key].strip():
                raise ValueError(f"{where}: {key} must be a nonempty string")
        if "coverage_checks" in row:
            scope = row["coverage_checks"]
            if (row["rung"] != "refused" or not isinstance(scope, list) or not scope
                    or not all(isinstance(check, str) and check.strip() for check in scope)
                    or len(set(scope)) != len(scope)):
                raise ValueError(f"{where}: coverage_checks must list exact unavailable checks on a refused entry")
        feature = row["feature"]
        if feature in seen or row["rung"] not in _FALLBACKS:
            raise ValueError(f"{where}: duplicate feature {feature!r} or invalid rung {row['rung']!r}")
        seen.add(feature)
        versions = row["checked_with"]
        if (not isinstance(versions, dict) or not versions or versions.keys() - spec.verified_with.keys()
                or not all(isinstance(v, str) for v in versions.values())):
            raise ValueError(f"{where}: checked_with must contain quoted versions of tracked packages")
        for value in versions.values():
            Version(value)
        probe = row["probe"]
        validate_probe(probe, where)
        cells = (f"`{feature}`", f"**{row['rung']}**: {row['fallback']}", row["reason"],
                 ", ".join(f"`{name} {v}`" for name, v in versions.items()), row["recheck_when"],
                 f"`{probe}`" if probe else "—")
        rows.append(tuple(text.replace("|", "\\|").replace("\n", " ") for text in cells))
    return rows


def write_upstream_tables(specs):
    expected = {name for name, (_, spec) in specs.items()}
    existing = {path.stem for path in UPSTREAM.glob("*.yaml")}
    if expected != existing:
        raise ValueError(f"Backend registry/YAML mismatch: {sorted(expected ^ existing)}")
    by_page = {}
    for name, (_, spec) in specs.items():
        rows = limitation_rows(UPSTREAM / f"{name}.yaml", spec)
        by_page.setdefault(page_for(name), []).append((name, rows))
    for page, sections in by_page.items():
        with mkdocs_gen_files.open(f"backends/{page}", "r") as original:
            content = original.read()
        lines = ["## Upstream limitations", "",
                 "Known constraints and verified routes in the audited upstream releases, not a list of missing adapter features. "
                 "See [Rescanning after an upstream release]"
                 "(../contributing/upstream-releases.md#rescanning-after-an-upstream-release).", ""]
        for name, rows in sections:
            if len(sections) > 1:
                lines.extend((f"### `{name}`", ""))
            lines.extend((f"[Registry source](upstream/{name}.yaml).", ""))
            if rows:
                lines.append(table(("Feature", "Rung and fallback", "Upstream reason", "Checked with",
                                    "Recheck when", "Conformance probe"), rows))
            else:
                lines.extend(("No upstream simulator; this is a built-in test backend.", ""))
        with mkdocs_gen_files.open(f"backends/{page}", "w") as generated:
            generated.write(content.rstrip() + "\n\n" + "\n".join(lines) + "\n")
        mkdocs_gen_files.set_edit_path(f"backends/{page}", f"docs/backends/{page}")


def status(name, spec, report, current):
    if spec.purpose == "testing":
        return "conformant" if name in current else "not verified"
    evidence = (report or {}).get("nightly") or {}
    return evidence.get("tier", "experimental") if name in current else "experimental"


def outcome_rows(report, name):
    rows = []
    for result in report["results"]:
        if result.get("backend") not in (None, name):
            continue
        test = result["id"].split("::", 1)[-1]
        detail = result.get("skip_reason", "")
        if not detail and result["outcome"] != "passed" and result.get("message"):
            detail = result["message"].strip().splitlines()[-1]
            detail = detail.rsplit("Skipped: ", 1)[-1].rstrip("')")
        mark = {"passed": "✅", "skipped": "⏭️", "failed": "❌"}.get(result["outcome"], result["outcome"])
        rows.append((f"`{test}`", f"{mark} {result['outcome']}", detail.replace("|", "\\|")))
    return rows


def escape_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def section_overview(w, specs, reports, names, link, current):
    w("---\nhide:\n  - navigation\n---\n\n# Support matrix\n\n")
    w("Tiers are computed by the latest full nightly: **verified** requires passing conformance, applicable "
      "drift within a covered baseline, and passing scheduled asset and pairing checks; **best effort** "
      "has documented skips or pending baseline coverage; **experimental** has no qualifying result or a "
      "failure. Historical conformance reports do not set a tier. Testing backends are listed separately.\n\n")

    w("??? info \"How this page is generated\"\n"
      "    This page is generated by `docs/gen_support_matrix.py` from the `BackendSpec` each package in "
      "this repository registers (its declared capabilities) and from the conformance reports committed in "
      "`docs/backends/reports/`. Edit the specs or refresh the reports, never this page; see "
      "[Running the conformance kit](../guides/running-conformance.md#refreshing-the-reports-on-this-site).\n\n")
    w("## Overview\n\n")
    rows = []
    for label, get in (
        ("Package", lambda n, s: f"`{specs[n][0]}`"),
        ("Verified with", lambda n, s: "<br>".join(f"`{p} {v}`" for p, v in sorted(s.verified_with.items())) or "—"),
        ("Roles", lambda n, s: " + ".join(r for r in ("physics", "render") if getattr(s, r))),
        ("Support tier", lambda n, s: f"**{status(n, s, reports.get(n), current)}**"),
        ("Nightly (UTC)", lambda n, s: reports.get(n, {}).get("nightly", {}).get("timestamp", "—")),
        ("Conformance", lambda n, s: ", ".join(f"{v} {k}" for k, v in sorted(reports[n]["counts"].items()))
         if n in reports else "no report"),
        ("Components", lambda n, s: cell(tuple(c for r in (s.physics, s.render) if r for c in r.components))),
        ("Asset targets", lambda n, s: cell(tuple(dict.fromkeys(t for r in (s.physics, s.render) if r
                                                               for t in r.asset_targets)))),
        ("Families", lambda n, s: cell(s.families)),
        ("Contracts", lambda n, s: ", ".join(f"{k} `{v}`" for k, v in s.contracts.items()) or "—"),
        ("Simulator extra", lambda n, s: cell(s.hosting.extras)),
    ):
        rows.append([label] + [get(n, specs[n][1]) for n in names])
    w(table(["", *(link[n] for n in names)], rows))


def section_physics(w, specs, present, link):
    w("\n## Physics role\n\n")
    def physics_cell(caps, key):
        value = caps.native_checkpoint or caps.native_batch_checkpoint if key == "native_batch_checkpoint" else getattr(caps, key)
        return "unrestricted" if value is None and key in {"loop_closure_kinds", "tendon_kinds"} else cell(value)

    rows = [[label] + [physics_cell(specs[n][1].physics.capabilities, key) for n in present]
            for key, label in PHYSICS_ROWS.items()]
    rows.append(["Native sensor nodes"] + [cell(SENSOR_KINDS & specs[n][1].physics.overrides.keys()) for n in present])
    w(table(["Capability", *(link[n] for n in present)], rows))
    w("Sensor shape and geometry restrictions are listed in [Sensor nodes](../concepts/sensors.md).\n")


def render_columns(specs, names):
    # One column per renderer variant, addressed as "<backend>.<variant>" in CameraSpec.outputs.
    # A variant without its own table inherits the backend's (RenderCapabilities.variants).
    columns = []
    for n in names:
        role = specs[n][1].render
        if role is not None:
            caps = role.capabilities
            for variant in caps.renderers:
                columns.append((n, variant, caps.for_variant(variant)))
    return columns


def section_render(w, columns, header, graphics_evidence):
    w("\n## Render role\n\n")
    w("One column per renderer variant, as selected in `CameraSpec.outputs` (`\"<backend>.<variant>\"`); the first "
      "variant of a backend is its default. A fused backend renders with its own physics; any of these can also "
      "render another backend's physics. **Outputs on** is array placement; **Draws with** is the graphics "
      "API and hardware. ✓ marks a path exercised successfully on the verification host (✓† for an archived run).\n\n")
    rows = [[label] + [render_cell(caps, key, f"{backend}.{variant}", graphics_evidence) for backend, variant, caps in columns] for key, label in RENDER_ROWS.items()]
    w(table(header, rows))

    w("\n## Lighting by renderer variant\n\n")
    w("These are native capabilities. See [Lighting and alternatives](../concepts/lighting-and-alternatives.md) "
      "for selection, fallback, and reporting. An independent background does not provide illumination.\n\n")
    rows = [[label] + [lighting_cell(caps.lighting, key) for _, _, caps in columns] for key, label in LIGHTING_ROWS.items()]
    w(table(header, rows))


def section_render_parity(w, columns, header, evidence):
    w("\n## Feature parity ladder\n\n")
    w("Cells are calculated from declared capabilities. A ✓ means a matching test property passed in a full kit report "
      "with current source fingerprints. ✓† is a match in an archived full report, not verification of this checkout. "
      "Unmarked cells are declarations, not test evidence. "
      "A refused feature cannot be supplied by the evaluated route.\n\n")


    rung = partial(parity_cell, evidence)


    def light_rung(rig, caps, name, variant, feature):
        items = evaluate(rig, caps, per_env=False, consumer=f"{name}.{variant}")
        category = max((item.category for item in items), key=PARITY_ORDER.index, default="native")
        return rung(f"{name}.{variant}", feature, category)


    lights = {"distant": DistantLight, "point": PointLight, "spot": SpotLight, "rect": RectLight, "disk": DiskLight}
    rows = []
    for label, light in lights.items():
        light = light(label, cast_shadows=False, **({"angle": 0.} if label == "distant" else {}))
        rig = Lighting(lights=[light], dome=None)
        rows.append([f"Lighting: {label}"] + [light_rung(rig, caps.lighting, n, v, f"lighting.{label}") for n, v, caps in columns])
    for label, rig in (("gradient", Lighting(background=Background(gradient=Gradient()), lights=(), dome=None)),
                       ("HDR dome", Lighting(dome=DomeLight(texture="fixture.hdr", visible=False), lights=()))):
        rows.append([f"Lighting: {label}"] + [light_rung(rig, caps.lighting, n, v, f"lighting.{label}") for n, v, caps in columns])
    for label in ("entity", "link", "visual", "class"):
        cells = []
        for backend, variant, caps in columns:
            output = f"seg_{label}"
            plan = segmentation_sources((output,), caps.seg_levels) if output in caps.outputs else None
            category = "refused" if plan is None else ("native" if plan[output] == output else "exact")
            cells.append(rung(f"{backend}.{variant}", f"segmentation.single.{label}", category))
        rows.append([f"Segmentation (standalone): {label}", *cells])
    rows.append(["Separate native debug pass", *(rung(f"{n}.{v}", "debug.separate_pass",
                 "native" if caps.debug_draw_separate_pass else "refused") for n, v, caps in columns)])
    for output in ("rgb", "depth"):
        rows.append([f"Scene splats: {output}", *(rung(f"{n}.{v}", f"splats.{output}",
                     "native" if caps.draws_splats(output) and output in caps.outputs else "refused")
                     for n, v, caps in columns)])
    for label, fixture in (
        ("roughness", PBRMaterial(roughness=.4)),
        ("normal map", PBRMaterial(normal_texture="normal.png")),
        ("occlusion map", PBRMaterial(occlusion_texture="ao.png")),
        ("separate ORM", PBRMaterial(roughness_texture="r.png", metallic_texture="m.png")),
        ("emission (opt-in)", PBRMaterial(emissive=(.3, 0., 0.), bake={"emissive": True})),
    ):
        cells = []
        for backend, variant, caps in columns:
            consumer = f"{backend}.{variant}"
            resolver = MaterialResolver(consumer, (consumer,), caps.material_channels,
                                        classic=caps.classic_material, classic_reflectance=caps.classic_reflectance,
                                        base_color_emission=caps.base_color_emission, alpha_test=caps.material_alpha_test)
            items = resolver.evaluate(fixture, "sample", equal_texture_dimensions=True)
            category = max((item.category for item in items), key=PARITY_ORDER.index, default="native")
            cells.append(rung(consumer, f"material.{label}", category))
        rows.append([f"Materials: {label}", *cells])
    w(table(header, rows))


def section_physics_parity(w, specs, present, link, evidence):
    rung = partial(parity_cell, evidence)


    rows = []
    for kind in sorted(SENSOR_KINDS):
        for implementation in ("native", "derived"):
            cells = []
            for name in present:
                physics = specs[name][1].physics
                offered = kind in (physics.overrides if implementation == "native" else physics.capabilities.derived_sensors)
                consumer = f"{name}:physics"
                item = sensor_decision("sample", kind, implementation if offered else "unsupported", consumer)
                category = ("approximated" if offered and implementation == "native"
                            and kind in physics.capabilities.native_sensor_approximations else item.category)
                cells.append(rung(consumer, f"sensor.{kind}", category))
            rows.append([f"{kind} ({implementation})", *cells])
    w("\n### Physics sensors\n\n")
    w(table(["Capability", *(link[n] for n in present)], rows))

    rows = []
    for representation in ("rod", "cloth", "volume"):
        cells = []
        for name in present:
            caps = specs[name][1].physics.capabilities
            consumer = f"{name}:physics"
            items = tuple(deformable_adapter_decisions(caps, representation, "sample", consumer=consumer, role="physics"))
            category = max((item.category for item in items), key=PARITY_ORDER.index, default="native")
            if representation not in caps.deformables:
                category = "refused"
            cells.append(rung(consumer, f"deformable.{representation}", category))
        rows.append([f"Deformable: {representation}", *cells])
    for mode in ("native", "reload", "park"):
        cells = []
        fixture = SceneSpec(.02, slots=[ObjectSlot("sample", (), mode=mode)])
        for name in present:
            try:
                resolve_slot_modes(fixture, specs[name][1].physics.capabilities, name)
            except ValueError:
                category = "refused"
            else:
                category = slot_decision(specs[name][1].physics.capabilities, name, "sample", mode).category
            cells.append(rung(f"{name}:physics", f"slot.{mode}", category))
        rows.append([f"Slot: {mode}", *cells])
    w("\n### Deformable and slot policies\n\n")
    if "mjwarp" in present:
        w("MJWarp [native slots](mujoco-warp.md#native-rigid-slots) require free, single-link rigid choices. `park` remains the default.\n\n")
    if "mjx" in present:
        w("MJX cells describe its default JAX implementation; see [MJX](mjx.md) for the separate CUDA Warp option and its flex probes.\n\n")
    w(table(["Capability", *(link[n] for n in present)], rows))

    rows = []
    for label, target, loss, native_source in (
        ("Imported MJCF inline mesh", "mjcf", LossEntry("inline_mesh", "shape", "dropped"), True),
        ("Passive velocity limit on MJCF export", "mjcf", LossEntry("joint_velocity_limit", "hinge", "dropped"), False),
        ("Joint dynamics omitted by URDF transport", "urdf+glb", LossEntry("joint_dynamics", "hinge", "dropped"), False),
    ):
        cells = []
        for name in present:
            role = specs[name][1].physics
            consumer = f"{name}:physics"
            if target not in role.asset_targets:
                cells.append("—")
                continue
            fixture = AssetIR("sample", "base", (Link("base"),))
            native = (loss.feature,) if native_source and verbatim_asset(name, "physics", target) else ()
            restored = None if native_source else transport_rules(name, "physics", target, fixture)
            item, = loss_fallbacks(LossReport((loss,)), "physics", consumer=consumer, native_features=native, restored=restored)
            cells.append(rung(consumer, item.feature, item.category))
        rows.append([label, *cells])
    w("\n### Asset transport policies\n\n")
    w("These inputs are representative parser/exporter losses. A dash means the role does not declare the target; "
      "it does not mean that the feature is unavailable through another format.\n\n")
    w(table(["Capability", *(link[n] for n in present)], rows))


def parity_cell(evidence, consumer, feature, category):
    return f"`{category}`" + evidence.get((consumer, feature, category), "")


def section_reports(w, specs, reports, names, testing):
    w("\n## Task replay and portability\n\n")
    w("Only tasks exercised in a committed report are listed; `non-portable` refers to a task's required native nodes, not a backend.\n\n")
    tasks = []
    for name, report in sorted(reports.items()):
        for result in report.get("results", ()):
            if result.get("backend") not in (None, name):
                continue
            disposition = result.get("task_portability")
            if not disposition:
                continue
            gate = result.get("replay_gate")
            outcome = "not run" if gate is None else ("passed" if gate["passed"] else "failed")
            required = ", ".join(row["name"] for row in disposition.get("nodes", ()) if row["native_required"]) or "—"
            tasks.append([escape_cell(disposition["task"]), f"`{name}`", "portable" if disposition["portable"] else "**non-portable**",
                          escape_cell(required), outcome])
    if tasks:
        w(table(["Task", "Backend", "Portability", "Required native nodes", "Replay gate"], tasks))
    else:
        w("No committed reports contain task portability results yet.\n")
    w("\n## Conformance reports\n\n")
    for name in names + testing:
        report = reports.get(name)
        if report is None:
            continue
        info = report.get("backends", {}).get(name) or {}
        env = report.get("environment", {})
        dependencies = env.get("dependencies")
        versions = (", ".join(f"`{dep}` {version}" for dep, version in dependencies.items() if version)
                    if dependencies is not None else f"MuJoCo {env['mujoco']}" if env.get("mujoco") else "")
        w(f"### {name}\n\n")
        w(f"[`{report['file']}`](reports/{report['file']}): `{info.get('distribution', specs[name][0])}` {info.get('version') or ''}, "
          f"core `unienv-sim` {report.get('core_version')}, Python {env.get('python')}, NumPy {env.get('numpy')}, "
          f"{versions + ', ' if versions else ''}on {env.get('platform')}.\n\n")
        if revision := report.get("source_revision") or (report.get("nightly") or {}).get("source_commit"):
            w(f"Measured at source revision `{revision[:12]}`.\n\n")
        devices = set()
        for r in report["results"]:
            entries = r.get("render_devices") or ()
            for entry in ([entries] if isinstance(entries, (str, dict)) else entries):
                if isinstance(entry, dict):
                    where = " ".join(str(entry[k]) for k in ("render_api", "render_device", "render_hardware") if entry.get(k))
                    devices.add(f"`{entry.get('renderer', '?')}`" + (f" ({where})" if where else ""))
                else:
                    devices.add(str(entry))
        if devices:
            w(f"Renderers exercised: {', '.join(sorted(devices))}.\n\n")
        w(f'??? note "{sum(report["counts"].values())} tests: '
          + ", ".join(f"{v} {k}" for k, v in sorted(report["counts"].items())) + '"\n\n')
        body = table(["Test", "Outcome", "Reason"], outcome_rows(report, name))
        w("".join(f"    {line}\n" for line in body.splitlines()) + "\n")


def section_drift(w, drift, pairings, testing):
    if drift:
        w("## Drift between backends\n\n")
        sources = ", ".join(f"[`{name}`](reports/{name})" for name in sorted({p["file"] for p in drift}))
        w(f"From {sources}: the same L1 start and the same actuator commands at matching control ticks "
          "on two simulators, compared on L0 state. The nightly gates applicable results against its frozen release baseline.\n\n")
        rows = []
        for pair in drift:
            if pair.get("anchor") in testing or pair.get("candidate") in testing:
                continue
            steps = f"{pair.get('steps')} × {pair.get('control_dt_s')} s"
            if "error" in pair:
                rows.append([f"`{pair.get('scene')}`", f"`{pair.get('anchor')}` → `{pair.get('candidate')}`", "",
                             "not compared", pair["error"].replace("|", "\\|"), ""])
            for field, values in pair.get("metrics", {}).items():
                rows.append([f"`{pair.get('scene')}`", f"`{pair.get('anchor')}` → `{pair.get('candidate')}`", steps,
                             f"`{field}`", f"{values['rms']:.3g}", f"{values['max_abs']:.3g}"])
        w(table(["Scene", "Anchor → candidate", "Steps", "Field", "RMS", "Max"], rows))

    if pairings:
        w("\n## Verified split pairings\n\n")
        w("Passing rigid-link checks from the last full nightly. Where both roles advertise cloth support, "
          "the check also projects stepped and masked cloth vertices. Other geometry and graphics paths are not inferred.\n\n")
        w(table(["Physics", "Hosted renderer", "Cloth"], [[f"`{p['physics']}`", f"`{p['renderer']}`",
                                                         "passed" if p.get("deformable") == "passed" else "—"] for p in pairings]))


def section_testing(w, specs, reports, testing, current):
    if testing:
        w("\n## Testing backends\n\n")
        w("Contract test doubles, not simulators: they have no dynamics, so they are not in the matrix above "
          "and are never compared for drift. They run the conformance kit (reports above) to check the kit "
          "itself, and back the core's tests and the [plugin guide](../guides/writing-a-backend.md).\n\n")
        w(table(["Backend", "Roles", "Status"],
                [[f"[{n}]({page_for(n)})",
                  " + ".join(r for r in ("physics", "render") if getattr(specs[n][1], r)),
                  f"**{status(n, specs[n][1], reports.get(n), current)}**"] for n in testing]))


def build_page(specs, reports, drift, pairings, *, checkout=None):
    """Build Markdown from declared capability and published report inputs."""
    # Read archived evidence, but only display backends still declared by this checkout.
    reports = {name: report for name, report in reports.items() if name in specs}
    drift = [row for row in drift if row["anchor"] in specs and row["candidate"] in specs]
    pairings = [row for row in pairings if row["physics"] in specs and row["renderer"].partition(".")[0] in specs]
    checkout = Path.cwd() if checkout is None else checkout
    fingerprints = checkout_fingerprints(checkout, (dist for dist, _ in specs.values()))
    current = {name for name, report in reports.items() if current_report(
        report, name, specs[name][0], fingerprints, dependencies=checkout_dependencies(checkout, (specs[name][0],)))}
    # Keep historical evidence visible without claiming that its fingerprints match.
    archived = {name for name, report in reports.items() if complete_report(report, name)} - current
    evidence, graphics_evidence = {}, {}
    for names_with_evidence, marker in ((archived, " ✓†"), (current, " ✓")):
        for name in names_with_evidence:
            report = reports[name]
            evidence.update(dict.fromkeys(verified_claims(report, name), marker))
            graphics_evidence.update({(row.get("renderer"), row.get("render_api"), row.get("render_device")): marker
                                      for row in report.get("graphics_paths", ()) if row.get("outcome") == "passed"})
    testing = [n for n in specs if specs[n][1].purpose == "testing"]
    names = [n for n in specs if n not in testing]
    link = {n: f"[{n}]({page_for(n)})" for n in names}
    present = [n for n in names if specs[n][1].physics]
    columns = render_columns(specs, names)
    header = ["Capability", *(f"[`{n}.{v}`]({page_for(n)})" for n, v, _ in columns)]
    out = []
    w = out.append
    section_overview(w, specs, reports, names, link, current)
    section_physics(w, specs, present, link)
    section_render(w, columns, header, graphics_evidence)
    section_render_parity(w, columns, header, evidence)
    section_physics_parity(w, specs, present, link, evidence)
    section_reports(w, specs, reports, names, testing)
    section_drift(w, drift, pairings, testing)
    section_testing(w, specs, reports, testing, current)
    return "".join(out)


def main():
    specs = registered_specs()
    write_upstream_tables(specs)
    with mkdocs_gen_files.open(OUT, "w") as fd:
        fd.write(build_page(specs, *load_published_reports(REPORTS)))


if __name__ in {"__main__", "<run_path>"}:
    main()
