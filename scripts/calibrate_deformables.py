#!/usr/bin/env python3
"""Fit native deformable coefficients to a measured reference trajectory."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from unienv_sim import DeformableMaterial
from unienv_sim.conformance.deformable_cases import calibrate, material_for, trace, REFERENCES


def _reference_trace(python, backend, case, material, **kwargs):
    # stdout is reserved for progress/logs from the simulator. The reference
    # process exits (and releases its runtime) before any candidate is built.
    with tempfile.TemporaryDirectory(prefix="unienv-calibration-") as temp:
        path = Path(temp) / "trace.npy"
        request = dict(backend=backend, case=case, material=asdict(material), options=kwargs)
        subprocess.run([str(python), __file__, "--trace-worker", str(path)],
                       input=json.dumps(request), text=True, check=True)
        return np.load(path, allow_pickle=False)


def main():
    import sys

    if len(sys.argv) == 3 and sys.argv[1] == "--trace-worker":
        request = json.load(sys.stdin)
        np.save(sys.argv[2], trace(request["backend"], request["case"],
                                  DeformableMaterial(**request["material"]), **request["options"]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend")
    parser.add_argument("cases", nargs="+", choices=list(REFERENCES))
    parser.add_argument("--reference")
    parser.add_argument("--reference-python", type=Path, help="Interpreter with the reference simulator installed")
    parser.add_argument("--device", help="Candidate native device (e.g. cpu or cuda:0)")
    parser.add_argument("--reference-device", help="Reference native device (e.g. cpu)")
    parser.add_argument("--parameter", action="append", metavar="NAME=INITIAL,LOW,HIGH", required=True)
    parser.add_argument("--evaluations", type=int, default=16)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    params = {}
    for arg in args.parameter:
        key, _, spec = arg.partition("=")
        params[key] = tuple(map(float, spec.split(",")))
    reference_runner, versions = trace, None
    if args.reference_python is not None:
        from functools import partial

        from _interpreters import python_path

        interpreter = python_path(str(args.reference_python))
        reference = args.reference or REFERENCES[args.cases[0]]
        version_probe = ("import json, sys; from unienv_sim.assets.calibration import calibration_versions; "
                         "print(json.dumps(calibration_versions(sys.argv[1])))")
        versions = json.loads(subprocess.check_output([str(interpreter), "-c", version_probe, reference], text=True))
        reference_runner = partial(_reference_trace, interpreter)
    result = calibrate(args.backend, args.cases, material_for(args.cases[0]), params,
                       reference=args.reference, max_evaluations=args.evaluations,
                       device=args.device, reference_device=args.reference_device, reference_trace=reference_runner,
                       reference_versions=versions)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(asdict(result), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(args.report)


if __name__ == "__main__":
    main()
