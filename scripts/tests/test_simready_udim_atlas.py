from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("pxr.Usd")
from library.objects.simready import udim_atlas as atlas


def test_quad_pair_assigns_shared_edges_by_face():
    grid = atlas.layout([1002, 1001], 1024)
    quad = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
    mapped = atlas.remap(np.concatenate([quad, quad + (1, 0)]), [4, 4], grid)
    pixels = mapped * grid.size
    np.testing.assert_allclose(pixels[:4], quad * 1024 + 2)
    np.testing.assert_allclose(pixels[4:], quad * 1024 + (1030, 2))


def test_seam_and_missing_tiles_are_held():
    grid = atlas.layout([1001, 1002], 32)
    with pytest.raises(atlas.Hold, match="seam-crossing .*1 faces"):
        atlas.remap([[0.9, 0.1], [1.1, 0.1], [1, 0.3]], [3], grid)
    with pytest.raises(atlas.Hold, match="missing tile 1021"):
        atlas.remap([[0, 2], [0, 3], [1, 3]], [3], grid)


def test_missing_channel_fill_row_order_and_extended_edge(tmp_path):
    grid = atlas.layout([1001, 1002, 1011], 16)
    src = tmp_path / "a.png"
    data = np.full((16, 16, 3), 65535, dtype=np.uint16)
    data[:, 0, 0] = 412
    assert atlas.cv2.imwrite(str(src), data)
    packed = atlas.pack({1001: src}, grid, (0.5, 0.5, 1.0, 1.0))
    assert packed.dtype == np.uint16
    assert np.all(packed[grid.cell :, :2, 0] == 412)
    assert np.all(packed[: grid.cell] == [65535, 32768, 32768])  # BGR
    assert np.all(packed[grid.cell :, grid.cell :] == [65535, 32768, 32768])


def test_missing_emission_and_ordinary_repeated_input(tmp_path):
    p = tmp_path / "material_emissive.1001.png"
    assert atlas.cv2.imwrite(str(p), np.full((8, 8, 3), 255, np.uint8))
    grid = atlas.layout([1001, 1002], 8)
    fallback = atlas._fallback(p)
    emission = atlas.pack({1001: p}, grid, fallback)
    ordinary = atlas.pack(dict.fromkeys(grid.ids, p), grid, fallback)
    assert np.all(emission[:, grid.cell :] == 0)
    assert np.all(emission[:, : grid.cell] == 255)
    assert np.all(ordinary == 255)


def test_oversize_atlas():
    grid = atlas.layout(range(1001, 1013), 4096)
    assert grid.size == (8192, 6144)
    assert grid.tile == 2040 and grid.pad == 4


def test_mixed_alpha_tiles_promoted_to_opaque_rgba(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    assert atlas.cv2.imwrite(str(a), np.zeros((4, 4, 3), dtype=np.uint8))
    assert atlas.cv2.imwrite(str(b), np.full((4, 4, 4), 7, dtype=np.uint8))
    grid = atlas.layout([1001, 1002], 4)
    result = atlas.pack({1001: a, 1002: b}, grid, (0, 0, 0, 1))
    assert np.all(result[:, : grid.cell] == [0, 0, 0, 255])
    assert np.all(result[:, grid.cell :] == 7)


def test_layer_copy_and_indexed_uv_override(tmp_path):
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    src = tmp_path / "source"
    src.mkdir()
    for tile in (1001, 1002):
        assert atlas.cv2.imwrite(
            str(src / f"alb.{tile}.png"), np.zeros((8, 8, 3), np.uint8)
        )
    path = src / "data.usda"
    stage = Usd.Stage.CreateNew(str(path))
    mesh = UsdGeom.Mesh.Define(stage, "/Asset")
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (1, 1, 0), (2, 0, 0)])
    mesh.CreateFaceVertexCountsAttr([3, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 1, 3, 2])
    primvar = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
        "st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex"
    )
    primvar.Set([(0, 0), (1, 0), (1, 1), (2, 0)])
    primvar.SetIndices([0, 1, 2, 3])
    mat = UsdShade.Material.Define(stage, "/Material")
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
    reader = UsdShade.Shader.Define(stage, "/Material/uv")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
    keys = []
    for name, sid, field in [
        ("Color", "UsdUVTexture", "file"),
        ("MDL", "mdl:OmniPBR", "diffuse_texture"),
    ]:
        node = UsdShade.Shader.Define(stage, "/Material/" + name)
        node.CreateIdAttr(sid)
        texture = node.CreateInput(field, Sdf.ValueTypeNames.Asset)
        texture.Set(Sdf.AssetPath("./alb.<UDIM>.png"))
        keys.append(texture.GetAttr().GetPath())
    stage.GetRootLayer().Save()
    before = path.read_bytes()
    dest = tmp_path / "package"
    result = atlas.build(src, path.name, dest)
    assert path.read_bytes() == before
    final = Usd.Stage.Open(str(dest / result["entry"]))
    assert not final.GetCompositionErrors()
    assert final.GetDefaultPrim().GetPath() == "/Asset"
    uv = UsdGeom.PrimvarsAPI(final.GetDefaultPrim()).GetPrimvar("st")
    assert uv.GetInterpolation() == "faceVarying" and not uv.IsIndexed()
    values = uv.ComputeFlattened()
    assert len(values) == 6 and values[1][0] < 0.5 < values[3][0]
    files = {final.GetAttributeAtPath(key).Get().resolvedPath for key in keys}
    assert len(files) == 1 and Path(files.pop()).is_file()
