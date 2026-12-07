"""Per-asset corpus stages for generated exports and re-import parity."""
from dataclasses import replace
from time import monotonic

from ._consistency import compare, compare_features
from .asset import _read
from .convert import AssetError, Diagnostic, available_exporters
from .exporters._common import token


def run_export(path, ir, *, scratch, combined_only=False):
    results, diagnostics = {}, []
    for index, (target, exporter) in enumerate(available_exporters().items()):
        roles = (None,) if target == "ir-json" or combined_only else (None, "physics", "render")
        for role in roles:
            label = f"{target}/{role or 'both'}"
            started = monotonic()
            try:
                result = exporter.export(ir, scratch / f"{index}_{token(target)}" / (role or "both"), role=role)
            except Exception as exc:
                diagnostics.append(Diagnostic("error", "CORPUS_EXPORT_FAILED", f"{label}: {exc}", str(path),
                                              element=label, hint="Inspect the target author's diagnostic and source feature."))
                if isinstance(exc, AssetError):
                    diagnostics.extend(_target_diagnostics(exc.diagnostics, label))
                diagnostics.append(_result(path, label, "failed", started))
                continue
            diagnostics.append(_result(path, label, "passed", started))
            results[target, role] = result
            diagnostics.extend(result.diagnostics)
            for entry in result.loss.entries:
                diagnostics.append(Diagnostic("warning", "EXPORT_LOSS_" + entry.feature.upper(),
                                              f"{label}: {entry.action}: {entry.detail}", str(path), element=entry.item))
    return (ir, results), tuple(diagnostics)


def _target_diagnostics(diagnostics, label):
    return [replace(d, message=f"{label}: {d.message}") for d in diagnostics]


def _result(path, label, status, started):
    return Diagnostic("info", "CORPUS_TARGET_RESULT", f"{status} {monotonic()-started:.6f}", str(path), element=label,
                      hint="Status and elapsed seconds for this target/role.")


def run_reimport(path, state, *, strict_features=False):
    ir, results = state
    diagnostics = []
    for (target, role), result in results.items():
        label = f"{target}/{role or 'both'}"
        started = monotonic()
        try:
            ds = _one_reimport(path, ir, target, role, result, label, strict_features)
        except Exception as exc:
            ds = [Diagnostic("error", "CORPUS_REIMPORT_FAILED", f"{label}: {type(exc).__name__}: {exc}", str(path),
                             element=label, hint="Inspect the generated file and reimport comparison.")]
        status = ("failed" if any(d.severity == "error" for d in ds) else
                  "skipped" if any(d.code in {"CORPUS_EMPTY_VISUAL_EXPORT", "CORPUS_NO_REIMPORTER"} for d in ds) else "passed")
        diagnostics.extend(ds)
        diagnostics.append(_result(path, label, status, started))
    if not results:
        diagnostics.append(Diagnostic("error", "CORPUS_NO_EXPORTS_REIMPORTED", "no successful exports to compare", str(path),
                                      hint="Inspect this asset's export diagnostics."))
    return state, tuple(diagnostics)


