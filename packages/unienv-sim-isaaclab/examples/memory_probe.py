"""Short, one-world memory probe, intended to be run in an external memory budget."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from time import sleep

from unienv_sim import CameraSpec, Intrinsics, Pose, make_world
from unienv_sim.conformance.scenes import arm_scene, contact_scene, initialize

# A workload-specific measuring point, not recommended universal capacities.
SMALL_CONTACT_SCENE = {
    "gpu_max_rigid_contact_count": 2**18,
    "gpu_max_rigid_patch_count": 2**15,
    "gpu_found_lost_pairs_capacity": 2**18,
    "gpu_found_lost_aggregate_pairs_capacity": 2**18,
    "gpu_total_aggregate_pairs_capacity": 2**18,
    "gpu_collision_stack_size": 2**23,
    "gpu_heap_capacity": 2**24,
    "gpu_temp_buffer_capacity": 2**22,
}


def memory(phase):
    import torch

    torch.cuda.synchronize()
    rows = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,used_gpu_memory",
                                    "--format=csv,noheader,nounits"], text=True)
    vram = sum(int(mib) for line in rows.splitlines() for pid, mib in [line.split(",")]
               if pid.strip() == str(os.getpid()) and mib.strip().isdigit())
    stats = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    print("RESULT", json.dumps(dict(phase=phase, pid=os.getpid(), rss_kib=int(stats["VmRSS"].split()[0]),
                                    peak_rss_kib=int(stats["VmHWM"].split()[0]), gpu_mib=vram,
                                    torch_bytes=torch.cuda.memory_allocated())), flush=True)
    sleep(.5)  # give an external sampler time to observe outstanding native memory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("isaaclab", "isaaclab-newton"))
    parser.add_argument("rows", type=int, choices=(64, 256, 1024))
    parser.add_argument("--camera", action="store_true")
    parser.add_argument("--small-contact-scene", action="store_true")
    args = parser.parse_args()
    if args.camera and args.rows > 64:
        parser.error("The camera probe is capped at 64 rows; benchmark larger atlases separately.")
    if args.small_contact_scene and (args.backend != "isaaclab" or args.rows > 256):
        parser.error("The smaller PhysX buffers are only verified for this scene through 256 rows.")
    scene = arm_scene()
    scene.objects = contact_scene().objects
    if args.camera:
        scene.cameras = [CameraSpec("cam", (64, 64), Intrinsics(62, 62, 32, 32), pose=Pose((0, 0, -.5)),
                                    outputs={key: None for key in ("rgb", "depth", "seg_visual")})]
    options = {"physx": SMALL_CONTACT_SCENE} if args.small_contact_scene else None
    memory("start")
    world = make_world(scene, physics=args.backend, num_envs=args.rows, options=options)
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
