"""Regression for Preview Surface panes authored as subset-only materials."""
import pytest

from unienv_sim import Asset


@pytest.mark.parametrize(('opacity', 'roughness', 'threshold', 'expected'), (
    (.02, .0, .0, (.34, .47, .52, .25)),  # almost clear dielectric pane
    (.02, .8, .0, (.01, .02, .03, .02)),  # not glass: preserve authored blend
    (.6, .0, .0, (.01, .02, .03, .6)),    # preserve stronger opacity
    (.15, .0, .4, (.01, .02, .03, .15)),  # a cutout is not transmission
))
def test_subset_only_opacity_reaches_mujoco_rgba(tmp_path, opacity, roughness, threshold, expected):
    pytest.importorskip('pxr')
    mj = pytest.importorskip('mujoco')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / 'door.usda'
    stage = Usd.Stage.CreateNew(str(path))
    t = Sdf.ValueTypeNames
    mesh = UsdGeom.Mesh.Define(stage, '/Door')
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([3, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 2, 1, 3])
    binding = UsdShade.MaterialBindingAPI(mesh.GetPrim())
    for index, name in enumerate(('Paint', 'Pane')):
        mat = UsdShade.Material.Define(stage, '/'+name)
        surface = UsdShade.Shader.Define(stage, '/'+name+'/Preview')
        surface.CreateIdAttr('UsdPreviewSurface')
        surface.CreateInput('diffuseColor', t.Color3f).Set((.01, .02, .03))
        surface.CreateInput('opacity', t.Float).Set(opacity if index else 1.)
        surface.CreateInput('opacityThreshold', t.Float).Set(threshold if index else 0.)
        surface.CreateInput('roughness', t.Float).Set(roughness)
        mat.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput('surface', t.Token))
        subset = binding.CreateMaterialBindSubset(name, [index])
        UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    assert not binding
    stage.GetRootLayer().Save()

    asset = Asset.load(path)
    assert {v.material.name for link in asset.ir.links for v in link.visuals} == {'Paint', 'Pane'}
    for path in (asset.export('mjcf', tmp_path / 'export', role='render').path,
                 asset.handle('mujoco', 'render', variant='gl').file('mjcf'),
                 asset.handle('mujoco', 'render', variant='filament').file('mjcf')):
        native = mj.MjModel.from_xml_path(str(path))
        assert native.nmat == 2
        assert native.mat_rgba[native.mat_rgba[:, 3].argmin()] == pytest.approx(expected)
        assert native.mat_rgba[native.mat_rgba[:, 3].argmax()] == pytest.approx((.01, .02, .03, 1.))
