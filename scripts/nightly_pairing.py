"""Measure the projection of a physically stepped rigid link through a split renderer."""
import argparse
import json
from pathlib import Path


def main():
    import numpy as np
    from unienv_sim import HostConfig, ObjectSpec, Pose, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize
    from unienv_sim.conformance.test_render import _projection_scene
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
        scene = _projection_scene(args.renderer, ("depth", kind) if kind else ("depth",))
        marker = scene.objects[0]
        # One rigid collision link; gravity alone produces the motion. Keep
        # its orientation fixed and leave the projection fixture unobstructed.
        scene.objects = [ObjectSpec("marker", asset("box.urdf"), pose=marker.pose), *scene.objects[1:]]
        rows = 2 if caps.batched else 1
        world = make_world(scene, physics=args.physics, render=backend, num_envs=rows,
                           render_host=HostConfig(interpreter=args.renderer_python, startup_timeout=450, call_timeout=300))
        initialize(world)
        mask = np.arange(rows) == rows - 1
        if rows == 2:
            p = marker.pose
            world.write_state({"marker": {"root_pose": [[p.position[0], p.position[1] + .045,
                                                         p.position[2], *p.quat]]}}, mask=mask)

        def compare():
            camera = scene.cameras[0]
            k = camera.intrinsics
            x, y, z = host(world.body_poses("marker"))[rows - 1, 0, :3]
            dx, dy, dz = np.array((x, y, z)) - camera.pose.position
            front = dz - .09  # camera and box have the same +90° Z rotation
            px, py = round(k.cx + k.fx * dy / front), round(k.cy - k.fy * dx / front)
            pipe = world.render_pipeline
            frame = pipe.render(["camera"], mask=mask)["camera"]
            depth = host(frame["depth"])
            assert depth.shape == (1, 80, 112), depth.shape
            observed = float(depth[0, py, px])
            np.testing.assert_allclose(observed, front, rtol=0., atol=.001)
            if kind:
                image = host(frame[kind])
                labels = pipe.segmentation_labels("camera", "link")
                label = image[0, py, px]
                assert labels[label] == "marker/box", (px, py, label)
                yy, xx = np.nonzero(image[0] == label)
                corners = [(k.cx + k.fx * (dy + sx) / (dz + sz),
                            k.cy + k.fy * (-dx + sy) / (dz + sz))
                           for sx in (-.04, .04) for sy in (-.07, .07) for sz in (-.09, .09)]
                np.testing.assert_allclose((xx.min(), yy.min()), np.min(corners, axis=0), atol=2.)
                np.testing.assert_allclose((xx.max(), yy.max()), np.max(corners, axis=0), atol=2.)
            metadata = pipe.output_metadata("camera", "depth")
            return {"expected_depth_m": float(front), "depth_m": observed, "pixel": [px, py],
                    **{k: metadata[k] for k in ("render_api", "render_device", "render_gpu") if k in metadata}}

        before = compare()
        for _ in range(round(.15 / world.world_timestep)):
            world.step()
        after = compare()
        assert before["expected_depth_m"] - after["expected_depth_m"] > .04, "physics did not move the tested link"
        assert before["pixel"] != after["pixel"], "projection did not move"
        output.update(status="passed", before=before, after=after, masked=rows == 2)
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
