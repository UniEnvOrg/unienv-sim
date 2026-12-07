"""Loss eligibility does not depend on how an asset's source was specified."""
from dataclasses import replace

import pytest

from unienv_sim import Alternative, Alternatives, Asset, ObjectSpec, SceneSpec, SelectionError, make_world


@pytest.mark.parametrize("form", ["single", "map", "ranked", "pinned"])
def test_mujoco_refuses_authored_joint_velocity_limit(form, tmp_path):
    pytest.importorskip("unienv_sim_mujoco")
    source = tmp_path / "arm.urdf"
    source.write_text('''<robot name="arm"><link name="base"/><link name="tip">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision></link>
      <joint name="hinge" type="revolute"><parent link="base"/><child link="tip"/>
        <limit lower="-1" upper="1" effort="10" velocity="2"/></joint></robot>''')
    if form == "single":
        value = source
    elif form == "map":
        value = {"*": source, "mujoco:physics": source}
    else:
        value = {"*": source, "mujoco:physics": Alternatives(Alternative(1, source, "urdf"),
                    overrides={"mujoco:physics": "urdf"} if form == "pinned" else None)}
    asset = Asset.load(value)
    handle = asset.handle("mujoco", "physics")
    with pytest.raises(SelectionError) as error:
        handle.file("mjcf")
    assert any(item.rule_id == "asset.joint_velocity_limit.dropped" and item.subject_id == "hinge"
               and item.consumer == "mujoco:physics" and item.refusal.code == "unsupported" for item in error.value.items)
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("arm", asset, fixed=True)]), physics="mujoco")
    with pytest.raises(SelectionError):
        world.reload()
    report = world.build_report()
    assert report["status"] == "failed"
    assert any(item["rule_id"] == "asset.joint_velocity_limit.dropped" for item in report["fallbacks"])


def test_transport_declarations_do_not_waive_unknown_rules():
    from unienv_sim.assets._source_selection import loss_fallbacks
    from unienv_sim.assets.convert import LossEntry, LossReport

    loss = LossEntry("unregistered_actuator", "motor", "dropped")
    result, = loss_fallbacks(LossReport((loss,)), "physics", restored=lambda _: True)
    assert result.category == "refused" and result.refusal.code == "no_rule"


def test_genesis_transport_refuses_meaning_changing_contact():
    pytest.importorskip("unienv_sim_genesis")
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, ContactParams, Link

    collider = CollisionGeom("foot", Box((.1, .1, .1)), contact=ContactParams(friction=.4))
    good = Asset(AssetIR("box", "base", (Link("base", collisions=(collider,)),)))
    handle = good.handle("genesis", "physics")
    handle.file("urdf+glb")
    assert any(item.rule_id == "asset.contact_parameters.restored" and item.category == "exact"
               for item in handle.provenance.selection.fallbacks)
    collider = replace(collider, contact=replace(collider.contact, backends={"genesis": {"unknown": 1.}}))
    bad = Asset(AssetIR("box", "base", (Link("base", collisions=(collider,)),)))
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", bad)]), physics="genesis")
    try:
        with pytest.raises(SelectionError) as exc:
            world.reload()
        assert any(item.rule_id == "asset.contact_parameters.dropped" and item.category == "refused"
                   for item in exc.value.items)
    finally:
        world.close()
