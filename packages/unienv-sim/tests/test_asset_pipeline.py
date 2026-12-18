import json
import os

import pytest

from unienv_sim.assets import (
    ActuatorOverride, Asset, AssetIR, AssetOverrides, Box, CollisionFilter, CollisionGeom, ContactParams, Frame,
    GeomOverride, Inertial, Joint, JointCoupling, JointLimits, JointOverride, Link, LinkOverride, MaterialOverride,
    Mesh, VisualGeom, apply_overrides, repair_inertia, validate_ir,
)
from unienv_sim.assets.corpus import CorpusReport, CorpusSource, run_corpus
from unienv_sim.scene.dist import Choice, Uniform
from unienv_sim.scene.spec import Pose


def test_overrides_precedence_scaling_and_distributions():
    ir = AssetIR("demo", "base", (Link("base"), Link("finger", Inertial(1, (1., 0., 0.), (1., 1., 1., 0., 0., 0.)),
        (VisualGeom("paint", Box((1., 2., 3.))),), (CollisionGeom("shape", Box((1., 2., 3.))),))),
        (Joint("slide", "prismatic", "base", "finger", limits=JointLimits(0, 1)),))
    patch = AssetOverrides(links={"re:fin.*": LinkOverride(friction=.8, mass=Uniform(1, 3)),
                                  "finger": LinkOverride(mass=2, material=MaterialOverride(roughness=.3,
                                      base_color=Choice(((1., 0., 0., 1.), (0., 1., 0., 1.)))))},
        geoms={"finger/shape": GeomOverride(friction=.4), "missing": GeomOverride(enabled=False)},
        joints={"slide": JointOverride(default_position=.2)},
        actuators={"slide": ActuatorOverride(kind="position", kp=3)},
        add_frames=(Frame("tip", "finger", Pose((1., 0., 0.))),), scale=2)
    assert AssetOverrides.from_dict(json.loads(json.dumps(patch.to_dict()))) == patch
    out, diagnostics = apply_overrides(ir, patch)
    assert [d.code for d in diagnostics] == ["OVERRIDE_NO_MATCH"]
    link = out.links[1]
    assert link.inertial.mass == 2 and link.inertial.inertia[:3] == (8., 8., 8.)
    assert link.inertial.com == (2., 0., 0.)
    assert link.visuals[0].geometry.size == (2., 4., 6.)
    assert link.visuals[0].material.roughness == .3 and link.visuals[0].material.base_color == (1.,)*4
    assert link.collisions[0].contact.friction == .4
    assert out.joints[0].limits.upper == 2 and out.joints[0].origin.position == pytest.approx((0., 0., .2))
    assert out.actuators[0].kp == 3 and out.frames[0].name == "tip"
    assert ir.links[1].inertial.mass == 1


def test_dynamic_only_override_preserves_source():
    ir = AssetIR("demo", "base", (Link("base", Inertial(1, inertia=(1,1,1,0,0,0))),))
    changed, diagnostics = apply_overrides(ir, AssetOverrides(links={"base": LinkOverride(mass=Uniform(1, 2))}))
    assert changed == ir and not diagnostics


def test_validation_and_opt_in_inertia_repair():
    material = ContactParams(backends={"test": {"v": (1, [2, (3,)]), "escape": {"_tuple": [4]}, "inf": float("inf")}})
    origin = Pose((1., 2., 3.))
    ir = AssetIR("demo", "a", (Link("a", Inertial(2, inertia=(1, 1, 3, 0, 0, 0)),
                 (VisualGeom("missing", Mesh("no.obj")),), (CollisionGeom("cube", Box((1., 1., 1.)), origin, material),)),
                 Link("disconnected")), couplings=(JointCoupling("missing", None),),
                 collision_filter=CollisionFilter(exclude_pairs=(("a", "unknown"),)))
    assert AssetIR.from_dict(json.loads(json.dumps(ir.to_dict(), allow_nan=False))) == ir
    assert {d.code for d in validate_ir(ir)} == {
        "TREE_ROOT_INVALID", "TREE_DISCONNECTED", "INERTIA_TRIANGLE_VIOLATION", "MESH_NOT_FOUND", "UNKNOWN_REFERENCE"}
    result, diagnostics = repair_inertia(ir)
    assert [d.code for d in diagnostics] == ["INERTIA_REPAIRED"]
    repaired = result.links[0].inertial
    assert repaired.source == "computed" and repaired.mass == 2 and repaired.com == origin.position
    assert repaired.inertia == pytest.approx((1/3, 1/3, 1/3, 0., 0., 0.))
    assert ir.links[0].inertial.inertia[2] == 3


def _probe_export(path, ir):
    assert isinstance(ir, AssetIR)
    if path.stem == "crash":
        os._exit(17)
    return (ir, path.suffix), ()


def _probe_reimport(path, state):
    assert state[0].root == "root" and state[1] == path.suffix
    return state[0], ()


