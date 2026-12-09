"""Measure a resolved FR3 pairing at home (MuJoCo CPU, no renderer or uploads).

Usage: python tools/scripts/audit_fr3_mount.py hf://... local://...
Positive distances are gaps. Compare against the visual datum separately:
MuJoCo's convex collision proxies do not reproduce fastener holes or recesses.
"""
import argparse
from itertools import product
import json
from pathlib import Path
import tempfile

from unienv_sim import Asset
from unienv_sim_assets.publish import frame


def measure(ref):
    import mujoco as mj
    import numpy as np

    asset = Asset.load(ref)
    ir = asset.ir
    frames = frame._frames(ir, asset, frame._home(ir))
    flange = frames["flange"]
    face = frames.get("g_mount_face")
    datum = None if face is None else {
        "centre_in_flange_mm": (1000 * (flange[:3, :3].T @ (face[:3, 3] - flange[:3, 3]))).round(6).tolist(),
        "normal_in_flange": (flange[:3, :3].T @ face[:3, 2]).round(6).tolist(),
    }
    with tempfile.TemporaryDirectory() as folder:
        mjcf = asset.export("mjcf", Path(folder), role="physics")
        model = mj.MjModel.from_xml_path(str(mjcf.path))
        data = mj.MjData(model)
        key = mj.mj_name2id(model, mj.mjtObj.mjOBJ_KEY, frame._home_name(ir))
        if key >= 0:
            mj.mj_resetDataKeyframe(model, data, key)
        mj.mj_forward(model, data)
        geoms = {i: model.body(model.geom_bodyid[i]).name for i in range(model.ngeom)
                 if model.geom_contype[i] or model.geom_conaffinity[i]}
        groups = {"link6": [i for i, n in geoms.items() if n == "fr3_link6"],
                  "link7": [i for i, n in geoms.items() if n == "fr3_link7"],
                  "adapter": [i for i, n in geoms.items() if n.startswith("a_")],
                  "eef": [i for i, n in geoms.items() if n.startswith("g_")]}
        collisions = {}
        for a, b in (("link7", "eef"), ("link6", "eef"), ("link7", "adapter"), ("link6", "adapter"), ("adapter", "eef")):
            cap = .15  # Only measure pairs within 150 mm.
            distances = [(mj.mj_geomDistance(model, data, i, j, cap, None), i, j)
                         for i, j in product(groups[a], groups[b])]
            if distances:
                distance, i, j = min(distances)
                collisions[f"{a}/{b}"] = {
                    "distance_mm": round(1000 * distance, 4), "capped": distance >= cap,
                    "pair": [f"{geoms[k]}/{model.geom(k).name}" for k in (i, j)],
                }
    return {"asset": str(ref), "mount_face": datum, "collision_proxies": collisions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("refs", nargs="+", help="Exact assembled asset refs or scratch recipe manifest paths")
    print(json.dumps([measure(ref) for ref in parser.parse_args().refs], indent=2))
