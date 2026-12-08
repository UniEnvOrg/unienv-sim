"""Relative admission and physical GPU binding for serial nightly jobs (Linux/NVIDIA)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from importlib.util import module_from_spec, spec_from_file_location
import subprocess
import time
import tomllib

from _repo import ROOT


# Load the stdlib-only GPU helper without importing or caching the adapter
# package in the scheduler's (possibly simulator-free) Python process.
_gpu_spec = spec_from_file_location("_nightly_mujoco_gpu", ROOT / "packages/unienv-sim-mujoco/src/unienv_sim_mujoco/gpu.py")
_gpu = module_from_spec(_gpu_spec)
_gpu_spec.loader.exec_module(_gpu)
nvidia_pci_selector = _gpu.nvidia_pci_selector
nvidia_vulkan_available = _gpu.nvidia_vulkan_available
nvidia_vulkan_environment = _gpu.nvidia_vulkan_environment


@dataclass(frozen=True)
class Need:
    free_mib: int
    primary_only: bool = False


# Budgets include context/cache overhead; split jobs reserve both processes.
with (ROOT / "baselines/gpu.toml").open("rb") as _file:
    _budgets = tomllib.load(_file)
NEEDS = {name: Need(cfg["free_mib"], cfg.get("primary_only", False)) for name, cfg in _budgets.items()}
SUITE_NEEDS = {name: Need(need.free_mib, _budgets[name].get("suite_primary_only", need.primary_only))
               for name, need in NEEDS.items()}


def need(*backends):
    return Need(sum(NEEDS[name].free_mib for name in backends),
                any(NEEDS[name].primary_only for name in backends))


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
        if nvidia_vulkan_available():
            env.update(nvidia_vulkan_environment(nvidia_pci_selector(self.pci_id)))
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
