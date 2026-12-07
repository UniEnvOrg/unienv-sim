#!/usr/bin/env python
"""Run every example the docs include (examples/*.py), each in a fresh process and scratch directory.

    MUJOCO_GL=egl MENAGERIE_DIR=~/src/mujoco_menagerie python scripts/run_doc_examples.py [--show] [NAME ...]

``--show`` prints each example's output (what the docs pages quote).

Needs unienv-sim with the mjcf, mesh, usd and viz extras, unienv-sim-mujoco[sim], and a clone
of MuJoCo Menagerie. Exits non-zero if any example fails.
"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def main(names):
    show = "--show" in names
    names = [name for name in names if name != "--show"]
    scripts = sorted(p for p in EXAMPLES.glob("*.py") if not p.name.startswith("_")
                     and p.stem != "teleport_backend")
    if names:
        scripts = [p for p in scripts if p.stem in names]
    env = {**os.environ, "MUJOCO_GL": os.environ.get("MUJOCO_GL", "egl")}
    failed = []
    for script in scripts:
        start = time.perf_counter()
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run([sys.executable, str(script)], cwd=cwd, env=env,
                                    capture_output=True, text=True, timeout=900)
        status = "ok" if result.returncode == 0 else f"FAILED ({result.returncode})"
        print(f"{script.name:28s} {status:12s} {time.perf_counter() - start:6.1f} s", flush=True)
        if show and not result.returncode:
            print(result.stdout)
        if result.returncode:
            failed.append(script.name)
            print(result.stdout[-2000:], result.stderr[-4000:], sep="\n")
    if failed:
        sys.exit(f"{len(failed)} example(s) failed: {', '.join(failed)}")


if __name__ == "__main__":
    main(sys.argv[1:])
