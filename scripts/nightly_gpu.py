"""Relative admission and physical GPU binding for serial nightly jobs (Linux/NVIDIA)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import subprocess
import time


@dataclass(frozen=True)
class Need:
    free_mib: int
    primary_only: bool = False


# Budget includes context/cache overhead and headroom; these are admission
# floors, not hard limits. A split job reserves memory for both processes.
NEEDS = {
    "mujoco": Need(4096), "mjwarp": Need(8192), "mjx": Need(6144),
    "genesis": Need(12288), "blender": Need(8192),
    "isaaclab-newton": Need(10240), "isaaclab": Need(24576, primary_only=True),
}


def need(*backends):
    return Need(sum(NEEDS[name].free_mib for name in backends),
                any(NEEDS[name].primary_only for name in backends))


# The complete Genesis suite mixes deformable solvers and all three renderers.
# On this shared verifier the 3080 lost enough headroom during that workload to
# OOM and then abort in Madrona. Keep the lighter split pairings eligible there.
SUITE_NEEDS = {**NEEDS, "genesis": Need(NEEDS["genesis"].free_mib, primary_only=True)}


@dataclass(frozen=True)
class GPU:
    index: int
    uuid: str
    name: str
    pci_id: str
    free_mib: int
    utilization: int

    def environment(self):
        # MuJoCo EGL uses CUDA ordering; Genesis's pyrender enumerates raw EGL
        # devices, which match NVML indices on the verification host.
        env = {"CUDA_VISIBLE_DEVICES": self.uuid, "CUDA_DEVICE_ORDER": "PCI_BUS_ID",
               "MUJOCO_EGL_DEVICE_ID": "0", "EGL_DEVICE_ID": str(self.index)}
        driver = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
        if driver.is_file():
            code = int(self.pci_id, 16)
            vendor, device = code & 0xFFFF, code >> 16
            env.update(VK_DRIVER_FILES=str(driver), VK_ICD_FILENAMES=str(driver),
                       VK_LOADER_DEVICE_SELECT=f"0x{vendor:04x}:0x{device:04x}",
                       MESA_VK_DEVICE_SELECT=f"{vendor:04x}:{device:04x}!")
        return env


def probe(*, timeout=10):
    fields = "index,uuid,name,pci.device_id,memory.free,utilization.gpu"
    text = subprocess.check_output(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                                   text=True, timeout=timeout)
    result = {}
    for index, uuid, name, pci_id, free, util in csv.reader(text.splitlines(), skipinitialspace=True):
        try:
            card = GPU(int(index), uuid, name, pci_id, int(free), int(util))
        except ValueError:
            # NVIDIA reports N/A on some logical devices. Don't treat that as
            # zero load (or discard other GPUs with valid counters).
            continue
        result[card.index] = card
    return result


class Deferred(TimeoutError):
    """No compatible GPU had the requested headroom in the allotted time."""


def admit(requirement, *, preferred, fallbacks, threshold, timeout, poll):
    start = time.monotonic()
    deadline = start + timeout
    # Keep pinned jobs on physical GPU 0, even when the operator prefers GPU 1.
    choices = (0,) if requirement.primary_only else (preferred, *fallbacks)
    cards = {}
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            cards = probe(timeout=min(10., remaining))
        except subprocess.TimeoutExpired:
            if time.monotonic() < deadline:
                raise
            break
        if time.monotonic() >= deadline:
            break
        for i in choices:
            card = cards.get(i)
            if card and card.free_mib >= requirement.free_mib and card.utilization <= threshold:
                return card, time.monotonic() - start
        time.sleep(min(poll, max(0., deadline - time.monotonic())))
    detail = "; ".join(f"GPU {i}: {cards[i].free_mib} MiB free, {cards[i].utilization}% busy"
                       if i in cards else f"GPU {i}: absent or counters unavailable" for i in choices)
    raise Deferred(f"needs {requirement.free_mib} MiB free and ≤{threshold}% utilization; {detail}")
