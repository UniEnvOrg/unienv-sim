"""Author and query only the pinned Kit SDF overlay, using public Kit APIs."""
import numpy as np

from unienv_sim.assets._kit_sdf import (BAND, RESOLUTION, VOLUME_SAMPLES, VOLUME_TRIALS, authored_hulls, canonical_hull,
                                       hull_triangles, triangle_hash)


# Kit 6.2's SDF schema defaults, except the measured resolution and band.
# Spell out the recipe so applying the API cannot activate a weaker USD value.
_SDF_PREFIX = 'physxSDFMeshCollision:'
_SDF_COOK = {f'{_SDF_PREFIX}{name}': value for name, value in {
    'sdfBitsPerSubgridPixel': 'BitsPerPixel16', 'sdfEnableRemeshing': False,
    'sdfMargin': float(np.float32(.01)), 'sdfNarrowBandThickness': float(np.float32(BAND)),
    'sdfResolution': RESOLUTION, 'sdfSubgridResolution': 6, 'sdfTriangleCountReductionFactor': 1.,
}.items()}
_ALTERNATE_COOK = ('physxCookedData:', 'physxMeshMergeCollision:', 'physxTriangleMeshCollision:',
                   'physxTriangleMeshSimplificationCollision:', 'physxConvexHullCollision:',
                   'physxConvexDecompositionCollision:', 'physxSphereFillCollision:')


def _require_static_collider(prim, owner, collision, mesh_api):
    from pxr import UsdGeom

    # These topology/activation opinions aren't all replaced by the overlay.
    # In particular Kit may evaluate a transform at time zero, not Default.
    mesh = UsdGeom.Mesh(prim)
    attributes = (collision.GetCollisionEnabledAttr(), mesh_api.GetApproximationAttr(), mesh.GetHoleIndicesAttr(),
                  mesh.GetOrientationAttr(), mesh.GetSubdivisionSchemeAttr())
    if any(attr.GetNumTimeSamples() for attr in attributes):
        raise ValueError(f'Kit SDF: time-sampled collider data at {prim.GetPath()}')
    if mesh.GetHoleIndicesAttr().Get() or mesh.GetOrientationAttr().Get() != 'rightHanded':
        raise ValueError(f'Kit SDF: collider topology has holes or noncanonical winding at {prim.GetPath()}')
    path = prim.GetPath()
    if not path.HasPrefix(owner.GetPath()):
        raise ValueError(f'Kit SDF: collider {path} is not under its canonical rigid link')
    while prim and not prim.IsPseudoRoot():
        if 'PhysxMeshMergeCollisionAPI' in prim.GetAppliedSchemas():
            raise ValueError(f'Kit SDF: mesh merge cook at {prim.GetPath()}')
        xform = UsdGeom.Xformable(prim)
        if xform and (xform.GetXformOpOrderAttr().GetNumTimeSamples()
                      or any(op.GetAttr().GetNumTimeSamples() for op in xform.GetOrderedXformOps())):
            raise ValueError(f'Kit SDF: time-sampled transform of {path} at {prim.GetPath()}')
        prim = prim.GetParent()


def _sdf_schema():
    from pxr import PhysxSchema

    return PhysxSchema.PhysxSDFMeshCollisionAPI


def _check_sdf_cook(prim, approximation):
    if approximation.GetNumTimeSamples() or approximation.Get() != 'sdf':
        raise ValueError(f'Kit SDF: effective approximation is not pinned at {prim.GetPath()}')
    for name, expected in _SDF_COOK.items():
        attr = prim.GetAttribute(name)
        if not attr or attr.GetNumTimeSamples() or attr.Get() != expected:
            raise ValueError(f'Kit SDF: effective cook opinion differs from the pin: {name} at {prim.GetPath()}')


