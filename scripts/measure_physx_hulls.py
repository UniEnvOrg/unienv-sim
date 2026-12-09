#!/usr/bin/env python3
"""Compare live convex cooking modes in disposable Isaac Sim 6.2 worlds.

Call once per source/mode with a Kit interpreter under the serial audit budget.
Only this process's USD stage is modified; no simulator library is patched.
"""
import argparse
import json
from pathlib import Path
from time import perf_counter


def measure(path, mode, *, sdf_resolution=None, sdf_band=None):
    import resource

    import numpy as np
    from scipy.spatial import ConvexHull
    from types import SimpleNamespace

    from unienv_sim import Asset, ObjectSpec, RobotSpec, SceneSpec, make_world
    from unienv_sim.assets.ir import Mesh
    from unienv_sim.assets.loaded_parity import _cloud, _native_cloud, _pose_cloud, _signed_hull_distance
    from unienv_sim.assets.exporters.primitives import usd_identifier
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_isaaclab._runtime import prepare_kit_assets

    prepare_kit_assets(device='cuda:0')
    from pxr import PhysxSchema, UsdGeom, UsdPhysics, Vt
    from unienv_sim_isaaclab import _usd
    from unienv_sim_isaaclab._repx import snapshot_disposable_kit_world

    assets = Asset.load(path)
    ir = assets.ir
    out = SimpleNamespace(ir=ir, backend='isaaclab', memo={}, fail=lambda code, detail, **_: ValueError(f"{code}: {detail}"))
    canon = {}
    for link in ir.links:
        for j, geom in enumerate(link.collisions):
            if not isinstance(geom.geometry, Mesh):
                continue
            cloud = _pose_cloud(_cloud(geom.geometry, out), geom.origin.position, geom.origin.quat)
            hull = ConvexHull(cloud)
            if max(len(hull.vertices), len(hull.simplices)) > 64:
                canon[link.name, j] = (f'C{j}_{usd_identifier(geom.name)}', cloud, hull)
    if not canon:
        raise ValueError(f'{path}: no canonical mesh exceeds the GPU budget')
    original = _usd._prepare_asset_prim
    sdf_shapes = {}

    def author_mode(stage, base, handle, pose, newton, resolved=None, *, consumer):
        source, root, links = original(stage, base, handle, pose, newton, resolved, consumer=consumer)
        for (link, _), (name, _, _) in canon.items():
            collider = links[link].GetChild(name)
            api = UsdPhysics.MeshCollisionAPI(collider)
            if not api or api.GetApproximationAttr().Get() != 'convexHull':
                raise ValueError(f'{collider.GetPath()}: expected a generated convexHull')
            if mode == 'sdf':
                mesh = UsdGeom.Mesh(collider)
                points = np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)
                local = ConvexHull(points)
                # Preserve the canonical convex solid, not the possibly open
                # or concave original triangles.
                faces = local.simplices.copy()
                normals = np.cross(points[faces[:, 1]] - points[faces[:, 0]],
                                   points[faces[:, 2]] - points[faces[:, 0]])
                flip = (normals * local.equations[:, :3]).sum(axis=1) < 0
                faces[flip] = faces[flip][:, ::-1]
                mesh.GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(np.full(len(faces), 3, dtype=np.int32)))
                mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(faces.astype(np.int32).ravel()))
                api.GetApproximationAttr().Set('sdf')
                sdf = PhysxSchema.PhysxSDFMeshCollisionAPI.Apply(collider)
                if sdf_resolution is not None:
                    sdf.CreateSdfResolutionAttr(sdf_resolution)
                if sdf_band is not None:
                    sdf.CreateSdfNarrowBandThicknessAttr(sdf_band)
                sdf_shapes[link, name] = (str(collider.GetPath()), points, local)
            elif mode != 'hull':
                api.GetApproximationAttr().Set('convexDecomposition')
                if mode in ('tight', 'dense'):
                    tuning = PhysxSchema.PhysxConvexDecompositionCollisionAPI.Apply(collider)
                    tuning.CreateErrorPercentageAttr(.25)
                    tuning.CreateMaxConvexHullsAttr(64)
                    if mode == 'dense':
                        tuning.CreateVoxelResolutionAttr(1_000_000)
        return source, root, links

    _usd._prepare_asset_prim = author_mode  # scoped to the disposable experiment
    entity = {'robots': [RobotSpec('asset', assets)]} if ir.movable_joints else {'objects': [ObjectSpec('asset', assets, fixed=True)]}
    import torch

    start = perf_counter()
    w = initialize(make_world(SceneSpec(.01, **entity), physics='isaaclab', render=False, device='cuda:0'))
    try:
        torch.cuda.synchronize()
        build = perf_counter() - start
        for _ in range(15):
            w.step()
        samples = []
        for _ in range(5):
            torch.cuda.synchronize()
            start = perf_counter()
            for _ in range(30):
                w.step()
            torch.cuda.synchronize()
            samples.append((perf_counter() - start) * 1000 / 30)
        if mode == 'sdf':
            import omni.physics.tensors as tensors

            sim = tensors.create_simulation_view('torch')
            stage = w._composed_world.native.stage
            # A fixed, welded asset can move the collider prim after authorship.
            # Resolve to the shape that actually carries the native collision API.
            welded = {prim.GetCustomDataByKey('unienvSimWeldSource'): str(prim.GetPath())
                      for prim in stage.Traverse() if prim.HasAPI(UsdPhysics.CollisionAPI)
                      and prim.HasAPI(PhysxSchema.PhysxSDFMeshCollisionAPI)
                      and prim.GetCustomDataByKey('unienvSimWeldSource')}
            metrics = []
            for (link, _), (name, _, _) in canon.items():
                collider_path, points, hull = sdf_shapes[link, name]
                # Vertices, edges and facet interiors. Paired signed controls
                # check the sign convention independently of the residual.
                triangles = points[hull.simplices]
                center = triangles.mean(axis=1)
                normals = hull.equations[:, :3]
                inside = points[hull.vertices].mean(axis=0)
                interior = center + .01 * (inside - center)
                depth = (normals * (center - interior)).sum(axis=1)
                exterior = center + depth[:, None] * normals
                surface = np.concatenate([points[hull.vertices], center,
                                          ((triangles + np.roll(triangles, -1, axis=1)) / 2).reshape(-1, 3)])
                uniform = np.random.default_rng(0).uniform(points.min(axis=0), points.max(axis=0), (48, 3))
                sample = np.concatenate([surface, uniform, interior, exterior])
                active_path = welded.get(collider_path, collider_path)
                api = PhysxSchema.PhysxSDFMeshCollisionAPI(stage.GetPrimAtPath(active_path))
                resolution = api.GetSdfResolutionAttr().Get()
                band = api.GetSdfNarrowBandThicknessAttr().Get()
                view = sim.create_sdf_shape_view(active_path, len(sample))
                try:
                    count = view.count
                except AttributeError as exc:
                    raise RuntimeError(f'{active_path}: Kit did not return a live SDF view') from exc
                if count != 1:
                    raise RuntimeError(f'{active_path}: expected one live SDF shape; got {count}')
                query = torch.as_tensor(sample[None, ...], device='cuda:0', dtype=torch.float32)
                # Kit's analytic-cube test confirms distance is in lane 3,
                # despite the conflicting Python docstring.
                values = view.get_sdf_and_gradients(query)[0, :, 3].clone().cpu().numpy()
                n = len(center)
                good = (np.isfinite(values).all() and float(np.median(values[-n:])) > 0
                        and float(np.median(values[-2*n:-n])) < 0)
                residual = values[len(surface):len(surface)+len(uniform)] - _signed_hull_distance(uniform, points, hull)
                surface_sdf = values[:len(surface)]
                metrics.append(dict(link=link, name=name, canonical_vertices=len(hull.vertices),
                                    sdf_resolution=resolution, sdf_band=band, samples=len(surface),
                                    signed_probe_valid=bool(good),
                                    inside_median_m=float(np.median(values[-2*n:-n])),
                                    outside_median_m=float(np.median(values[-n:])),
                                    max_missing_m=max(0., float(np.max(surface_sdf))),
                                    max_excess_m=max(0., -float(np.min(surface_sdf))),
                                    max_uniform_sdf_error_m=float(np.max(np.abs(residual)))))
            return dict(source=str(path), mode=mode, build_s=build, step_ms=float(np.median(samples)),
                        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, shapes=metrics)
        observed = snapshot_disposable_kit_world(w._composed_world, 'asset')['geoms']
        metrics = []
        for (link, slot), (name, cloud, hull) in canon.items():
            matched = [g for g in observed.get(link, ()) if g.get('canonical_slot') == slot]
            pieces = [_native_cloud(g) for g in matched]
            if not pieces or any(p is None for p in pieces):
                metrics.append(dict(link=link, name=name, missing_geometry=True))
                continue
            cooked = [(p, ConvexHull(p)) for p in pieces]
            # Include every canonical hull vertex (not just the 48 in the
            # production probe). A positive miss of >1 mm is conclusive;
            # passing this sampled necessary condition isn't a proof of parity.
            vertices = cloud[hull.vertices]
            d = np.min([_signed_hull_distance(vertices, p, h) for p, h in cooked], axis=0)
            excess = max(float(np.max(_signed_hull_distance(p[h.vertices], cloud, hull))) for p, h in cooked)
            metrics.append(dict(link=link, name=name, canonical_vertices=len(vertices),
                                pieces=len(pieces), cooked_vertices=[len(h.vertices) for _, h in cooked],
                                max_missing_m=max(0., float(np.max(d))), max_excess_m=max(0., excess)))
        return dict(source=str(path), mode=mode, build_s=build, step_ms=float(np.median(samples)),
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, shapes=metrics)
    finally:
        w.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('--mode', choices=('hull', 'default', 'tight', 'dense', 'sdf'), required=True)
    p.add_argument('--sdf-resolution', type=int, help='grid resolution along the longest axis (Kit default: 256)')
    p.add_argument('--sdf-band', type=float, help='fine-grid band in fractions of the bounding-box diagonal')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    if args.sdf_resolution is not None and (args.mode != 'sdf' or args.sdf_resolution < 2):
        p.error('--sdf-resolution requires --mode sdf and a value of at least 2')
    if args.sdf_band is not None and (args.mode != 'sdf' or not 0 < args.sdf_band <= 1):
        p.error('--sdf-band requires --mode sdf and a value in (0, 1]')
    result = measure(args.source, args.mode, sdf_resolution=args.sdf_resolution, sdf_band=args.sdf_band)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
