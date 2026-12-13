import json

import pytest

from unienv_sim import (Alternative, Alternatives, Asset, CameraSpec, Choice, Intrinsics, ObjectSpec, SceneSpec, make_world)
from unienv_sim.assets import AssetOverrides, GeomOverride, PBRMaterial
from unienv_sim.assets.materials import MaterialResolver
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS
from unienv_sim.world.graphics import GraphicsUnavailable


def test_complete_materials_rank_and_round_trip():
    rich = PBRMaterial(base_color=(.4, .2, .1, 1.), metallic=.5, normal_texture="normal.png")
    flat = PBRMaterial(base_color=(.2, .3, .4, 1.))
    options = Alternatives(Alternative(20, rich, "rich"), Alternative(0, flat, "flat"))
    patch = AssetOverrides(geoms={"base/draw": GeomOverride(material=options)})
    assert AssetOverrides.from_dict(json.loads(json.dumps(patch.to_dict()))) == patch
    resolver = MaterialResolver("mujoco.gl", ("mujoco.gl", "*"), BASE_COLOR_CHANNELS)
    assert resolver(options, "base/draw") == flat
    pinned = Alternatives(*options.options, overrides={"mujoco.gl": "rich"})
    result = resolver(pinned, "base/draw")
    assert result.base_color == rich.base_color and result.metallic == 0 and result.normal_texture is None
    assert [f["feature"] for f in resolver.report["base/draw"]["fallback_items"]] == [
        "material.metallic", "material.normal_texture"]
    with pytest.raises(ValueError, match="fallback='strict'"):
        resolver(Alternatives(*options.options, overrides=pinned.overrides, fallback="strict"), "base/draw")


def test_choice_is_rejected_at_the_material_boundary(tmp_path):
    source = tmp_path / "box.urdf"
    source.write_text('<robot name="box"><link name="base"/></robot>')
    options = Alternatives(Alternative(0, Choice([PBRMaterial(), PBRMaterial(metallic=.5)])))
    overrides = AssetOverrides(geoms={"base/draw": GeomOverride(material=options)})
    with pytest.raises(ValueError, match="per-environment Choice/distributions"):
        make_world(SceneSpec(.02, objects=[ObjectSpec("box", source, overrides=overrides)]), physics="reference").freeze_scene()


def test_variant_materials_keep_same_physics_and_report(tmp_path):
    pytest.importorskip("mujoco")
    path = tmp_path / "box.urdf"
    path.write_text('''<robot name="box"><link name="base"><visual name="draw"><geometry><box size="1 1 1"/>
        </geometry></visual><collision><geometry><box size="1 1 1"/></geometry></collision></link></robot>''')
    from PIL import Image

    normal = tmp_path / "normal.png"
    Image.new("RGB", (4, 4), (127, 127, 255)).save(normal)
    # Metallic maps to the classic model; the missing tangent-space normal
    # channel is the actual reason GL chooses the lower-priority material.
    rich = PBRMaterial(base_color=(.8, .2, .1, 1.), metallic=.5, normal_texture=str(normal))
    flat = PBRMaterial(base_color=(.1, .2, .8, 1.))
    options = Alternatives(Alternative(10, rich, "rich"), Alternative(0, flat, "flat"))
    source = Asset.load(path, overrides=AssetOverrides(geoms={"base/draw": GeomOverride(material=options)}))
    scene = SceneSpec(.02, objects=[ObjectSpec("box", source)], cameras=[
        CameraSpec(v, (16, 16), Intrinsics(12, 12, 8, 8), outputs={"rgb": f"mujoco.{v}"})
        for v in ("gl", "filament")])
    world = make_world(scene, physics="mujoco")
    try:
        try:
            world.freeze_scene()
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        pipeline = world.render_pipeline
        assert pipeline.renderer_for_route(("mujoco", "gl")) is pipeline.world
        assert pipeline.renderer_for_route(("mujoco", "filament")) is not pipeline.world
        report = world.asset_report()["materials"]
        assert report["mujoco.gl"]["box"]["base/draw"]["option"] == "flat"
        assert report["mujoco.filament"]["box"]["base/draw"]["option"] == "rich"
        assert world.physics_assets["box"].ir.links[0].visuals[0].material == rich
        world.reload()
        world.reload_stage2()
        world.after_reload()
        assert world.render_pipeline.output_metadata("gl", "rgb")["materials"] == report["mujoco.gl"]
    finally:
        world.close()


def test_single_variant_resolves_materials_without_hashing_for_comparison(tmp_path, monkeypatch):
    pytest.importorskip("mujoco")
    from unienv_sim.assets.asset import AssetHandle

    path = tmp_path / "box.urdf"
    path.write_text('''<robot name="box"><link name="base"><visual name="draw"><geometry><box size="1 1 1"/>
        </geometry></visual><collision><geometry><box size="1 1 1"/></geometry></collision></link></robot>''')
    options = Alternatives(Alternative(0, PBRMaterial(), "flat"))
    source = Asset.load(path, overrides=AssetOverrides(geoms={"base/draw": GeomOverride(material=options)}))
    camera = CameraSpec("view", (16, 16), Intrinsics(12, 12, 8, 8))
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", source)], cameras=[camera]), physics="mujoco")
    monkeypatch.setattr(AssetHandle, "representation_key", lambda self: pytest.fail("no other variant to compare"))
    try:
        try:
            world.freeze_scene()
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        assert world.asset_report()["materials"]["mujoco.gl"]["box"]["base/draw"]["option"] == "flat"
    finally:
        world.close()
