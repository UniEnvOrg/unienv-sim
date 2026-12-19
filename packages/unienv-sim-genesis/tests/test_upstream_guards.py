"""Fail closed when a pinned adapter hook is missing instead of patching a new attribute."""

from types import SimpleNamespace as NS

import pytest

from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim_genesis import _upstream as native


@pytest.mark.parametrize("hook", [native.bind_nyx_pose, native.set_nyx_light_units, native.install_nyx_recon])
def test_nyx_native_hooks_are_not_created_when_missing(hook, monkeypatch):
    monkeypatch.setattr(native, "_require_nyx_layout", lambda: None)
    renderer = NS(_deformable_verts_backend=object(), _deformable_indices_backend=object())
    camera = NS(_shared_metadata=NS(renderer=renderer))
    with pytest.raises(RuntimeError, match="missing .*hook"):
        hook(camera)
    assert not hasattr(renderer, "_update_recon_slot")
    assert not hasattr(camera, "_convert_light_dict_to_asset")


@pytest.mark.parametrize("engine, plugin", [("1.5.1", "0.1.12"), ("1.6.0", "0.1.13")])
def test_renderer_version_pairs(engine, plugin, monkeypatch):
    versions = {"genesis-world": engine, "gs-nyx-plugin": plugin, "gs-nyx": "0.1.12", "gs-madrona": "0.0.10"}
    monkeypatch.setattr(native, "version", versions.__getitem__)
    native._require_nyx_layout.cache_clear()
    native._require_nyx_layout()
    native.require_madrona_layout()
    native._require_nyx_layout.cache_clear()
    versions["gs-nyx-plugin"] = "0.1.12" if plugin == "0.1.13" else "0.1.13"
    with pytest.raises(RuntimeError, match="require gs-nyx-plugin"):
        native.bind_nyx_pose(NS(_apply_camera_transform=lambda _: None))
    versions.update({"gs-nyx-plugin": plugin, "gs-nyx": "0.1.13", "gs-madrona": "0.0.11"})
    with pytest.raises(RuntimeError, match="gs-nyx 0.1.12"):
        native._require_nyx_layout()
    with pytest.raises(RuntimeError, match="gs-madrona 0.0.10"):
        native.require_madrona_layout()


def test_genesis_17_requires_pinned_madrona_and_has_no_nyx_plugin(monkeypatch):
    versions = {"genesis-world": "1.7.0", "gs-nyx-plugin": "0.1.13", "gs-nyx": "0.1.12", "gs-madrona": "0.0.10"}
    monkeypatch.setattr(native, "version", versions.__getitem__)
    native._require_nyx_layout.cache_clear()
    with pytest.raises(RuntimeError, match="no plugin for Genesis 1.7"):
        native._require_nyx_layout()
    native.require_madrona_layout()
    versions["gs-madrona"] = "0.0.11"
    with pytest.raises(RuntimeError, match="gs-madrona 0.0.10"):
        native.require_madrona_layout()


@pytest.mark.parametrize("engine", ["1.5.1", "1.6.0", "1.7.0"])
def test_collision_pair_table_uses_global_geom_indices(engine, monkeypatch):
    import numpy as np

    monkeypatch.setattr(native, "version", lambda _: engine)
    pairs = np.array([[0, 2], [1, 3]], dtype=np.int32)
    inverse = np.full((4, 4), -1)
    inverse[0, 2] = inverse[2, 0] = 0
    inverse[1, 3] = inverse[3, 1] = 1
    collider = NS(geom_pair_idx=inverse)
    solver = NS(collider=collider, n_geoms=4)
    assert native.eligible_geom_pairs(solver) is None
    if engine == "1.5.1":
        collider._valid_collision_pairs = pairs
    else:
        collider._valid_geom_pairs = pairs
    assert native.eligible_geom_pairs(solver) == {(0, 2), (1, 3)}
    if engine != "1.5.1":
        inverse[3, 1] = 0  # correct count but wrong inverse for one orientation
        with pytest.raises(RuntimeError, match="collision filters disagree"):
            native.eligible_geom_pairs(solver)
    pairs[0, 1] = 4
    with pytest.raises(RuntimeError, match="invalid eligible collision geom indices"):
        native.eligible_geom_pairs(solver)


def test_collision_pair_table_excludes_same_link_and_fixed_pairs(world_factory):
    from dataclasses import replace

    from genesis_test_helpers import box_link
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetIR
    from unienv_sim.conformance.scenes import initialize

    box = box_link("base")
    second = replace(box.collisions[0], name="second", origin=Pose((.3, 0., 0.)))
    compound = replace(box, collisions=(*box.collisions, second))
    # Nothing touches. Both geoms on the free body can collide with each
    # fixed body, but not with each other, and the fixed bodies cannot collide.
    objects = [ObjectSpec(name, Asset(AssetIR(name, "base", (link,))), fixed=name != "free",
                          pose=Pose((float(i), 0., 0.)))
               for i, (name, link) in enumerate((("left", box), ("free", compound), ("right", box)))]
    w = initialize(world_factory(SceneSpec(.01, objects=objects)))
    moving = w._rigids["free"].native.geoms
    fixed = [w._rigids[name].native.geoms[0] for name in ("left", "right")]
    assert len(moving) == 2
    assert native.eligible_geom_pairs(w.native.rigid_solver) == {
        tuple(sorted((a.idx, b.idx))) for a in moving for b in fixed
    }


def test_nyx_fixed_slots_use_public_set_light_without_sdk_bridge():
    from unienv_sim import DistantLight, Lighting
    from unienv_sim_genesis._render.nyx import Nyx

    calls = []
    # There is no shared metadata or stale flag in this fixed-light path.
    camera = NS(set_light=lambda slot, light: calls.append((slot, light)))
    adapter = Nyx.__new__(Nyx)
    adapter.native = {"cam": camera}
    adapter._lighting = Lighting(dome=None, lights=(DistantLight("sun", illuminance=100.),))
    adapter._replace_dome = None
    rig = Lighting(dome=None, lights=(DistantLight("sun", illuminance=300.),))
    adapter.apply_lighting(None, rig)
    assert calls == [(0, adapter._nyx_lights(rig)[0])]
    assert adapter._replace_dome is None


def test_nyx_dome_bridge_refuses_wrong_renderer_or_dynamic_textures(monkeypatch):
    pytest.importorskip("genesis")
    pytest.importorskip("gs_nyx.nyx_py_renderer")
    monkeypatch.setattr(native, "_require_nyx_layout", lambda: None)
    mesh = object()
    textures = {}
    scene = NS(rigid_solver=NS(vgeoms=[NS(vmesh=mesh)], render_context=NS(dynamic_textures=textures)))
    camera = NS(_shared_metadata=NS(renderer=NS(_renderer=object()),
                                      scene_exporter=NS(_entity_uuid_pairs=[], scene_asset=object())))
    with pytest.raises(GraphicsUnavailable, match="unexpected SDK renderer type"):
        native.bind_nyx_dome_replacement(camera, scene)
    textures[mesh] = object()
    with pytest.raises(GraphicsUnavailable, match="dynamic textures"):
        native.bind_nyx_dome_replacement(camera, scene)


def test_madrona_rebuild_refuses_missing_retriever():
    pytest.importorskip("genesis")
    with pytest.raises(RuntimeError, match="missing geometry retriever"):
        native.bind_batch_geometry_reset(NS())
