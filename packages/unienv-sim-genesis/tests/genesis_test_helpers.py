"""Small canonical box fixtures used in Genesis-specific probes."""

from unienv_sim.assets import Box, CollisionGeom, Inertial, Link, VisualGeom


def box_link(name, size=(.2, .2, .2), mass=.5, *, visible=True, collision=True,
             visual_name="v", collision_name="c"):
    box = Box(size)
    return Link(name, Inertial(mass, inertia=(.01, .01, .01, 0., 0., 0.)),
                (VisualGeom(visual_name, box),) if visible else (),
                (CollisionGeom(collision_name, box),) if collision else ())
