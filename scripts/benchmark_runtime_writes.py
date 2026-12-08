#!/usr/bin/env python3
"""Measure write paths that do more than a native setter, one case per process.

The command uses the running interpreter, not a backend-specific environment.
Use --output to retain each completed case, including an upstream refusal.
"""

import argparse
import json
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np
from unienv_sim import (
    CameraSpec,
    DistantLight,
    DomeLight,
    Intrinsics,
    Lighting,
    ObjectSlot,
    ObjectSpec,
    Pose,
    RenderSpec,
    Uniform,
    make_world,
)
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


def measure(world, fn, count, *, stats=None):
    fn()  # Exclude the first graph capture, JIT compile and renderer warm-up.
    fence(world)
    values = []
    for _ in range(count):
        t = perf_counter_ns()
        fn()
        fence(world)
        values.append((perf_counter_ns() - t) / 1e6)
    if stats is not None:
        q1, q3 = np.percentile(values, [25, 75])
        stats.update(samples=count, min_ms=round(min(values), 6), q1_ms=round(float(q1), 6),
                     q3_ms=round(float(q3), 6), max_ms=round(max(values), 6))
    return round(median(values), 6)


def fixture(case, backend, tmp):
    scene = replace(contact_scene(), robots=arm_scene().robots, cameras=[])
    if case in {"mass", "contact"}:
        field = "mass" if case == "mass" else "restitution" if backend == "isaaclab-newton" else "friction"
        dist = Uniform(.08, .12) if field == "mass" else Uniform(.35, .65)
        scene.objects = [replace(obj, **{field: dist}, resample_on="reset") if obj.name == "box" else obj
                         for obj in scene.objects]
    elif case == "park":
        box = asset("box.urdf")
        scene = replace(scene, slots=[ObjectSlot("pool", [ObjectSpec("a", box), ObjectSpec("b", box)], mode="park",
                                                  pose=Pose((.75, 0., .4)))])
    elif case.startswith("camera-reset-"):
        route = "ovphysx.ovrtx" if backend == "ovphysx" else "isaaclab-newton.ovrtx"
        scene = replace(scene, cameras=[CameraSpec("cam", (32, 32), Intrinsics(25, 25, 16, 16),
                                                pose=Pose((0., 0., 1.), (0., 1., 0., 0.)), outputs={"depth": route})],
                        render=RenderSpec(backends={backend: {"ovrtx": {"async_rendering": case.endswith("-async")}}}))
    elif case.startswith(("light-", "dome-")):
        dome = case.startswith("dome-")
        route = case.split("-", 1)[1]
        texture = None
        if route in {"mujoco.gl", "mujoco.filament", "mjwarp.raytrace"}:
            from PIL import Image

            # An asymmetric 512x256 source so every new yaw really rebakes.
            texture = str(Path(tmp) / "dome.png")
            Image.fromarray(np.random.default_rng(17).integers(40, 216, (256, 512, 3), dtype=np.uint8)).save(texture)
        scene = replace(scene, cameras=[CameraSpec("cam", (32, 32), Intrinsics(25, 25, 16, 16),
                                                pose=Pose((0., 0., 1.), (0., 1., 0., 0.)), outputs={"rgb": route})],
                        lighting=Lighting(lights=() if dome else (
                            DistantLight("key", illuminance=500., runtime_control=True),),
                            dome=DomeLight(texture=texture, intensity=500., runtime_control=True) if dome else None))
    return scene


