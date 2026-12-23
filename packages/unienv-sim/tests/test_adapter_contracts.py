"""Adapter APIs are exercised without importing any native simulator."""
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim.assets.exporters.primitives import collision_groups_exclude, usd_identifier
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.plugins import get_backend
from unienv_sim.plugins.parity import parity_rule_catalog
from unienv_sim.remote.documents import FileHandle
from unienv_sim.remote.services import service_endpoint, service_spec
from unienv_sim.scene.spec import Pose
from unienv_sim.state import fields as f
from unienv_sim.state.slots import (
    assign_active_choices,
    assign_choice_in_place,
    empty_slot_alias,
    merge_slot_alias,
    slot_choice_out_of_range,
)


def test_slot_choice_and_alias_helpers_keep_packed_row_order():
    first = np.array([True, False, True])
    second = np.array([False, False, True])
    choice = np.zeros(3, dtype=int)
    with pytest.raises(ValueError, match="active conflict"):
        assign_active_choices(choice.copy(), ((0, first), (1, second)), assign=assign_choice_in_place,
                              explicit_rows=np.zeros(3, dtype=bool), conflict_message="active conflict")
    chosen = assign_active_choices(choice, [(1, second)],
                                   assign=lambda current, mask, i: np.where(mask, i, current))
    np.testing.assert_array_equal(chosen, [0, 0, 1])
    np.testing.assert_array_equal(slot_choice_out_of_range(np.array([-1, 0, 2]), 2), [True, False, True])
    space = {f.SLOT_CHOICE: SimpleNamespace(shape=(3,)), f.ROOT_TWIST: SimpleNamespace(shape=(3, 2))}
    fields = {f.ROOT_TWIST: np.arange(6).reshape(3, 2)}
    for where in (None, np.where):
        alias = empty_slot_alias(space, np.zeros)
        merge_slot_alias(alias, fields, second, where=where)
        assert set(alias) == {f.ROOT_TWIST}
        np.testing.assert_array_equal(alias[f.ROOT_TWIST], [[0, 0], [0, 0], [4, 5]])


def test_asset_primitive_helpers_preserve_pose_and_names():
    import math

    half = math.sqrt(.5)
    pose = compose_pose(Pose((1, 0, 0), (half, 0, 0, half)), Pose((1, 0, 0)))
    np.testing.assert_allclose(pose.position, (1, 1, 0))
    assert usd_identifier("link/mesh-2.3") == "link_mesh_2_3"
    assert collision_groups_exclude({("a", "b")}, {"b"}, {"a"})


@pytest.mark.parametrize("selection, supplied, native", [(None, True, True), ({"native": True}, True, True),
                                                         ({"native": False}, True, False), (None, False, False)])
def test_host_asset_metadata_reports_verbatim_files(selection, supplied, native, tmp_path):
    source = tmp_path / 'source.usd'
    path = source if native else tmp_path / 'converted.usd'
    path.write_text('')
    doc = dict(ir='test', role='physics', target='usd', selection=selection, source_key='*' if supplied else None,
               source_path=str(source) if supplied else None, joint_map={}, body_map={}, overrides={}, files={'usd': str(path)})
    handle = FileHandle(doc, lambda _: None)
    assert handle.file('usd') == path
    assert handle.supplied == supplied
    assert handle.native == native


def test_rule_catalog_discovers_lightweight_adapter_tables():
    names = ['blender', 'mjwarp', 'genesis', 'isaaclab-newton']
    for name in names:
        try:
            get_backend(name)
        except ValueError:
            pytest.skip(f'{name} spec not installed')
    core = parity_rule_catalog()
    assert core is parity_rule_catalog()
    plugin = parity_rule_catalog(*names)
    assert set(core) < set(plugin)
    assert plugin['output.mjwarp.splat.dc'].category == 'approximated'
    assert plugin['lighting.blender.spot'].category == 'approximated'
    assert plugin['physics.genesis.restitution'].category == 'approximated'
    with pytest.raises(TypeError):
        plugin['new'] = None


def test_service_resolution_uses_simulator_contract_and_planner_declaration():
    from unienv_sim.remote.endpoint import Endpoint

    assert service_endpoint(service_spec('reference')) is Endpoint
    planning = service_spec('curobo')
    assert planning.hosting.extras is None
    assert service_endpoint(planning).__name__ == 'PlanningEndpoint'


@pytest.mark.parametrize("semantic", [False, True])
@pytest.mark.parametrize("rows", [0, 3])
def test_slot_spaces_declare_packed_choice_and_active_flag(semantic, rows):
    from unienv_interface.backends import NumpyComputeBackend as backend
    from unienv_sim.state.spaces import slot_active_space, slot_choice_space

    choices = slot_choice_space(iter(["first", "second"]), rows, backend=backend, semantic=semantic)
    active = slot_active_space(rows, backend=backend, semantic=semantic)
    assert choices.shape == active.shape == (rows,)
    assert choices.dtype == backend.int32
    assert choices.metadata["choices"] == ("first", "second")
    assert choices.metadata.get("kind") == ("slot_choice" if semantic else "proprio")
    assert (active.metadata or {}).get("kind") == ("active" if semantic else None)
    if rows:
        np.testing.assert_array_equal(choices.low, np.zeros(rows))
        np.testing.assert_array_equal(choices.high, np.ones(rows))


