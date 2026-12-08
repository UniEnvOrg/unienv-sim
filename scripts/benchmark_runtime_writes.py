#!/usr/bin/env python3
"""Measure write paths that do more than a native setter, one case per process.

The command uses the running interpreter, not a backend-specific environment.
Use --output to retain each completed case, including an upstream refusal.
"""

import argparse
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSlot, ObjectSpec, Pose, Uniform, make_world
from unienv_sim.conformance.scenes import arm_scene, asset, contact_scene, initialize
from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins import backends, resolve_component
from unienv_sim.plugins.registry import register


def fence(world):
    if world.backend_name == "mjx":
        import jax

        jax.block_until_ready(world.world_state)
    elif str(world.device).startswith("cuda"):
        import torch

        torch.cuda.synchronize(world.device)


def measure(world, fn, count):
    fn()  # Exclude the first graph capture, JIT compile and renderer warm-up.
    fence(world)
    values = []
    for _ in range(count):
        t = perf_counter_ns()
        fn()
        fence(world)
        values.append((perf_counter_ns() - t) / 1e6)
    return round(median(values), 6)


def fixture(case):
    scene = replace(contact_scene(), robots=arm_scene().robots, cameras=[])
    if case in {"mass", "contact"}:
        key, dist = ("mass", Uniform(.08, .12)) if case == "mass" else ("friction", Uniform(.35, .65))
        scene.objects = [replace(obj, **{key: dist}, resample_on="reset") if obj.name == "box" else obj
                         for obj in scene.objects]
    elif case == "park":
        box = asset("box.urdf")
        scene = replace(scene, slots=[ObjectSlot("pool", [ObjectSpec("a", box), ObjectSpec("b", box)], mode="park")])
    elif case.startswith("light-"):
        route = case.removeprefix("light-")
        scene = replace(scene, cameras=[CameraSpec("cam", (32, 32), Intrinsics(25, 25, 16, 16),
                                                pose=Pose((0., 0., 1.)), outputs={"rgb": route})],
                        lighting=Lighting(lights=[DistantLight("key", illuminance=500., runtime_control=True)]))
    return scene


def run(args, result):
    if args.backend == "ovphysx" and args.backend not in backends():
        # Source checkouts may have an older editable package's entry points.
        from unienv_sim_isaaclab.spec import OVPHYSX

        register(OVPHYSX)
    scene = fixture(args.case)
    options = {"impl": args.impl} if args.impl else {}
    if args.case == "enabled":
        options["runtime_body_properties"] = True
    if args.backend == "ovphysx" and args.case == "contact":
        options["runtime_materials_on_cpu"] = True
    mask = np.arange(args.envs) % 2 == 0
    with closing(make_world(scene, physics=args.backend, num_envs=args.envs, options=options, device=args.device)) as world:
        initialize(world, seed=17)
        build_step = measure(world, world.step, args.samples)
        result["step_ms"] = build_step
        result["measurements_ms"] = timings = {}

        def time(name, fn, count=args.samples):
            timings[name] = measure(world, fn, count)
            print(f"{args.backend} {args.case} N={args.envs} {name}: {timings[name]:.6f} ms", flush=True)

        if args.case in {"baseline", "enabled", "mass", "contact", "park"}:
            time("reset_masked", lambda: world.reset(mask=mask))
            time("reset_all", world.reset)
        if args.case in {"mass", "contact"}:
            props = resolve_component(args.backend, "BodyProperties")(world, "bench_properties")
            field = "mass" if args.case == "mass" else "friction"
            level = .11 if args.case == "mass" else .51
            time("setter_masked", lambda: props.set("box", field, np.full((int(mask.sum()), 1), level), mask=mask))
            time("setter_all", lambda: props.set("box", field, np.full((args.envs, 1), level)))
        elif args.case == "checkpoint":
            packet = world.native_state()
            time("restore_all", lambda: world.write_native_state(packet))
            if not world.native_state_space.metadata.get("whole_batch", False):
                packet = world.native_state(mask)
                time("restore_masked", lambda: world.write_native_state(packet, mask=mask))
        elif args.case == "rebuild":
            time("reload_all", lambda: initialize(world), count=min(3, args.samples))
        elif args.case.startswith("light-"):
            pipe = world.render_pipeline
            pipe.render(["cam"])
            val = 500.

            def edit():
                nonlocal val
                val = 1300. - val
                pipe.set_light("key", illuminance=val)
                pipe.render(["cam"])

            time("capture_all", lambda: pipe.render(["cam"]))
            time("edit_and_capture_all", edit, count=min(3, args.samples))
        report = world.build_report()
        result["versions"] = report.get("upstream", {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend")
    parser.add_argument("case", help="baseline, enabled, mass, contact, park, checkpoint, rebuild or light-BACKEND.VARIANT")
    parser.add_argument("--envs", type=int, choices=(1, 64, 1024), required=True)
    parser.add_argument("--impl", choices=("jax", "warp"), help="MJX implementation")
    parser.add_argument("--device", default=None)
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = {"backend": args.backend, "case": args.case, "envs": args.envs, "impl": args.impl}
    try:
        run(args, result)
    except (UnsupportedError, NotImplementedError) as exc:
        result["refused"] = str(exc)
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n")
    print(text, flush=True)


if __name__ == "__main__":
    main()
