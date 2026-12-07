#!/usr/bin/env python
"""Run every example the docs include (examples/*.py), each in a fresh process and scratch directory.

    MUJOCO_GL=egl MENAGERIE_DIR=~/src/mujoco_menagerie python scripts/run_doc_examples.py [--show] [--check] [NAME ...]

``--show`` prints each example's output. ``--check`` compares it with the output quoted on the
docs pages (the ```text block after "Output" that follows the example's include) and fails on a
difference; temporary and absolute asset paths are ignored. Needs unienv-sim with the mjcf, mesh,
usd and viz extras, unienv-sim-mujoco[sim], and a clone of MuJoCo Menagerie; the Genesis and
MuJoCo Warp examples also need those backends and a CUDA GPU; the MJX example needs
unienv-sim-mjx[sim] and a working JAX device. Exits non-zero if any example fails.
"""

import difflib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
QUOTED = re.compile(r'--8<-- "examples/(\w+)\.py"\n```\n\n(?:Output[^\n]*:\n\n)```text\n(.*?)```', re.S)


def _normalize(text):
    text = re.sub(r"\S*/examples/assets/", ".../examples/assets/", text)
    return re.sub(r"/tmp/[^/\s]+/", "/tmp/.../", text).strip()


def quoted_outputs():
    quoted = {}
    for page in sorted((ROOT / "docs").rglob("*.md")):
        for match in QUOTED.finditer(page.read_text(encoding="utf-8")):
            quoted.setdefault(match.group(1), []).append((page.relative_to(ROOT), match.group(2)))
    return quoted


def main(args):
    show, check = "--show" in args, "--check" in args
    names = [arg for arg in args if not arg.startswith("--")]
    scripts = sorted(p for p in EXAMPLES.glob("*.py") if not p.name.startswith("_")
                     and p.stem != "teleport_backend")
    if names:
        scripts = [p for p in scripts if p.stem in names]
    quoted = quoted_outputs() if check else {}
    env = {**os.environ, "MUJOCO_GL": os.environ.get("MUJOCO_GL", "egl")}
    failed = []
    for script in scripts:
        start = time.perf_counter()
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run([sys.executable, str(script)], cwd=cwd, env=env,
                                    capture_output=True, text=True, timeout=900, check=False)
        status = "ok" if result.returncode == 0 else f"FAILED ({result.returncode})"
        for page, text in quoted.get(script.stem, ()) if not result.returncode else ():
            if _normalize(text) != _normalize(result.stdout):
                status = f"OUTPUT DIFFERS from {page}"
                print("\n".join(difflib.unified_diff(_normalize(text).splitlines(),
                                                     _normalize(result.stdout).splitlines(),
                                                     "quoted", "actual", lineterm="", n=0)))
        print(f"{script.name:28s} {status:12s} {time.perf_counter() - start:6.1f} s", flush=True)
        if show and not result.returncode:
            print(result.stdout)
        if status != "ok":
            failed.append(script.name)
            if result.returncode:
                print(result.stdout[-2000:], result.stderr[-4000:], sep="\n")
    if failed:
        sys.exit(f"{len(failed)} example(s) failed: {', '.join(failed)}")


if __name__ == "__main__":
    main(sys.argv[1:])