def run(args, result, tmp):
    if args.backend == "ovphysx" and args.backend not in backends():
        # Source checkouts may have an older editable package's entry points.
        from unienv_sim_isaaclab.spec import OVPHYSX

        register(OVPHYSX)
    scene = fixture(args.case, args.backend, tmp)
    options = {"impl": args.impl} if args.impl else {}
    if args.case == "enabled" or (args.case == "mass" and args.backend in {"mujoco", "mjwarp", "mjx"}):
        options["runtime_body_properties"] = True
    if args.backend == "ovphysx" and args.case == "contact":
        options["runtime_materials_on_cpu"] = True
    mask = np.arange(args.envs) % 2 == 0
    with closing(make_world(scene, physics=args.backend, num_envs=args.envs, options=options, device=args.device)) as world:
        initialize(world, seed=17)
        build_step = measure(world, world.step, args.samples)
        result["step_ms"] = build_step
        result["versions"] = world.build_report()["upstream_versions"]
        if args.case in {"baseline", "enabled"}:
            if args.backend == "mjwarp":
                import warp as wp

                native = world._model
                result["mutable_model_bytes"] = sum(wp.to_torch(getattr(native, name)).nbytes
                                                    for name in world._checkpoint_fields)
            elif args.backend == "mjx":
                result["mutable_model_bytes"] = sum(x.nbytes for x in world.world_state.parameters.values())

        result["measurements_ms"] = timings = {}

        def time(name, fn, count=args.samples):
            stats = result.setdefault("spread_ms", {}).setdefault(name, {})
            timings[name] = measure(world, fn, count, stats=stats)
            print(f"{args.backend} {args.case} N={args.envs} {name}: {timings[name]:.6f} ms", flush=True)

        if args.case in {"baseline", "enabled", "mass", "contact", "park"}:
            time("reset_masked", lambda: world.reset(mask=mask))
            time("reset_all", world.reset)
        if args.case in {"mass", "contact"}:
            props = resolve_component(args.backend, "BodyProperties")(world, "bench_properties")
            field = "mass" if args.case == "mass" else "restitution" if args.backend == "isaaclab-newton" else "friction"
            low, high = (.09, .11) if field == "mass" else (.45, .55)

            def alternating_setter(selected, n):
                # Repeated equal writes exercise the no-op shortcut, not constant refresh.
                first, second = (np.full((n, 1), x) for x in (low, high))
                current = first

                def edit():
                    nonlocal current
                    current = second if current is first else first
                    props.set("box", field, current, mask=selected)

                return edit

            time("setter_masked", alternating_setter(mask, int(mask.sum())))
            time("setter_all", alternating_setter(None, args.envs))
        elif args.case == "park":
            def switch(selected, n):
                choice = 0

                def edit():
                    nonlocal choice
                    choice = 1 - choice
                    world.write_state({"pool": {"choice": np.full(n, choice, np.int32)}}, mask=selected)

                return edit

            time("setter_masked", switch(mask, int(mask.sum())))
            time("setter_all", switch(None, args.envs))
        elif args.case.startswith("camera-reset-"):
            pipe = world.render_pipeline
            pipe.render(["cam"])
            time("reset_masked", lambda: world.reset(mask=mask))
            time("reset_all", world.reset)
        elif args.case == "checkpoint":
            packet = world.native_state()
            time("restore_all", lambda: world.write_native_state(packet))
            if not world.native_state_space.metadata.get("whole_batch", False):
                packet = world.native_state(mask)
                time("restore_masked", lambda: world.write_native_state(packet, mask=mask))
        elif args.case == "rebuild":
            time("reload_all", lambda: initialize(world), count=min(3, args.samples))
        elif args.case.startswith(("light-", "dome-")):
            pipe = world.render_pipeline
            pipe.render(["cam"])
            val = 500.

            def edit_and_capture():
                nonlocal val
                if args.case in {"dome-mujoco.gl", "dome-mujoco.filament", "dome-mjwarp.raytrace"}:
                    val += 1.
                    pipe.set_dome(rotation=val / 100.)
                elif args.case.startswith("dome-"):
                    val = 1300. - val
                    pipe.set_dome(intensity=val)
                else:
                    val = 1300. - val
                    pipe.set_light("key", illuminance=val)
                pipe.render(["cam"])

            def refresh_capture():
                world.step()
                pipe.render(["cam"])

            time("step_and_capture_all", refresh_capture)
            time("edit_and_capture_all", edit_and_capture, count=min(3, args.samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend")
    parser.add_argument("case", choices=("baseline", "enabled", "mass", "contact", "park", "checkpoint", "rebuild",
                                 "light-genesis.batch", "dome-genesis.nyx", "dome-mujoco.filament", "dome-mujoco.gl",
                                 "dome-mjwarp.raytrace", "camera-reset-sync", "camera-reset-async"))
    parser.add_argument("--envs", type=int, choices=(1, 64, 1024), required=True)
    parser.add_argument("--impl", choices=("jax", "warp"), help="MJX implementation")
    parser.add_argument("--device", default=None)
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = {"backend": args.backend, "case": args.case, "envs": args.envs, "impl": args.impl}
    try:
        with TemporaryDirectory(prefix="runtime-writes-") as tmp:
            run(args, result, tmp)
    except (UnsupportedError, NotImplementedError) as exc:
        result["refused"] = str(exc)
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n")
    print(text, flush=True)


if __name__ == "__main__":
    main()
