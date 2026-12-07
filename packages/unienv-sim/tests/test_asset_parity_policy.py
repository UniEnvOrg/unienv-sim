"""Native, explicitly specified and ranked sources have distinct eligibility."""
import pytest

from unienv_sim import Alternative, Alternatives, Asset, ObjectSpec, SceneSpec, SelectionError, make_world
from unienv_sim.conformance.scenes import initialize


@pytest.mark.parametrize("form", ["single", "map", "ranked", "pinned"])
def test_mujoco_reports_or_refuses_authored_joint_velocity_limit(form, tmp_path):
    pytest.importorskip("unienv_sim_mujoco")
    source = tmp_path / "arm.urdf"
    source.write_text('''<robot name="arm"><link name="base"/><link name="tip">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision></link>
      <joint name="hinge" type="revolute"><parent link="base"/><child link="tip"/>
        <limit lower="-1" upper="1" effort="10" velocity="2"/></joint><transmission name="drive"/></robot>''')
    if form == "single":
        value = source
    elif form == "map":
        value = {"*": source, "mujoco:physics": source}
    else:
        value = {"*": source, "mujoco:physics": Alternatives(Alternative(1, source, "urdf"),
                    overrides={"mujoco:physics": "urdf"} if form == "pinned" else None)}
    asset = Asset.load(value)
    handle = asset.handle("mujoco", "physics")
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("arm", asset, fixed=True)]), physics="mujoco")
    try:
        if form in {"ranked", "pinned"}:
            with pytest.raises(SelectionError) as error:
                handle.file("mjcf")
            assert any(item.rule_id == "asset.joint_velocity_limit.dropped" and item.subject_id == "hinge"
                       and item.consumer == "mujoco:physics" and item.refusal.code == "unsupported"
                       and item.refusal.requested_category == "approximated" for item in error.value.items)
            with pytest.raises(SelectionError):
                initialize(world)
            category = "refused"
        else:
            initialize(world)
            category = "approximated"
        report = world.build_report()
        assert report["status"] == ("failed" if category == "refused" else "built")
        applied = {item["rule_id"]: item["category"] for item in report["fallbacks"]}
        assert applied["asset.joint_velocity_limit.dropped"] == category
        assert applied["asset.diagnostic.urdf_extension_ignored"] == category
    finally:
        world.close()


def test_transport_declarations_do_not_waive_unknown_rules():
    from unienv_sim.assets._source_selection import loss_fallbacks
    from unienv_sim.assets.convert import LossEntry, LossReport

    loss = LossEntry("unregistered_actuator", "motor", "dropped")
    result, = loss_fallbacks(LossReport((loss,)), "physics", restored=lambda _: True)
    assert result.category == "refused" and result.refusal.code == "no_rule"


@pytest.fixture
def concave_mesh(tmp_path):
    from trimesh import creation, util

    mesh = tmp_path / "concave.stl"
    parts = [creation.box(extents=(.1, .1, .1)).apply_translation((x, 0., 0.)) for x in [-.09, .09]]
    util.concatenate(parts).export(mesh)
    return mesh


@pytest.mark.parametrize("backend", ["mujoco", "mjwarp", "mjx"])
@pytest.mark.parametrize("form", ["single", "map", "ranked"])
def test_native_mjcf_bypasses_portable_reader_losses(backend, form, concave_mesh):
    pytest.importorskip(f"unienv_sim_{backend}")
    model = concave_mesh.with_suffix(".xml")
    model.write_text(f'''<mujoco model="loaded"><asset><mesh name="mesh" file="{concave_mesh.name}"/></asset>
      <worldbody><body name="base"><body name="tip"><joint name="slide" type="slide"/>
        <geom name="collider" type="mesh" mesh="mesh"/></body></body></worldbody>
      <keyframe><key name="bookmark" qpos=".1"/></keyframe></mujoco>''')
    key = f"{backend}:physics"
    source = (model if form == "single" else {"*": model, key: model if form == "map" else
              Alternatives(Alternative(1, model), fallback="strict")})
    asset = Asset.load(source)
    assert "keyframe" in asset.handle("reference", "physics").loss("ir-json").features()
    handle = asset.handle(backend, "physics")
    assert handle.file("mjcf") == handle.source_path == model
    assert handle.provenance.native and not handle.provenance.selection.fallbacks and not handle.loss("mjcf")
    if backend == "mujoco" and form == "single":
        from unienv_sim.assets import AssetOverrides

        patched = asset.with_overrides(AssetOverrides(scale=2.))
        assert patched.handle(backend, "physics").file("mjcf") != model
        world = make_world(SceneSpec(.02, objects=[ObjectSpec("loaded", asset, fixed=True)]), physics=backend)
        try:
            initialize(world)
            assert world.physics_assets["loaded"].provenance.native
        finally:
            world.close()


def test_explicit_concave_urdf_mesh_builds_and_reports_convex_hull(concave_mesh):
    pytest.importorskip("unienv_sim_mujoco")
    model = concave_mesh.with_suffix(".urdf")
    model.write_text(f'''<robot name="box"><link name="base">
      <collision name="hull"><geometry><mesh filename="{concave_mesh.name}"/></geometry></collision>
      </link></robot>''')
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", Asset.load(model), fixed=True)]), physics="mujoco")
    try:
        initialize(world)
        assert any((item["rule_id"], item["category"]) == ("asset.mesh_collision.approximated", "approximated")
                   for item in world.build_report()["fallbacks"])
    finally:
        world.close()


@pytest.mark.parametrize(('feature', 'action'), [
    ('body', 'dropped'), ('frame', 'dropped'), ('joint', 'dropped'), ('joint', 'approximated'),
    ('joint_type', 'approximated'), ('joint_coupling', 'dropped'), ('equality', 'dropped'),
    ('tendon', 'dropped'), ('loop_closure', 'dropped'), ('actuator', 'dropped'),
    ('tendon_actuator', 'dropped'), ('collision_filter', 'dropped'), ('joint_limits', 'dropped'),
])
def test_direct_source_still_refuses_structural_losses(feature, action):
    from unienv_sim.assets._source_selection import loss_fallbacks
    from unienv_sim.assets.convert import LossEntry, LossReport

    loss = LossEntry(feature, 'element', action)
    item, = loss_fallbacks(LossReport((loss,)), 'physics', ranked=False)
    assert loss.category == item.category == 'refused'
    assert item.refusal.code == 'unsupported' and item.refusal.requested_category is None


def test_direct_conversion_refuses_loss_of_nonlinear_equality(tmp_path):
    pytest.importorskip("mujoco")
    model = tmp_path / 'linked.xml'
    model.write_text("""<mujoco><worldbody><body name="base">
      <body name="first"><joint name="j1"/><geom type="sphere" size=".1"/></body>
      <body name="second"><joint name="j2"/><geom type="sphere" size=".1"/></body>
      </body></worldbody><equality><joint joint1="j1" joint2="j2" polycoef="0 1 0.1 0 0"/></equality></mujoco>""")
    asset = Asset.load(model)
    assert asset.handle('mujoco', 'physics').file('mjcf') == model
    with pytest.raises(SelectionError, match='nonlinear joint equality') as exc:
        asset.handle('reference', 'physics').file('ir-json')
    item, = exc.value.items
    assert (item.rule_id, item.category) == ('asset.joint_equality.dropped', 'refused')
