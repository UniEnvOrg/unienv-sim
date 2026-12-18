"""Shared native and cubemap fisheye alignment, independent of any simulator's projection utilities."""
from functools import lru_cache

import numpy as np
from scipy.spatial.transform import Rotation
from unienv_sim import (
    Asset,
    CameraSpec,
    Distortion,
    DomeLight,
    Intrinsics,
    Lighting,
    ObjectSpec,
    Pose,
    SceneSpec,
    make_world,
)
from unienv_sim.assets import (
    AssetIR,
    Box,
    CollisionGeom,
    Inertial,
    Link,
    PBRMaterial,
    Sphere,
    TriangleMesh,
    VisualGeom,
)
from unienv_sim.cameras.lens import rays, rays_project
from unienv_sim.conformance.scenes import host, initialize

# Five planes; rotate the grids in-plane to avoid axis-locked sampling artifacts.
BOARDS = ((0, 0, 26), (70, 0, 19), (-70, 0, -34), (0, 40, -27), (0, -40, 31))
CELL = .08
SIDE = 6
BALLS = ((-.65, -.31, 1.08), (.68, -.27, 1.13), (-.74, .32, 1.03))
RADIUS = .155
CUBE = (.68, .36, 1.16)
EXTENT = .15


def _object(name, geom, center, rotation=None, visuals=()):
    link = Link("body", Inertial(1., inertia=(.04, .04, .04, 0., 0., 0.)),
                visuals=visuals or (VisualGeom("surface", geom, material=PBRMaterial(base_color=(.3, .6, .8, 1.))),),
                collisions=(CollisionGeom("shape", geom),))
    if rotation is None:
        rotation = Rotation.identity()
    pose = Pose(tuple(center), tuple(np.roll(rotation.as_quat(), 1)))
    return ObjectSpec(name, Asset(AssetIR(name, "body", (link,))), pose=pose, fixed=True)


def _boards(square):
    for angles in BOARDS:
        rotation = Rotation.from_euler('YXZ', angles, degrees=True)
        yield rotation, rotation.apply([0., 0., 1.2]), CELL
    if square:
        # Four more boards completely behind the camera, in the corners.
        for x in (-1., 1.):
            for y in (-1., 1.):
                yield Rotation.from_euler('Y', 90*x, degrees=True), np.array([x*.76, y*.38, -.096]), .032


@lru_cache(maxsize=1)
def _sphere():
    # Use identical, explicit visual triangles rather than testing how each
    # renderer tessellates a USD sphere (several mm at this scale).
    from trimesh.creation import icosphere

    mesh = icosphere(subdivisions=3, radius=RADIUS)
    return TriangleMesh(tuple(map(tuple, mesh.vertices.tolist())), tuple(map(tuple, mesh.faces.tolist())))


def _tiles(cell):
    tiles = []
    for i, j in np.ndindex(SIDE, SIDE):
        shade = .92 if (i + j) % 2 else .005
        pose = Pose(((i + .5 - SIDE/2)*cell, (j + .5 - SIDE/2)*cell, 0.))
        tiles.append(VisualGeom(f"tile{i}_{j}", Box((cell, cell, .01)), pose,
                                PBRMaterial(base_color=(shade, shade, shade, 1.))))
    return tuple(tiles)


def alignment_scene(route, scale, coefficients, focal=None):
    surface = VisualGeom("sphere", _sphere(), material=PBRMaterial(base_color=(.3, .6, .8, 1.)))
    objects = [_object(f"ball{i}", Sphere(RADIUS), p, visuals=(surface,)) for i, p in enumerate(BALLS)]
    objects.append(_object("cube", Box((2 * EXTENT,) * 3), CUBE))
    for i, (rotation, center, cell) in enumerate(_boards(focal is not None)):
        objects.append(_object(f"board{i}", Box((cell*SIDE, cell*SIDE, .01)),
                               center + rotation.apply([0, 0, .005]), rotation, _tiles(cell)))
    camera = CameraSpec("lens", (int(1280 * scale), int(720 * scale)),
                        Intrinsics(focal or 502.3, focal or 332.7, 639.5, 359.5).scaled(scale),
                        distortion=Distortion("equidistant", coefficients, max_angle=94. if focal is None else None),
                        outputs=dict.fromkeys(("rgb", "range", "depth", "seg_entity"), route))
    return SceneSpec(.02, objects=objects, cameras=[camera],
                     lighting=Lighting(dome=DomeLight(intensity=240., visible=False), lights=()))


