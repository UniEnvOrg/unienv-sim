"""V1 room photometry. Positions are in the shell frame, before anchoring."""

from dataclasses import replace
from math import log2, pi

from unienv_sim import DistantLight, PointLight, Pose, RectLight
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim_assets.layout import WALLS
from unienv_sim_collection.scenes.shell import WALL_THICKNESS, lighting


# Least-squares OVRTX 0.7 fit to 36 furnished rooms, 18% card at the task centre.
# 2.5 * 2**EV * Y_linear/Y_target = 2**bias * (direct + daylight[program]).
_DAYLIGHT = {'kitchen': 20.5, 'office': 20.2, 'living_room': 18.2}
_BIAS = -.6


def _balanced(kelvin):
    # 20% residual in mired. At 25%, the Planckian 6504 K vs D65 offset
    # and wall bounce put 7/36 OVRTX cards above b*=4 (worst 4.38).
    d65 = 1e6 / 6504
    return 1e6 / (d65 + .20 * (1e6 / kelvin - d65))


def work_point(layout):
    if not getattr(layout, 'workstations', ()):
        return (0., 0., .75)
    top = layout.workstations[0].top
    # Area centroid, also for non-rectangular reserved polygons.
    x = y = area2 = 0.
    for a, b in zip(top.free, (*top.free[1:], top.free[0])):
        cross = a[0] * b[1] - a[1] * b[0]
        area2 += cross
        x += (a[0] + b[0]) * cross
        y += (a[1] + b[1]) * cross
    return (x / (3 * area2), y / (3 * area2), top.z)


def _lux(light, point):
    dx, dy, dz = (x - y for x, y in zip(light.pose.position, point))
    if dz <= 0:
        return 0.
    if isinstance(light, PointLight):
        return light.power * dz / (4 * pi * (dx**2 + dy**2 + dz**2)**1.5)
    # Baked panels face straight down. A Lambertian patch of flux dPhi
    # contributes dPhi/pi * cos(emission) * cos(incidence) / distance².
    n = 12
    w, h = light.size
    total = 0.
    for i in range(n):
        x = dx + w * ((i + .5) / n - .5)
        for j in range(n):
            y = dy + h * ((j + .5) / n - .5)
            total += dz**2 / (x**2 + y**2 + dz**2)**2
    return light.power * total / (pi * n**2)


def _sun_lux(layout, sun):
    """Horizontal direct sun if any of the work polygon sees the sun disk centre."""
    shell = layout.shell
    if not shell.window or not getattr(layout, 'workstations', ()):
        return 0.
    top = layout.workstations[0].top
    axis, sign = WALLS[shell.window_wall]
    across = 1 - axis
    # A distant lamp emits along local -Z. Trace the reverse ray from
    # the task plane to the aperture, in along-wall / height coordinates.
    ray = rotation(sun.pose.quat)[:, 2]
    if ray[2] <= 0 or sign * ray[across] <= 1e-9:
        return 0.
    slope = ray[[axis, 2]] / (sign * ray[across])
    poly = [(p[axis], top.z) + slope * (shell.size[across]/2 - sign * p[across]) for p in top.free]
    # Clip the projected polygon against both faces of the window reveal.
    # Vertex-only tests miss strips of sunlight crossing the middle.
    w, h, z = shell.window
    for i, low, high in ((0, shell.window_offset - w/2, shell.window_offset + w/2), (1, z, z + h)):
        shift = WALL_THICKNESS * slope[i]
        for edge, side in ((low - min(0., shift), 1), (high - max(0., shift), -1)):
            clipped = []
            for a, b in zip(poly, poly[1:] + poly[:1]):
                d, e = side * (a[i] - edge), side * (b[i] - edge)
                if d >= 0:
                    clipped.append(a)
                if d * e < 0:
                    clipped.append(a + (b - a) * (d / (d - e)))
            poly = clipped
            if len(poly) < 3:
                return 0.
    return float(sun.illuminance * ray[2])


# V3 photometry is layout-only. Freeze the measured luminance of the sampled
# stock rather than resolving extra materials for live rooms with no opt-in.
# For each _table_parts._batch: decode base_color_texture from sRGB, apply
# the linear RGB multiplier, take the Rec.709 Y mean. Block uses walnut stock.
_LUMINANCE = {
    'laminate': .791938, 'oak': .623362, 'maple': .669519, 'walnut': .109462,
    'butcher_block': .109462, 'melamine': .770605, 'quartz': .746391,
    'granite': .014773, 'stainless': .535685,
}
# Upper envelope of OVRTX 0.7 slab p99.5 / analytic peak, measured at
# grey EV + 2 on office.2/.3/.5 (package white) and office.2 (laminate).
_SUN_PEAK_GAIN = 1.413


def surface_luminance(layout, desks):
    from unienv_sim_collection.scenes._room_finishes import sampled_table

    if not getattr(layout, 'workstations', ()):
        return .8
    station = layout.workstations[0]  # Same reserved polygon as _sun_lux.
    if station.mode == 'table':
        finish, _ = sampled_table(layout, station.surface.name)
    else:
        finish = desks.get(station.surface)
    return _LUMINANCE[finish] if finish else .8


def calibrated_lighting(layout, program, *, luminance=None):
    rig = lighting(layout.lighting, Pose())
    point = work_point(layout)
    direct = sum(_lux(light, point) for light in rig.lights if isinstance(light, (RectLight, PointLight)))
    daylight = _DAYLIGHT.get(program, 20.)
    room = direct + daylight
    grey_ev = log2(room / 2.5) + _BIAS
    sun = _sun_lux(layout, next(lamp for lamp in rig.lights if isinstance(lamp, DistantLight)))
    # The grey-card calibration maps 18% to 118 sRGB. Protect a sunlit
    # 80% diffuse surface at 97% of encoded white, within one stop.
    limit = ((.97 + .055) / (118/255 + .055))**2.4
    albedo = .8 if luminance is None else max(.8, luminance)
    gain = 1. if luminance is None else _SUN_PEAK_GAIN
    raise_ev = max(0., log2((albedo/.18) * (room + sun) * gain / room / limit)) if sun else 0.
    ev = grey_ev + min(raise_ev, 1.)
    lights = [replace(light, temperature_k=_balanced(light.temperature_k)) for light in rig.lights]
    manifest = dict(work_point=point, direct_lux=direct, daylight_lux=daylight, sun_lux=sun,
                    grey_ev100=grey_ev, exposure_ev100=ev, highlight_capped=raise_ev >= 1.,
                    temperature_k={light.name: light.temperature_k for light in rig.lights},
                    effective_k={light.name: light.temperature_k for light in lights})
    if sun and luminance is not None:
        manifest.update(sun_peak_gain=gain, finish_luminance=luminance, highlight_albedo=albedo)
    return replace(rig, lights=lights, exposure_ev100=ev), manifest
