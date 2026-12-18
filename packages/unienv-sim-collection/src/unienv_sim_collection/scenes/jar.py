"""A hollow screw-top jar and its control-boundary release latch (SI units)."""
from math import cos, isfinite, pi, sin, tan, tau
from typing import Literal

from unienv_interface.world import WorldNode
from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets.ir import (
    AssetIR, Box, CollisionFilter, CollisionGeom, ContactParams, Cylinder, EqualitySolverParameters,
    Inertial, Joint, JointCoupling, JointLimits, Link, PBRMaterial, TriangleMesh, VisualGeom,
)

_STOP = .04  # radians between release and the physical stop


def sample_jar_recipe(rng):
    """Draw keyword arguments for :func:`screw_top_jar` from a seeded NumPy Generator."""
    return dict(radius=rng.uniform(.03, .06), height=rng.uniform(.08, .18), lid_height=rng.uniform(.014, .024),
                pitch=rng.uniform(.003, .005), turns=rng.uniform(1., 1.5),
                finish=str(rng.choice(('glass', 'pet', 'amber'), p=(.45, .4, .15))),
                lid_finish=str(rng.choice(('metal', 'plastic'))), label=bool(rng.random() < .4))


def _revolve(profile, segments=64, *, knurl=()):
    """Outer wall bottom to top, then inwards and down. A zero radius is a pole."""
    vertices, faces, previous = [], [], None
    for k, (r, z) in enumerate(profile):
        ring = []
        for i in range(segments if r else 1):
            angle = tau * i / segments
            radius = r + (.0006 if i % 2 and k in knurl else 0.)
            ring.append(len(vertices))
            vertices.append((radius * cos(angle), radius * sin(angle), z))
        if len(ring) == 1:
            ring *= segments
        if previous:
            for i in range(segments):
                a, b, c, d = previous[i-1], previous[i], ring[i], ring[i-1]
                if a != b:
                    faces.append((a, b, c))
                if c != d:
                    faces.append((a, c, d))
        previous = ring
    return TriangleMesh(tuple(vertices), tuple(faces))


def _thread(radius, height, pitch, turns):
    # A rounded helical bead at the neck. Contact mechanics use the equality,
    # not triangles or an approximation to the thread's convex hull.
    vertices, faces = [], []
    n = round(72 * turns)
    for i in range(n + 1):
        angle = tau * turns * (i / n - .5) + pi / 2
        for j in range(8):
            phase = tau * j / 8
            r = radius + .0013 * cos(phase)
            z = height - .0042 - pitch * turns * (1 - i / n) + .00095 * sin(phase)
            vertices.append((r * cos(angle), r * sin(angle), z))
            if i:
                a = (i - 1) * 8 + j
                b = (i - 1) * 8 + (j + 1) % 8
                faces.extend(((a, a + 8, b + 8), (a, b + 8, b)))
    for j in range(1, 7):
        faces.extend(((0, j, j+1), (8*n, 8*n+j+1, 8*n+j)))
    return TriangleMesh(tuple(vertices), tuple(faces))


def _wall(label, inner, outer, lower, upper):
    # Overlap the ends tangentially so there are no gaps between boxes.
    count = 20
    mid = (inner + outer) / 2
    box = Box((outer - inner, 2 * outer * tan(pi / count), upper - lower))
    for i in range(count):
        a = tau * i / count
        pose = Pose((mid * cos(a), mid * sin(a), (lower + upper) / 2), (cos(a/2), 0., 0., sin(a/2)))
        yield CollisionGeom(f'{label}_{i}', box, pose)


def _inertia(mass, radius, height, z, *, hollow=False):
    axial = mass * radius**2 * (1. if hollow else .5)
    radial = axial / 2 + mass * height**2 / 12
    return Inertial(mass, (0., 0., z), (radial, radial, axial, 0., 0., 0.), source='computed')


