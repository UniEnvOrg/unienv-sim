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
