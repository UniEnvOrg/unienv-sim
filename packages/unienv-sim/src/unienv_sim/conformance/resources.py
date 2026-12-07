"""Resource counters for conformance and benchmark jobs (NVIDIA/Linux)."""
import csv
import os
import subprocess


def process_gpu_mib(pid=None, *, device=None):
    """Sum NVML's compute-process memory for a PID, or return None if absent."""
    command = ["nvidia-smi"]
    if device is not None:
        command += ["-i", str(device)]
    command += ["--query-compute-apps=pid,used_gpu_memory", "--format=csv,noheader,nounits"]
    text = subprocess.check_output(command, text=True)
    pid = str(os.getpid() if pid is None else pid)
    rows = csv.reader(text.splitlines(), skipinitialspace=True)
    own = [int(row[1]) for row in rows if len(row) == 2 and row[0].strip() == pid and row[1].strip().isdigit()]
    return sum(own) if own else None
