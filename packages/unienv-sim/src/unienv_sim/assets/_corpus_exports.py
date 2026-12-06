"""Per-asset corpus stages for generated exports and re-import parity."""
from dataclasses import replace

from ._consistency import compare
from .asset import _read
from .convert import AssetError, Diagnostic, available_exporters
from .exporters._common import token


def run_export(path, ir, *, scratch):
    results, diagnostics = {}, []
    for index, (target, exporter) in enumerate(available_exporters().items()):
        roles = (None,) if target == "ir-json" else (None, "physics", "render")
        for role in roles:
            label = f"{target}/{role or 'both'}"
            try:
                result = exporter.export(ir, scratch / f"{index}_{token(target)}" / (role or "both"), role=role)
            except AssetError as exc:
                diagnostics.append(Diagnostic("error", "CORPUS_EXPORT_FAILED", f"{label}: {exc}", str(path)))
                continue
            results[target, role] = result
            diagnostics.extend(result.diagnostics)
            for entry in result.loss.entries:
                diagnostics.append(Diagnostic("warning", "EXPORT_LOSS_" + entry.feature.upper(),
                                              f"{label}: {entry.action}: {entry.detail}", str(path), element=entry.item))
    return (ir, results), tuple(diagnostics)


def run_reimport(path, state):
    ir, results = state
    diagnostics = []
    for (target, role), result in results.items():
        label = f"{target}/{role or 'both'}"
        try:
            reloaded = _read(result.path)
        except AssetError as exc:
            if any(d.code == "IMPORTER_NOT_FOUND" for d in exc.diagnostics):
                diagnostics.append(Diagnostic("info", "CORPUS_NO_REIMPORTER",
                                              f"{label}: export checked, no registered IR reimporter", str(path)))
            else:
                diagnostics.append(Diagnostic("error", "CORPUS_REIMPORT_FAILED", f"{label}: {exc}", str(path)))
            continue
        diagnostics.extend(reloaded.diagnostics)
        if target == "ir-json":
            if reloaded.ir != ir:
                diagnostics.append(Diagnostic("error", "CORPUS_IR_JSON_MISMATCH", "IR JSON did not preserve IR", str(path)))
            continue
        other = reloaded.ir
        # MuJoCo always exposes the global world body. It is not a link in a
        # canonical URDF, so remove the extra empty wrapper before comparison.
        if target == "mjcf" and other.root == "world" != ir.root:
            children = [j for j in other.joints if j.parent == other.root]
            if len(children) == 1 and children[0].type == "fixed" and children[0].child == ir.root:
                other = replace(other, root=ir.root, links=tuple(l for l in other.links if l.name != "world"),
                                joints=tuple(j for j in other.joints if j != children[0]))
        # MJCF does not name fixed tree edges. Map them back by child link.
        fixed = {j.child: j.name for j in ir.joints if j.type == "fixed"}
        joint_map = {j.name: fixed[j.child] for j in other.joints if j.type == "fixed" and j.child in fixed}
        problems = compare(ir, other, joint_map=joint_map, physics=role != "render")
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
    return state, tuple(diagnostics)
