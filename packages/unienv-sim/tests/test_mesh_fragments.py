"""The geometry cache is an optimization, not a new document format."""

from dataclasses import replace

import numpy as np
import pytest
from unienv_sim.assets import _mesh_fragments as fragments
from unienv_sim.assets import _resources as resources
from unienv_sim.assets.ir import AssetIR, CollisionGeom, Link, TriangleMesh, VisualGeom


@pytest.fixture
def cache(monkeypatch):
    cache = fragments._Fragments(1 << 20)
    monkeypatch.setattr(fragments, "_cache", cache)
    return cache


def mesh(value=0.0):
    return TriangleMesh(
        ((value, 0.0, 1.0),) * 2800,
        ((0, 1, 2),),
        normals=(((0.0, 1.0, 0.0),) * 3,),
        texcoords=(((0.0, 1.0),) * 3,),
    )


def asset(geometry):
    link = Link(
        "part",
        visuals=(VisualGeom("v", geometry),),
        collisions=(CollisionGeom("c", geometry),),
    )
    return AssetIR("model", link.name, (link,))


def test_fragment_bytes_and_reuse(cache, tmp_path):
    side = tmp_path / "rest.bin"
    side.write_bytes(b"first")
    ir = replace(asset(mesh()), deformable_rest=str(side))
    data = ir.to_dict()
    content = ir.content_hash()
    for sort in (True, False):
        expected = resources._document_bytes(data, sort_keys=sort)
        assert resources._ir_document(ir, sort_keys=sort) == expected
        assert fragments._fragment(mesh(), sort) is fragments._fragment(mesh(), sort)
    assert len(cache.entries) == 2  # one per field ordering, shared across roles
    portable = b"portable-v1\0" + resources._document_bytes(
        resources._portable_value(data)
    )
    assert resources.portable_fingerprint(ir) == resources.fingerprint(
        ir, _document=portable
    )
    assert ir.content_hash() == content
    initial = resources.fingerprint(ir)
    ir.controllers["drive"] = {"stiffness": 100}
    edited = resources.fingerprint(ir)
    assert initial != edited
    side.write_bytes(b"second")
    assert resources.fingerprint(ir) != edited
    assert len(cache.entries) == 2


@pytest.mark.parametrize("a,b", [(-0.0, 0.0), (1, 1.0)])
def test_equal_tuples_with_distinct_json(cache, a, b):
    assert mesh(a) == mesh(b)
    for value in (a, b, a):
        ir = asset(mesh(value))
        assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    assert len(cache.entries) == 2


class TupleSubclass(tuple):
    pass


@pytest.mark.parametrize(
    "convert",
    [
        list,
        np.asarray,
        TupleSubclass,
        lambda rows: tuple(map(TupleSubclass, rows)),
        lambda rows: tuple(map(list, rows)),
    ],
)
def test_non_plain_sequences_fall_back(cache, convert):
    rows = convert(mesh().vertices)
    ir = asset(replace(mesh(), vertices=rows))
    assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    if isinstance(rows, (list, np.ndarray)):
        rows[0] = (1.0, 2.0, 3.0)
        assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    assert not cache.entries


def test_codec_fallback_and_literal_token(cache):
    for geometry in (mesh(float("inf")), TriangleMesh((), ())):
        ir = asset(geometry)
        assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    assert not cache.entries
    ir = replace(asset(mesh()), name=fragments._TOKEN + "0")
    assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    assert len(cache.entries) == 1


def test_byte_budget_eviction_and_disable(monkeypatch):
    cache = fragments._Fragments(5)
    cache.put("a", b"aa")
    cache.put("b", b"bbb")
    assert cache.get("a") == b"aa"
    cache.put("c", b"c")
    cache.put("d", b"123456")
    assert list(cache.entries) == ["a", "c"] and cache.size == 3
    disabled = fragments._Fragments(0)
    monkeypatch.setattr(fragments, "_cache", disabled)
    ir = asset(mesh())
    assert resources._ir_document(ir) == resources._document_bytes(ir.to_dict())
    assert not disabled.entries