def screw_top_jar(name: str, *, radius=.045, height=.12, lid_height=.018, pitch=.004, turns=1.25,
                  finish: Literal['glass', 'pet', 'amber'] = 'glass', lid_finish: Literal['metal', 'plastic'] = 'metal',
                  label=False, pose=Pose(), fixed=False) -> ObjectSpec:
    """Base at z=0, mouth at height. Attach :class:`JarLid` to release the lid.

    Collision: cylinder floor, box rings for the wall, shoulder and neck,
    and one cylinder for the entire knurled lid. The jar and lid exclude one
    another: the screw joint, not the decorative helical thread, couples them.
    An invisible 1 g carrier takes the hinge so the lid can have a separate
    axial slide; the slide stays on-axis even after release.
    """
    r, h, depth = radius, height, lid_height
    if (not all(map(isfinite, (r, h, depth, pitch, turns))) or r < .025 or h < .05 or not .009 <= depth < h / 2
            or pitch < .002 or turns < .25 or pitch * turns > min(depth - .005, .15)):
        raise ValueError('Invalid dimensions: require radius >= .025, height >= .05, .009 <= lid_height < height/2, '
                         'pitch >= .002, turns >= .25 and pitch*turns <= min(lid_height - .005, .15)')
    if finish not in ('glass', 'pet', 'amber') or lid_finish not in ('metal', 'plastic'):
        raise ValueError('Unknown jar or lid finish')
    glass, metal = finish != 'pet', lid_finish == 'metal'
    # Preserve transmission and IOR in the IR. On MJCF and USD PreviewSurface
    # the common glass exporter converts these linear tints to blended alpha.
    tint, roughness, ior = {
        'glass': ((.78, .96, .90), .08, 1.52),
        'pet': ((.86, .92, 1.), .17, 1.57),
        'amber': ((.96, .35, .075), .10, 1.52),
    }[finish]
    body_material = PBRMaterial(finish, (*tint, .78), roughness=roughness, alpha_mode='blend', transmission=1., ior=ior)
    edge = PBRMaterial('thick_rim', (*[c*.67 for c in tint], 1.), roughness=roughness, transmission=1., ior=ior)
    cap_material = (PBRMaterial('brushed_brass', (.76, .47, .16, 1.), metallic=.84, roughness=.32)
                    if metal else PBRMaterial('blue_pp', (.025, .115, .28, 1.), roughness=.4))
    t = .0026 if glass else .0013
    neck, cap = .82 * r, .94 * r
    shoulder = h - depth - .002
    foot = _revolve(((0., 0.), (.9*r, 0.), (.97*r, .001), (r, .004)))
    body = _revolve(((r, .004), (r, shoulder-.008),
                     (.99*r, shoulder-.005), (.95*r, shoulder-.002), (.85*r, shoulder+.001),
                     (neck, shoulder+.003), (neck, h-.001), (neck-.0004, h), (neck-t, h),
                     (neck-t, shoulder), (r-t, shoulder-.008), (r-t, .006), (.9*r, .004), (0., .004)))
    jar_mass = (tau*r*h*t + pi*r*r*.004) * (2450 if glass else 1380)
    lip = _revolve(((neck-.0002, h-.0019), (neck+.0009, h-.0018), (neck+.0014, h-.0013),
                    (neck+.0014, h-.0007), (neck+.001, h-.0002), (neck-.0004, h)))
    visuals = [VisualGeom('body', body, material=body_material), VisualGeom('foot', foot, material=edge),
               VisualGeom('lip', lip, material=edge),
               VisualGeom('thread', _thread(neck+.00075, h, pitch, turns), material=edge)]
    if label:
        paper = PBRMaterial('ivory_paper', (.91, .85, .68, 1.), roughness=.88)
        band = _revolve(((r+.0002, .19*shoulder), (r+.0002, .69*shoulder)))
        visuals.append(VisualGeom('label', band, material=paper))
    jar = Link('jar', _inertia(jar_mass, r, h, h*.46, hollow=True), visuals=tuple(visuals), collisions=(
        CollisionGeom('bottom', Cylinder(r, .004), Pose((0., 0., .002))),
        *_wall('wall', r-t, r, .004, shoulder), *_wall('shoulder', neck-t, r, shoulder, shoulder+.003),
        *_wall('neck', neck-t, neck, shoulder+.003, h)))
    # Lid origin is at the rim. Only 4 mm of the cap is above it when closed.
    z = .004 - depth
    # Turned-in rim, ribbed skirt and counterbore. Vary the top profile
    # independently of the primitive used for the grip surface.
    skirt = ((0., .0004), (neck+.0022, .0004), (neck+.0022, z), (cap-.0006, z),
             (cap, z+.0006), (cap, .0025), (cap-.0005, .0034), (cap-.001, .004))
    if metal:
        # Pressed outer bead, recessed field and central vacuum indicator.
        crown = ((.91*cap, .004), (.88*cap, .0036), (.86*cap, .0024), (.83*cap, .0021),
                 (.80*cap, .0024), (.77*cap, .003), (.30*cap, .003), (.26*cap, .0023),
                 (.22*cap, .0023), (.19*cap, .0033), (.12*cap, .0038), (0., .0039))
    else:
        # Injection-moulded cap with a shallow dome and a fine annular groove.
        crown = ((.89*cap, .0037), (.86*cap, .0028), (.84*cap, .0028), (.81*cap, .0034),
                 (.6*cap, .00365), (.35*cap, .0039), (0., .004))
    top = _revolve(skirt + crown, 144, knurl=(4, 5))
    mass = (pi*cap**2 + tau*cap*depth) * (1.4 if metal else 1.8)
    carrier = Link('lid_carrier', _inertia(.001, cap, depth, 0.))
    lid = Link('lid', _inertia(mass-.001, cap, depth, .004-depth*.35),
               visuals=(VisualGeom('knurled_cap', top, material=cap_material),),
               collisions=(CollisionGeom('cap', Cylinder(cap, depth), Pose((0., 0., .004-depth/2)), ContactParams(.85)),))
    turn = Joint('lid_turn', 'revolute', 'jar', 'lid_carrier', Pose((0., 0., h)),
                 limits=JointLimits(0., tau*turns + _STOP), damping=.012, armature=.00025, friction=.28, friction_hold=True)
    lift = Joint('lid_lift', 'prismatic', 'lid_carrier', 'lid', limits=JointLimits(0., .15))
    thread = JointCoupling('lid_lift', 'lid_turn', pitch/tau,
                           solver_parameters=EqualitySolverParameters((.003, 1.), (.9999, .9999, .001, .5, 2.)))
    ir = AssetIR(name, 'jar', (jar, carrier, lid), (turn, lift), couplings=(thread,),
                 collision_filter=CollisionFilter(exclude_pairs=(('jar', 'lid'),)))
    return ObjectSpec(name, Asset(ir), pose=pose, fixed=fixed)


