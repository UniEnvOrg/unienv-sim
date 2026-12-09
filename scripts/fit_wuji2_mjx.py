#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reproduce experimental MJX-only collision candidates from a staged Wuji2 hand."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

from unienv_sim import Asset
from unienv_sim.assets.ir import Box, Capsule
from unienv_sim.assets.loaded_parity import _cloud, _pose_cloud, _signed_hull_distance

MAX_ERROR_M = .005
MAX_ERROR_FRACTION = .15
SAMPLE_SEED = 0


def _primitive_distance(points, pose, size, kind):
    local = (points - pose[:3]) @ Rotation.from_rotvec(pose[3:]).as_matrix()
    if kind == "box":
        offset = np.abs(local) - size
        return np.linalg.norm(np.maximum(offset, 0), axis=1) + np.minimum(offset.max(axis=1), 0)
    local[:, 2] -= np.clip(local[:, 2], -size[1], size[1])
    return np.linalg.norm(local, axis=1) - size[0]


def _sample_errors(canonical, fitted):
    # Same seed, points, hull tessellation, sign, and distances as loaded G7.
    rng = np.random.default_rng(SAMPLE_SEED)
    points = rng.uniform(np.minimum(canonical.min(0), fitted.min(0)),
                         np.maximum(canonical.max(0), fitted.max(0)), (48, 3))
    hulls = [(cloud, ConvexHull(cloud)) for cloud in (canonical, fitted)]
    extra = [cloud[rng.choice(hull.vertices, min(48, len(hull.vertices)), replace=False)]
             for cloud, hull in hulls]
    points = np.concatenate((points, *extra))
    before, after = [_signed_hull_distance(points, cloud, hull) for cloud, hull in hulls]
    return len(points), float(np.max(np.abs(before - after))), float(np.mean(np.abs(before - after)))


def _fit(vertices):
    extent = float(np.ptp(vertices, axis=0).max())
    shift = (vertices.max(0) + vertices.min(0)) / 2
    vertices = (vertices - shift) / extent
    hull = ConvexHull(vertices)
    surface = vertices[hull.vertices]
    centroid = vertices[hull.simplices].mean(axis=1)
    rng = np.random.default_rng(1)  # Separate from the evidence seed.
    corners = surface[rng.choice(len(surface), min(100, len(surface)), replace=False)]
    faces = centroid[rng.choice(len(centroid), min(60, len(centroid)), replace=False)]
    ambient = rng.uniform(vertices.min(0) - .04, vertices.max(0) + .04, (100, 3))
    samples = np.concatenate((ambient, corners, faces))
    target = _signed_hull_distance(samples, vertices, hull)
    _, _, principal = np.linalg.svd(surface - surface.mean(0), full_matrices=False)
    axes = principal[[1, 2, 0]].T  # Use the longest axis for the capsule's local Z.
    if np.linalg.det(axes) < 0:
        axes[:, 0] *= -1
    candidates = []
    for kind, basis in (("box", np.eye(3)), ("box", axes), ("capsule", axes)):
        local = surface @ basis
        center = (local.max(0) + local.min(0)) / 2
        half = np.ptp(local, axis=0) / 2
        radius = np.mean(half[:2])
        size = half if kind == "box" else [max(.01, radius), max(.001, half[2] - radius)]
        initial = np.r_[basis @ center, Rotation.from_matrix(basis).as_rotvec(), size]
        bounds = (np.r_[[-np.inf] * 6, [1e-5] * len(size)], np.full(len(initial), np.inf))

        def residual(value):
            return _primitive_distance(samples, value[:6], value[6:], kind) - target

        result = least_squares(residual, initial, bounds=bounds, max_nfev=100).x
        # Reweight the search to emphasize large errors, not just mean fit.
        for width in (.025, .012):
            def weighted(value):
                error = residual(value)
                return error * np.sqrt(1 + (error / width)**2)

            result = least_squares(weighted, result, bounds=bounds, max_nfev=70).x
        error = np.abs(residual(result))
        candidates.append((error.max() + error.mean(), kind, result))
    _, kind, result = min(candidates, key=lambda candidate: candidate[0])
    xyz = result[:3] * extent + shift
    quat = Rotation.from_rotvec(result[3:6]).as_quat()[[3, 0, 1, 2]]
    return kind, xyz, quat, result[6:] * extent, extent


