"""Per-asset corpus stages for generated exports and re-import parity."""
from dataclasses import replace
from time import monotonic

from ._consistency import Difference, compare_structure, compare_feature_values, value_text
from .asset import _read
from .convert import AssetError, Diagnostic, available_exporters, native_exception
from .exporters.primitives import usd_identifier


def run_export(path, ir, *, scratch, combined_only=False):
    results, diagnostics = {}, []
    sources = _source_index(ir)
    for index, (target, exporter) in enumerate(available_exporters().items()):
        roles = (None,) if target == "ir-json" or combined_only else (None, "physics", "render")
        for role in roles:
            label = f"{target}/{role or 'both'}"
            started = monotonic()
            try:
                result = exporter.export(ir, scratch / f"{index}_{usd_identifier(target)}" / (role or "both"), role=role)
            except Exception as exc:
                reason = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
                diagnostics.append(Diagnostic("error", "CORPUS_EXPORT_FAILED", f"{label}: {reason}", str(path),
                                              element=label, target=target, role=role or "both",
                                              native=() if isinstance(exc, AssetError) else native_exception("exporter", exc),
                                              hint="Inspect the target author's diagnostic and source feature."))
                if isinstance(exc, AssetError):
                    diagnostics.extend(_target_diagnostics(exc.diagnostics, label))
                diagnostics.append(_result(path, label, "failed", started))
                continue
            diagnostics.append(_result(path, label, "passed", started))
            results[target, role] = result
            diagnostics.extend(_target_diagnostics(result.diagnostics, label))
            for entry in result.loss.entries:
                diagnostics.append(Diagnostic.at("info" if entry.category == "exact" else "warning", "EXPORT_LOSS_" + entry.feature.upper(),
                                                f"{label}: {entry.category}: {entry.detail}", sources.get(entry.item),
                                                file=str(path), element=entry.item, target=target, role=role or "both",
                                                hint="Choose a target that supports this feature if the loss is unacceptable."))
    return (ir, results), tuple(diagnostics)


def _source_index(ir):
    by_name = {}
    for obj in (*ir.links, *ir.joints, *ir.frames, *ir.actuators, *ir.tendons, *ir.loop_closures):
        by_name.setdefault(obj.name, set()).add(obj.source)
    for link in ir.links:
        for geom in (*link.visuals, *link.collisions):
            by_name.setdefault(geom.name, set()).add(geom.source)
            by_name.setdefault(f"{link.name}/{geom.name}", set()).add(geom.source)
    # Names in different namespaces can coincide. Never guess a source.
    return {name: next(iter(locations)) for name, locations in by_name.items() if len(locations) == 1}


def _target_diagnostics(diagnostics, label):
    target, role = label.rsplit("/", 1)
    return [replace(d, message=f"{label}: {d.message}", target=target, role=role) for d in diagnostics]


