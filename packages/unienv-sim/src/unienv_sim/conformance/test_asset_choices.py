"""Ranked sources must select before a build and survive native role loading."""
from unienv_sim import (Alternative, Alternatives, Asset, CameraSpec, Intrinsics,
                        ObjectSpec, Pose, SceneSpec, make_world)

from .scenes import initialize


def test_ranked_sources_reach_physics_and_renderer(sim_backend, physics, tmp_path, record_property):
    high, low = (tmp_path / name for name in ("authored.urdf", "portable.urdf"))
    document = '''<robot name="block"><link name="base">
      <inertial><mass value="1"/><inertia ixx=".00666667" iyy=".00666667" izz=".00666667" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision name="solid"><geometry><box size=".2 .2 .2"/></geometry></collision>
      <visual name="paint"><geometry><box size=".2 .2 .2"/></geometry><material name="blue">
        <color rgba="0 0 1 1"/>{texture}</material></visual>
    </link></robot>'''
    high.write_text(document.format(texture='<texture filename="unavailable.png"/>'))
    low.write_text(document.format(texture=''))
    asset = Asset.load(Alternatives(Alternative(10, high, "authored"), Alternative(0, low, "portable")))
    camera = CameraSpec("camera", (20, 20), Intrinsics(20, 20, 10, 10), outputs={"rgb": "reference-camera.flat"})
    # A movable object exercises the selected physics representation and also
    # keeps this fixture valid on functional solvers that need a nonempty qvel.
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("block", asset, pose=Pose((0., 0., 1.)))],
                                 cameras=[camera]), physics=sim_backend, render="reference-camera")
    try:
        initialize(world)
        report = world.asset_report()
        physics_choice = report[f"{sim_backend}:physics"]["block"].to_metadata()
        render = report['reference-camera.flat']['block'].to_metadata()
        assert physics_choice['option'] == 'authored' and not physics_choice['fallback_items']
        assert render['option'] == 'portable' and {f['feature'] for f in render['considered'][0]['fallback_items']} == {'asset.texture'}
        assert world.render_pipeline.render(['camera'])['camera']['rgb'].shape == (1, 20, 20, 3)
        assert world.render_pipeline.output_metadata('camera', 'rgb')['asset_sources']['block'] == render
        record_property('source_selections', [physics_choice, render])
    finally:
        world.close()


def test_ranked_material_reaches_the_render_role(sim_backend, tmp_path, record_property):
    import numpy as np
    import pytest
    from unienv_sim.assets import AssetOverrides, GeomOverride, PBRMaterial
    from unienv_sim.plugins import get_backend

    from .scenes import host

    spec = get_backend(sim_backend)
    if spec.render is None:
        pytest.skip("No renderer")
    base = spec.render.capabilities
    variants = {v: base.variants.get(v, base) for v in base.renderers}
    variants = {v: c for v, c in variants.items() if "rgb" in c.outputs and "base_color" in c.material_channels}
    if not variants:
        pytest.skip("No declared base-color renderer variant")
    path = tmp_path / "material.urdf"
    path.write_text('''<robot name="card"><link name="base">
       <visual name="panel"><geometry><box size=".5 .5 .12"/></geometry></visual>
       <collision><geometry><box size=".5 .5 .12"/></geometry></collision>
    </link></robot>''')
    high = PBRMaterial(base_color=(.8, .1, .1, 1.), metallic=.5)
    low = PBRMaterial(base_color=(.1, .1, .8, 1.))
    overrides = AssetOverrides(geoms={"base/panel": GeomOverride(material=Alternatives(
        Alternative(10, high, "metallic"), Alternative(0, low, "color")))})
    names = tuple(variants)
    scene = SceneSpec(.02, objects=[ObjectSpec("card", path, overrides=overrides, fixed=True, pose=Pose((0., 0., 1.5)))],
                      cameras=[CameraSpec(v, (32, 32), Intrinsics(25, 25, 16, 16), outputs={"rgb": f"{sim_backend}.{v}"})
                               for v in names])
    world = make_world(scene, physics=sim_backend if spec.physics else "reference", render=sim_backend)
    try:
        initialize(world)
        pipe = world.render_pipeline
        frames = pipe.render(names)
        reports = {}
        for name, caps in variants.items():
            report = pipe.output_metadata(name, "rgb")["materials"]["card"]["base/panel"]
            expected = "metallic" if "metallic" in caps.material_channels else "color"
            assert report["option"] == expected and not report["fallback_items"]
            center = np.mean(host(frames[name]["rgb"])[0, 13:19, 13:19], axis=(0, 1))
            # Keep the photometric check insensitive to tonemapping/exposure.
            assert (center[0] > center[2]) if expected == "metallic" else (center[2] > center[0]), (name, center)
            reports[name] = report
        record_property("material_selections", reports)
    finally:
        world.close()
