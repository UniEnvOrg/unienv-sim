import os
import sys
from types import SimpleNamespace

import pytest
from unienv_sim_genesis import _madrona_cache as cache


def test_madrona_cache_separates_kernel_compile_targets(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    props = SimpleNamespace(major=12, minor=0, multi_processor_count=188)
    path = cache._cache_dir(props, "0.0.10", "13.0")
    assert path == tmp_path / "unienv_sim/genesis-madrona/0.0.10-cuda13.0/sm_120-188sms"
    assert cache._cache_dir(props, "0.0.11", "13.0") != path
    assert cache._cache_dir(props, "0.0.10", "13.1") != path
    assert cache._cache_dir(SimpleNamespace(**{**vars(props), "multi_processor_count": 170}), "0.0.10", "13.0") != path
    assert cache._cache_dir(SimpleNamespace(major=8, minor=6, multi_processor_count=68), "0.0.10", "13.0") != path


@pytest.mark.parametrize("old", [None, "/legacy"])
def test_madrona_cache_scopes_native_root_and_restores_it_on_error(tmp_path, monkeypatch, old):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    if old is None:
        monkeypatch.delenv(cache._CACHE_ENV, raising=False)
    else:
        monkeypatch.setenv(cache._CACHE_ENV, old)
    props = SimpleNamespace(major=8, minor=6, multi_processor_count=68)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        cuda=SimpleNamespace(get_device_properties=lambda device: props if device == "cuda:0" else None),
        version=SimpleNamespace(cuda="13.0")))
    monkeypatch.setitem(sys.modules, "gs_madrona", SimpleNamespace(renderer_gs=object()))
    monkeypatch.setattr(cache, "version", lambda _: "0.0.10")
    with pytest.raises(RuntimeError, match="native build"):
        with cache.madrona_kernel_cache("cuda:0"):
            path = cache._cache_dir(props, "0.0.10", "13.0")
            assert os.environ[cache._CACHE_ENV] == str(path)
            assert (path / "build.lock").is_file()
            raise RuntimeError("native build")
    assert os.environ.get(cache._CACHE_ENV) == old


def test_madrona_runtime_rebuild_scopes_cache_and_warns_once(tmp_path, monkeypatch):
    torch = pytest.importorskip('torch')
    pytest.importorskip('genesis')
    from genesis.vis import batch_renderer
    from unienv_sim import DistantLight
    from unienv_sim.plugins.capabilities import LightingCapabilities
    from unienv_sim.world._runtime_writes import RuntimeWriteWarning
    from unienv_sim.world.graphics import GraphicsUnavailable
    from unienv_sim_genesis._render.batch import Batch
    from unienv_sim_genesis._render.raster import Raster
    from unienv_sim_genesis.world import GenesisWorld

    props = SimpleNamespace(major=8, minor=6, multi_processor_count=68)
    monkeypatch.setattr(torch.cuda, 'get_device_properties', lambda device: props if device == 'cuda:0' else None)
    monkeypatch.setattr(torch.version, 'cuda', '13.0')
    monkeypatch.setitem(sys.modules, 'gs_madrona', SimpleNamespace(renderer_gs=object()))
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path))
    monkeypatch.setenv(cache._CACHE_ENV, '/legacy')
    monkeypatch.setattr(cache, 'version', lambda _: '0.0.10')
    built = []
    path = cache._cache_dir(props, '0.0.10', '13.0')

    def build(**kwargs):
        assert os.environ[cache._CACHE_ENV] == str(path)
        assert (path / 'build.lock').is_file()
        built.append(kwargs)

    class Retriever:
        def __init__(self, rigid_solver, seg_level):
            self.rigid_solver, self.seg_level = rigid_solver, seg_level

    monkeypatch.setattr(batch_renderer, "GenesisGeomRetriever", Retriever)
    renderer = SimpleNamespace(destroy=lambda: None, reset=lambda: None, build=build,
                               _geom_retriever=Retriever(object(), 'geom'))
    scene = SimpleNamespace(visualizer=SimpleNamespace(batch_renderer=renderer), build=build,
                            options=SimpleNamespace(coupler=None), rigid_solver=None)
    world = SimpleNamespace(_scene=scene, _cameras=SimpleNamespace(variants={'batch'}), device='cuda:0', batch_size=2,
                            graphics_paths={}, lighting=lambda _: plan)
    plan = SimpleNamespace(selection=SimpleNamespace(value=SimpleNamespace(
        lights=(DistantLight('key', runtime_control=True),), dome=None)), capabilities=LightingCapabilities())
    class CameraOwner:
        pass

    cameras = CameraOwner()
    cameras.world = world
    batch = Batch(cameras, scene, None)
    rig = SimpleNamespace(lights=())
    GenesisWorld._build_native_scene(world)
    with pytest.warns(RuntimeWriteWarning, match='96 MiB') as warnings:
        batch.finalize(scene)
    assert len(warnings) == 1
    for _ in range(10):
        before = renderer._geom_retriever
        batch.apply_lighting(scene, rig)
        assert renderer._geom_retriever is not before
        assert vars(renderer._geom_retriever) == vars(before)
        assert os.environ[cache._CACHE_ENV] == '/legacy'
    assert built == [{'n_envs': 2}] + [{}] * 10

    raster = Raster(cameras, scene, None)
    egl = {"render_api": "opengl-egl"}
    raster.register(egl)
    with pytest.raises(GraphicsUnavailable, match="EGL_BAD_CONTEXT"):
        batch.register({})
    raster.release()
    batch.register({})
    with pytest.raises(GraphicsUnavailable, match="EGL_BAD_CONTEXT"):
        raster.register(egl)
    batch.release()
    raster.register(egl)
    raster.release()
