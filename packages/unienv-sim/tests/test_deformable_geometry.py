"""Topology is backend-independent and generated once for both roles."""
from dataclasses import replace
import json

import numpy as np
import pytest

from unienv_sim import (Asset, Attachment, ClothGrid, DeformableSpec, ParticleBlock, PhysicsCapabilities,
                        Rod, SceneSpec, VolumeGrid, rest_geometry)
from unienv_sim.assets import initial_deformable_state
from unienv_sim.assets.deformables import prepare_deformable_asset, validate_deformable
from unienv_sim.assets._resources import resolve
from unienv_sim.state import deformable_state_space


@pytest.fixture(autouse=True)
def cache(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.mark.parametrize("kind, source, shape", [
    ("rod", Rod(.3, 4), (4, 3)), ("cloth", ClothGrid((.3, .2), (4, 3)), (12, 3)),
    ("volume", VolumeGrid((.3, .2, .5), (4, 3, 4)), (48, 3)),
    ("particles", ParticleBlock((.3, .2, .5)), (7, 3)),
])
def test_scene_codec_and_cached_topology(kind, source, shape):
    d = DeformableSpec("soft", kind, source, max_particles=7 if kind == "particles" else None)
    doc = json.loads(json.dumps(SceneSpec(.01, deformables=[d]).to_dict()))
    restored = SceneSpec.from_dict(doc).deformables[0]
    assert restored.asset == source
    first, second = [prepare_deformable_asset(x).ir for x in (d, restored)]
    assert resolve(first, first.deformable_rest) == resolve(second, second.deformable_rest)
    r = rest_geometry(first, kind)
    assert r.vertices.shape == shape
    assert not r.vertices.flags.writeable and not r.elements.flags.writeable
    assert rest_geometry(second, kind) is r
    if kind == "volume":
        tetra = r.vertices[r.elements]
        determinants = np.linalg.det(tetra[:, 1:] - tetra[:, :1])
        assert np.all(determinants > 0)
        assert sum(determinants) / 6 == pytest.approx(.3*.2*.5)
        assert np.all(np.einsum('ij,ij->i', np.cross(r.vertices[r.faces[:,1]]-r.vertices[r.faces[:,0]],
                                                    r.vertices[r.faces[:,2]]-r.vertices[r.faces[:,0]]),
                                r.vertices[r.faces].mean(axis=1)) > 0)


def test_particle_state_uses_capacity_and_world_frame():
    s = DeformableSpec("pool", "particles", ParticleBlock((1., 1., 1.)), max_particles=9,
                       initial_particles=5, particle_kind="granular", topology_seed=19)
    r = rest_geometry(prepare_deformable_asset(s).ir, "particles")
    other = rest_geometry(prepare_deformable_asset(replace(s, topology_seed=20)).ir, "particles")
    assert not np.array_equal(r.vertices, other.vertices)
    a = np.sqrt(.5)
    state = initial_deformable_state(s, r, np.array([[2., 3., 4., a, 0., 0., a], [0., 0., 0., 1., 0., 0., 0.]]))
    space = deformable_state_space(s, r, 2)
    assert state.keys() == space.keys()
    assert state['pos'].shape == space['pos'].shape == (2, 9, 3)
    assert np.dtype(space['active'].dtype) == np.dtype(bool)
    np.testing.assert_array_equal(state['active'][0], [True]*5 + [False]*4)
    np.testing.assert_array_equal(state['pos'][:, 5:], 0)
    np.testing.assert_allclose(state['pos'][0, :5] - (2., 3., 4.), r.vertices[:, [1, 0, 2]] * (-1, 1, 1))


def test_npz_validation_and_content_invalidation(tmp_path):
    path = tmp_path / "wire.npz"
    s = DeformableSpec("wire", "rod", path)
    np.savez(path, vertices=[[0, 0, 0], [1, 0, 0]], edges=[[0, 1]])
    a = prepare_deformable_asset(s)
    np.savez(path, vertices=[[0, 0, 0], [2, 0, 0]], edges=[[0, 1]])
    b = prepare_deformable_asset(s)
    assert a.ir.deformable_rest != b.ir.deformable_rest
    assert rest_geometry(b.ir, "rod").vertices[1, 0] == 2.
    np.savez(path, vertices=[[0, 0, 0], [1, 0, 0]], edges=[[0, 0]])
    with pytest.raises(ValueError, match="repeats"):
        prepare_deformable_asset(s)


def test_obj_surface_and_tetrahedralization(tmp_path):
    import trimesh

    p = tmp_path / "solid.obj"
    trimesh.creation.box((.1, .2, .3)).export(p)
    s = DeformableSpec("body", "volume", p)
    r = rest_geometry(prepare_deformable_asset(s).ir, "volume")
    assert r.faces.shape == (12, 3)
    assert r.elements.shape == (12, 4)
    assert np.linalg.det(r.vertices[r.elements[:, 1:]] - r.vertices[r.elements[:, :1]]).sum()/6 == pytest.approx(.006)
    p.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    with pytest.raises(ValueError, match="closed"):
        prepare_deformable_asset(s)
    assert rest_geometry(prepare_deformable_asset(replace(s, representation="cloth")).ir, "cloth").faces.shape == (1, 3)


def test_attachments_and_capabilities_validate_before_native_import(tmp_path):
    from unienv_sim.assets import AssetIR, Link

    r = Asset(AssetIR("mount", "tip", (Link("tip"),)))
    s = DeformableSpec("wire", "rod", Rod(.2, 4), attachments=[Attachment([0, 3], "fixture", "tip")])
    a = prepare_deformable_asset(s)
    validate_deformable(s, a.ir, {"fixture": r}, {"fixture"})
    with pytest.raises(ValueError, match="unknown attachment link"):
        validate_deformable(replace(s, attachments=[Attachment([0], "fixture", "missing")]), a.ir,
                            {"fixture": r}, {"fixture"})
    with pytest.raises(ValueError, match="invalid or repeated"):
        validate_deformable(replace(s, attachments=[Attachment([4], "fixture", "tip")]), a.ir,
                            {"fixture": r}, {"fixture"})
    with pytest.raises(ValueError, match="requires a supported representation"):
        PhysicsCapabilities(deformable_attachments=frozenset({"volume"}))


@pytest.mark.parametrize("extension", ["glb", "usda"])
def test_transformed_surface_file_is_canonical(tmp_path, extension):
    filename = tmp_path / f"surface.{extension}"
    if extension == "usda":
        pytest.importorskip("pxr.Usd")
        filename.write_text('''#usda 1.0
(
    upAxis = "Z"
    metersPerUnit = 1
)
def Xform "part"
{
    double3 xformOp:translate = (1, 2, 3)
    uniform token[] xformOpOrder = ["xformOp:translate"]
    def Mesh "tri"
    {
        point3f[] points = [(0,0,0),(1,0,0),(0,1,0)]
        int[] faceVertexCounts = [3]
        int[] faceVertexIndices = [0,1,2]
    }
}
''')
    else:
        import trimesh

        scene = trimesh.Scene()
        mesh = trimesh.Trimesh(vertices=[[0, 0, 0], [1, 0, 0], [0, 0, -1]], faces=[[0, 1, 2]], process=False)
        transform = trimesh.transformations.translation_matrix([1, 3, -2])
        scene.add_geometry(mesh, transform=transform)
        scene.export(filename)
    d = DeformableSpec("sheet", "cloth", filename)
    rest = rest_geometry(prepare_deformable_asset(d).ir, "cloth")
    np.testing.assert_allclose(rest.vertices.min(axis=0), [1, 2, 3])
    np.testing.assert_allclose(rest.vertices.max(axis=0), [2, 3, 3])
    assert rest.elements.shape == (1, 3)


def test_state_transfer_refuses_same_size_different_rest_geometry():
    from unienv_sim.state import check_compatible

    rod = DeformableSpec("soft", "rod", Rod(.2, 4))
    larger = replace(rod, asset=Rod(.4, 4))
    a, b = [deformable_state_space(spec, rest_geometry(prepare_deformable_asset(spec).ir, "rod"), 1)
            for spec in (rod, larger)]
    assert check_compatible(a, a).ok
    report = check_compatible(a, b)
    assert not report.ok and any("rest_geometry" in m.detail for m in report.mismatches)


def test_deformable_render_capabilities_are_per_representation_and_route():
    from unienv_sim.plugins import PhysicsCapabilities, RenderCapabilities

    physics = PhysicsCapabilities(deformables=frozenset({"cloth", "rod"}), deformable_attachments=frozenset({"cloth", "rod"}))
    assert physics.deformable_fixed_attachment_motion == frozenset({"cloth", "rod"})
    with pytest.raises(ValueError, match="Fixed attachment motion requires attachment support"):
        PhysicsCapabilities(deformables=frozenset({"cloth"}), deformable_fixed_attachment_motion=frozenset({"cloth"}))
    renderer = RenderCapabilities(deformable_surfaces=True, split_deformable_surfaces=False,
                                  outputs=frozenset({"rgb", "normals", "seg_visual"}),
                                  deformable_outputs={"cloth": frozenset({"rgb", "normals"}),
                                                      "rod": frozenset({"rgb", "seg_visual"})})
    assert renderer.draws_deformable("cloth", "normals")
    assert renderer.draws_deformable("rod", "seg_visual")
    assert not renderer.draws_deformable("cloth", "seg_visual")
    assert not renderer.draws_deformable("rod", "rgb", split=True)
    assert not renderer.draws_deformable("volume", "rgb")
    split = replace(renderer, split_deformable_surfaces=True, split_deformable_kinds=frozenset({"cloth"}))
    assert split.draws_deformable("cloth", "normals", split=True)
    assert split.draws_deformable("rod", "rgb")
    assert not split.draws_deformable("rod", "rgb", split=True)


def test_contact_thickness_is_cloth_only_and_does_not_resample():
    from unienv_sim import DeformableMaterial
    from unienv_sim.assets.deformables import validate_deformable_spec

    panel = DeformableSpec('panel', 'cloth', ClothGrid((.1, .1), (3, 3)))
    padded = replace(panel, material=DeformableMaterial(contact_thickness=.008))
    assert "contact_thickness" not in SceneSpec(.01, deformables=[panel]).to_dict()["deformables"][0]["material"]
    validate_deformable_spec(padded)
    saved = SceneSpec(.01, deformables=[padded]).to_dict()
    assert SceneSpec.from_dict(saved).deformables[0].material == padded.material
    assert prepare_deformable_asset(panel).ir.deformable_rest == prepare_deformable_asset(padded).ir.deformable_rest
    for size in (0., -.1, np.nan, np.inf, True):
        with pytest.raises(ValueError, match='contact_thickness'):
            validate_deformable_spec(replace(panel, material=DeformableMaterial(contact_thickness=size)))
    with pytest.raises(ValueError, match='contact_thickness'):
        validate_deformable_spec(replace(padded, representation='rod', asset=Rod(.1, 3)))
    with pytest.raises(ValueError, match='contact_thickness'):
        validate_deformable_spec(replace(padded, material=replace(padded.material, radius=.004)))


def test_cloth_sensor_refusal_and_config():
    from types import SimpleNamespace
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.nodes import ClothContactNode, sensor_from_config

    world = SimpleNamespace(backend_name='fake', capabilities=PhysicsCapabilities(), scene_frozen=False,
                            _sensor_choices={}, _scene_checks=[], scene=SceneSpec(.01))
    with pytest.raises(UnsupportedError, match='ClothContact'):
        ClothContactNode(world, 'load', cloth='panel', mount=('robot', 'finger'))
    world.capabilities = PhysicsCapabilities(derived_sensors=frozenset({'ClothContact'}))
    ClothContactNode(world, 'load', cloth='panel', mount=('robot', 'finger'))
    row = world._sensor_choices.pop('load')
    restored = sensor_from_config(world, 'load', row)
    assert (restored.cloth, restored.mount) == ('panel', ('robot', 'finger'))
    assert row == world._sensor_choices['load']


def test_metric_cloth_uv_and_scene_roundtrip():
    from unienv_sim import UnsupportedError
    from unienv_sim.assets import PBRMaterial
    from unienv_sim.assets.deformables import cloth_uv, validate_deformable_spec

    panel = DeformableSpec("panel", "cloth", ClothGrid((.4, .3), (5, 4)))
    original = SceneSpec(.01, deformables=[panel]).to_dict()["deformables"][0]
    assert not {"visual_material", "uv_tile_m", "uv_offset"}.intersection(original)
    fabric = PBRMaterial(base_color_texture="color.jpg", normal_texture="normal.jpg")
    towel = replace(panel, visual_material=fabric, uv_tile_m=.1, uv_offset=(.25, -.5))
    doc = json.loads(json.dumps(SceneSpec(.01, deformables=[towel]).to_dict()))
    assert SceneSpec.from_dict(doc).deformables[0] == towel
    ir = prepare_deformable_asset(towel).ir
    assert ir.deformable_rest == prepare_deformable_asset(panel).ir.deformable_rest
    rest = rest_geometry(ir, "cloth")
    uv = cloth_uv(towel, rest)
    np.testing.assert_allclose(uv, (rest.vertices[:, :2] + (.2, .15)) * 10 + (.25, -.5))
    for tile in (None, 0., -.1, np.nan, np.inf, True):
        with pytest.raises(ValueError, match="uv_tile_m"):
            validate_deformable_spec(replace(towel, uv_tile_m=tile))
    for offset in ((.1,), (0., np.nan), (1., 2., 3.)):
        with pytest.raises(ValueError, match="uv_offset"):
            validate_deformable_spec(replace(towel, uv_offset=offset))
    for spec in (replace(towel, asset="sheet.npz"), replace(towel, representation="rod", asset=Rod(.1, 4)),
                 replace(towel, visual_material=replace(fabric, alpha_mode="blend"))):
        with pytest.raises(UnsupportedError) as exc:
            validate_deformable_spec(spec)
        assert exc.value.items[0].rule_id == "output.cloth_material.unsupported"


def test_cloth_material_capabilities_are_route_specific():
    from unienv_sim import CameraSpec, Intrinsics, UnsupportedError
    from unienv_sim.assets import PBRMaterial
    from unienv_sim.plugins import RenderCapabilities
    from unienv_sim.world._routes import plan_routes

    panel = DeformableSpec("panel", "cloth", ClothGrid((.4, .3), (5, 4)), visual_material=PBRMaterial(), uv_tile_m=.1)
    camera = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs={"rgb": "test.visual"})
    scene = SceneSpec(.01, cameras=[camera], deformables=[panel])
    caps = RenderCapabilities(renderers=("visual",), deformable_surfaces=True, outputs=frozenset({"rgb"}),
                              cloth_material_routes=frozenset({"split"}))
    plan_routes(scene, {"test": caps}, "test", 1)
    with pytest.raises(UnsupportedError, match="fused") as exc:
        plan_routes(scene, {"test": caps}, "test", 1, fused="test")
    assert exc.value.items[0].rule_id == "output.cloth_material.unsupported"
    with pytest.raises(UnsupportedError, match="split"):
        plan_routes(scene, {"test": replace(caps, cloth_material_routes=frozenset())}, "test", 1)
