#!/usr/bin/env python3
"""Small CPU-only core performance probes. Run each case in a fresh process.

Measure peak RSS with /usr/bin/time -v and pin to a consistent CPU set. Place
this checkout on PYTHONPATH with its plugin metadata (or install its editables).
FR3 cases use the default local MuJoCo Menagerie cache; no downloads are started.
"""

import argparse
import gc
import statistics
import sys
import tempfile
import time
from dataclasses import replace


def measure(name, f, loops, blocks=5):
    for _ in range(2):
        f()
    gc.collect()
    numbers = []
    for _ in range(blocks):
        t = time.perf_counter()
        for _ in range(loops):
            f()
        numbers.append(1000 * (time.perf_counter() - t) / loops)
    print(
        f"{name}: {statistics.median(numbers):.6f} ms ({min(numbers):.6f}–{max(numbers):.6f})",
        flush=True,
    )


def cold(args):
    kind = args.case

    ts = time.perf_counter()
    import unienv_sim as sim

    if kind != "cold":
        from unienv_sim.plugins import backends

        assert sim.SceneSpec and sim.Asset and backends()
    assert sim.__version__
    print(
        f"{kind}: {(time.perf_counter() - ts) * 1000:.3f} ms; loaded {sorted({'torch', 'jax', 'numpy'} & sys.modules.keys())}"
    )
    return


def metadata(_args):

    from unienv_sim import Asset, make_world
    from unienv_sim.conformance.scenes import arm_scene, initialize
    from unienv_sim.assets._cache_store import cache_home

    from importlib.resources import files

    from unienv_sim.plugins import backends

    src = files("unienv_sim.conformance").joinpath("fixtures", "arm.xml")
    fr3 = cache_home() / "corpus/mujoco_menagerie/franka_fr3/fr3.xml"
    s = arm_scene()

    def freeze():
        w = make_world(s, physics="mujoco", num_envs=64)
        w.freeze_scene()
        w.close()

    measure("backends", backends, 20)
    measure("compose+freeze / 64", freeze, 12)
    measure("Asset.load arm", lambda: Asset.load(src), 12)
    measure("Asset.load FR3", lambda: Asset.load(fr3), 8)
    for n in (1, 1024):
        w = initialize(make_world(s, physics="mujoco", num_envs=n))

        def reload(w=w):
            w.reload()
            w.reload_stage2()
            w.after_reload()

        measure(f"reload / {n}", reload, 3)
        measure(
            f"record_state_space after step / {n}",
            lambda w=w: (w.step(), w.record_state_space()),
            12,
        )
        measure(f"cached state / {n}", w.state, 1000)
        w.close()


def camera(args):
    kind = args.case

    import numpy as np
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import initialize

    from unienv_sim.conformance.helpers import projection_scene

    scene = projection_scene("reference-camera.flat", ("rgb",))
    scene.cameras = [replace(scene.cameras[0], name="a", resolution=(640, 480))]
    w = initialize(
        make_world(scene, physics="reference", render="reference-camera", num_envs=64)
    )
    pipeline = w.render_pipeline
    img = np.full((64, 480, 640, 3), 25, np.uint8)
    one = np.arange(64) == 16
    # Isolate observation-cache cost; no renderer time in the measured block.
    pipeline._render = lambda requests, mask: (
        {"a": {"rgb": img if mask is None else img[16:17]}},
        {("a", "rgb"): np.arange(64) if mask is None else np.array([16])},
    )

    def flush(mask):
        pipeline.schedule("a", ("rgb",), mask)
        return pipeline.observation("a", ("rgb",))["rgb"]

    flush(None)
    prior = [None]

    def sparse():
        prior[0] = flush(one) if kind.endswith("retained") else flush(one).shape

    measure(kind, sparse, 6)
    w.close()


def record(args):
    kind = args.case
    physics = args.physics

    import numpy as np
    from unienv_sim import make_env, make_world
    from unienv_sim.conformance.scenes import arm_scene

    from unienv_sim.conformance.helpers import ReachTask
    from unienv_sim.nodes import ActuatorTargetNode, RecordingNode
    from unienv_sim.recording import Episode

    n = int(kind.split("-")[-1])

    for rec in (False, True):
        with tempfile.TemporaryDirectory() as out:
            w = make_world(arm_scene(), physics=physics, num_envs=n)
            nodes = [ActuatorTargetNode(w, "targets", "arm"), ReachTask(w, "reach")]
            if rec:
                node = RecordingNode(w, directory=out, task="perf")
                nodes.append(node)
            env = make_env(w, nodes)
            env.reset()
            u = w.backend.asarray(
                np.tile([0.17, 0.0], (n, 1)),
                dtype=env.action_space.dtype,
                device=w.device,
            )
            measure(
                f"{physics}/{n}/recording={rec}", lambda env=env, u=u: env.step(u), 12
            )
            t = time.perf_counter()
            env.close()
            print(
                f"{physics}/{n}/recording={rec} close {(time.perf_counter() - t) * 1000:.3f} ms",
                flush=True,
            )
            if rec:
                with Episode(node.episodes[0]) as ep:
                    print("episode steps", len(ep), flush=True)


