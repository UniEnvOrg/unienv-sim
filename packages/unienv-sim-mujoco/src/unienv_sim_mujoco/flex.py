"""MuJoCo point-DOF flexes: shared topology, native collisions and elasticity."""
import math
from dataclasses import dataclass

import numpy as np
from unienv_sim.assets import initial_deformable_state, rest_geometry
from unienv_sim.state import fields as f

from .model import mj, native_id

FLEX_KINDS = frozenset({"rod", "cloth", "volume"})


@dataclass
class Flex:
    spec: object
    rest: object
    name: str
    origin: np.ndarray
    anchors: tuple
    id: int = -1
    vertices: slice | None = None
    q: np.ndarray | None = None
    v: np.ndarray | None = None
    equalities: tuple = ()

    def bind(self, model):
        self.id = native_id(model, "flex", self.name)
        self.vertices = slice(model.flex_vertadr[self.id], model.flex_vertadr[self.id] + len(self.rest.vertices))
        jids = np.array([[native_id(model, "joint", f"{self.name}:{i}:{axis}") for axis in range(3)]
                         for i in range(len(self.rest.vertices))])
        self.q, self.v = model.jnt_qposadr[jids], model.jnt_dofadr[jids]
        self.equalities = tuple((vertex, entity, link, native_id(model, "equality", name))
                                for vertex, entity, link, name in self.anchors)


def _material(d, rest, backend):
    kind, m = d.representation, d.material
    radius = m.radius if m.radius is not None else (.5 * m.thickness if kind == "cloth" and m.thickness else .005)
    thickness = m.thickness if m.thickness is not None else 2 * radius
    young = m.youngs_modulus if m.youngs_modulus is not None else 1e4
    poisson = m.poisson_ratio if m.poisson_ratio is not None else .25
    if kind == 'cloth' and m.stretch_stiffness is not None:
        young = m.stretch_stiffness / thickness
    if kind == "cloth" and m.shear_stiffness is not None:
        # For an isotropic membrane, the integrated shear G*t determines nu.
        if m.shear_stiffness <= 0:
            raise ValueError(f"{backend}: {d.name!r} needs positive membrane shear stiffness")
        derived = young * thickness / (2 * m.shear_stiffness) - 1
        if not -1. < derived < .5 or (m.poisson_ratio is not None and not math.isclose(poisson, derived)):
            raise ValueError(f"{backend}: {d.name!r} cloth shear is inconsistent with isotropic elasticity")
        poisson = derived
    options = dict(radius=radius, young=young, poisson=poisson, shear=0., thickness=thickness, damping=m.damping)
    override = {**m.overrides.get("mujoco", {}), **m.overrides.get(backend, {})}
    # The soft contact constraint has its own response, separate from bulk E
    # and Rayleigh damping. MuJoCo mixes this solref with the opposing geom.
    contact = (override.pop("contact_time_constant", None), override.pop("contact_damping_ratio", None))
    for key, value in zip(("contact_time_constant", "contact_damping_ratio"), contact):
        if value is not None and (not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0):
            raise ValueError(f"{backend}: {d.name!r} flex {key} must be finite and positive")
    if bad := override.keys() - options.keys():
        raise ValueError(f"{backend}: {d.name!r} unknown flex material overrides {sorted(bad)}")
    options.update(override)
    for key, value in options.items():
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{backend}: {d.name!r} flex material option {key} must be finite")
    if not all(options[key] > 0 for key in ("radius", "young", "thickness")) or options["damping"] < 0 or options["shear"] < 0:
        raise ValueError(f"{backend}: {d.name!r} flex dimensions and Young's modulus must be positive; damping and shear must be nonnegative")
    if not -1 < options["poisson"] < .5:
        raise ValueError(f"{backend}: {d.name!r} flex Poisson ratio must be in (-1, .5)")
    if contact != (None, None):
        # Match MjSpec's positive-format defaults for omitted components.
        options["solref"] = tuple(default if value is None else value
                                  for default, value in zip((.02, 1.), contact))
    radius, thickness = options['radius'], options['thickness']
    if kind == "cloth" and m.bend_stiffness is not None:
        if any(key in override for key in ("thickness", "young")):
            raise ValueError(f"{backend}: {d.name!r} cannot combine bend_stiffness with a native thickness/Young override")
        if m.bend_stiffness <= 0 or young <= 0:
            raise ValueError(f"{backend}: {d.name!r} needs positive bending and membrane stiffness for elastic cloth")
        # E*t is held constant while E*t^3/(12*(1-nu^2)) fits bending.
        elastic_thickness = math.sqrt(12 * (1-options["poisson"]**2) * m.bend_stiffness/(young*thickness))
        options["young"] *= thickness / elastic_thickness
        options["thickness"] = elastic_thickness
    if kind == "cloth":
        options["elastic2d"] = 3
    if kind == "volume":
        options["elastic3d"] = 1
    return options, _vertex_masses(rest, kind, radius, thickness, m.density)


def _vertex_masses(rest, kind, radius, thickness, density):
    e = rest.elements
    v = rest.vertices[e]
    if kind == "rod":
        size = np.linalg.norm(v[:, 1] - v[:, 0], axis=1) * math.pi * radius**2
    elif kind == "cloth":
        size = .5 * np.linalg.norm(np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0]), axis=1) * thickness
    else:
        size = np.linalg.det(v[:, 1:]-v[:, :1])/6
    return np.bincount(e.ravel(), weights=np.repeat((density * size) / e.shape[1], e.shape[1]), minlength=len(rest.vertices))


