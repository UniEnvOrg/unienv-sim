"""Bimanual brush-and-pan sweep with measured per-row stroke waypoints."""
from dataclasses import replace
from math import cos, isfinite, radians, sin

from unienv_sim.state.kinematics import (
    compose_pose,
    quaternion_product,
    relative_pose,
    rotate,
)

from ..tasks.predicates import at_rest, upright
from ..tasks.sweep_trash import PAN_DEPTH, PAN_HALF_WIDTH, PAN_HEIGHT
from .base import RefFuncPolicy, RefPolicy
from .combined import Combined
from .obs import _path, _read
from .pick_place import grasp
from .program import (
    SUCCESS,
    CaptureSlots,
    Carry,
    Check,
    Fn,
    Graph,
    MoveTo,
    Slot,
)


def sweep(env, *, brush_grasps, pan_grasps, brush_gripper, pan_gripper, obs_maps, action_maps,
          brush, pan, paper, paper_twists, brush_pad_force, pan_pad_force, table_z,
          paper_centres=None, max_strokes=3, start_back=.09, past_lip=.065, hover=.06, press=.004,
          pan_tilt=radians(7.), sweep_speed=.15, stroke_yaw=0., settle_timeout=1.,
          brush_grasp_options=None, pan_grasp_options=None, seed=None, **motion):
    """Build a portable RefPolicy for a brush in the left jaw and a pan in the right.

    The env has nested action groups ``left`` and ``right`` (e.g. public
    CombinedWorldNode groups). Supply an ObsMap and ActionMap for each group;
    both read the full observation and bind an arm named ``arm``. Tool and
    paper inputs are paths to packed world poses [N,7], paper twists to
    world [N,6], and pad inputs to partner-filtered forces. P2 grasp candidates
    are expressed in the corresponding tool frame. No asset is loaded here.

    The pan frame is at the mouth, +X into the pan, and +Z up. The pan's
    rear (positive X) is raised about the lip; the brush frame is at the
    bristle row, with local +X across the stroke. ``press`` is the commanded
    depth below the support surface; use a negative value for clearance
    when rigid tool/fixture geometry needs it. ``paper_centres`` are local
    offsets of the task's paper bounds centres from their root frames.
    """
    paper, paper_twists = tuple(map(_path, paper)), tuple(map(_path, paper_twists))
    centres = ((0., 0., 0.),) * len(paper) if paper_centres is None else tuple(map(tuple, paper_centres))
    if (not 1 <= len(paper) <= 3 or len(paper) != len(paper_twists) or len(paper) != len(centres)
            or any(len(v) != 3 or not all(map(isfinite, v)) for v in centres)):
        raise ValueError('Supply poses, twists and optional finite local centres for one to three pieces')
    if type(max_strokes) is not int or max_strokes < 1:
        raise ValueError('max_strokes must be a positive integer')
    if not all(map(isfinite, (table_z, press, stroke_yaw))) or not 0 < pan_tilt < radians(15):
        raise ValueError('Sweep needs finite geometry and a pan tilt between 0 and 15 degrees')
    if any(not isfinite(v) or v <= 0 for v in (start_back, hover, sweep_speed, settle_timeout)) or not .015 < past_lip < PAN_DEPTH:
        raise ValueError('Sweep needs positive clearances/speed and a stroke endpoint inside the pan')
    if (set(obs_maps) != {'left', 'right'} or set(action_maps) != {'left', 'right'}
            or set(env.action_space.keys()) != {'left', 'right'}):
        raise ValueError('Sweep requires left/right observation mappings and matching nested action groups')
    brush, pan, pan_pad_force = map(_path, (brush, pan, pan_pad_force))
    move = {'max_lin': .24, 'max_ang': 2., 'pos_tol': .01, 'rot_tol': .12, 'settle': .04, 'timeout': 6., **motion}
    waypoint_names = ('sweep_hover', 'sweep_low', 'sweep_finish')
    pan_home = 'sweep_pan_home'
    left_slots = {**obs_maps['left'].slots, **dict.fromkeys(waypoint_names, brush)}
    right_slots = {**obs_maps['right'].slots, pan_home: pan}
    if obs_maps['left'].slots.keys() & set(waypoint_names) or pan_home in obs_maps['right'].slots:
        raise ValueError('The sweep waypoint and pan-home slots are reserved')

    def constant(xp, like, value):
        return xp.asarray(value, dtype=like.dtype, device=xp.device(like))

    def to_pan(xp, obs):
        tray = _read(obs, pan)
        pq = tray[:, 3:]
        inverse = xp.concat((pq[:, :1], -pq[:, 1:]), axis=-1)
        poses = xp.stack([_read(obs, p) for p in paper], axis=1)
        pos = poses[..., :3] + rotate(poses[..., 3:], constant(xp, tray, centres), xp)
        delta = pos - tray[:, None, :3]
        local = rotate(inverse[:, None], delta, xp)
        x, y, z = (local[..., i] for i in range(3))
        inside = (x > .015) & (x < PAN_DEPTH) & (xp.abs(y) < PAN_HALF_WIDTH) & (z > 0.) & (z < PAN_HEIGHT)
        return tray, delta, inside

    def done(xp, obs, _):
        tray, _, inside = to_pan(xp, obs)
        twist = xp.stack([_read(obs, p) for p in paper_twists], axis=1)
        return upright(xp, tray[:, 3:], radians(15.)) & xp.all(inside & at_rest(xp, twist, .02, .10), axis=1)

    def tool_contact(xp, obs, path, options):
        force = _read(obs, path)
        limit = options.get('min_force', .1)
        count = options.get('min_pads', 2)
        pads = xp.all(xp.isfinite(force), axis=-1) & (xp.sum(force * force, axis=-1) > limit ** 2)
        return xp.sum(pads, axis=-1) >= count

    brush_force_path = _path(brush_pad_force)
    brush_options = dict(brush_grasp_options or {})

    def can_stroke(xp, obs, state):
        return pan_ready(xp, obs, state) & tool_contact(xp, obs, brush_force_path, brush_options)

    pan_options = dict(pan_grasp_options or {})

    def pan_ready(xp, obs, _):
        # Measured tilt and contact, not a timer guessing when the other arm
        # has completed its grasp.  The lower bound allows compliant tracking.
        tray = _read(obs, pan)
        longitudinal = rotate(tray[:, 3:], constant(xp, tray, (1., 0., 0.)), xp)
        return ((longitudinal[:, 2] >= sin(pan_tilt / 3.)) & upright(xp, tray[:, 3:], radians(15.))
                & tool_contact(xp, obs, pan_pad_force, pan_options))

    def plan(xp, obs, state):
        tray, paper_delta, inside = to_pan(xp, obs)
        tool = _read(obs, brush)
        tcp = state['entry'][:, 0]
        # Mouth normal is local -X projected onto the tabletop.
        normal = rotate(tray[:, 3:], constant(xp, tray, (-1., 0., 0.)), xp)
        normal = xp.concat((normal[:, :2], xp.zeros_like(normal[:, :1])), axis=-1)
        normal = normal / xp.clip(xp.linalg.vector_norm(normal, axis=-1, keepdims=True), min=1e-8)
        tangent = xp.stack((-normal[:, 1], normal[:, 0], normal[:, 2]), axis=-1)
        outside = ~inside
        outside = outside | ~xp.any(outside, axis=1, keepdims=True)
        along = xp.sum(paper_delta * normal[:, None, :], axis=-1)
        across = xp.sum(paper_delta * tangent[:, None, :], axis=-1)
        distance = xp.max(xp.where(outside, along, -1e6), axis=1, keepdims=True)
        lane = xp.sum(xp.where(outside, across, 0.), axis=1, keepdims=True) / xp.sum(outside, axis=1, keepdims=True)
        lip = tray[:, :3] + xp.clip(lane, -.06, .06) * tangent
        start = lip + (distance + start_back) * normal
        end = lip - past_lip * normal
        # Yaw the bristle row across the stroke and keep the grasp tilt.
        side = xp.where(tangent[:, 1:2] < 0., -tangent, tangent)
        axis = rotate(tool[:, 3:], constant(xp, tool, (1., 0., 0.)), xp)
        half = (xp.atan2(side[:, 1], side[:, 0]) - xp.atan2(axis[:, 1], axis[:, 0]) + stroke_yaw) / 2.
        zero = xp.zeros_like(half)
        turn = xp.stack((xp.cos(half), zero, zero, xp.sin(half)), axis=-1)
        quat = quaternion_product(turn, tool[:, 3:], xp)
        transform = relative_pose(tool, tcp, xp)

        def at(point, z):
            tool_pose = xp.concat((point[:, :2], xp.full_like(point[:, :1], z), quat), axis=-1)
            return compose_pose(tool_pose, transform, xp)

        return xp.stack((at(start, table_z + hover), at(start, table_z - press),
                         at(end, table_z - press)), axis=1)

    def raised(xp, _, state):
        pose = state['entry'][:, 0]
        return xp.concat((pose[:, :3] + constant(xp, pose, (0., 0., hover)), pose[:, 3:]), axis=-1)

    right_home = tuple(right_slots).index(pan_home)

    def tilted(xp, _, state):
        home = state['slots'][:, right_home]
        local = constant(xp, home, (0., 0., 0., cos(pan_tilt/2.), 0., -sin(pan_tilt/2.), 0.))
        return compose_pose(home, local, xp)

    def acquire(obj, table, grip, pads, options):
        return grasp(obj, table, gripper=grip, pad_force=pads, **{**move, **(options or {})})

    left_carry = dict(move, gripper=brush_gripper.close)
    right_carry = dict(move, gripper=pan_gripper.close)
    right = acquire(pan, pan_grasps, pan_gripper, pan_pad_force, pan_grasp_options).then(Graph((
        MoveTo('tilt_pan', Carry(Fn(tilted), pan), **right_carry),
        Check('pan_held', pan_ready, .6),
    ), {'tilt_pan': 'pan_held'}))
    phases = [MoveTo('raise_brush', Fn(raised), **left_carry), Check('wait_pan', can_stroke, 8.)]
    ok = {'raise_brush': 'wait_pan', 'wait_pan': 'check_0'}
    fail = {}
    for i in range(max_strokes):
        check, above, lower, stroke, lift = (f'{name}_{i}' for name in ('check', 'hover', 'lower', 'stroke', 'lift'))
        phases.extend((Check(check, done, settle_timeout if i else .02),
                       MoveTo(above, Slot(waypoint_names[0]), capture=CaptureSlots(waypoint_names, plan), **left_carry),
                       MoveTo(lower, Slot(waypoint_names[1]), **left_carry),
                       MoveTo(stroke, Slot(waypoint_names[2]), **{**left_carry, 'max_lin': sweep_speed}),
                       MoveTo(lift, Fn(raised), **left_carry)))
        fail[check] = above
        ok.update({check: SUCCESS, above: lower, lower: stroke, stroke: lift, lift: f'check_{i + 1}'})
    phases.append(Check(f'check_{max_strokes}', done, settle_timeout))
    left = acquire(brush, brush_grasps, brush_gripper, brush_pad_force, brush_grasp_options).then(Graph(phases, ok, fail))
    groups = {'left': (left, left_slots), 'right': (right, right_slots)}
    return RefPolicy(Combined({side: RefFuncPolicy(
        graph, replace(obs_maps[side], slots=slots), action_maps[side], observation_space=env.observation_space,
        context_space=env.context_space, action_space=env.action_space[side], backend=env.backend,
        device=env.device, batch_size=env.batch_size) for side, (graph, slots) in groups.items()}), seed=seed)
