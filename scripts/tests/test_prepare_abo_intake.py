import sys
from pathlib import Path

import pytest

pytest.importorskip("trimesh")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_abo_intake as abo

TETRA = """v 0 0 0
v 1 0 0
v 0 1 0
v 0 0 1
v 0 0 0
vt 0 0
vt 1 0
vt 0 1
vn 0 0 1
f 1/1/1 2/2/1 3/3/1
f 5/1 4/2 2/3
f 5/1 3/2 4/3
f 2/1 4/2 3/3
"""
OPEN = """v 0 0 -1
v 1 0 -1
v 0 1 -1
f 6/1/1 7/2/1 8/3/1
"""


def test_inverted_closed_part_preserves_uvs_and_open_sheet(tmp_path):
    a, b, c = [tmp_path / s for s in ("a", "b", "c")]
    a.write_text(TETRA + OPEN)
    result = abo.convert_visual("example", a, b)
    assert result["winding_flipped"] and result["flipped_components"] == [0]
    assert result["open_or_nonmanifold_components"] == [1]
    assert "f 3/3/2 2/2/2 1/1/2" in b.read_text()
    assert "vn -0.0 -0.0 -1.0" in b.read_text()
    assert b.read_text().endswith(OPEN)
    assert not abo.convert_visual("example", b, c)["winding_flipped"]
    assert b.read_bytes() == c.read_bytes()


def test_nonmanifold_and_changed_override_input(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text(TETRA + "f 1 2 3\n")
    assert not abo.convert_visual("example", a, b)["winding_flipped"]
    assert b.read_bytes() == a.read_bytes()
    with pytest.raises(ValueError, match="override|component"):
        abo.convert_visual("B073P18X3G", a, tmp_path / "c")


def test_touching_solids_are_not_vertex_manifold(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text(
        TETRA
        + """v -1 0 0
v 0 -1 0
v 0 0 -1
f 1 7 6
f 1 6 8
f 1 8 7
f 6 7 8
"""
    )
    result = abo.convert_visual("example", a, b)
    assert not result["winding_flipped"]
    assert result["open_or_nonmanifold_components"] == [0]
    assert b.read_bytes() == a.read_bytes()


def test_only_reviewed_open_print_is_flipped(tmp_path, monkeypatch):
    a, b, c = [tmp_path / s for s in ("a", "b", "c")]
    a.write_text("v 0 0 0\nv 1 0 0\nv 1 0 1\nv 0 0 1\nf 3 2 1\nf 4 3 1\n")
    (reviewed,) = abo.OVERRIDES
    assert reviewed["asin"] == "B073P18X3G" and reviewed["component"] == 1
    override = dict(
        reviewed, component=0, sha256=abo.sha256(a.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(abo, "OVERRIDES", (override,))
    result = abo.convert_visual("B073P18X3G", a, b)
    assert result["flipped_components"] == [0]
    assert result["override_reasons"] == [reviewed["reason"]]
    assert b.read_text().endswith("f 1 2 3\nf 1 3 4\n")
    assert not abo.convert_visual("another", a, c)["winding_flipped"]
    assert c.read_bytes() == a.read_bytes()


def test_exact_family_and_size_neighbours():
    design = abo.SourceDesign
    candidate = design("mesh", "blue", (2.0, 0.6, 1.0))
    for peer, relation in (
        (candidate, "duplicate"),
        (design("mesh", "green", candidate.extents_m), "colour"),
    ):
        assert candidate.relation(peer, published=False, same_design=False) == relation
    near = design("other", "blue", (2.08, 0.63, 1.04))
    assert candidate.relation(near, published=True, same_design=True) == "size"
    assert candidate.relation(near, published=False, same_design=True) == "separate"
    assert candidate.relation(near, published=True, same_design=False) == "separate"
    for far in ((2.1, 0.6, 1.0), (2.0, 0.64, 1.0)):
        peer = design("other", "blue", far)
        assert candidate.relation(peer, published=True, same_design=True) == "separate"


def _glb(factor, indices=(0, 1)):
    import json
    import struct

    pbr = {"baseColorTexture": {"index": 0}}
    if factor is not None:
        pbr["baseColorFactor"] = factor
    doc = {
        "meshes": [{"primitives": [{"material": i} for i in indices]}],
        "materials": [{"pbrMetallicRoughness": pbr}] * 2,
    }
    data = json.dumps(doc).encode()
    data += b" " * (-len(data) % 4)
    tail = struct.pack("<I4s", 4, b"BIN\x00") + bytes((0, 33, 143, 255))
    return (
        struct.pack(
            "<4sIII4s", b"glTF", 2, 20 + len(data) + len(tail), len(data), b"JSON"
        )
        + data
        + tail
    )


@pytest.mark.parametrize("factor", [None, [1, 1, 1, 1]])
def test_default_atlas_factor_omitted_before_trimesh(factor):
    import json
    import struct

    source = _glb(factor)
    converted = abo.prepare_atlas_glb(source)
    size, length = struct.unpack_from("<II", converted, 8)
    assert size == len(converted) and length % 4 == 0
    assert converted[20 + length :] == source[-12:]
    assert json.loads(converted[20 : 20 + length]) == json.loads(_glb(None)[20:-12])
    assert abo.prepare_atlas_glb(converted) == converted
    if factor is None:
        assert source == converted


def test_atlas_keeps_tint_alpha_and_single_material_sources():
    for source in (
        _glb([1, 1, 1, 1], (0, 0)),
        _glb([0.999, 1, 1, 1]),
        _glb([1, 1, 1, 0.5]),
    ):
        assert abo.prepare_atlas_glb(source) == source
