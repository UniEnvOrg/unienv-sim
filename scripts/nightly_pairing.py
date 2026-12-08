"""Check stepped rigid geometry and, where supported, cloth in a split renderer."""
import argparse
import json
from pathlib import Path


def check_cloth(make, renderer, rows):
    """Project a deformable surface after stepping and masked vertex motion."""
    import numpy as np
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, Pose, SceneSpec
    from unienv_sim.conformance.render_probes import check_cloth_pixel, offset_cloth
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.state import fields as f

    sheet = DeformableSpec("sheet", "cloth", ClothGrid((.35, .35), (4, 4)), pose=Pose((0, 0, 1.)))
    k = Intrinsics(60, 60, 32, 30)
    cam = CameraSpec("cloth_camera", (88, 60), k, outputs=dict.fromkeys(("depth", "seg_visual"), renderer))
    world = make(SceneSpec(.01, deformables=[sheet], cameras=[cam]))
    try:
        initialize(world)
        for _ in range(round(.08 / world.world_timestep)):
            world.step()
        mask = np.arange(rows) == rows - 1
        poses = host(world.state(mask=mask)["sheet"][f.VERTEX_POS]).copy()
        assert 0.85 < poses[..., 2].mean() < .99, "cloth physics did not move the surface"
        offset_cloth(world, "sheet", mask, .5)
        expected = host(world.state(mask=mask)["sheet"][f.VERTEX_POS]).mean(axis=(0, 1))
        px = round(k.cx + k.fx * expected[0] / expected[2])
        pipe = world.render_pipeline
        frame = pipe.render([cam.name], mask=mask)[cam.name]
        ids = host(frame["seg_visual"])
        assert ids.shape[0] == 1
        depth = check_cloth_pixel(pipe, cam.name, frame, "sheet", row=0, pixel=(px, 30),
                                  depth=expected[2], atol=.01, background=(32, 30))
        if rows == 2:
            untouched = pipe.render([cam.name], mask=~mask)[cam.name]
            assert host(untouched["seg_visual"])[0, 30, 32] != 0, "masked write moved the other cloth"
        return {"status": "passed", "expected_depth_m": float(expected[2]), "depth_m": depth, "pixel": [px, 30]}
    finally:
        world.close()


def main():
    import numpy as np
    from unienv_sim import HostConfig, ObjectSpec, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.conformance.render_probes import check_box_projection
    from unienv_sim.plugins import get_backend

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("physics")
    parser.add_argument("renderer")
    parser.add_argument("--renderer-python", required=True)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    output = {"physics": args.physics, "renderer": args.renderer, "status": "failed"}
    world = None
    try:
        backend, variant = args.renderer.split(".", 1)
        role = get_backend(backend).render
        caps = role.capabilities.variants.get(variant, role.capabilities)
        if variant not in role.capabilities.renderers or "depth" not in caps.outputs:
            raise ValueError(f"{args.renderer} does not expose metric depth")
        kind = "seg_link" if "seg_link" in caps.outputs else None
        scene = projection_scene(args.renderer, ("depth", kind) if kind else ("depth",))
        marker = scene.objects[0]
        # One rigid collision link; gravity alone produces the motion. Keep
        # its orientation fixed and leave the projection fixture unobstructed.
        scene.objects = [ObjectSpec("marker", asset("box.urdf"), pose=marker.pose), *scene.objects[1:]]
        rows = 2 if caps.batched else 1

        def make(scene):
            return make_world(scene, physics=args.physics, render=backend, num_envs=rows,
                              render_host=HostConfig(interpreter=args.renderer_python, startup_timeout=450, call_timeout=300))

        world = make(scene)
        initialize(world)
        mask = np.arange(rows) == rows - 1
        if rows == 2:
            p = marker.pose
            world.write_state({"marker": {"root_pose": [[p.position[0], p.position[1] + .045,
                                                         p.position[2], *p.quat]]}}, mask=mask)

        def compare():
            camera = scene.cameras[0]
            x, y, z = host(world.body_poses("marker"))[rows - 1, 0, :3]
            dx, dy, dz = np.array((x, y, z)) - camera.pose.position
            pipe = world.render_pipeline
            frame = {key: host(value) for key, value in pipe.render(["camera"], mask=mask)["camera"].items()}
            labels = pipe.segmentation_labels("camera", "link") if kind else {}
            evidence = check_box_projection(camera, frame, labels, "marker", (dy, -dx, dz),
                                            bounds_atol=2., depth_atol=.001)
            metadata = pipe.output_metadata("camera", "depth")
            return {**evidence, **{k: metadata[k] for k in ("render_api", "render_device", "render_gpu") if k in metadata}}

        before = compare()
        for _ in range(round(.15 / world.world_timestep)):
            world.step()
        after = compare()
        assert before["expected_depth_m"] - after["expected_depth_m"] > .04, "physics did not move the tested link"
        assert before["pixel"] != after["pixel"], "projection did not move"
        world.close()
        world = None
        if "cloth" not in get_backend(args.physics).physics.capabilities.deformables:
            cloth = {"status": "not_applicable", "reason": f"{args.physics} does not simulate cloth"}
        else:
            missing = [key for key in ("depth", "seg_visual") if not caps.draws_deformable("cloth", key, split=True)]
            if missing:
                reason = (f"{args.renderer} does not support cloth surfaces on split routes"
                          if caps.deformable_surfaces and not caps.split_deformable_surfaces else
                          f"{args.renderer} does not support split cloth {', '.join(missing)}")
                cloth = {"status": "not_applicable", "reason": reason}
            else:
                cloth = check_cloth(make, args.renderer, rows)
        output.update(status="passed", before=before, after=after, masked=rows == 2, deformable=cloth)
    except Exception as exc:
        output["reason"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        try:
            if world is not None:
                world.close()
        finally:
            args.report.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
