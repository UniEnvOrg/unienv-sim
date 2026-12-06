"""Uniform scaling of IR geometry and length-valued dynamics."""
from dataclasses import replace

from ..scene.spec import Pose
from ._resources import replace_ir
from .ir import Box, Capsule, Cylinder, Mesh, Plane, Sphere


def scale_ir(ir, factor):
    if factor <= 0:
        raise ValueError("asset scale must be positive")
    if factor == 1:
        return ir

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
        elif type(s).__name__ == "Ellipsoid":
            s = replace(s, radii=vec(s.radii))
        elif type(s).__name__ == "TriangleMesh":
            s = replace(s, vertices=tuple(map(vec, s.vertices)))
        return replace(g, origin=pose(g.origin), geometry=s)

    def link(l):
        i = l.inertial
        return replace(l, inertial=replace(i, com=vec(i.com), inertia=vec(i.inertia, factor**2)) if i else None,
                       collisions=tuple(geom(g) for g in l.collisions), visuals=tuple(geom(g) for g in l.visuals))

    def joint(j):
        kw = dict(origin=pose(j.origin))
        if hasattr(j, "pivot"):
            kw["pivot"] = vec(j.pivot)
        if j.type == "prismatic":
            kw["default_position"] = j.default_position * factor
            if j.limits:
                l = j.limits
                kw["limits"] = replace(l, lower=l.lower*factor, upper=l.upper*factor,
                                       velocity=l.velocity*factor if l.velocity is not None else None)
        return replace(j, **kw)

    units = {j.name: factor if j.type == "prismatic" else 1. for j in ir.joints}
    return replace_ir(ir, links=tuple(link(l) for l in ir.links), joints=tuple(joint(j) for j in ir.joints),
                      frames=tuple(replace(f, origin=pose(f.origin)) for f in ir.frames),
                      loop_closures=tuple(replace(c, anchor_a=pose(c.anchor_a), anchor_b=pose(c.anchor_b)) for c in ir.loop_closures),
                      couplings=tuple(replace(c, offset=c.offset * units[c.follower],
                                              multiplier=c.multiplier * units[c.follower] / units.get(c.leader, 1.)) for c in ir.couplings),
                      tendons=tuple(replace(t, joints=tuple((j, coef / units[j]) for j, coef in t.joints)) for t in ir.tendons),
                      actuators=tuple(replace(a, ctrl_range=vec(a.ctrl_range, units[a.joint])
                                              if a.ctrl_range is not None and a.kind in ("position", "velocity") else a.ctrl_range,
                                              velocity_limit=a.velocity_limit * units[a.joint]
                                              if a.velocity_limit is not None else None) for a in ir.actuators))
