"""Short, one-world memory probe, intended to be run in an external memory budget."""
import argparse
import json
import os
from pathlib import Path
from time import sleep


from unienv_sim import CameraSpec, Intrinsics, Pose, make_world
from unienv_sim.conformance.resources import process_gpu_mib
from unienv_sim.conformance.scenes import arm_scene, contact_scene, initialize

def memory(phase):
    import torch

    torch.cuda.synchronize()
    vram = process_gpu_mib() or 0
    stats = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    print("RESULT", json.dumps(dict(phase=phase, pid=os.getpid(), rss_kib=int(stats["VmRSS"].split()[0]),
                                    peak_rss_kib=int(stats["VmHWM"].split()[0]), gpu_mib=vram,
                                    torch_bytes=torch.cuda.memory_allocated())), flush=True)
    sleep(.5)  # give an external sampler time to observe outstanding native memory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("ovphysx", "isaaclab-newton"))
    parser.add_argument("rows", type=int, choices=(64, 256, 1024))
    parser.add_argument("--camera", action="store_true")
    args = parser.parse_args()
    if args.rows > 1024 or (args.camera and args.rows > 64):
        parser.error("The fused probes are capped at 1024 physics rows or 64 camera rows.")
    scene = arm_scene()
    scene.objects = contact_scene().objects
    if args.camera:
        scene.cameras = [CameraSpec("cam", (64, 64), Intrinsics(62, 62, 32, 32), pose=Pose((0, 0, -.5)),
                                    outputs=dict.fromkeys(("rgb", "depth", "seg_visual")))]
    memory("start")
    world = make_world(scene, physics=args.backend, num_envs=args.rows)
    try:
        initialize(world)
        memory("built")
        world.step()
        world.state()
        memory("stepped")
        if args.camera:
            world.render_pipeline.render(["cam"])
            memory("drawn")
    finally:
        world.close()
        memory("closed")


if __name__ == "__main__":
    main()