def _one_reimport(path, ir, target, role, result, label, strict_features):
    diagnostics = []
    has_visuals = any(link.visuals for link in ir.links)
    visual_only = target == "gltf" or (target == "usd" and role == "render")
    if target == "gltf" and (role == "physics" or not has_visuals):
        diagnostics.append(Diagnostic("info", "CORPUS_EMPTY_VISUAL_EXPORT", f"{label}: no visuals expected", str(path)))
        return diagnostics
    try:
        reloaded = _read(result.path)
    except AssetError as exc:
        if any(d.code == "IMPORTER_NOT_FOUND" for d in exc.diagnostics):
            diagnostics.append(Diagnostic("info", "CORPUS_NO_REIMPORTER",
                                          f"{label}: export checked, no registered IR reimporter", str(path)))
        else:
            diagnostics.append(Diagnostic("error", "CORPUS_REIMPORT_FAILED", f"{label}: {exc}", str(path)))
            diagnostics.extend(_target_diagnostics(exc.diagnostics, label))
        return diagnostics
    diagnostics.extend(reloaded.diagnostics)
    if target == "ir-json":
        if reloaded.ir != ir:
            diagnostics.append(Diagnostic("error", "CORPUS_IR_JSON_MISMATCH", f"{label}: IR JSON did not preserve IR", str(path)))
        return diagnostics
    other = reloaded.ir
    if visual_only:
        # A baked render target cannot be compared as an articulated physics IR.
        if has_visuals and not any(link.visuals for link in other.links):
            diagnostics.append(Diagnostic("error", "CORPUS_PARITY_MISMATCH", f"{label}: missing visuals", str(path)))
        else:
            diagnostics.append(Diagnostic("info", "CORPUS_VISUAL_REIMPORT", f"{label}: checked as a visual asset", str(path)))
            if strict_features:
                if target == "gltf":
                    issues = _baked_gltf_materials(ir, result.path)
                else:
                    other, aliases = _normalize_world(ir, other, target)
                    issues = ((item, detail) for _, item, detail in compare_features(
                        ir, other, {}, aliases, physics=False, render=True))
                for item, detail in issues:
                    declared = any(e.feature in ("material", "texture", "visual") and e.item == item for e in result.loss.entries)
                    diagnostics.append(Diagnostic("warning" if declared else "error",
                        "CORPUS_PARITY_LOSS" if declared else "CORPUS_PARITY_MISMATCH",
                        f"{label}: {detail}", str(path), element=item,
                        hint="Compare the baked PBR data with the source material or record the exporter loss."))
        return diagnostics
    other, body_map = _normalize_world(ir, other, target)
    # MJCF does not name fixed tree edges. Map them back by child link.
    fixed = {j.child: j.name for j in ir.joints if j.type == "fixed"}
    joint_map = {j.name: fixed[body_map.get(j.child, j.child)] for j in other.joints
                 if j.type == "fixed" and body_map.get(j.child, j.child) in fixed}
    problems = compare(ir, other, joint_map=joint_map, body_map=body_map, physics=role != "render")
    if strict_features:
        allowed_kinds = {"joint_layout": ("joint", "joint_type"), "actuator_gains": ("actuator", "actuator_gain"),
                         "actuator_transmission": ("actuator", "actuator_transmission"),
                         "collision": ("collision", "mesh_collision"), "collision_filter": ("collision_filter",),
                         "material": ("material", "texture", "visual")}
        for feature, item, detail in compare_features(ir, other, joint_map, body_map,
                                                       physics=role != "render", render=role != "physics"):
            kinds = (feature, *allowed_kinds.get(feature, ()))
            declared = any(entry.feature in kinds and (not item or not entry.item or entry.item == item)
                           for entry in result.loss.entries)
            diagnostics.append(Diagnostic("warning" if declared else "error",
                "CORPUS_PARITY_LOSS" if declared else "CORPUS_PARITY_MISMATCH", f"{label}: {feature}: {detail}",
                str(path), element=item or label, hint="Compare the documented exporter loss with the authored IR."))
    lossy = result.loss.entries
    for problem in problems:
        # Allow specifically declared losses; other parity differences still fail the asset.
        kind = ""
        if "inertia" in problem:
            kind = "inertia"
        elif "effort limits" in problem:
            kind = "joint_effort_limit"
        elif "velocity limits" in problem:
            kind = "joint_velocity_limit"
        elif "position limits" in problem:
            kind = "joint_limits"
        expected = any(e.feature == kind and problem.startswith((f"body {e.item}:", f"joint {e.item}:")) for e in lossy)
        expected |= any(e.feature in ("joint_pivot", "joint_type", "joint") for e in lossy) and (
            "tree" in problem or "type differs" in problem or "joint" in problem and "limits" not in problem
            or "body" in problem and "inertia" not in problem
        )
        diagnostics.append(Diagnostic("warning" if expected else "error", "CORPUS_PARITY_LOSS" if expected
                                      else "CORPUS_PARITY_MISMATCH", f"{label}: {problem}", str(path)))
    return diagnostics


def _normalize_world(ir, other, target):
    if target not in ("mjcf", "usd") or other.root != "world":
        return other, {}
    world = next((link for link in other.links if link.name == "world"), None)
    if world is None or world.visuals or world.collisions or world.inertial is not None:
        return other, {}
    children = [j for j in other.joints if j.parent == other.root]
    if len(children) != 1 or children[0].type != "fixed":
        return other, {}
    wrapper = children[0]
    mapped = wrapper.child == ir.root or (target == "usd" and ir.root == "world" and wrapper.child == "world_2")
    if not mapped:
        return other, {}
    # The empty world wrapper is an importer convention, not an extra authored body.
    return replace(other, root=wrapper.child, links=tuple(link for link in other.links if link is not world),
                   joints=tuple(j for j in other.joints if j != wrapper)), ({wrapper.child: ir.root} if wrapper.child != ir.root else {})


def _baked_gltf_materials(ir, path):
    """Check scalar PBR factors and texture-role presence on baked GLB materials.

    This is a set comparison rather than per-face material/UV or pixel parity.
    Embedded source materials without an IR override do not have scalar fields
    to compare here.
    """
    import numpy as np
    from pygltflib import GLTF2

    source = [(g.name, g.material) for link in ir.links for g in link.visuals if g.material is not None]
    if not source:
        return
    doc = GLTF2().load(str(path))
    rows = []
    for mat in doc.materials:
        pbr = mat.pbrMetallicRoughness
        rgba = tuple(pbr.baseColorFactor or (1.,)*4) if pbr else (1.,)*4
        metallic = float(pbr.metallicFactor) if pbr and pbr.metallicFactor is not None else 1.
        roughness = float(pbr.roughnessFactor) if pbr and pbr.roughnessFactor is not None else 1.
        factors = (*rgba, metallic, roughness, *(mat.emissiveFactor or (0.,)*3))
        roles = (bool(pbr and pbr.baseColorTexture is not None), bool(pbr and pbr.metallicRoughnessTexture is not None),
                 mat.normalTexture is not None, mat.occlusionTexture is not None, mat.emissiveTexture is not None)
        rows.append((factors, roles, (mat.alphaMode or "OPAQUE").lower()))
    for name, mat in source:
        factors = (*mat.base_color, mat.metallic, mat.roughness, *mat.emissive)
        roles = (bool(mat.base_color_texture or mat.opacity_texture),
                 bool(mat.metallic_roughness_texture or mat.metallic_texture or mat.roughness_texture),
                 bool(mat.normal_texture), bool(mat.occlusion_texture), bool(mat.emissive_texture))
        if not any(np.allclose(factors, numbers, rtol=1e-5, atol=1/255) and all(not a or b for a, b in zip(roles, maps))
                   and mode == mat.alpha_mode for numbers, maps, mode in rows):
            yield name, f"no baked GLB material matches the explicit PBR factors and texture roles of {name!r}"
