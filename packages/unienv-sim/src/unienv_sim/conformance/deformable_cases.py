"""Standard fixtures and SI measurements for deformable material calibration."""
from dataclasses import replace
import math

import numpy as np

from unienv_sim import (Asset, Attachment, ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec,
                        ParticleBlock, PhysicsSpec, Pose, RobotSpec, Rod, SceneSpec, VolumeGrid, make_world)
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Joint, Link, Sphere
from unienv_sim.assets.calibration import (REFERENCES, cache_calibration, calibration_inputs, channel_relative_rmse,
                                           fit_calibration)

from .scenes import host, initialize


CATEGORIES = {"cloth_sag": "cloth", "cloth_drape": "cloth", "rod_cantilever": "rod", "rod_cantilever_static": "rod", "volume_compression": "volume",
              "volume_bounce": "volume", "dam_break": "liquid", "angle_of_repose": "granular"}


def _body(name, geometry, at, *, mass=None):
    inertia = Inertial(mass or 1., inertia=(.002, .002, .002, 0, 0, 0))
    return ObjectSpec(name, Asset(AssetIR(name, "body", (Link("body", inertia, collisions=(CollisionGeom("solid", geometry),)),))),
                      fixed=mass is None, pose=Pose(at))


def _floor():
    return _body("floor", Box((3., 3., .1)), (0., 0., -.05))


def _particle_box():
    return [_floor(), _body("sideA", Box((2.8, .05, .75)), (0., .32, .35)),
            _body("sideB", Box((2.8, .05, .75)), (0., -.32, .35)),
            _body("endA", Box((.05, .65, .75)), (1.35, 0., .35)),
            _body("endB", Box((.05, .65, .75)), (-1.35, 0., .35))]


def _compression_platen(mass):
    # A vertical guide carries the lateral loads, not the specimen. Gravity
    # supplies a known force; joint damping removes the platen's own ringing.
    platen = Link("platen", Inertial(mass, inertia=(.002, .002, .002, 0, 0, 0)),
                  collisions=(CollisionGeom("face", Box((.27, .27, .03))),))
    slide = Joint("vertical", "prismatic", "base", "platen", Pose((0, 0, .16)),
                  axis=(0., 0., 1.), damping=14.)
    return RobotSpec("load", Asset(AssetIR("guided_platen", "base", (Link("base"), platen), (slide,))))


def calibration_scene(case, material, *, platen_mass=.75, drop_height=.35):
    """Return a fixed fixture and its sampling times (seconds)."""
    kind = CATEGORIES[case]
    robots = []
    times = np.linspace(.05, 1.2, 24)
    if kind == "cloth":
        source = ClothGrid((.28, .28), (5, 5))
        if case == "cloth_sag":
            objects = [_body("mount", Box((.02, .02, .02)), (-.25, 0., 1.))]
            d = DeformableSpec("sample", kind, source, material, Pose((0., 0., 1.)),
                               attachments=[Attachment([0, 4], "mount", "body")])
        else:
            objects = [_body("sphere", Sphere(.085), (0., 0., .50))]
            d = DeformableSpec("sample", kind, source, material, Pose((0., 0., .61)), friction=.45)
    elif kind == "rod":
        if case == "rod_cantilever_static":
            times = np.linspace(4.5, 5., 11)
        objects = [_body("mount", Box((.02, .02, .02)), (-.12, 0., .65))]
        d = DeformableSpec("sample", kind, Rod(.24, 7), material, Pose((0., 0., .65)),
                           attachments=[Attachment([0, 1], "mount", "body")])
    elif kind == "volume":
        objects = [_floor()]
        if case == "volume_compression":
            source = VolumeGrid((.16, .16, .12), (3, 3, 3))
            d = DeformableSpec("sample", kind, source, material, Pose((0., 0., .065)))
            robots.append(_compression_platen(platen_mass))
            # Fit the plateau, not ill-aligned transient contact impulses.
            times = np.arange(16) * .02 + .90
        else:
            # Canonical low-resolution solid ball, not a backend-generated FEM grid.
            import trimesh
            from unienv_sim.assets import TriangleMesh, VisualGeom

            mesh = trimesh.creation.icosphere(subdivisions=1, radius=.075)
            geom = TriangleMesh(tuple(map(tuple, mesh.vertices)), tuple(map(tuple, mesh.faces)))
            source = Asset(AssetIR("soft_ball", "surface", (Link("surface", visuals=(VisualGeom("surface", geom),)),)))
            d = DeformableSpec("sample", kind, source, material, Pose((0., 0., drop_height)))
            # Focus on first contact and rebound; the common free-fall would
            # otherwise dilute errors. Sample at 400 Hz to resolve thickness.
            impact = math.sqrt(2 * (drop_height - .075) / 9.81)
            times = np.arange(145) * .0025 + impact - .015
    else:
        objects = _particle_box()
        # Dam break is the instantaneous release of an initially confined column.
        # The granular case deposits a narrow column onto the floor and measures
        # the settled slope relative to its centre instead of a peak particle.
        size, at = ((.27, .43, .39), (-.95, 0., .205)) if kind == "liquid" else ((.18, .18, .47), (0., 0., .27))
        d = DeformableSpec("sample", "particles", ParticleBlock(size), material, Pose(at),
                           particle_kind=kind, max_particles=256, topology_seed=17)
    return SceneSpec(.005, robots=robots, objects=objects, deformables=[d], physics=PhysicsSpec()), times


