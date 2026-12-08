"""Fail closed when a pinned adapter hook is missing instead of patching a new attribute."""

from types import SimpleNamespace as NS

import pytest

from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim_genesis import _upstream as native


@pytest.mark.parametrize("model", ["pbd", "fem"])
def test_canonical_nonrigid_layout_guard(model, monkeypatch):
    pytest.importorskip("genesis")
    monkeypatch.setattr(native, "version", lambda _: "1.5.0")
    solver = NS(entities=[], _n_particles=0, _n_edges=0, _n_inner_edges=0,
                _n_vertices=0, _n_elements=0, _n_surfaces=0)
    solvers = {"pbd_solver": solver, "fem_solver": solver}
    sim = NS(entities=[], **solvers)
    sim._entities = sim.entities
    solver._entities = []  # same values as .entities, but not its backing list
    with pytest.raises(RuntimeError, match="verified 1.5.0 FEM/PBD layout"):
        native.add_canonical_deformable(NS(sim=sim), None, None, None, model, None, None)
    assert not sim.entities and not solver.entities


@pytest.mark.parametrize("hook", [native.bind_nyx_pose, native.set_nyx_light_units, native.install_nyx_recon])
def test_nyx_native_hooks_are_not_created_when_missing(hook, monkeypatch):
    monkeypatch.setattr(native, "_require_nyx_layout", lambda: None)
    renderer = NS(_deformable_verts_backend=object(), _deformable_indices_backend=object())
    camera = NS(_shared_metadata=NS(renderer=renderer))
    with pytest.raises(RuntimeError, match="missing .*hook"):
        hook(camera)
    assert not hasattr(renderer, "_update_recon_slot")
    assert not hasattr(camera, "_convert_light_dict_to_asset")


def test_nyx_native_hook_version_guard(monkeypatch):
    native._require_nyx_layout.cache_clear()
    monkeypatch.setattr(native, "version", lambda _: "0.1.13")
    with pytest.raises(RuntimeError, match="require gs-nyx-plugin and gs-nyx 0.1.12"):
        native.bind_nyx_pose(NS(_apply_camera_transform=lambda _: None))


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
