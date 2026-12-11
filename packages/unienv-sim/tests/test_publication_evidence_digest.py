"""Representation evidence compares everything except provably shared geometry."""
from dataclasses import replace
from types import SimpleNamespace

from unienv_sim.assets import loaded_parity as parity
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, PBRMaterial, TriangleMesh, VisualGeom


def _ir(size):
    return AssetIR('test', 'root', (Link('root', collisions=(CollisionGeom('solid', Box((size,) * 3)),)),))


def _audit(canonical, selected):
    handle = SimpleNamespace(selected_part_ir=lambda: selected, source_key='mujoco:physics')
    audit = parity.Audit('mujoco', canonical, parity.ParityTolerances())
    parity._publication_evidence(audit, handle, {}, 0, assembled=False)
    return audit.evidence


def _count_hashes(monkeypatch):
    original = AssetIR.content_hash
    calls = []

    def record(self):
        digest = original(self)
        calls.append((self, digest))
        return digest

    monkeypatch.setattr(AssetIR, 'content_hash', record)
    return calls


def test_same_ir_needs_no_digest(monkeypatch):
    ir = _ir(1.)
    calls = _count_hashes(monkeypatch)
    assert _audit(ir, ir) == {}
    assert calls == []


def test_shared_mesh_elides_only_geometry_and_never_resources(tmp_path, monkeypatch):
    from unienv_sim.assets._resources import bind, replace_ir

    mesh = TriangleMesh(((1., 0., 0.), (0., 0., 0.), (0., 1., 0.)), ((0, 1, 2),))
    visual = VisualGeom('surface', mesh, material=PBRMaterial('paint', base_color_texture='paint.png'))
    left, right = tmp_path / 'a.png', tmp_path / 'b.png'
    left.write_bytes(b'same')
    right.write_bytes(b'same')
    link = Link('root', visuals=(visual,))
    canonical = bind(AssetIR('test', 'root', (link,)), {'paint.png': left})
    selected = bind(AssetIR('test', 'root', (replace(link, visuals=(replace(visual),)),)), {'paint.png': right})
    calls = _count_hashes(monkeypatch)
    assert parity._same_representation(canonical, selected)
    assert len(calls) == 2
    assert all(not ir.links[0].visuals[0].geometry.faces for ir, _ in calls)
    assert canonical.links[0].visuals[0].geometry is mesh
    right.write_bytes(b'different')
    assert not parity._same_representation(canonical, selected)

    right.write_bytes(b'same')
    changed = replace(visual, geometry=replace(mesh, faces=((1, 0, 2),)))
    assert not parity._same_representation(canonical, replace_ir(selected, links=(replace(link, visuals=(changed,)),)))


def test_distinct_ir_objects_keep_both_digests_even_for_equal_fields(monkeypatch):
    canonical = _ir(1.)
    selected = replace(canonical)
    calls = _count_hashes(monkeypatch)
    assert selected is not canonical and _audit(canonical, selected) == {}
    assert len(calls) == 2 and calls[0][0] is canonical and calls[1][0] is selected
    assert calls[0][1] == calls[1][1]


def test_distinct_collision_ir_runs_both_representation_checks(monkeypatch):
    canonical, selected = _ir(1.), _ir(2.)
    calls = _count_hashes(monkeypatch)
    comparisons = []

    def observed(audit, model, seed, *, losses):
        size = audit.ir.links[0].collisions[0].geometry.size[0]
        comparisons.append(audit.ir)
        audit.evidence['measurements'] = [{'observed_size': size}]

    monkeypatch.setattr(parity, '_collisions', observed)
    evidence = _audit(canonical, selected)['selected_representation']
    assert evidence['source_key'] == 'mujoco:physics' and evidence['different'] is True
    assert len(calls) == 2 and calls[0][0] is canonical and calls[1][0] is selected
    assert calls[0][1] != calls[1][1]
    assert comparisons[0] is canonical and comparisons[1] is selected
    assert evidence['canonical']['measurements'] == [{'observed_size': 1.}]
    assert evidence['selected']['measurements'] == [{'observed_size': 2.}]


def test_content_hash_canonical_json_scalars_and_nested_values():
    from hashlib import sha256

    import numpy as np

    ir = AssetIR("edge", "root", (), controllers={"é": {"β": [
        -0., 1., 1, 5e-324, 1.7976931348623157e308, float("nan"), float("inf"), -float("inf"),
        (np.float64(-0.), [], {}, "☃"),
    ]}})
    raw = ir._content_bytes(lambda _: None)
    assert (b'"controllers":{"\\u00e9":{"\\u03b2":[{"$float":"0x0.0p+0"},'
            b'{"$float":"0x1.0000000000000p+0"},1,{"$float":"0x0.0000000000001p-1022"},'
            b'{"$float":"0x1.fffffffffffffp+1023"},{"$float":"nan"},{"$float":"inf"},{"$float":"-inf"},'
            b'[{"$float":"0x0.0p+0"},[],{},"\\u2603"]]}}') in raw
    assert ir.content_hash() == sha256(raw).hexdigest()


def test_content_hash_keeps_rejecting_unserializable_numpy_values():
    from dataclasses import replace

    import numpy as np
    import pytest

    ir = AssetIR("edge", "root", ())
    for value in (np.float32(1.), np.int64(1), np.array([])):
        with pytest.raises(TypeError, match="not JSON serializable"):
            replace(ir, controllers={"test": {"value": value}}).content_hash()
