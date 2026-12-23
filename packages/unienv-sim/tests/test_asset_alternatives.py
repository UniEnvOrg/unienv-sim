"""Small files for ranked source selection; no simulator assets are downloaded."""
import json

import pytest

from unienv_sim import Alternative, Alternatives, Asset, CameraSpec, HostConfig, Intrinsics, ObjectSpec, SceneSpec, make_world
from unienv_sim.assets import asset as asset_module
from unienv_sim.assets.source_selection import AssetSelection, loss_fallbacks
from unienv_sim.assets.convert import LossEntry, LossReport
from unienv_sim.scene.alternatives import Selection, SelectionError
from unienv_sim.scene.parity import FallbackItem


def urdf(tmp, name, *, colors=("1 0 0 1",), texture=False, size=1):
    parts = ''.join(f'<visual name="visual{i}"><geometry><box size="{size} {size} {size}"/></geometry>'
                    f'<material name="paint{i}"><color rgba="{color}"/>'
                    + (f'<texture filename="missing{i}.png"/>' if texture else '') + '</material></visual>'
                    for i, color in enumerate(colors))
    path = tmp / (name + ".urdf")
    path.write_text(f'<robot name="{name}"><link name="base">{parts}</link></robot>')
    return path


def ranked(*paths, **kwargs):
    return Alternatives(*(Alternative(100 - i, path, path.stem) for i, path in enumerate(paths)), **kwargs)


def test_laziness_and_explicit_consumer_precedence(tmp_path, monkeypatch):
    canonical = urdf(tmp_path, "good")
    never = tmp_path / "absent.urdf"
    special = urdf(tmp_path, "explicit", colors=("0 1 0 1",))
    called = []
    real = asset_module._read

    def read(path, **kwargs):
        called.append(path)
        return real(path, **kwargs)

    monkeypatch.setattr(asset_module, "_read", read)
    asset = Asset.load({"*": ranked(canonical, never), "reference:render": special})
    assert called == [canonical, special]
    phys = asset.handle("reference", "physics")
    assert phys.file("urdf+glb") == canonical
    assert phys.provenance.selection.reason == "highest priority without fallback"
    assert [item["path"] for item in phys.provenance.considered] == [str(canonical)]
    render = asset.handle("reference", "render", variant="flat")
    assert render.file("urdf+glb") == special
    assert render.provenance.selection.reason == "explicit source key 'reference:render'"
    assert render.source_path == special
    assert render.ir.links[0].visuals[0].material.base_color == (0., 1., 0., 1.)
    assert called == [canonical, special]


@pytest.mark.parametrize("select,expected", [("priority", "large"), ("fewest_fallbacks", "small")])
def test_fallback_selection_and_report(tmp_path, select, expected):
    large = urdf(tmp_path, "large", texture=True, colors=("1 0 0 1", "0 0 1 1"))
    small = urdf(tmp_path, "small", texture=True)
    asset = Asset.load(ranked(large, small, select=select), canonical_option="small")
    physics = asset.handle("reference", "physics")
    physics.prepare()
    assert physics.provenance.selection.option.name == "large"  # material isn't a physics input
    render = asset.handle("reference", "render", variant="flat")
    assert render.file("urdf+glb").is_file()
    assert render.source_path.stem == expected
    assert render.provenance.native is False  # Missing source maps are dropped in the conversion.
    info = render.provenance.to_metadata()
    assert info['consumer'] == 'reference.flat'
    assert info['option'] == expected
    assert {item['feature'] for item in info['fallback_items']} == {'asset.texture'}
    assert len(info['considered']) == 2 and info['canonical']['source_path'] == str(small)


def test_historical_asset_source_selectors_round_trip(tmp_path):
    path = urdf(tmp_path, "old")
    asset = Asset.load({"*": path, "isaaclab:physics": path, "isaaclab.rtx": path})
    doc = json.loads(json.dumps(asset.to_dict()))
    assert Asset.from_dict(doc).to_dict() == doc


def test_retained_native_feature_is_not_an_asset_fallback(tmp_path):
    path = tmp_path / "native.usd"
    native = FallbackItem("asset.mdl_material", "shader", "retain", category="native")
    mapped = FallbackItem("asset.material", "texture", "convert", category="mapped")
    selection = Selection("isaaclab.rtx", 0, Alternative(10, path, "mdl"), (native, mapped), "test")
    info = AssetSelection("isaaclab:render", "render", "usd", selection, None, None, path, True).to_metadata()
    assert info["fallbacks"] == [str(mapped)]
    assert info["fallback_items"] == [mapped.to_metadata()]
    assert info["decisions"] == [native.to_metadata(), mapped.to_metadata()]