def overlay(args):
    kind = args.case

    import numpy as np

    from unienv_sim import CameraSpec, Intrinsics
    from unienv_sim.viz import Viz
    from unienv_sim.viz.overlay import composite

    w, h = map(int, kind.split("-")[1:])
    camera = CameraSpec("a", (w, h), Intrinsics(w * 0.8, w * 0.8, w / 2, h / 2))
    viz = Viz(1, camera_debug=True)
    rng = np.random.default_rng(42)
    start = rng.uniform([-0.8, -0.35, 1.1], [0.25, 0.35, 2.3], (32, 3))
    viz.lines(
        np.stack((start, start + [0.46, 0.16, 0.1]), axis=1),
        width=0.03,
        color=(0.7, 0.2, 1, 0.7),
    )
    rgb = np.zeros((1, h, w, 3), dtype=np.uint8)
    depth = np.full((1, h, w), np.inf, np.float32)
    pose = np.array([[0, 0, 0, 1, 0, 0, 0]], np.float32)

    def draw():
        return composite(camera, pose, rgb, depth, viz.primitives(), np.arange(1))

    t = time.perf_counter()
    draw()
    print("first draw ms:", (time.perf_counter() - t) * 1000)
    measure(kind, draw, 6)


def viewer(args):
    kind = args.case
    physics = args.physics

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import arm_scene, initialize

    # Pass "reference" to measure opt-in instancing; default is individual handles.
    from unienv_sim.viz import Viewer

    w = initialize(make_world(arm_scene(), physics="reference", num_envs=64))
    with Viewer(
        w,
        max_envs=32,
        port=0,
        cameras=[],
        plot_reward=False,
        instanced=physics == "reference",
    ) as v:
        q = w.state()["arm"]["joint_pos"].copy()

        def update():
            q[:, 0] = 0.1 - q[:, 0]
            w.write_state({"arm": {"joint_pos": q}})
            v.update()

        print("instanced:", bool(v._links[0].instances))
        measure(kind, update, 15)
    w.close()


def ik(_args):

    import numpy as np
    from unienv_sim import Asset
    from unienv_sim.assets._cache_store import cache_home

    from unienv_sim.controllers import NumpyDampedLeastSquaresIK
    from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose

    ir = Asset.load(
        cache_home() / "corpus/mujoco_menagerie/franka_fr3/fr3.xml"
    ).ir
    names = [j.name for j in ir.movable_joints][:7]
    frame = next(f for f in ir.frames if f.name == "attachment_site")
    link = next(i for i, x in enumerate(ir.links) if x.name == frame.link)
    for n in (1, 64, 512):
        init = np.tile([0, -0.25, 0.1, -1.8, -0.15, 1.65, -0.78], (n, 1))
        actual = init + np.random.default_rng(21).uniform(-0.18, 0.18, init.shape)
        root = np.tile([0, 0, 0, 1, 0, 0, 0], (n, 1)).astype(float)
        target = compose_pose(
            body_poses_from_joints(ir, root, actual)[:, link],
            np.array((*frame.origin.position, *frame.origin.quat)),
        )[:, None]
        solver = NumpyDampedLeastSquaresIK()
        solver.setup(ir, ["attachment_site"], names)
        measure(
            f"FR3 IK / {n}",
            lambda solver=solver, target=target, init=init: solver.solve(target, init),
            5,
        )


def usd(args):
    kind = args.case

    from unienv_sim import Asset
    from unienv_sim.assets._cache_store import cache_home

    from unienv_sim.assets import get_exporter
    from unienv_sim.assets._cache import export_cached

    ir = Asset.load(
        cache_home() / "corpus/mujoco_menagerie/franka_fr3/fr3.xml"
    ).ir
    exporter = get_exporter("usd")

    def write():
        with tempfile.TemporaryDirectory() as d:
            res = export_cached(ir, exporter, None, False, cache_dir=d)
            return (
                res.path.suffix,
                sum(p.stat().st_size for p in res.files),
                res.path.stat().st_size,
            )

    print("format, total bytes, main bytes", write(), flush=True)
    measure(kind, write, 2, 3)


def remote_render(_args):

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import initialize

    from unienv_sim import HostConfig
    from unienv_sim.conformance.helpers import projection_scene

    scene = projection_scene("reference-camera.flat", ("rgb", "depth"))
    w = initialize(
        make_world(
            scene,
            physics="reference",
            render="reference-camera",
            num_envs=1,
            render_host=HostConfig(),
        )
    )
    try:
        measure(
            "hosted split RGB+depth / 1",
            lambda: w.render_pipeline.render(["camera"]),
            14,
        )
    finally:
        w.close()


CASES = {
    "cold": cold,
    "cold-discovery": cold,
    "metadata": metadata,
    "camera": camera,
    "camera-retained": camera,
    "record-1": record,
    "record-8": record,
    "record-64": record,
    "overlay-112-80": overlay,
    "overlay-320-240": overlay,
    "viewer": viewer,
    "ik": ik,
    "usd": usd,
    "remote-render": remote_render,
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("physics", choices=("mujoco", "reference"), default="mujoco", nargs="?",
                        help="physics for record cases; reference selects viewer instancing")
    args = parser.parse_args(argv)
    CASES[args.case](args)


if __name__ == "__main__":
    main()