def test_corpus_json_stage_and_custom_workers(tmp_path):
    for name in ("crash", "good"):
        (tmp_path / f"{name}.urdf").write_text('<robot name="demo"><link name="root"/></robot>')
    (tmp_path / "broken.urdf").write_text('<robot>')
    report = run_corpus((CorpusSource("tiny", str(tmp_path)),), workers=1,
                        stages=("import", "ir-json", "validate", "export", "reimport"),
                        stage_functions={"export": _probe_export, "reimport": _probe_reimport})
    assert [(o.passed, o.failed) for o in report.outcomes] == [(None, "import"), ("validate", "export"), ("reimport", None)]
    counts = report.summary()
    assert counts["import"]["URDF_READ_ERROR"] == 1
    assert counts["ir-json"]["passed"] == 2
    assert counts["export"]["CORPUS_WORKER_CRASH"] == 1
    assert counts["reimport"]["passed"] == 1
    output = tmp_path / "report.json"
    report.to_json(output)
    assert CorpusReport.from_json(output) == report
    extension = run_corpus((CorpusSource("tiny", str(tmp_path / "good.urdf")),), workers=1,
                           stages=("import", "ir-json", "custom"), stage_functions={"custom": _probe_export})
    assert extension.summary()["custom"]["passed"] == 1


def _failed_export(path, ir):
    from unienv_sim.assets.convert import AssetError, Diagnostic

    raise AssetError("no exporter handoff", (Diagnostic("error", "EXPORTER_ENTRY_POINT_ERROR", "bad metadata"),))


def test_partial_corpus_keeps_stage_exception_without_cascading(tmp_path):
    path = tmp_path / "valid.urdf"
    path.write_text('<robot name="demo"><link name="root"/></robot>')
    report = run_corpus((CorpusSource("tiny", str(path)),), workers=1,
                        stages=("import", "export", "reimport"), continue_partial_exports=True,
                        stage_functions={"export": _failed_export, "reimport": _probe_reimport})
    out, = report.outcomes
    assert out.failed_stages == ("export",)
    assert [d.code for d in out.diagnostics if d.severity == "error"] == ["EXPORTER_ENTRY_POINT_ERROR"]


def test_duplicate_identical_exporter_metadata_is_idempotent(monkeypatch):
    from importlib.metadata import EntryPoint

    from unienv_sim.assets import AssetError
    from unienv_sim.assets.convert import available_exporters

    same = EntryPoint("mjcf", "unienv_sim.assets.exporters.mjcf:MJCFExporter", "unienv_sim.asset_exporters")
    monkeypatch.setattr("importlib.metadata.entry_points", lambda **kw: (same, same))
    assert available_exporters()["mjcf"].target == "mjcf"
    invalid = EntryPoint("mjcf", "unienv_sim.assets.exporters.usd:USDExporter", "unienv_sim.asset_exporters")
    monkeypatch.setattr("importlib.metadata.entry_points", lambda **kw: (same, invalid))
    with pytest.raises(AssetError) as exc:
        available_exporters()
    assert exc.value.diagnostics[0].code == "EXPORTER_ENTRY_POINT_ERROR"


def test_asset_load_repair_is_opt_in_and_serializes(tmp_path):
    path = tmp_path / "invalid_inertia.urdf"
    path.write_text("""<robot name="test"><link name="link">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="3" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size="1 1 1"/></geometry></collision>
    </link></robot>""")
    assert [d.code for d in validate_ir(Asset.load(path).ir)] == ["INERTIA_TRIANGLE_VIOLATION"]
    repaired = Asset.load(path, repair="inertia")
    assert not validate_ir(repaired.ir)
    assert [d.code for d in repaired.diagnostics] == ["INERTIA_REPAIRED"]
    handle = repaired.handle("reference", "physics")
    handle.prepare()
    item, = handle.provenance.selection.fallbacks
    assert (item.rule_id, item.category, item.requires_opt_in, item.opted_in) == (
        "asset.diagnostic.inertia_repaired", "approximated", True, True)
    assert Asset.from_dict(json.loads(json.dumps(repaired.to_dict()))).ir == repaired.ir


def test_strict_feature_audit_detects_discrepancies():
    from dataclasses import replace

    from unienv_sim.assets import Actuator, PBRMaterial
    from unienv_sim.assets._consistency import compare_features

    a = Link("base", visuals=(VisualGeom("shell", Box((1, 1, 1)), material=PBRMaterial(roughness=.2)),),
             collisions=(CollisionGeom("base_shape", Box((1, 1, 1))),))
    b = Link("tool", collisions=(CollisionGeom("tool_shape", Box((1, 1, 1))),))
    ir = AssetIR("probe", "base", (a, b), (Joint("hinge", "revolute", "base", "tool"),),
                 actuators=(Actuator("servo", "hinge", "position", kp=5),),
                 collision_filter=CollisionFilter(parent_child_collisions=True))
    changed = replace(ir, actuators=(replace(ir.actuators[0], kp=6),),
                      collision_filter=CollisionFilter(exclude_pairs=(("base", "tool"),)),
                      links=(replace(a, visuals=(replace(a.visuals[0], material=PBRMaterial(roughness=.5)),)), b))
    assert {feature for feature, _, _ in compare_features(ir, changed, {}, {}, physics=True, render=True)} == {
        "actuator_gains", "collision_filter", "material"}


