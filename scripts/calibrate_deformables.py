#!/usr/bin/env python3
"""Fit native deformable coefficients to a measured reference trajectory."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from unienv_sim.conformance.deformable_cases import calibrate, material_for, REFERENCES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend")
    parser.add_argument("cases", nargs="+", choices=list(REFERENCES))
    parser.add_argument("--reference")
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
    result = calibrate(args.backend, args.cases, material_for(args.cases[0]), params,
                       reference=args.reference, max_evaluations=args.evaluations,
                       device=args.device, reference_device=args.reference_device)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(asdict(result), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(args.report)


if __name__ == "__main__":
    main()