def test_pinned_strict_fallback_rejected_but_portable_render_wins(tmp_path):
    rich = urdf(tmp_path, "rich", texture=True)
    portable = urdf(tmp_path, "portable")
    asset = Asset.load(ranked(rich, portable, fallback="strict", overrides={"reference:physics": "rich"}))
    physics = asset.handle("reference", "physics")
    physics.prepare()
    assert physics.provenance.selection.reason == "override 'reference:physics'"
    render = asset.handle("reference", "render", variant="flat")
    render.prepare()
    assert render.provenance.selection.option.name == "portable"
    pinned = Asset.load(ranked(rich, portable, fallback="strict", overrides={"reference.flat": "rich"}))
    with pytest.raises(SelectionError, match=r"pinned by override 'reference.flat'.*fallback='strict'"):
        pinned.handle("reference", "render", variant="flat").prepare()


def test_meaning_changes_rejected_even_when_pinned_and_not_strict(tmp_path):
    nojoint = urdf(tmp_path, "nojoint")
    arm = tmp_path / "arm.urdf"
    arm.write_text('<robot name="arm"><link name="base"/><link name="finger"/>'
                   '<joint name="slide" type="prismatic"><parent link="base"/><child link="finger"/>'
                   '<limit lower="0" upper=".1" effort="10" velocity=".5"/></joint></robot>')
    asset = Asset.load(ranked(nojoint, arm), canonical_option="arm", strict=False)
    handle = asset.handle("reference", "render")
    assert handle.file("urdf+glb") == arm
    assert {item['feature'] for item in handle.provenance.considered[0]['fallback_items']} == {'asset.canonical_mismatch'}
    pinned = Asset.load(ranked(nojoint, arm, overrides={"*:render": "nojoint"}), canonical_option="arm", strict=False)
    with pytest.raises(SelectionError, match=r"pinned.*canonical_mismatch"):
        pinned.handle("reference", "render").prepare()
    projected = Asset.load(ranked(arm, fallback="strict")).handle("reference", "render")
    projected.file("gltf")
    item, = projected.provenance.selection.fallbacks
    assert (item.rule_id, item.category) == ("asset.render_joint_projection.exact", "exact")


def test_loss_table_conservative_and_by_role():
    report = LossReport(tuple(LossEntry(feature, "item", "dropped") for feature in
                              ("mdl_material", "inertia", "joint", "plugin_unknown")))
    assert [(i.feature, i.category == "refused") for i in loss_fallbacks(report, 'render')] == [
        ('asset.mdl_material', False), ('asset.render_joint_projection', False), ('asset.plugin_unknown', True)]
    assert [i.feature for i in loss_fallbacks(report, 'physics')] == ['asset.inertia', 'asset.joint', 'asset.plugin_unknown']


def test_asset_and_scene_round_trips_and_world_provenance(tmp_path):
    rich = urdf(tmp_path, "rich", texture=True)
    portable = urdf(tmp_path, "portable", size=2)
    asset = Asset.load(ranked(rich, portable, overrides={"reference.flat": "portable"}), canonical_option="portable")
    asset_copy = Asset.from_dict(json.loads(json.dumps(asset.to_dict())))
    assert asset_copy.to_dict() == asset.to_dict()
    raw = {"*": ranked(rich, portable)}
    scene = SceneSpec(.02, objects=[ObjectSpec("one", asset), ObjectSpec("two", raw)], cameras=[
        CameraSpec("front", (6, 6), Intrinsics(3, 3, 3, 3), outputs={"rgb": "reference.flat"})])
    restored = SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict())))
    assert restored.objects[0].asset.to_dict() == asset.to_dict()
    assert isinstance(restored.objects[1].asset['*'], Alternatives)
    world = make_world(SceneSpec(restored.control_dt), physics="reference")
    try:
        for obj in restored.objects:
            world.scene.add_object(obj, owner="assets")
        world.scene.add_camera(restored.cameras[0], owner="view")
        world.freeze_scene()
        frozen = SceneSpec.from_dict(json.loads(json.dumps(world.scene.to_dict())))
        assert frozen.owners["one"] == frozen.owners["two"] == "assets"
        assert frozen.objects[0].asset.to_dict() == asset.to_dict()
        assert isinstance(frozen.objects[1].asset["*"], Alternatives)
        reports = world.asset_report()
        assert reports['reference:physics']['one'].selection.option.name == 'rich'
        assert reports['reference.flat']['one'].selection.option.name == 'portable'
        assert world.visual_assets['one'].ir.links[0].visuals[0].geometry.size == (2., 2., 2.)
        assert world.visual_assets['two'].ir.links[0].visuals[0].geometry.size == (2., 2., 2.)
        metadata = world.render_pipeline.output_metadata('front', 'rgb')['asset_sources']['one']
        assert metadata['source']['source_path'] == str(portable)
        assert metadata['reason'] == "override 'reference.flat'"
    finally:
        world.close()


