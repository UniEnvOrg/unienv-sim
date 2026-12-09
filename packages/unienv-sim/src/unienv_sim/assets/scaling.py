"""Uniform scaling of IR geometry and length-valued dynamics."""
from dataclasses import replace
from math import isfinite

from ..scene.spec import Pose
from ._resources import replace_ir
from .ir import Box, Capsule, Cylinder, Ellipsoid, Mesh, Plane, Sphere, TriangleMesh


def scale_ir(ir, factor, *, preserve_density=False):
    """Resize an asset, keeping mass by default (or density for ObjectSpec.scale)."""
    if not isfinite(factor) or factor <= 0:
        raise ValueError("asset scale must be positive")
    if factor == 1:
        return ir

    if any(a.kind == 'pid' for a in ir.actuators):
        raise ValueError('Scaling a PID actuator is not represented')

    def vec(v, s=factor):
        return tuple(x * s for x in v)

    def pose(p):
        return Pose(vec(p.position), p.quat)

    def geom(g):
        s = g.geometry
        if isinstance(s, (Capsule, Cylinder)):
            s = replace(s, radius=s.radius*factor, length=s.length*factor)
        elif isinstance(s, Sphere):
            s = replace(s, radius=s.radius*factor)
        elif isinstance(s, (Plane, Box)):
            s = replace(s, size=vec(s.size))
        elif isinstance(s, Mesh):
            s = replace(s, scale=vec(s.scale))
        elif isinstance(s, Ellipsoid):
            s = replace(s, radii=vec(s.radii))
        elif isinstance(s, TriangleMesh):
            s = replace(s, vertices=tuple(map(vec, s.vertices)))
        return replace(g, origin=pose(g.origin), geometry=s)

    mass_factor = factor**3 if preserve_density else 1.

    def link(l):
        i = l.inertial
        return replace(l, inertial=replace(i, mass=i.mass*mass_factor, com=vec(i.com),
                                               inertia=vec(i.inertia, mass_factor*factor**2)) if i else None,
                       collisions=tuple(geom(g) for g in l.collisions), visuals=tuple(geom(g) for g in l.visuals))

    def joint(j):
        kw = dict(origin=pose(j.origin))
        if hasattr(j, "pivot"):
            kw["pivot"] = vec(j.pivot)
        if j.type == "prismatic":
            kw["default_position"] = j.default_position * factor
            kw["springref"] = j.springref * factor
            if j.limits:
                l = j.limits
                kw["limits"] = replace(l, lower=l.lower*factor, upper=l.upper*factor,
                                       velocity=l.velocity*factor if l.velocity is not None else None,
                                       planning_velocity=l.planning_velocity*factor if l.planning_velocity is not None else None)
        return replace(j, **kw)

    units = {j.name: factor if j.type == "prismatic" else 1. for j in ir.joints}
    return replace_ir(ir, links=tuple(link(l) for l in ir.links), joints=tuple(joint(j) for j in ir.joints),
                      keyframes={name: {j: q * units[j] for j, q in row.items()} for name, row in ir.keyframes.items()},
                      frames=tuple(replace(f, origin=pose(f.origin)) for f in ir.frames),
                      loop_closures=tuple(replace(c, anchor_a=pose(c.anchor_a), anchor_b=pose(c.anchor_b)) for c in ir.loop_closures),
                      couplings=tuple(replace(c, offset=c.offset * units.get(c.follower, 1.),
                                              multiplier=c.multiplier * units.get(c.follower, 1.) / units.get(c.leader, 1.)) for c in ir.couplings),
                      tendons=tuple(replace(t, joints=tuple((j, coef / units.get(j, 1.)) for j, coef in t.joints)) for t in ir.tendons),
                      actuators=tuple(replace(a, ctrl_range=vec(a.ctrl_range, units.get(a.joint, 1.))
                                              if a.ctrl_range is not None and a.kind in ("position", "velocity") else a.ctrl_range,
                                              velocity_limit=a.velocity_limit * units.get(a.joint, 1.)
                                              if a.velocity_limit is not None else None) for a in ir.actuators))