def _result(path, label, status, started):
    target, role = label.rsplit("/", 1)
    return Diagnostic("info", "CORPUS_TARGET_RESULT", f"{status} {monotonic()-started:.6f}", str(path), element=label,
                      target=target, role=role, hint="Status and elapsed seconds for this target/role.")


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
                             element=label, target=target, role=role or "both",
                             native=native_exception("corpus reimport", exc), hint="Inspect the generated file and reimport comparison.")]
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
            diagnostics.append(Diagnostic("error", "CORPUS_REIMPORT_FAILED", f"{label}: could not import generated file {result.path.name}", str(path),
                                          target=target, role=role or "both", hint="Inspect the following native or importer diagnostics."))
            diagnostics.extend(_target_diagnostics(exc.diagnostics, label))
        return diagnostics
    diagnostics.extend(_target_diagnostics(reloaded.diagnostics, label))
    if target == "ir-json":
        if reloaded.ir.to_dict() != ir.to_dict():
            diagnostics.append(Diagnostic("error", "CORPUS_IR_JSON_MISMATCH", f"{label}: IR JSON did not preserve IR", str(path)))
        return diagnostics
    other = reloaded.ir
    if visual_only:
        if has_visuals and not any(link.visuals for link in other.links):
            diagnostics.append(_parity(path, target, role, Difference("visual", ir.name, "visual presence", True, False), result.loss.entries))
        else:
            diagnostics.append(Diagnostic("info", "CORPUS_VISUAL_REIMPORT", f"{label}: checked as a visual asset", str(path)))
            if strict_features:
                if target == "gltf":
                    issues = _baked_gltf_materials(ir, result.path)
                else:
                    other, aliases = _normalize_world(ir, other, target)
                    issues = compare_feature_values(ir, other, {}, aliases, physics=False, render=True)
                diagnostics.extend(_parity(path, target, role, d, result.loss.entries) for d in issues)
        return diagnostics
    other, body_map = _normalize_world(ir, other, target)
    # MJCF does not name fixed tree edges. Map them back by child link.
    fixed = {j.child: j.name for j in ir.joints if j.type == "fixed"}
    baked = None
    if target == "mjcf" and role == "render" and ir.movable_joints:
        dropped = {e.item for e in result.loss.entries if e.feature in {"joint", "render_joint_projection"}}
        fixed.update({j.child: j.name for j in ir.movable_joints if j.name in dropped})
        # The kinematic tree still has a fixed edge at the reference pose.
        # Audit that pose even though the authored joint's DOFs were dropped.
        baked = replace(ir, joints=tuple(replace(j, type="fixed", limits=None) if j.name in dropped else j
                                          for j in ir.joints))
    joint_map = {j.name: fixed[body_map.get(j.child, j.child)] for j in other.joints
                 if j.type == "fixed" and body_map.get(j.child, j.child) in fixed}
    problems = compare_structure(baked or ir, other, joint_map=joint_map, body_map=body_map, physics=role != "render")
    if target == "urdf+glb":
        contracted, owners = _contract_urdf_pivots(other, result.loss.entries)
        if owners:
            # Keep the declared topology findings above. Test FK separately:
            # declared extra links do not excuse incorrect pivot transforms.
            problems += tuple(d for d in compare_structure(ir, contracted, physics=role != "render") if d.feature == "fk")
            originals = {j.name: j.source for j in ir.joints}
            problems = tuple(replace(d, source=originals.get(owners[d.item]))
                             if d.field == "name" and d.expected is None and d.item in owners else d for d in problems)
    if strict_features:
        diagnostics.extend(_parity(path, target, role, d, result.loss.entries) for d in compare_feature_values(
            ir, other, joint_map, body_map, physics=role != "render", render=role != "physics"))
    diagnostics.extend(_parity(path, target, role, d, result.loss.entries) for d in problems)
    return diagnostics


_LOSS_ALIASES = {"collision_filter": ("collision_welded_island",), "joint_layout": ("joint_layout",), "actuator_gains": ("actuator", "actuator_gain"),
                 "actuator_transmission": ("actuator",), "actuator_limits": ("actuator", "actuator_velocity_limit"),
                 "joint_type": ("joint",), "joint": ("joint_type", "joint_pivot_helper"), "body": ("root_link",),
                 "material": ("texture", "visual")}