def capture(scene, backend, **options):
    world = make_world(scene, physics=backend, num_envs=1, **options)
    try:
        initialize(world)
        pipe = world.render_pipeline
        frames = pipe.render(["lens"])["lens"]
        labels = pipe.segmentation_labels("lens", "entity")
        effective = pipe.output_camera("lens", "range")
        metadata = pipe.output_metadata("lens", "range")
        limits = world.build_report()["lens_limits"]["lens"][metadata["renderer"]]
        assert all(metadata[key] == value for key, value in limits.items())
        assert metadata['lens_route'] == ('cubemap' if metadata['backend_lens_path'] == 'cubemap' else 'native')
        if effective.distortion != scene.cameras[0].distortion:
            assert 'backend_lens_rule' in metadata
        return {k: host(v)[0].copy() for k, v in frames.items()}, {v: k for k, v in labels.items()}
    finally:
        world.close()


def _mesh_distance(directions, center):
    # For a convex triangle mesh the intersection interval is the intersection
    # of its oriented triangle half-spaces. Bound peak memory by chunking rays.
    a, b, c = (np.asarray(_sphere().vertices)[np.asarray(_sphere().faces)] + center).transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    bound = (normal * a).sum(-1)
    result = []
    for start in range(0, len(directions), 512):
        dot = directions[start:start+512] @ normal.T
        with np.errstate(divide='ignore'):
            t = bound / dot
        enter = np.where(dot < 0, t, -np.inf).max(-1)
        leave = np.where(dot > 0, t, np.inf).min(-1)
        result.append(np.where(enter <= leave, enter, np.inf))
    return np.concatenate(result)


def _intersections(camera, labels):
    """Nearest analytic hits for the disjoint test objects, in camera coordinates."""
    dirs, valid = rays(camera.resolution, camera.intrinsics, camera.distortion)
    d = dirs.astype(float)
    distance = np.full(valid.shape, np.inf)
    ids = np.zeros(valid.shape, dtype=int)

    def add(name, t, hit):
        closer = hit & (t > 0) & (t < distance) & valid
        distance[closer] = t[closer]
        ids[closer] = labels[name]

    for i, center in enumerate(BALLS):
        b = d @ center
        discriminant = b*b - (np.dot(center, center) - RADIUS**2)
        # A smooth sphere bounds the triangle mesh; test only candidate rays.
        candidate = (discriminant > 0) & (b > 0)
        t = np.full_like(distance, np.inf)
        t[candidate] = _mesh_distance(d[candidate], center)
        add(f'ball{i}', t, candidate)
    with np.errstate(divide='ignore'):
        a, b = (np.asarray(CUBE) - EXTENT) / d, (np.asarray(CUBE) + EXTENT) / d
        near = np.minimum(a, b).max(-1)
        add('cube', near, near < np.maximum(a, b).min(-1))
        for i, (rotation, center, cell) in enumerate(_boards(camera.intrinsics.fx == camera.intrinsics.fy)):
            local = d @ rotation.as_matrix()
            offset = rotation.inv().apply(center)
            t = offset[2] / local[..., 2]
            hit = t[..., None] * local[..., :2] - offset[:2]
            add(f'board{i}', t, np.abs(hit).max(-1) < cell * SIDE/2)
    return distance, ids, dirs, valid


def _corners(camera, rgb):
    """Localize each interior checker crossing from gradient lines in the rendered image."""
    from scipy.ndimage import gaussian_filter

    _, valid = rays(camera.resolution, camera.intrinsics, camera.distortion)
    gray = gaussian_filter(rgb.mean(-1), .65)
    dy, dx = np.gradient(gray)
    expected, observed = [], []
    k = camera.intrinsics
    for rotation, center, cell in _boards(k.fx == k.fy):
        radius = min(10, max(3, round(k.fy * cell / np.linalg.norm(center) * .43)))
        y, x = np.mgrid[-radius:radius+1, -radius:radius+1]
        points = np.stack([x.ravel(), y.ravel()], axis=1)
        corners = [[cell*(i-SIDE/2), cell*(j-SIDE/2), 0.] for i in range(1, SIDE) for j in range(1, SIDE)]
        pixels = rays_project(center + rotation.apply(corners), camera.intrinsics, camera.distortion)
        for pixel in pixels:
            if not np.isfinite(pixel).all():
                continue
            u, v = np.rint(pixel).astype(int)
            if not (radius < u < rgb.shape[1]-radius and radius < v < rgb.shape[0]-radius):
                continue
            region = np.s_[v-radius:v+radius+1, u-radius:u+radius+1]
            if not valid[region].all():
                continue
            gradients = np.stack([dx[region].ravel(), dy[region].ravel()], axis=1)
            # Crossings are the least-squares intersection of tangents to the two edges.
            offset = np.zeros(2)
            for _ in range(6):
                r2 = ((points-offset)**2).sum(-1)
                weight = np.exp(-r2 / (.55*radius)**2)
                g = gradients * weight[:, None]
                offset = np.linalg.solve(g.T @ gradients, g.T @ (points * gradients).sum(-1))
            expected.append(pixel)
            observed.append(offset + [u, v])
    return np.array(expected), np.array(observed)


