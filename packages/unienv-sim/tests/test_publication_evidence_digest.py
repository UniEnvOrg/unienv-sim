"""Representation evidence must reuse a digest only for the very same IR."""
from dataclasses import replace
from types import SimpleNamespace

from unienv_sim.assets import loaded_parity as parity
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, Mesh, Provenance, VisualGeom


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


def test_same_ir_hashes_once_per_call_and_does_not_cache_referenced_bytes(tmp_path, monkeypatch):
    mesh = tmp_path / 'visual.obj'
    mesh.write_text('first')
    ir = AssetIR('test', 'root', (Link('root', visuals=(VisualGeom('visual', Mesh(mesh.name)),)),),
                 provenance=Provenance(str(tmp_path / 'main.usda'), 'usd', '', 'usd', '1'))
    calls = _count_hashes(monkeypatch)
    assert _audit(ir, ir) == {}
    assert len(calls) == 1 and calls[0][0] is ir
    mesh.write_text('second')
    assert _audit(ir, ir) == {}
    assert len(calls) == 2 and calls[1][0] is ir and calls[0][1] != calls[1][1]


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