class JarLid(WorldNode):
    """Add to make_env's nodes, or call update() once per manual control step."""
    post_environment_step_priorities = {1}

    def __init__(self, world, entity):
        if not world.capabilities.coupling_active or world.hosted_physics:
            from unienv_sim.errors import unsupported
            from unienv_sim.world.build_report import WORLD_RULES

            raise unsupported(WORLD_RULES, 'world.coupling_active', f'{entity}/lid_lift',
                              'Jar release needs runtime joint coupling on local MuJoCo or MJWarp',
                              consumer=world.backend_name, role='physics')
        self.world, self.entity = world, entity
        self.name = f'{entity}_release'
        self.control_timestep = world.scene.control_dt

    def update(self):
        """Latch open lanes at the release angle; never infer re-engagement from pose."""
        w = self.world
        state = w.state()[self.entity]
        active = state['coupling_active'][:, 0]
        turn = state['joint_pos'][:, 0]
        threshold = w.asset_ir(self.entity).joints[0].limits.upper - _STOP
        w.set_coupling_active(self.entity, 'lid_lift', active & (turn < threshold))

    def post_environment_step(self, dt, *, priority=0):
        self.update()

    def lid_removed(self):
        """True once unthreaded, even if the lid has not been lifted yet."""
        return ~self.world.coupling_active(self.entity, 'lid_lift')
