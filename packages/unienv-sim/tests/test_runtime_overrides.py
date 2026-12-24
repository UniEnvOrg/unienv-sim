from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSlot, ObjectSpec, PhysicsCapabilities, SceneSpec, Uniform, make_world
from unienv_sim.assets import AssetIR, AssetOverrides, Link, LinkOverride, OverridePath
from unienv_sim._reference import spec
from unienv_sim.conformance.scenes import initialize


def test_capability_path_validation_and_unsupported_draw_fails_at_composition():
    assert str(OverridePath.LINK_MASS) == "link.mass"
    with pytest.raises(ValueError, match="joint.dampening"):
        PhysicsCapabilities(per_env_overrides=frozenset({"joint.dampening"}))
    asset = Asset(AssetIR("block", "block", (Link("block"),)),
                  overrides=AssetOverrides(links={"block": LinkOverride(mass=Uniform(1., 2.))}))
    scene = SceneSpec(.02, slots=[ObjectSlot("slot", [ObjectSpec("one", asset)])])
    with pytest.raises(ValueError, match="reference.*link.mass.*slot/one"):
        make_world(scene, physics="reference").freeze_scene()


@pytest.mark.parametrize("mode, declared, expected", [
    (None, (), None), ("native", ("park", "reload"), None), ("park", ("reload",), None),
    (None, ("reload",), "reload"), (None, ("park", "reload"), "park"),
    (None, ("native", "park", "reload"), "park"),
])
def test_slot_support_and_default_mode_resolution(mode, declared, expected, monkeypatch):
    caps = replace(spec.BACKEND.physics.capabilities, slot_modes=frozenset(declared))
    monkeypatch.setattr(spec, "BACKEND", replace(spec.BACKEND, physics=replace(spec.BACKEND.physics, capabilities=caps)))
    asset = Asset(AssetIR("block", "block", (Link("block"),)))
    slot = ObjectSlot("slot", [ObjectSpec("one", asset), ObjectSpec("two", asset)], mode=mode)
    scene = SceneSpec(.02, slots=[slot])
    if expected is None:
        with pytest.raises(ValueError, match="reference.*unsupported.*slot"):
            make_world(scene, physics="reference").freeze_scene()
        return
    world = initialize(make_world(scene, physics="reference", num_envs=8, seed=11))
    try:
        assert world.slot_modes == {"slot": expected}
        assert slot.mode is None
        assert len(np.unique(world.state()["slot"]["choice"])) == (1 if expected == "reload" else 2)
    finally:
        world.close()