def _rod_length_constraint(d, rest, masses, backend):
    axial = d.material.stretch_stiffness
    if axial is None:
        return (.006, 1.), (.99, .999, .0001, .5, 2.)
    if not math.isfinite(axial) or axial <= 0:
        raise ValueError(f"{backend}: {d.name!r} needs positive finite rod axial stiffness")
    # Each edge of rest length L has a spring constant EA/L. A flex has one
    # equality solref, not one per edge: use the series compliance weighted
    # by effective edge mass. A high, flat impedance limits regularization.
    edges = rest.elements
    lengths = np.linalg.norm(rest.vertices[edges[:, 1]] - rest.vertices[edges[:, 0]], axis=1)
    if np.any(~np.isfinite(masses[edges]) | (masses[edges] <= 0.)) or np.any(lengths <= 0.):
        raise ValueError(f"{backend}: {d.name!r} needs positive vertex masses and edge lengths for axial stiffness")
    inv_mass = (1 / masses[edges]).sum(axis=1)
    rate = axial * inv_mass.sum() / lengths.sum()
    impedance = .995
    # In steady state r = a_unconstrained * (1 - d) / stiffness.
    # Scale the damping along with the restoring acceleration.
    scale = impedance * (1 - impedance)
    return (-rate * scale, -2 * math.sqrt(rate) * scale), (impedance, impedance, .001, .5, 2.)


def attach_flexes(mjs, scene, assets, parts, sample, backend, render_only, *, flex_factory=Flex):
    result = {}
    for i, d in enumerate(scene.deformables):
        if d.representation not in FLEX_KINDS:
            raise ValueError(f"{backend}: cannot build {d.representation} for {d.name!r}")
        rest = rest_geometry(assets[d.name].ir, d.representation)
        origin = initial_deformable_state(d, rest, sample.values[d.name]["pose"][:1])[f.VERTEX_POS][0]
        name = f"__unienv_flex{i}"
        options, masses = _material(d, rest, backend) if not render_only else ({"radius": d.material.radius or .005}, np.ones(len(origin)))
        vertbody = []
        for j, (xyz, mass) in enumerate(zip(origin, masses)):
            body = mjs.worldbody.add_body(name=f"{name}:{j}", pos=xyz, mass=float(mass),
                                         inertia=[max(1e-12, float(mass) * options['radius']**2 * .4)]*3)
            vertbody.append(body.name)
            for axis, vector in enumerate(np.eye(3)):
                body.add_joint(name=f"{body.name}:{axis}", type=mj.mjtJoint.mjJNT_SLIDE, axis=vector,
                               damping=0.)
        collide = int(not render_only)
        mjs.add_flex(name=name, dim=rest.elements.shape[1]-1, elem=rest.elements.ravel(),
                     vertbody=vertbody, vert=np.zeros(origin.size), contype=collide, conaffinity=collide,
                     rgba=d.color, flatskin=1, friction=(d.friction if d.friction is not None else 1., .005, .0001),
                     selfcollide=mj.mjtFlexSelf.mjFLEXSELF_AUTO if d.self_collision and collide else mj.mjtFlexSelf.mjFLEXSELF_NONE,
                     **options)
        anchors = []
        if not render_only:
            if d.representation == "rod":
                solref, solimp = _rod_length_constraint(d, rest, masses, backend)
                mjs.add_equality(name=f"{name}:length", type=mj.mjtEq.mjEQ_FLEX,
                                 objtype=mj.mjtObj.mjOBJ_FLEX, name1=name, data=np.zeros(12),
                                 solref=solref, solimp=solimp)
            for attachment in d.attachments:
                p = parts[attachment.entity]
                target = p.body_name(attachment.link)
                for j in attachment.vertex_ids:
                    key = f"{name}:pin:{j}"
                    mjs.add_equality(name=key, type=mj.mjtEq.mjEQ_CONNECT, objtype=mj.mjtObj.mjOBJ_BODY,
                                     name1=vertbody[j], name2=target, data=np.zeros(12), solref=(.008, 1.),
                                     solimp=(.99, .999, .0001, .5, 2.))
                    anchors.append((j, attachment.entity, attachment.link, key))
        result[d.name] = flex_factory(d, rest, name, origin, tuple(anchors))
    return result


def configure_flex(spec, flexes, options):
    """Enforce discrete integration and CG for anchored flexes and rods."""
    if not flexes:
        return
    values = options.get("option", {})
    integrator = values.get("integrator", options.get("integrator", "discrete"))
    if str(integrator).lower() != "discrete":
        raise ValueError("Native elastic flexes require the discrete integrator")
    spec.option.integrator = mj.mjtIntegrator.mjINT_DISCRETE
    if any(flex.anchors or flex.spec.representation == "rod" for flex in flexes.values()):
        solver = spec.option.solver
        spec.option.solver = mj.mjtSolver.mjSOL_CG
        if "solver" in values and solver != spec.option.solver:
            raise ValueError("option.solver: native anchored flexes and rods require CG")