def _measure(case, points, rest):
    z = points[:, 2]
    if case == "cloth_sag":
        return [rest[:, 2].mean()-z.mean(), rest[:, 2].max()-z.min()]
    if case == "cloth_drape":
        return [np.ptp(z), np.quantile(z, .25)]
    if CATEGORIES[case] == "rod":
        return [rest[-1, 2]-z[-1]]
    if case == "volume_compression":
        # Follow the authored end-face IDs rather than whichever two vertices
        # happen to be extrema. Translation and edge outliers are not strain.
        rz = rest[:, 2]
        top, bottom = np.isclose(rz, rz.max()), np.isclose(rz, rz.min())
        return [(rz[top].mean() - rz[bottom].mean()) - (z[top].mean() - z[bottom].mean())]
    if case == "volume_bounce":
        return [z.mean(), np.ptp(z)]
    if case == "dam_break":
        return [np.quantile(points[:, 0], .95) - np.quantile(rest[:, 0], .95)]
    xy = points[:, :2] - np.median(points[:, :2], axis=0)
    r = np.linalg.norm(xy, axis=1)
    inner, outer = r < np.quantile(r, .35), r > np.quantile(r, .7)
    return [math.atan2(max(0., np.quantile(z[inner], .8)-np.quantile(z[outer], .8)),
                       np.median(r[outer])-np.median(r[inner]))]


def trace(backend, case, material, *, device=None, timestep=None, platen_mass=.75, drop_height=.35):
    """Step a native world and record the specified observable at fixed physical times."""
    scene, times = calibration_scene(case, material, platen_mass=platen_mass, drop_height=drop_height)
    if timestep is None and CATEGORIES[case] == "volume":
        timestep = .0005  # same resolved step for FEM/flex; subdivides control_dt
    options = {} if timestep is None else {"timestep": timestep}
    world = make_world(scene, physics=backend, num_envs=1, seed=73, device=device, options=options)
    try:
        initialize(world, seed=73)
        particles = scene.deformables[0].representation == "particles"
        position_key = "pos" if particles else "vertex_pos"

        def points():
            state = world.state()["sample"]
            p = host(state[position_key])[0]
            if particles:
                p = p[host(state["active"])[0]]
            if len(p) < 2 or not np.isfinite(p).all():
                raise ValueError(f"{backend}: {case} lost the material or produced nonfinite state")
            return p

        initial = points().copy()
        samples = []
        advanced = 0.
        for t in times:
            while advanced + world.world_timestep/2 < t:
                advanced += world.step()
            samples.append(_measure(case, points(), initial))
        return np.asarray(samples, dtype=np.float64)
    finally:
        world.close()


def calibrate(backend, cases, material, parameters, *, reference=None, max_evaluations=16,
              device=None, reference_device=None, reference_trace=None, reference_versions=None):
    """Fit nominal fixtures; validate volume responses at two held-out loads/heights."""
    if reference_trace is None:
        reference_trace = trace
    cases = tuple(cases)
    refs = {REFERENCES[k] for k in cases}
    if not cases or (reference is None and len(refs) != 1):
        raise ValueError("Fit a nonempty suite with one reference backend")
    reference = reference or refs.pop()
    validation = {"volume_compression": (dict(platen_mass=.25), dict(platen_mass=1.5)),
                  "volume_bounce": (dict(drop_height=.25), dict(drop_height=.45))}
    held_out = {f"{case}/{key}={value:g}": (case, cfg)
                for case in cases for cfg in validation.get(case, ()) for key, value in cfg.items()}
    document = {**calibration_inputs(backend, reference, cases, material, parameters), "max_evaluations": max_evaluations,
                "device": None if device is None else str(device),
                "reference_device": None if reference_device is None else str(reference_device),
                "held_out": held_out}

    if reference_versions is not None:
        document["versions"][reference] = tuple(reference_versions)

    def generate():
        def patch(values):
            return replace(material, overrides={**material.overrides,
                           backend: {**material.overrides.get(backend, {}), **values}})

        targets = {case: reference_trace(reference, case, material, device=reference_device) for case in cases}
        held_targets = {label: reference_trace(reference, case, material, device=reference_device, **cfg)
                        for label, (case, cfg) in held_out.items()}

        def measure(values):
            return {case: trace(backend, case, patch(values), device=device) for case in cases}

        fit = fit_calibration(measure, targets, parameters, backend=backend, reference=reference,
                              max_evaluations=max_evaluations)
        held_base, held_fit = {}, {}
        baseline = patch({key: limits[0] for key, limits in parameters.items()})
        fitted = patch(fit.overrides)
        for label, (case, cfg) in held_out.items():
            target = held_targets[label]
            held_base[label] = channel_relative_rmse(trace(backend, case, baseline, device=device, **cfg), target)
            held_fit[label] = channel_relative_rmse(trace(backend, case, fitted, device=device, **cfg), target)
        return replace(fit, validation_channel_relative_rmse=held_fit, baseline_validation_channel_relative_rmse=held_base)

    return cache_calibration(document, generate)


def material_for(case):
    # The 256-sample dam column has ~5–6 cm spacing. A diameter of 1.8 cm
    # leaves it below SPH's supported neighbour density; use 6 cm instead.
    return DeformableMaterial(density=900., youngs_modulus=1e7 if case == "rod_cantilever_static" else 2e4, poisson_ratio=.25,
                              radius=.03 if case == "dam_break" else .009,
                              thickness=.004 if case.startswith("cloth") else None, damping=.05 if case == "rod_cantilever_static" else .003)