def test_structured_parity_carries_source_and_only_accepts_named_loss(tmp_path):
    from dataclasses import replace
    from unienv_sim.assets import LossEntry, PBRMaterial, SourceLocation
    from unienv_sim.assets._consistency import compare_feature_values
    from unienv_sim.assets._corpus_exports import _parity

    source = SourceLocation("included.urdf", 11, 7, "robot/link/visual/material")
    a = VisualGeom("case", Box((1, 1, 1)), material=PBRMaterial(roughness=.2, source=source))
    ir = AssetIR("probe", "base", (Link("base", visuals=(a,)),))
    altered = replace(ir, links=(replace(ir.links[0], visuals=(replace(a, material=PBRMaterial(roughness=.7)),)),))
    difference, = compare_feature_values(ir, altered, {}, {}, physics=False, render=True)
    unrelated = LossEntry("material", "different", "approximated", "unrelated approximation")
    d = _parity(tmp_path / "main.urdf", "usd", "render", difference, (unrelated,))
    assert (d.file, d.line, d.column, d.element) == (source.file, source.line, source.column, source.element_path)
    assert (d.target, d.role, d.field, d.expected, d.actual, d.tolerance) == (
        "usd", "render", "PBR.roughness", "0.2", "0.7", "rtol=1e-5, atol=1e-7")
    assert d.code == "CORPUS_PARITY_MISMATCH"
    declared = LossEntry("material", "case", "approximated", "material rounded")
    assert _parity(tmp_path / "main.urdf", "usd", "render", difference, (declared,)).code == "CORPUS_PARITY_LOSS"


def test_export_loss_carries_target_and_original_element(tmp_path):
    from unienv_sim.assets import Actuator, SourceLocation
    from unienv_sim.assets._corpus_exports import run_export

    pytest.importorskip("trimesh")
    loc = SourceLocation(str(tmp_path / "included.urdf"), 11, 3, "robot/transmission")
    ir = AssetIR("bot", "base", (Link("base"), Link("tip")), (Joint("hinge", "continuous", "base", "tip"),),
                 actuators=(Actuator("servo", "hinge", "position", kp=5., source=loc),))
    _, diagnostics = run_export(tmp_path / "root.urdf", ir, scratch=tmp_path / "out", combined_only=True)
    matching = [d for d in diagnostics if d.code == "EXPORT_LOSS_ACTUATOR" and d.target == "urdf+glb"]
    d, = matching
    assert (d.role, d.file, d.line, d.column, d.element) == ("both", loc.file, loc.line, loc.column, loc.element_path)
    assert d.hint


def test_corpus_serializes_native_warning_and_stage(tmp_path):
    path = tmp_path / "bad.urdf"
    path.write_text('<robot>\n  <link>\n</robot>')
    report = run_corpus((CorpusSource("test", str(path)),), workers=1)
    file = tmp_path / "report.json"
    report.to_json(file)
    d, = report.outcomes[0].diagnostics
    assert d.stage == "import" and d.native[0].library == "Expat"
    assert CorpusReport.from_json(file) == report


def test_usd_tensor_tolerance_tracks_float32_principal_axes_not_near_zero_entry():
    from dataclasses import replace
    from unienv_sim.assets import Provenance
    from unienv_sim.assets._consistency import compare_structure

    i = Inertial(10., inertia=(1., 2., 2.5, 0., 0., 0.))
    ir = AssetIR("base", "base", (Link("base", i),))

    def compare_offset(xy):
        altered = replace(ir, links=(Link("base", replace(i, inertia=(1., 2., 2.5, xy, 0., 0.))),),
                          provenance=Provenance("asset.usda", "usd", "test", "usd", "test"))
        return compare_structure(ir, altered)

    assert not compare_offset(5e-8)
    mismatch, = compare_offset(.001)
    assert mismatch.field == "inertial.inertia" and "atol=" in mismatch.tolerance


@pytest.mark.parametrize("target", ["mjcf", "usd", "urdf"])
def test_continuous_hinge_with_limit_override(tmp_path, target):
    if target != "urdf":
        pytest.importorskip("mujoco" if target == "mjcf" else "pxr.Usd")
    ir = AssetIR("cart", "base", (Link("base"), Link("wheel", Inertial(1, inertia=(1, 1, 1, 0, 0, 0)))),
                 (Joint("axle", "continuous", "base", "wheel"),))

    def patch(lower, upper):
        return Asset(ir).with_overrides(AssetOverrides(joints={
            "axle": JointOverride(limits=JointLimits(lower, upper)),
        }))

    for bounds in [(-float("inf"), .1), (-.1, float("inf")), (-float("inf"), float("inf"))]:
        assert patch(*bounds).ir.joints[0].type == "continuous"
    locked = patch(-.0001, .0001)
    assert ir.joints[0].type == "continuous"
    assert locked.ir.joints[0].type == "revolute"
    result = locked.export(target, tmp_path / target)
    joint = next(j for j in Asset.load(result.path).ir.joints if j.type != "fixed")
    assert joint.type == "revolute"
    assert (joint.limits.lower, joint.limits.upper) == pytest.approx((-.0001, .0001))