def test_invalid_consumer_and_two_render_variants_build_different_sources(tmp_path):
    one = urdf(tmp_path, "one", size=1)
    two = urdf(tmp_path, "two", size=2)
    with pytest.raises(SelectionError, match="reference.brush"):
        Asset.load(ranked(one, two, overrides={"reference.brush": "one"}))
    asset = Asset.load(ranked(one, two, overrides={"reference.flat": "two"}))
    scene = SceneSpec(.02, objects=[ObjectSpec("prop", asset)], cameras=[
        CameraSpec("flat", (6, 6), Intrinsics(3, 3, 3, 3), outputs={"rgb": "reference.flat"}),
        CameraSpec("points", (6, 6), Intrinsics(3, 3, 3, 3), outputs={"rgb": "reference.points"}),
    ])
    attached = make_world(scene, physics="reference", physics_host=HostConfig(address="tcp://127.0.0.1:1"))
    with pytest.raises(SelectionError, match="require separate renderer instances") as exc:
        attached.freeze_scene()
    assert [(item.rule_id, item.role) for item in exc.value.items] == [("output.host.variants", "render")]
    assert attached.build_report()["fallbacks"][0]["category"] == "refused"

    world = make_world(scene, physics="reference", render_options={"reference": {
        "graphics": {"flat": "numpy", "points": "numpy"}, "device": {"flat": "cpu", "points": "cpu"}}})
    try:
        world.reload()
        world.reload_stage2()
        world.after_reload()
        pipe = world.render_pipeline
        a, b = (pipe.renderer_for_route(("reference", v)) for v in ("points", "flat"))
        assert a is pipe.world and b is not pipe.world
        assert a.graphics_paths == {"points": ("numpy", "cpu")}
        assert b.graphics_paths == {"flat": ("numpy", "cpu")}
        assert a.render_options["device"] == {"points": "cpu"}
        for cam in ("flat", "points"):
            meta = pipe.output_metadata(cam, "rgb")
            assert (meta["render_api"], meta["render_device"], meta["render_gpu"]) == ("numpy", "cpu", None)
        assert a._boxes[0][0].geometry.size == (1., 1., 1.)
        assert b._boxes[0][0].geometry.size == (2., 2., 2.)
        frames = pipe.render(['flat', 'points'])
        assert all(frames[cam]['rgb'].shape == (1, 6, 6, 3) for cam in frames)
        assert pipe.output_metadata('flat', 'rgb')['asset_sources']['prop']['option'] == 'two'
        assert pipe.output_metadata('points', 'rgb')['asset_sources']['prop']['option'] == 'one'
    finally:
        world.close()


def test_ranked_render_split_refuses_local_singleton_world(tmp_path, monkeypatch):
    from dataclasses import replace

    from unienv_sim.errors import UnsupportedError
    from unienv_sim.plugins import registry

    discovered = registry.backends()
    status = discovered["reference"]
    spec = status.spec
    discovered["reference"] = replace(status, spec=replace(
        spec, physics=replace(spec.physics, capabilities=replace(spec.physics.capabilities, worlds_per_process=1)),
        render=replace(spec.render, standalone_renderer=None)))
    monkeypatch.setattr(registry, "backends", lambda: discovered)
    one = urdf(tmp_path, "one", size=1)
    two = urdf(tmp_path, "two", size=2)
    asset = Asset.load(ranked(one, two, overrides={"reference.flat": "two"}))
    scene = SceneSpec(.02, objects=[ObjectSpec("prop", asset)], cameras=[
        CameraSpec(v, (6, 6), Intrinsics(3, 3, 3, 3), outputs={"rgb": f"reference.{v}"}) for v in ("points", "flat")])
    world = make_world(scene, physics="reference")
    try:
        with pytest.raises(UnsupportedError, match=r"\[reference.points\] / \[reference.flat\].*HostConfig") as exc:
            world.freeze_scene()
        assert [(item.rule_id, item.role) for item in exc.value.items] == [("output.instance.unsupported", "render")]
        assert exc.value.build_report["failure"]["stage"] == "freeze"
    finally:
        world.close()


