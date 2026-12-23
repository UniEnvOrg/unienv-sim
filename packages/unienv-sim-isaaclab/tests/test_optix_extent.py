"""Newton OptiX world-cell precision, swaps and out-of-cell diagnostics."""
import warnings

import numpy as np
import pytest


@pytest.mark.parametrize("value", [True, 0, -.1, float("nan"), float("inf")])
def test_invalid_extent(value):
    from unienv_sim.plugins import get_backend
    from unienv_sim.world.native_options import resolve

    backend = "isaaclab-newton"
    with pytest.raises(ValueError, match="extent"):
        resolve(get_backend(backend), "render", {backend: {"optix": {"extent": value}}}, variant="optix")


def _box(name, size):
    from unienv_sim import Asset, ObjectSpec
    from unienv_sim.assets.ir import (
        AssetIR,
        Box,
        CollisionGeom,
        Inertial,
        Link,
        VisualGeom,
    )

    shape = Box((size, size, size))
    link = Link("box", Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)),
                visuals=(VisualGeom("face", shape),), collisions=(CollisionGeom("solid", shape),))
    return ObjectSpec(name, Asset(AssetIR(name, "box", (link,))))


def _camera(variant):
    from unienv_sim import CameraSpec, Intrinsics, Pose

    return CameraSpec(variant, (64, 64), Intrinsics(60., 60., 32., 32.), pose=Pose((0., 0., -.31)),
                      outputs={"depth": f"isaaclab-newton.{variant}"})


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("split", [False, True])
def test_optix_park_swaps(isaac_backend, isaac_world, split):
    from unienv_sim import ObjectSlot, Pose, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize

    choices = [_box(f"box{i}", size) for i, size in enumerate((.05, .09, .13, .24))]
    slot = ObjectSlot("part", choices, p=[1., 0., 0., 0.], mode="park", allow_empty=True)
    scene = SceneSpec(.002, slots=[slot], cameras=[_camera("warp"), _camera("optix")])
    options = None if split else {"env_spacing": .12}
    w = initialize(isaac_world(scene, physics="reference" if split else isaac_backend, render=isaac_backend,
                               num_envs=4, options=options, debug=False))
    pipe = w.render_pipeline
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Newton OptiX hid")
        # First draw only sees the small choice. Include the big one's radius
        # when sizing the tree, even though it is initially parked in all rows.
        pipe.render(["optix"])
        if not split:
            assert w.native.backend_manager.backend.model.optix_shapes.extent >= .12 + .24 * np.sqrt(3.) - 1e-6
        for turn in range(5):
            ids = (np.arange(4) + turn) % 4 if turn != 4 else np.full(4, -1)
            w.write_state({"part": {"choice": ids, "root_pose": np.tile([0., 0., 0., 1., 0., 0., 0.], (4, 1))}})
            for distance in (.41, 1.15):
                for name in ("optix", "warp"):
                    pipe.set_camera_pose(name, Pose((0., 0., -distance)))
                result = pipe.render(["warp", "optix"])
                a, b = [host(result[v]["depth"]) for v in ("warp", "optix")]
                np.testing.assert_array_equal(np.isfinite(a).any((1, 2)), ids >= 0)
                np.testing.assert_array_equal(np.isfinite(a), np.isfinite(b))
                np.testing.assert_allclose(a, b, atol=1e-5)
        if split:
            w.close()
            return
        # A *live* choice really leaving the cell must still be reported,
        # even if it is back in the cell by the time we read the flag.
        for x in (2., 0.):
            w.write_state({"part": {"choice": np.zeros(4, dtype=int),
                                     "root_pose": np.tile([x, 0., 0., 1., 0., 0., 0.], (4, 1))}})
            pipe.render(["optix"])
        with pytest.warns(RuntimeWarning, match="extent"):
            w.reset()
        w.close()


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("extent, debug", [(None, False), (None, True), (4., False)])
def test_optix_departure(isaac_backend, isaac_world, extent, debug):
    from unienv_sim import Pose, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.scene.spec import RenderSpec

    render = RenderSpec(backends={isaac_backend: {"optix": {"extent": extent}}}) if extent else RenderSpec()
    scene = SceneSpec(.002, objects=[_box("part", .05)], cameras=[_camera("optix")], render=render)
    w = initialize(isaac_world(scene, physics=isaac_backend, num_envs=1, debug=debug))
    pipe = w.render_pipeline

    def visible():
        return bool(np.isfinite(host(pipe.render(["optix"])["optix"]["depth"])).any())

    assert visible()
    w.write_state({"part": {"root_pose": np.array([[2., 0., 0., 1., 0., 0., 0.]])}})
    pipe.set_camera_pose("optix", Pose((2., 0., -.31)))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert visible() == bool(extent)
        escaped = [v for v in caught if "extent" in str(v.message)]
        assert len(escaped) == int(debug)
        w.close()
        assert len([v for v in caught if "extent" in str(v.message)]) == int(not extent)
