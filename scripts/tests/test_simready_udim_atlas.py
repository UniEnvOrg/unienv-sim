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


def _seam_stage():
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    stage = Usd.Stage.CreateInMemory()
    mesh = UsdGeom.Mesh.Define(stage, "/Item")
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr([(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (-1, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3, 0, 3, 4])
    mesh.CreateNormalsAttr(
        [(0, 0, 1), (1, 0, 0), (1, 0, 0), (0, 0, 1)] + [(0, 1, 0)] * 3
    )
    mesh.SetNormalsInterpolation("faceVarying")
    api = UsdGeom.PrimvarsAPI(mesh)
    st = api.CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying")
    st.Set([(0, 0), (2, 0), (2, 1), (0, 1), (1, 1)])
    st.SetIndices([0, 1, 2, 3, 0, 4, 3])
    value = api.CreatePrimvar("heat", Sdf.ValueTypeNames.FloatArray, "vertex")
    value.Set([2, 0, -1])
    value.SetIndices([1, 0, 0, 1, 2])
    api.CreatePrimvar("section", Sdf.ValueTypeNames.IntArray, "uniform").Set([10, 11])
    mat = UsdShade.Material.Define(stage, "/Material")
    group = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).CreateMaterialBindSubset(
        "coated", [0]
    )
    UsdShade.MaterialBindingAPI.Apply(group.GetPrim()).Bind(mat)
    UsdGeom.Subset.CreateGeomSubset(mesh, "labels", "face", [0, 1])
    return stage, mesh, mat


def _area(xy):
    x, y = xy.T
    return (x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def test_clip_quad_with_subsets_and_indexed_primvars():
    from pxr import Usd, UsdGeom

    stage, mesh, mat = _seam_stage()
    grid = atlas.layout([1001, 1002], 32)
    layer = Usd.Stage.CreateInMemory()
    assert atlas._overrides(stage, {mat.GetPath(): (grid, "st")}, layer) == (1, 1, 4)
    layer.GetRootLayer().subLayerPaths = [stage.GetRootLayer().identifier]
    result = UsdGeom.Mesh.Get(layer, "/Item")
    api = UsdGeom.PrimvarsAPI(result)
    points = np.asarray(result.GetPointsAttr().Get())
    indices = np.asarray(result.GetFaceVertexIndicesAttr().Get())
    counts = np.asarray(result.GetFaceVertexCountsAttr().Get())
    st = np.asarray(api.GetPrimvar("st").ComputeFlattened())
    # Three cuts including the shared fan diagonal; no duplicated positions.
    assert len(points) == 8
    np.testing.assert_array_equal(points[:5], mesh.GetPointsAttr().Get())
    np.testing.assert_array_equal(indices[:3], [0, 3, 4])
    np.testing.assert_array_equal(st[:3], [[0, 0], [1, 1], [0, 1]])
    np.testing.assert_allclose(api.GetPrimvar("heat").ComputeFlattened(), points[:, 0])
    np.testing.assert_array_equal(api.GetPrimvar("section").Get(), [11, 10, 10, 10, 10])
    assert list(UsdGeom.Subset.Get(layer, "/Item/coated").GetIndicesAttr().Get()) == [
        1,
        2,
        3,
        4,
    ]
    assert list(UsdGeom.Subset.Get(layer, "/Item/labels").GetIndicesAttr().Get()) == [
        0,
        1,
        2,
        3,
        4,
    ]
    normals = np.asarray(result.GetNormalsAttr().Get())
    np.testing.assert_array_equal(normals[:3], [[0, 1, 0]] * 3)
    np.testing.assert_allclose(
        normals[indices >= 5], np.full((sum(indices >= 5), 3), [1, 0, 1]) / np.sqrt(2)
    )
    areas = np.zeros(2)
    surface = 0
    for i, n in zip(counts.cumsum()[1:] - counts[1:], counts[1:]):
        xy = points[indices[i : i + n], :2]
        tile = int(xy[:, 0].mean())
        surface += _area(xy)
        uv = (st[i : i + n] * grid.size - grid.pad - [tile * grid.cell, 0]) / grid.tile
        np.testing.assert_allclose(uv, xy - [tile, 0], atol=1e-6)
        areas[tile] += _area(uv)
    assert surface == pytest.approx(2)
    np.testing.assert_allclose(areas, [1, 1], atol=1e-6)


@pytest.mark.parametrize("attr", ["HoleIndices", "CreaseIndices", "CornerIndices"])
def test_special_topology_on_seam_held(attr):
    from pxr import Usd

    stage, mesh, mat = _seam_stage()
    getattr(mesh, "Create" + attr + "Attr")([0])
    with pytest.raises(atlas.Hold, match="hole, corner or crease"):
        atlas._overrides(
            stage,
            {mat.GetPath(): (atlas.layout([1001, 1002], 16), "st")},
            Usd.Stage.CreateInMemory(),
        )


def test_multi_axis_cut_preserves_triangle_area_and_winding():
    tri = np.array([[0.25, 0.25], [2.75, 0.25], [0.25, 2.75]])
    pieces = atlas._clip_triangle(tri)
    area = 0
    for poly in pieces:
        coords, weights = map(np.array, zip(*poly))
        np.testing.assert_allclose(coords, weights @ tri)
        tile = np.floor(coords.mean(axis=0))
        assert ((coords >= tile) & (coords <= tile + 1)).all()
        assert _area(coords) > 0
        area += _area(coords)
    assert area == pytest.approx(_area(tri))


def test_build_splits_only_material_subset_in_wrapper(tmp_path):
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    source = tmp_path / "source"
    source.mkdir()
    stage, mesh, _mat = _seam_stage()
    stage.SetDefaultPrim(mesh.GetPrim())
    texture = UsdShade.Shader.Define(stage, "/Material/map")
    texture.CreateIdAttr("UsdUVTexture")
    texture.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(
        Sdf.AssetPath("./alb.<UDIM>.png")
    )
    for tile in (1001, 1002):
        assert atlas.cv2.imwrite(
            str(source / f"alb.{tile}.png"), np.zeros((8, 8, 3), np.uint8)
        )
    path = source / "data.usda"
    stage.GetRootLayer().Export(str(path))
    before = path.read_bytes()
    result = atlas.build(source, path.name, tmp_path / "package", default_uv="st")
    assert path.read_bytes() == before
    assert (
        "UDIM: 1 face crossing tile boundaries split along the tile edges (4 new faces)"
        in result["attribution"]
    )
    mapped = Usd.Stage.Open(str(tmp_path / "package" / result["entry"]))
    assert (
        len(UsdGeom.Mesh(mapped.GetDefaultPrim()).GetFaceVertexCountsAttr().Get()) == 5
    )
    assert list(UsdGeom.Subset.Get(mapped, "/Item/coated").GetIndicesAttr().Get()) == [
        1,
        2,
        3,
        4,
    ]