def metrics(camera, frames, labels):
    from scipy.ndimage import binary_erosion, maximum_filter, minimum_filter

    expected, observed = _corners(camera, frames['rgb'])
    delta = observed - expected
    errors = np.linalg.norm(delta, axis=1)
    distance, ids, dirs, valid = _intersections(camera, labels)
    seg = frames['seg_entity']
    good = (maximum_filter(ids, size=3) == minimum_filter(ids, size=3)) & valid
    ious = {}
    for name in ('ball0', 'ball1', 'ball2', 'cube'):
        actual = seg == labels[name]
        truth = ids == labels[name]
        ious[name] = (actual & truth & good).sum() / ((actual | truth) & good).sum()
    interior = binary_erosion(good, structure=np.ones((3, 3))) & (ids > 0) & (ids != labels['cube'])
    r = frames['range'][interior]
    error = np.abs(r - distance[interior])
    z = frames['depth'][interior]
    ray_z = dirs[..., 2][interior]
    rear = ray_z <= 0
    # Missing an interior ray (e.g. a subpixel crack between two tiles)
    # remains an infinite range error. Z/range is defined only for hits.
    hit = np.isfinite(r)
    assert np.isposinf(r[~hit]).all() and np.isposinf(z[~hit]).all()
    assert np.isnan(z[rear & hit]).all()
    forward = ~rear & hit
    z_error = np.abs(z[forward] / (r[forward] * ray_z[forward]) - 1)
    if rear.any():
        truth = (ids > 0) & (dirs[..., 2] <= 0)
        actual = (seg > 0) & (dirs[..., 2] <= 0)
        ious['rear'] = (actual & truth & good).sum() / ((actual | truth) & good).sum()
    return dict(rear=int((rear & hit).sum()), corners=len(errors), median_px=np.median(errors), max_px=errors.max(),
                offset=delta.mean(0).tolist(), median_mm=1000*np.median(error), p99_mm=1000*np.percentile(error, 99),
                z_relative=float(np.max(z_error)), iou=ious, masked=bool((seg[~valid] == -1).all()))


def seam_grids():
    """One grid normal to each cube-edge midpoint, with bars crossing the seam."""
    for i, j in ((0, 1), (1, 2), (2, 0)):
        for a in (-1, 1):
            for b in (-1, 1):
                x, y = a*np.eye(3)[i], b*np.eye(3)[j]
                normal = (x + y) / np.sqrt(2.)
                across = (x - y) / np.sqrt(2.)
                rotation = Rotation.from_matrix(np.stack((across, np.cross(normal, across), normal), axis=1))
                yield rotation, normal


def seam_scene(route):
    bars = []
    for i, y in enumerate((-.10, 0., .10)):
        bars.append(VisualGeom(f'bar{i}', Box((.44, .05, .01)), Pose((0., y, 0.)),
                               PBRMaterial(base_color=(.8, .6, .3, 1.))))
    objects = [_object(f'grid{i}', Box((.44, .25, .01)), 1.005*normal, rotation, tuple(bars))
               for i, (rotation, normal) in enumerate(seam_grids())]
    camera = CameraSpec('lens', (800, 800), Intrinsics(128., 128., 399.5, 399.5),
                        distortion=Distortion('equidistant', (0.,)*4),
                        outputs=dict.fromkeys(('rgb', 'range', 'depth', 'seg_entity'), route))
    return SceneSpec(.02, objects=objects, cameras=[camera],
                     lighting=Lighting(dome=DomeLight(intensity=240., visible=False), lights=()))