def test_alternative_mjcf_wrapper_is_not_a_canonical_link(tmp_path):
    pytest.importorskip("mujoco")
    portable = urdf(tmp_path, "portable")
    native = tmp_path / "native.xml"
    native.write_text('<mujoco><worldbody><body name="base"><geom name="visual0" type="box" size=".5 .5 .5" '
                      'mass="0" contype="0" conaffinity="0"/></body></worldbody></mujoco>')
    asset = Asset.load(ranked(native, portable), canonical_option="portable")
    handle = asset.handle("reference", "render")
    assert handle.file("mjcf") == native
    assert [link.name for link in handle.ir.links] == ["base"]
    assert handle.provenance.considered[0]["fallback_items"] == []
    generated = handle.file("ir-json")
    assert handle.provenance.selection.option.name == "native"
    assert Asset.load(generated).ir.root == "base"


def test_native_mdl_declaration_only_applies_to_verbatim_render_input(tmp_path, monkeypatch):
    from dataclasses import replace

    from unienv_sim._reference.spec import BACKEND

    preferred = urdf(tmp_path, "native")
    portable = urdf(tmp_path, "portable")
    # Unit test the boundary independently of a simulator installation.
    real = asset_module._read

    def read(path, **kwargs):
        result = real(path, **kwargs)
        if path == preferred:
            return replace(result, loss=LossReport((LossEntry("mdl_material", "surface", "dropped"),)))
        return result

    monkeypatch.setattr(asset_module, "_read", read)
    asset = Asset.load(ranked(preferred, portable))
    asset._backends['reference'] = replace(BACKEND, render=replace(BACKEND.render, asset_targets=("urdf+glb",),
                                                                  native_asset_features=frozenset({"mdl_material"})))
    handle = asset.handle('reference', 'render')
    assert handle.file('urdf+glb') == preferred
    item, = handle.provenance.selection.fallbacks
    assert item.category == 'native' and not item.counted
    assert handle.provenance.considered[0]['fallback_items'] == []
    handle.file('ir-json')
    assert handle.source_path == portable  # A material the exporter cannot see is still lost on conversion.


def test_explicit_variant_without_ranked_list_prepares_render_ir(tmp_path):
    canonical = urdf(tmp_path, "canonical", colors=("0 0 1 1",))
    explicit = urdf(tmp_path, "explicit", colors=("0 1 0 1",))
    source = Asset.load({"*": canonical, "reference-camera.flat": explicit})
    plain = source.handle("reference-camera", "render", variant="points")
    selected = source.handle("reference-camera", "render", variant="flat")
    plain.prepare()
    selected.prepare()
    assert plain.ir.links[0].visuals[0].material.base_color == (0., 0., 1., 1.)
    assert selected.ir.links[0].visuals[0].material.base_color == (0., 1., 0., 1.)
    report = selected.provenance.to_metadata()
    assert report["consumer"] == "reference-camera.flat" and report["path"] == str(explicit)


def test_ranked_asset_accepts_equivalent_material_mapping(tmp_path):
    pytest.importorskip("unienv_sim_mujoco.spec")
    from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, VisualGeom

    def card(name, material):
        ir = AssetIR(name, 'base', (Link('base', visuals=(VisualGeom('face', Box((1., 1., 1.)), material=material),)),))
        return Asset(ir).export('ir-json', tmp_path / name).path

    rich = card('rich', PBRMaterial(roughness=.23))
    simple = card('simple', PBRMaterial())
    asset = Asset.load(Alternatives(Alternative(2, rich, 'rich'), Alternative(1, simple, 'simple'), fallback='strict'))
    handle = asset.handle('mujoco', 'render', variant='gl')
    handle.prepare()
    assert handle.provenance.selection.option.name == 'rich'
    assert {row['category'] for row in handle.provenance.considered[0]['fallback_items']} == {'mapped'}
    assert {item['category'] for row in handle.material_report.values() for item in row['fallback_items']} == {'mapped'}