def _author_cook(prim, approximation):
    schema = _sdf_schema()
    if set(schema.GetSchemaAttributeNames()) != _SDF_COOK.keys():
        raise ValueError('Kit SDF: unrecognized native SDF schema cook fields')
    for name in prim.GetAuthoredPropertyNames():
        if name.startswith(_ALTERNATE_COOK) or (name.startswith(_SDF_PREFIX) and name not in _SDF_COOK):
            raise ValueError(f'Kit SDF: alternate mesh cook opinion {name} at {prim.GetPath()}')
    for name in _SDF_COOK:
        attr = prim.GetAttribute(name)
        if attr and attr.GetNumTimeSamples():
            raise ValueError(f'Kit SDF: time-sampled cook opinion {name} at {prim.GetPath()}')
    if not schema.Apply(prim):
        raise ValueError(f'Kit SDF: could not apply the native SDF schema at {prim.GetPath()}')
    approximation.Set('sdf')
    for name, value in _SDF_COOK.items():
        attr = prim.GetAttribute(name)
        if not attr or not attr.Set(value):
            raise ValueError(f'Kit SDF: could not pin cook opinion {name} at {prim.GetPath()}')
    _check_sdf_cook(prim, approximation)


def author(handle, stage, links, collider_paths):
    """Keep the original collider prim, pose, filters, materials and ownership."""
    asset = getattr(handle, '_asset', None) or getattr(handle, 'kit_sdf_asset', None)
    selected = authored_hulls(asset) if asset is not None else {}
    if not selected:
        return {}
    if not handle.ir.movable_joints or handle.ir.scene_base:
        raise ValueError('Kit SDF: locked overlays require an articulation with ordinary rigid links')
    from pxr import UsdGeom, UsdPhysics, Vt

    from unienv_sim.assets.exporters.primitives import usd_identifier
    from unienv_sim.assets.importers.primitives import rotation

    exact = {key: path for path, key in collider_paths}
    paths = {}
    cache = UsdGeom.XformCache()
    for link in handle.ir.links:
        for slot, geom in enumerate(link.collisions):
            key = (link.name, geom.name)
            if key not in selected:
                continue
            owner = links[link.name]
            path = exact.get(key, owner.GetPath().AppendChild(f'C{slot}_{usd_identifier(geom.name)}'))
            prim = stage.GetPrimAtPath(path)
            collision = UsdPhysics.CollisionAPI(prim)
            mesh_api = UsdPhysics.MeshCollisionAPI(prim)
            if not collision or not collision.GetCollisionEnabledAttr().Get() or not mesh_api:
                raise ValueError(f'Kit SDF: no active USD mesh collider at {path}')
            _require_static_collider(prim, owner, collision, mesh_api)
            if (mesh_api.GetApproximationAttr().Get() != 'convexHull'
                    or 'PhysxSDFMeshCollisionAPI' in prim.GetAppliedSchemas()):
                raise ValueError(f'Kit SDF: not an unmodified convex-hull collider at {path}')
            # Check the transform even on a supplied USD, which otherwise
            # could carry the same local points on a different link frame.
            world_owner = cache.GetLocalToWorldTransform(owner)
            basis = np.asarray(world_owner)[:3, :3]
            if not np.allclose(basis.T @ basis, np.eye(3), rtol=0, atol=1e-7) or np.linalg.det(basis) <= 0:
                raise ValueError(f'Kit SDF: non-rigid owner transform at {owner.GetPath()}')
            relative = cache.GetLocalToWorldTransform(prim) * world_owner.GetInverse()
            wanted = np.eye(4)
            wanted[:3, :3] = rotation(geom.origin.quat).T
            wanted[3, :3] = geom.origin.position
            if not np.allclose(relative, wanted, rtol=0, atol=1e-7):
                raise ValueError(f'Kit SDF: baked pose does not match the canonical collider at {path}')
            points, faces = canonical_hull(handle.ir, geom)
            mesh = UsdGeom.Mesh(prim)
            if (triangle_hash(points, faces) != selected[key]
                    or triangle_hash(*hull_triangles(mesh.GetPointsAttr().Get())) != selected[key]):
                raise ValueError(f'Kit SDF: pinned, canonical and selected USD hulls disagree at {path}')
            mesh.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(points))
            mesh.GetExtentAttr().Set(Vt.Vec3fArray.FromNumpy(np.stack((points.min(axis=0), points.max(axis=0)))))
            mesh.GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(np.full(len(faces), 3, dtype=np.int32)))
            mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(faces.ravel()))
            mesh.GetSubdivisionSchemeAttr().Set('none')
            for attr in (mesh.GetPointsAttr(), mesh.GetExtentAttr(), mesh.GetFaceVertexCountsAttr(),
                         mesh.GetFaceVertexIndicesAttr(), mesh.GetSubdivisionSchemeAttr()):
                if attr.GetNumTimeSamples():
                    raise ValueError(f'Kit SDF: authored defaults did not replace time samples on {attr.GetPath()}')
            _author_cook(prim, mesh_api.GetApproximationAttr())
            paths[str(path)] = (key, selected[key], geom.origin)
    if len(paths) != len(selected):
        raise ValueError('Kit SDF: selected USD changed the locked collider identities')
    return paths