def _fmt(numbers):
    return " ".join(f"{number:.12g}" for number in numbers)


def generate(source, output, metrics, *, preset="aliased"):
    ir = Asset.load(source).ir
    links = {link.name: link for link in ir.links}

    def fail(code, message, **_):
        raise ValueError(f"{code}: {message}")

    out = SimpleNamespace(ir=ir, memo={}, backend="mjx", fail=fail)
    xml = ET.parse(source, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    meshes = {mesh.attrib["name"]: mesh for mesh in xml.findall("./asset/mesh")}
    aliases, rows = {}, []
    for body in xml.findall(".//worldbody//body"):
        name = body.get("name")
        collisions = links[name].collisions
        elements = [geom for geom in body.findall("geom")
                    if geom.get("contype") != "0" or geom.get("conaffinity") != "0"]
        if not collisions and not elements:
            continue
        if len(collisions) != 1 or len(elements) != 1 or elements[0].get("type") != "mesh":
            raise ValueError(f"{name}: expected one explicitly colliding mesh on this Wuji link")
        collider, = collisions
        geom, = elements
        cloud = _pose_cloud(_cloud(collider.geometry, out), collider.origin.position, collider.origin.quat)
        kind, xyz, quat, size, extent = _fit(cloud)
        # Record the geometry represented by the emitted MJCF precision.
        xyz, quat, size = (np.fromstring(_fmt(value), sep=" ") for value in (xyz, quat, size))
        primitive = Box(tuple(2 * size)) if kind == "box" else Capsule(size[0], 2 * size[1])
        primitive_cloud = _pose_cloud(_cloud(primitive, out), xyz, quat)
        n, max_error, mean_error = _sample_errors(cloud, primitive_cloud)
        fit = {"type": kind, "position_m": xyz.tolist(), "quaternion_wxyz": quat.tolist(),
               "mjcf_size_m": size.tolist(), "samples": n, "max_error_m": max_error, "mean_error_m": mean_error}
        retain = preset != "primitive" and max_error > min(MAX_ERROR_M, MAX_ERROR_FRACTION * extent)
        row = {"link": name, "hull_max_extent_m": extent}
        if retain:
            mesh_name = geom.attrib["mesh"]
            mesh = meshes[mesh_name]
            path = mesh.attrib["file"]
            data = (source.parent / path).read_bytes()
            shared_path = path
            if preset == "aliased":
                options = tuple(sorted((key, val) for key, val in mesh.items() if key not in {"name", "file"}))
                # MJX groups by mesh ID. Share only byte-identical files
                # with identical MJCF mesh attributes.
                shared, shared_path = aliases.setdefault((data, options), (mesh_name, path))
                geom.set("mesh", shared)
            row.update({"type": "vendor_mesh", "canonical_mesh": path, "selected_mesh": shared_path,
                        "sha256": sha256(data).hexdigest(), "max_error_m": 0., "mean_error_m": 0.,
                        "rejected_fit": fit})
        else:
            geom.attrib.pop("mesh")
            geom.attrib.update(type=kind, pos=_fmt(xyz), quat=_fmt(quat), size=_fmt(size))
            row.update(fit)
        rows.append(row)
    if not rows or {row["link"] for row in rows} != {link.name for link in ir.links if link.collisions}:
        raise ValueError("generated variant did not account for every colliding link")
    # All body poses, joint and drive parameters, assets, visuals, and
    # authored exclusions are left unchanged.
    xml.getroot().insert(0, ET.Comment(" Generated by scripts/fit_wuji2_mjx.py; collision-only MJX variant. "))
    ET.indent(xml, space="  ")
    output.write_bytes(ET.tostring(xml.getroot(), encoding="utf-8") + b"\n")
    evidence = {"sample_seed": SAMPLE_SEED, "max_error_limit_m": MAX_ERROR_M,
                "max_error_fraction_of_hull_extent": MAX_ERROR_FRACTION, "links": rows}
    metrics.write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="staged canonical Wuji2 MJCF with its locked mesh directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--preset", choices=("primitive", "mixed", "aliased"), default="aliased")
    args = parser.parse_args()
    generate(args.source, args.output, args.metrics, preset=args.preset)


if __name__ == "__main__":
    main()