def _parity(path, target, role, difference, losses):
    # An unrelated loss does not authorize a mismatch elsewhere in the asset.
    # An exporter must name the feature and affected element, not just the format.
    role = role or "both"
    allowed = (difference.feature, *_LOSS_ALIASES.get(difference.feature, ()))
    if difference.feature == "material" and difference.field in {"PBR.emissive", "PBR.emissive_texture"}:
        allowed += ("texture_emissive_layer",)
    if difference.feature == "material" and difference.field in {
        "PBR.metallic_roughness_texture", "PBR.occlusion_texture", "PBR.roughness_texture", "PBR.metallic_texture"
    }:
        allowed += ("texture_orm_packing",)
    items = (difference.item, *difference.loss_items)
    if difference.feature in {"joint_effort_limit", "joint_velocity_limit"} and difference.expected is None:
        allowed += ("unbounded_drive_transport",)
    def structural_encoding(e):
        # These are representational nodes, not an excuse for FK loss. The
        # contracted tree has its FK checked independently above.
        return (target == "urdf+glb" and e.item == difference.item and (
            (e.feature == "body" and difference.expected is None and difference.field == "name")
            or (e.feature == "joint_pivot" and difference.field == "parent/child tree")
            or (e.feature == "joint_pivot_helper" and difference.expected is None and difference.field == "name")))

    declared = [e for e in losses if e.feature in allowed and e.item in items
                and (e.category not in {"native", "exact"} or structural_encoding(e))]
    detail = f"{target}/{role}: {difference}"
    if declared:
        detail += "; declared export loss: " + "; ".join(f"{e.feature}/{e.item}: {e.detail}" for e in declared)
    return Diagnostic.at("warning" if declared else "error",
                         "CORPUS_PARITY_LOSS" if declared else "CORPUS_PARITY_MISMATCH", detail, difference.source,
                         file=str(path), element=difference.item, target=target, role=role, field=difference.field,
                         expected=value_text(difference.expected), actual=value_text(difference.actual),
                         tolerance=difference.tolerance, hint="Compare the authored element with the generated target property.")


def _contract_urdf_pivots(ir, losses):
    """Reconstruct the original child frame for FK, using the exported transforms."""
    from ._kinematics import compose

    pivot_joints = {e.item for e in losses if e.feature == "joint_pivot"}
    named_aux = {e.item for e in losses if e.feature == "body"}
    named_offsets = {e.item for e in losses if e.feature in {"joint", "joint_pivot_helper"}}
    if not pivot_joints:
        return ir, {}
    links = {l.name: l for l in ir.links}
    by_parent = {}
    for j in ir.joints:
        by_parent.setdefault(j.parent, []).append(j)
    replacements, omit_joints, omit_links, owners = {}, set(), set(), {}
    for j in ir.joints:
        if j.name not in pivot_joints or j.child not in named_aux or j.type not in ("continuous", "revolute"):
            continue
        aux = links[j.child]
        children = by_parent.get(aux.name, ())
        if aux.inertial or aux.visuals or aux.collisions or len(children) != 1:
            continue
        offset, = children
        if offset.type != "fixed" or offset.name not in named_offsets or offset.origin.quat != (1., 0., 0., 0.):
            continue
        replacements[j.name] = replace(j, child=offset.child, origin=compose(j.origin, offset.origin),
                                       pivot=tuple(-v for v in offset.origin.position))
        omit_links.add(aux.name)
        omit_joints.add(offset.name)
        owners[aux.name] = owners[offset.name] = j.name
    if not replacements:
        return ir, {}
    return replace(ir, links=tuple(l for l in ir.links if l.name not in omit_links),
                   joints=tuple(replacements.get(j.name, j) for j in ir.joints if j.name not in omit_joints)), owners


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

    source = [(f"{link.name}/{g.name}", g) for link in ir.links for g in link.visuals if g.material is not None]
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
    for name, geom in source:
        mat = geom.material
        factors = (*mat.base_color, mat.metallic, mat.roughness, *mat.emissive)
        roles = (bool(mat.base_color_texture or mat.opacity_texture),
                 bool(mat.metallic_roughness_texture or mat.metallic_texture or mat.roughness_texture),
                 bool(mat.normal_texture), bool(mat.occlusion_texture), bool(mat.emissive_texture))
        if not any(np.allclose(factors, numbers, rtol=1e-5, atol=1/255) and all(not a or b for a, b in zip(roles, maps))
                   and mode == mat.alpha_mode for numbers, maps, mode in rows):
            # Show the nearest candidate rather than dumping every material in a large mesh scene.
            nearest = min(rows, key=lambda r: np.linalg.norm(np.asarray(r[0]) - factors)) if rows else None
            yield Difference("material", name, "baked PBR factors/texture roles/alpha mode", (factors, roles, mat.alpha_mode),
                             nearest, "factors rtol=1e-5, atol=1/255; authored texture roles and alpha mode exact",
                             mat.source or geom.source, "closest baked GLB material", (geom.name,))