def observe(stage, overlays):
    """Before RepX stops the world, sample the native field at the same shape path."""
    import omni.physics.tensors as tensors
    from pxr import PhysxSchema, UsdGeom, UsdPhysics

    sim = tensors.create_simulation_view('torch')
    rows = {}
    for path, (_, expected, _) in overlays.items():
        prim = stage.GetPrimAtPath(path)
        mesh = UsdGeom.Mesh(prim)
        api = PhysxSchema.PhysxSDFMeshCollisionAPI(prim)
        if not api:
            raise ValueError(f'Kit SDF: no effective SDF schema at {path}')
        _check_sdf_cook(prim, UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr())
        points = np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)
        counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
        if (not len(counts) or np.any(counts != 3) or len(points) > 4096
                or not np.isfinite(points).all()):
            raise ValueError(f'Kit SDF: live triangles invalid at {path}')
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        digest = triangle_hash(points, indices)
        if len(indices) != len(counts) or digest != expected:
            raise ValueError(f'Kit SDF: live collider triangles differ at {path}')
        rows[path] = dict(triangles_sha256=digest, resolution=api.GetSdfResolutionAttr().Get(),
                          band=api.GetSdfNarrowBandThicknessAttr().Get(), **_sample(sim, path, points))
    return rows


def _sample(sim, path, points):
    from scipy.spatial import ConvexHull
    from scipy.stats import qmc
    import torch

    from unienv_sim.assets.loaded_parity import _signed_hull_distance

    hull = ConvexHull(points)
    triangles = points[hull.simplices]
    center = triangles.mean(axis=1)
    normals = hull.equations[:, :3]
    inside = center + .01 * (points[hull.vertices].mean(axis=0) - center)
    outside = center + (normals * (center - inside)).sum(axis=1)[:, None] * normals
    surface = np.concatenate((points[hull.vertices], center, ((triangles + np.roll(triangles, -1, axis=1)) / 2).reshape(-1, 3)))
    lo, hi = points.min(axis=0), points.max(axis=0)
    probes = np.random.default_rng(0).uniform(lo, hi, (48, 3))

    def view(count):
        v = sim.create_sdf_shape_view(path, count)
        if getattr(v, 'count', None) != 1:
            raise ValueError(f'Kit SDF: expected one live GPU solver shape at {path}')
        return v

    def signed(v, positions):
        q = torch.as_tensor(positions[None], device=sim.device, dtype=torch.float32)
        # Lane 3 is signed distance (verified against an analytic cube in Kit).
        values = v.get_sdf_and_gradients(q)[0, :, 3].cpu().numpy()
        if not np.isfinite(values).all():
            raise ValueError(f'Kit SDF: native signed query failed at {path}')
        return values

    positions = np.concatenate((surface, probes, inside, outside))
    measured = signed(view(len(positions)), positions)
    limits = lo - .002, hi + .002
    box = limits[1] - limits[0]
    obs = view(4096)
    volume_errors = []
    for seed in range(VOLUME_TRIALS):
        q = limits[0] + qmc.Sobol(d=3, scramble=True, seed=seed).random_base2(VOLUME_SAMPLES.bit_length() - 1) * box
        count = 0
        for batch in np.split(q, len(q) // 4096):
            real = signed(obs, batch) <= 0
            ideal = (batch @ normals.T + hull.equations[:, 3] <= 0).all(axis=1)
            count += int(real.sum()) - int(ideal.sum())
        volume_errors.append(float(count * np.prod(box) / (len(q) * hull.volume)))
    first, n = len(surface), len(center)
    return dict(surface_samples=first, distance_samples=len(probes), volume_samples_per_trial=VOLUME_SAMPLES,
                max_surface_residual_m=float(np.abs(measured[:first]).max()),
                max_sampled_distance_error_m=float(np.abs(measured[first:first + len(probes)]
                                                         - _signed_hull_distance(probes, points, hull)).max()),
                inside_median_m=float(np.median(measured[-2*n:-n])), outside_median_m=float(np.median(measured[-n:])),
                paired_volume_error_fractions=volume_errors)
