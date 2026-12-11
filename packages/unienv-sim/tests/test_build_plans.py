"""The actual host adapter and local composition consume equivalent inputs."""
import numpy as np
import pytest
from unienv_sim import ObjectSlot, ObjectSpec, make_world
from unienv_sim.conformance.helpers import projection_scene
from unienv_sim.conformance.scenes import asset
from unienv_sim.plugins import get_backend
from unienv_sim.remote.documents import (
    archive_assets,
    pack_lighting,
    pack_sample,
    pack_segmentation,
    scene_document,
)
from unienv_sim.remote.endpoint import WIRE_VERSION, Endpoint, MainThread


def test_local_and_hosted_fused_plans_match():
    from unienv_sim import __version__

    scene = projection_scene("reference.points", ("depth", "seg_link"))
    scene.slots = (ObjectSlot("slot", (ObjectSpec("one", asset("box.urdf")),), mode="reload"),)
    world = make_world(scene, physics="reference", num_envs=2, seed=1)
    spec = get_backend("reference")
    endpoint = Endpoint(spec, MainThread())
    try:
        world.reload()
        local_physics, local_render = world.physics_plan, world.render_plan
        lease, *_ = endpoint.dispatch("open", (WIRE_VERSION, __version__, sorted(local_physics.roles),
                                               scene_document(world.scene.snapshot()), 2, None, 1, {}, {}, ["points"]), {})
        archive = archive_assets(spec, world.physics_assets, world.visual_assets, local_physics.roles)
        endpoint.dispatch("build", (lease, pack_sample(world.sampler.sample("build")), archive,
                                    {name: sorted(pairs) for name, pairs in local_render.routes.items()},
                                    pack_lighting(local_render.lighting), pack_segmentation(local_render.segmentation)), {})
        hosted_physics, hosted_render = endpoint.obj.physics_plan, endpoint.obj.render_plan
        assert hosted_physics.backend_name == local_physics.backend_name
        assert hosted_physics.roles == local_physics.roles
        assert hosted_physics.slot_modes == local_physics.slot_modes == {"slot": "reload"}
        assert hosted_physics.capabilities == local_physics.capabilities
        assert list(hosted_physics.physics_assets) == list(local_physics.physics_assets)
        assert hosted_physics.split_slots == local_physics.split_slots
        assert tuple(endpoint.obj.slot_specs) == tuple(world.slot_specs) == ("slot",)
        mask = np.array([False, True])
        np.testing.assert_array_equal(endpoint.obj.env_ids(mask), [1])
        np.testing.assert_array_equal(endpoint.obj.sampled_scene(mask).values["slot"]["pose"],
                                      world.sampled_scene(mask).values["slot"]["pose"])
        assert hosted_render.routes == local_render.routes
        assert hosted_render.graphics_paths == local_render.graphics_paths
        assert hosted_render.requested_options == local_render.requested_options
        assert pack_lighting(hosted_render.lighting) == pack_lighting(local_render.lighting)
        assert pack_segmentation(hosted_render.segmentation) == pack_segmentation(local_render.segmentation)
        # The exact render plan is consumed, not a parallel set of mutable inputs.
        for attr, value in (("render_options", {}), ("segmentation", None), ("graphics_paths", {}),
                            ("roles", frozenset()), ("backend_name", "other")):
            with pytest.raises(AttributeError):
                setattr(endpoint.obj, attr, value)
        assert endpoint.obj.render_options is hosted_render.options
        assert endpoint.obj.segmentation is hosted_render.segmentation
        assert endpoint.obj.graphics_paths is hosted_render.graphics_paths
        assert endpoint.obj.lighting("points") is hosted_render.lighting["points"]
    finally:
        endpoint.close()
        world.close()


def test_reference_compile_pure_and_adopt_complete_scene_sample():
    from unienv_sim import ObjectSpec, SceneSpec
    from unienv_sim.scene.sample import SceneSample

    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"))]),
                       physics="reference", num_envs=2)
    try:
        world.freeze_scene()

        def pure(value):
            return value + 2

        compiled = world.compile_pure(pure)
        np.testing.assert_array_equal(compiled(np.array([1, 4])), [3, 6])
        poses = np.array([[0., 0., 1., 1., 0., 0., 0.], [2., 0., 1., 1., 0., 0., 0.]])
        world.adopt_scene_sample(SceneSample("build", np.arange(2), {"box": {"pose": poses}}))
        np.testing.assert_array_equal(world.sampled_scene([False, True]).values["box"]["pose"], poses[1:])
        world.adopt_scene_sample(SceneSample("build", np.arange(2), {}))
        assert world.sampled_scene().values == {}
    finally:
        world.close()


def test_constructing_world_preserves_adapter_declared_compute_backend():
    from unienv_interface.backends import NumpyComputeBackend
    from unienv_sim._reference.backend import ReferenceWorld
    from unienv_sim.scene.spec import SceneSpec

    class DeclaredBackend(NumpyComputeBackend):
        pass

    class Adapter(ReferenceWorld):
        backend = DeclaredBackend

    world = Adapter(SceneSpec(.02), num_envs=1)
    try:
        assert world.backend is DeclaredBackend
    finally:
        world.close()


def test_host_bundle_reuses_document_and_keeps_portable_codec(tmp_path, monkeypatch):
    import json

    from unienv_sim.assets.export_cache import export_cached
    from unienv_sim.assets.exporters.ir_json import HostIRJSONExporter, IRJSONExporter, read
    from unienv_sim.assets.ir import AssetIR, Link, PBRMaterial, Provenance, TriangleMesh, VisualGeom
    from unienv_sim.assets._resources import resolve

    texture = tmp_path / 'paint.png'
    texture.write_bytes(b'texture bytes')
    mesh = TriangleMesh(((0., -0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),),
                        (((0., 0., 1.),)*3,), (((0., 0.), (1., 0.), (0., 1.)),))
    visual = VisualGeom('shape', mesh, material=PBRMaterial('paint', base_color_texture=texture.name))
    ir = AssetIR('test', 'root', (Link('root', visuals=(visual,)),),
                 controllers={'z': {'value': 3}, 'a': {'value': 4}},
                 provenance=Provenance(str(tmp_path / 'asset.usda'), 'usd', 'source', 'usd', '1'))
    public = IRJSONExporter().export(ir, tmp_path / 'public').path

    to_dict, calls = AssetIR.to_dict, []

    def counted(self):
        calls.append(self)
        return to_dict(self)

    monkeypatch.setattr(AssetIR, 'to_dict', counted)
    exporter = HostIRJSONExporter()
    packed = export_cached(ir, exporter, None, False, tmp_path / 'cache').path
    assert calls == [ir]  # one IR walk for the key and the file together
    assert len(packed.read_bytes()) < len(public.read_bytes())
    assert json.loads(packed.read_bytes()) == json.loads(public.read_bytes())
    hosted = read(packed).ir
    assert list(hosted.controllers) == ['z', 'a']
    assert hosted.content_hash() == ir.content_hash()
    assert resolve(hosted, 'paint.png').read_bytes() == b'texture bytes'
    assert export_cached(ir, exporter, None, False, tmp_path / 'cache').path == packed
    texture.write_bytes(b'new texture bytes')
    changed = export_cached(ir, exporter, None, False, tmp_path / 'cache').path
    assert changed != packed and resolve(read(changed).ir, 'paint.png').read_bytes() == b'new texture bytes'
