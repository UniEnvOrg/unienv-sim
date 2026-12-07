"""Uniform object scale: a projected silhouette, a drop, and inertia properties."""

import numpy as np
import pytest

from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
from unienv_sim.plugins import get_backend, resolve_component

from .scenes import asset, host, initialize


def test_uniform_object_scale_collision_and_mass(create_world, sim_backend, physics):
    if get_backend(sim_backend).purpose == "testing":
        pytest.skip("requires contact dynamics, not a testing backend")
    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[
        ObjectSpec("scaled", box, fixed=True, scale=(3., 3., 3.)),
        ObjectSpec("unit", box, fixed=True, pose=Pose((2., 0., 0.))),
        # Both probes miss an unscaled support. The scaled support reaches
        # x=.12, so it can catch a cube centered at x=.10.
        ObjectSpec("caught", box, pose=Pose((.1, 0., .72))),
        ObjectSpec("missed", box, pose=Pose((2.1, 0., .72))),
        ObjectSpec("density_preserved", box, scale=2., pose=Pose((4., 0., .72))),
        ObjectSpec("mass_replaced", box, scale=2., mass=3.5, pose=Pose((6., 0., .72))),
    ])
    world = create_world(scene, num_envs=2)
    try:
        initialize(world)
        if "BodyProperties" in physics.components:
            props = resolve_component(sim_backend, "BodyProperties")(world, "props")
            np.testing.assert_allclose(host(props.get("density_preserved", "mass")), 16., rtol=1e-6)
            np.testing.assert_allclose(host(props.get("mass_replaced", "mass")), 3.5, rtol=1e-6)
        for _ in range(round(.75 / world.world_timestep)):
            world.step()
        state = world.state()
        np.testing.assert_allclose(host(state["caught"]["root_pose"])[:, 2], .36, atol=.018)
        assert np.all(host(state["missed"]["root_pose"])[:, 2] < -.4)
        assert np.all(np.abs(host(state["caught"]["root_twist"])[:, 2]) < .07)
    finally:
        world.close()


def test_scaled_object_rendered_size(sim_backend, create_world):
    role = get_backend(sim_backend).render
    if not role or get_backend(sim_backend).purpose == "testing":
        pytest.skip("requires a simulator renderer")
    variants = [v for v in role.capabilities.renderers
                if "seg" in role.capabilities.variants.get(v, role.capabilities).outputs]
    if not variants:
        pytest.skip("silhouette probe needs a renderer with segmentation")
    k = Intrinsics(100., 100., 72., 64.)
    for variant in variants:
        camera = CameraSpec("camera", (144, 128), k, outputs={"seg": f"{sim_backend}.{variant}"})
        scene = SceneSpec(.02, cameras=[camera], objects=[ObjectSpec("block", asset("box.urdf"),
                           scale=2., fixed=True, pose=Pose((0., 0., 1.)))])
        world = create_world(scene)
        try:
            initialize(world)
            pipeline = world.render_pipeline
            labels = pipeline.segmentation_labels("camera")
            seg = host(pipeline.render(["camera"])["camera"]["seg"])[0]
            ids = [i for i, label in labels.items() if label in {"block", "block/box"}]
            yy, xx = np.nonzero(np.isin(seg, ids))
            front = 1. - .18  # optical-axis depth of the scaled front face
            assert len(xx), (sim_backend, variant, labels)
            np.testing.assert_allclose([np.ptp(xx) + 1, np.ptp(yy) + 1],
                                       [k.fx * .16 / front, k.fy * .28 / front], atol=2., err_msg=variant)
        finally:
            world.close()