def test_local_and_host_asset_handles_share_the_adapter_contract(tmp_path):
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, Link
    from unienv_sim.assets.handles import AdapterAssetHandle

    ir = AssetIR("demo", "root", (Link("root"),))
    local = Asset(ir).handle("reference", "physics")
    path = tmp_path / "asset.usd"
    path.touch()
    payload = dict(ir="canonical", role="physics", target="usd", source_key="*", source_path=str(path),
                   selection={"native": True}, consistency_passed=True, joint_map={}, body_map={},
                   overrides={}, files={"usd": str(path)})
    hosted = FileHandle(payload, lambda _: ir)
    for handle in (local, hosted):
        assert isinstance(handle, AdapterAssetHandle)
        assert handle.ir == ir and handle.role == "physics" and callable(handle.file)
    assert not (local.supplied or local.native or local.has_selection or local.consistency_passed)
    assert local.selected_target is None
    assert hosted.supplied and hosted.native and hosted.has_selection and hosted.consistency_passed
    assert hosted.file(hosted.selected_target) == path
    with pytest.raises(ValueError, match="was not declared"):
        hosted.file("mjcf")


@pytest.mark.parametrize("kind", ["numpy", "jax", "pytorch"])
def test_slot_rows_reject_noninteger_choices_without_coercion(kind):
    from unienv_interface.backends.serialization import deserialize_backend
    from unienv_sim.state.slots import validate_slot_rows

    if kind != "numpy":
        pytest.importorskip("torch" if kind == "pytorch" else "jax")
    backend = deserialize_backend(kind)
    for values in ([0., 1.], [False, True], [0 + 0j, 1 + 0j]):
        with pytest.raises(ValueError, match="choice must use an integer dtype"):
            validate_slot_rows(backend.asarray(values), (2,), backend=backend, name="s")
    for values, activity in (([0], False), ([True], True), ([[True], [False]], True)):
        with pytest.raises(ValueError, match="shape must match selected rows"):
            validate_slot_rows(backend.asarray(values), (2,), backend=backend, name="s", activity=activity)
    with pytest.raises(ValueError, match="activity must be boolean"):
        validate_slot_rows(backend.asarray([0, 1]), (2,), backend=backend, name="s", activity=True)
    for values, activity in (([0, 1], False), ([True, False], True)):
        validate_slot_rows(backend.asarray(values), (2,), backend=backend, name="s", activity=activity)


def test_bad_slot_mask_does_not_partially_change_mutable_choices():
    choice = np.array([1, 0, 1])
    with pytest.raises(ValueError, match="activity shape"):
        assign_active_choices(choice, ((0, np.ones(3, bool)), (1, np.ones(1, bool))), assign=assign_choice_in_place)
    np.testing.assert_array_equal(choice, [1, 0, 1])


def test_reference_slot_rejects_bad_packed_leaves_and_keeps_state():
    from unienv_sim import ObjectSlot, ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, initialize

    box = asset("box.urdf")
    slot = ObjectSlot("s", [ObjectSpec("a", box), ObjectSpec("b", box)], mode="reload")
    world = initialize(make_world(SceneSpec(.02, slots=[slot]), physics="reference", num_envs=2))
    try:
        original = world.state()["s"][f.SLOT_CHOICE]
        for choices, error in ((original.astype(float), "integer dtype"),
                               (original.astype(bool), "integer dtype"),
                               ([0], "shape"), ([0, 2], "Invalid choice")):
            with pytest.raises(ValueError, match=error):
                world.write_state({"s": {f.SLOT_CHOICE: choices}})
            np.testing.assert_array_equal(world.state()["s"][f.SLOT_CHOICE], original)
    finally:
        world.close()


def test_shared_slot_transfers_articulation_and_actuation_until_emptied():
    from unienv_sim import ObjectSlot, ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, initialize

    arm = asset("arm.xml")
    slot = ObjectSlot("s", [ObjectSpec("a", arm), ObjectSpec("b", arm)], mode="park", p=[1, 0], allow_empty=True)
    world = initialize(make_world(SceneSpec(.02, slots=[slot]), physics="reference", num_envs=2))
    try:
        initial = world.state()["s"]
        keys = (f.JOINT_POS, f.JOINT_VEL, f.ACTUATOR_TARGET_POS, f.ACTUATOR_TARGET_VEL, f.ACTUATOR_EFFORT)
        patch = {key: np.full_like(initial[key], i / 10) for i, key in enumerate(keys, 1)}
        world.write_state({"s": patch})
        world.write_state({"s": {f.SLOT_CHOICE: [-1]}}, mask=[True, False])
        world.write_state({"s": {f.SLOT_CHOICE: [1, 1]}})
        actual = world.state()["s"]
        for key in keys:
            np.testing.assert_array_equal(actual[key], [initial[key][0], patch[key][1]])
    finally:
        world.close()
