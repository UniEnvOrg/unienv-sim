"""Resolve ranked lighting without importing a simulator. See design §3 for the vocabulary.

Unitless Lambertian renderers multiply albedo by irradiance divided by pi and
by the camera saturation luminance (1.2 * 2**EV100 nits). Convert lux with
``diffuse_gain``; for a local light apply it to candela and use 1/r² native
attenuation. A uniform dome illuminates a surface with pi * radiance lux.
Physical PBR APIs which already apply the Lambertian 1/pi must not apply it again.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, fields, replace
from functools import cached_property, lru_cache
from typing import Sequence

import numpy as np

from ..scene.alternatives import Alternatives, FallbackItem, Selection, choose
from ..scene.dist import Choice, Dist, Fixed, Normal, Uniform
from ..scene.parity import ParityRule, ParityRules
from ..scene.sample import DOME_FIELDS, LIGHT_FIELDS, SceneSample, _plain
from ..scene.spec import (
    AnyLight,
    Background,
    DiskLight,
    DistantLight,
    DomeLight,
    Lighting,
    PointLight,
    Pose,
    RectLight,
    SpotLight,
)
from .capabilities import LightingCapabilities
from .light_texture import LUMA, bake_gradient, reduce_texture, tint_texture

_KINDS = {DistantLight: "distant", PointLight: "point", SpotLight: "spot", RectLight: "rect", DiskLight: "disk"}


# Keep rule IDs separate from the descriptive actions (notably the dome combination).
LIGHTING_RULES = ParityRules("lighting", (
    *(ParityRule(f"lighting.{kind}.drop", f"light.{kind}", "dropped", "drop") for kind in _KINDS.values()),
    *(ParityRule(f"lighting.{kind}.spot", f"light.{kind}", "approximated", "spot") for kind in ("rect", "disk")),
    ParityRule("lighting.spot.point", "light.spot", "approximated", "point"),
    *(ParityRule(f"lighting.{name}", f"light.{name}", rung, action) for name, rung, action in (
        ("radius", "dropped", "ideal"), ("angle", "dropped", "ideal"), ("shadows", "dropped", "off"),
        ("temperature", "exact", "canonical linear RGB"),
        ("exposure", "mapped", "convert through EV100"),
        ("cone_softness", "approximated", "map angular profile"))),
    ParityRule("lighting.capacity", "light.count", "dropped", "drop dimmest"),
    *(ParityRule(f"lighting.per_env.{part}", f"per_env.{part}", "refused", "unsupported")
      for part in ("lights", "background", "dome")),
    *(ParityRule(f"lighting.dome.{action}", "dome.texture", "baked", action)
      for action in ("ambient", "key", "ambient+key")),
    *(ParityRule(f"lighting.dome.{kind}.drop", f"dome.{kind}", "dropped", "drop") for kind in ("uniform", "texture")),
    ParityRule("lighting.dome.visibility", "dome.visibility", "approximated", "visible"),
    ParityRule("lighting.dome.shadows.on", "dome.shadows", "approximated", "on"),
    ParityRule("lighting.dome.shadows.off", "dome.shadows", "dropped", "off"),
    ParityRule("lighting.background.gradient", "background.gradient", "exact", "canonical lat-long texels"),
    ParityRule("lighting.background.tint", "background.tint", "exact", "multiply linear texels"),
    ParityRule("lighting.background.average", "background.texture", "baked", "average color"),
    *(ParityRule(f"lighting.background.{kind}.drop", f"background.{kind}", "dropped", "drop")
      for kind in ("color", "texture")),
))


_EXPOSURE_MAPPING = set()


def register_exposure_mapping(*consumers):
    """Declare which renderer adapters map photometric values through EV100."""
    _EXPOSURE_MAPPING.update(consumers)


def _item(rule, subject_id, subject=None, detail=""):
    return LIGHTING_RULES.decide("lighting." + rule, subject_id, subject=subject, detail=detail, role="render")


def light_kind(light: AnyLight) -> str:
    return _KINDS[type(light)]


def saturation_luminance(ev100: float) -> float:
    return 1.2 * math.exp2(ev100) if hasattr(math, "exp2") else 1.2 * 2. ** ev100


def diffuse_gain(lux, ev100: float):
    return lux / (math.pi * saturation_luminance(ev100))


def radiance_gain(nits, ev100: float):
    return nits / saturation_luminance(ev100)


def spot_exponent(angle: float, softness: float) -> float:
    """Cosine-power cone: 0 is flat and 1 reaches a Lambertian hemisphere at 90°."""
    return float(softness) * 90. / max(float(angle), 1e-6)


def spot_solid_angle(angle: float, softness: float) -> float:
    """Integral of the axis-normalized cosine-power profile over the cone, in sr."""
    n = spot_exponent(angle, softness) + 1.
    cos_cutoff = max(0., math.cos(math.radians(angle)))
    return 2*math.pi * (1. if cos_cutoff == 0 else -math.expm1(n * math.log(cos_cutoff))) / n


def candela(light: PointLight | RectLight | DiskLight) -> float:
    """On-axis luminous intensity (lumens per effective steradian)."""
    if isinstance(light, SpotLight):
        omega = spot_solid_angle(light.cone_angle, light.cone_softness)
    else:
        omega = math.pi if isinstance(light, (RectLight, DiskLight)) else 4*math.pi
    return float(light.power) / omega


def direction(pose: Pose):
    """World-space direction along the light's local -Z axis (wxyz quaternion)."""
    w, x, y, z = pose.quat
    return np.array((-2*(x*z+w*y), -2*(y*z-w*x), 2*(x*x+y*y)-1))


def _key_pose(toward):
    x, y, z = toward
    q = np.asarray((1+z, -y, x, 0.))  # rotate +Z to source; light shines back along -Z
    n = np.linalg.norm(q)
    return Pose(quat=tuple(q/n) if n > 1e-12 else (0., 1., 0., 0.))


def temperature_rgb(kelvin: float):
    """Planckian locus (CIE 1931 xy, Kang et al.) to linear sRGB, peak normalized.

    Kelvin sets chromaticity, not strength. Out-of-gamut components are clipped;
    the locus approximation is defined from 1667 to 25000 K.
    """
    if not math.isfinite(kelvin) or kelvin <= 0:
        raise ValueError("Light temperature must be a positive finite kelvin value")
    t = min(25000., max(1667., kelvin))
    if t < 4000:
        x = -.2661239e9/t**3 - .2343580e6/t**2 + .8776956e3/t + .179910
    else:
        x = -3.0258469e9/t**3 + 2.1070379e6/t**2 + .2226347e3/t + .240390
    a, b, c, d = ((-1.1063814, -1.34811020, 2.18555832, -.20219683) if t < 2222 else
                  (-.9549476, -1.37418593, 2.09137015, -.16748867) if t < 4000 else
                  (3.0817580, -5.87338670, 3.75112997, -.37001483))
    y = ((a*x + b)*x + c)*x + d
    matrix = np.array(((3.2404542, -1.5371385, -.4985314), (-.9692660, 1.8760108, .0415560),
                       (.0556434, -.2040259, 1.0572252)))
    rgb = np.maximum(0, matrix @ (x/y, 1., (1-x-y)/y))
    return tuple(rgb / rgb.max())


def _varies(value):
    if isinstance(value, Fixed):
        return False
    if isinstance(value, Choice):
        choices = value.options if value.p is None else [v for v, p in zip(value.options, value.p) if p > 0]
        return bool(choices) and any(not np.array_equal(v, choices[0]) for v in choices[1:])
    if isinstance(value, Uniform):
        return bool(np.any(np.asarray(value.low) != value.high))
    if isinstance(value, Normal):
        return (bool(np.any(np.asarray(value.std) != 0)) and
                not (value.low is not None and value.high is not None and np.array_equal(value.low, value.high)))
    return isinstance(value, Dist)


def _varying_fields(spec, names):
    return [name for name in names if _varies(getattr(spec, name, None))]


def _image_fields(spec):
    # Rotation of a solid sky is an exact no-op, not per-environment variation.
    return ("texture", "intensity", "rotation") if spec and spec.texture is not None else ("intensity",)


def _dome_kind(dome):
    return "uniform" if dome.texture is None else "texture"


def _dome_background(option, caps):
    return bool(option.dome and _dome_kind(option.dome) in caps.dome and caps.dome_background_coupled)


def _background(option, caps):
    if option.background is not None:
        return option.background
    dome = option.dome
    if dome is None or not dome.visible or _dome_background(option, caps):
        return None
    # Dome tint is applied separately when materializing its implicit background.
    return Background(color=dome.color if dome.texture is None else None, texture=dome.texture,
                      rotation=dome.rotation, intensity=dome.intensity, layout=dome.layout)


def _shadows(caps, kind):
    return caps.shadows and (caps.shadow_lights is None or kind in caps.shadow_lights)


def _convert_light(light, caps, report):
    subject = f"light {light.name!r}"

    def fallback(rule):
        report(_item(rule, f"light/{light.name}", subject))

    if type(light) in (RectLight, DiskLight) and light_kind(light) not in caps.lights:
        fallback(light_kind(light) + ".spot")
        light = SpotLight(light.name, light.pose, light.color, light.temperature_k, light.cast_shadows,
                          light.power, cone_angle=90., cone_softness=1.)
    if isinstance(light, SpotLight) and "spot" not in caps.lights:
        fallback("spot.point" if "point" in caps.lights else "spot.drop")
        if "point" not in caps.lights:
            return None
        # Keep on-axis candela. The isotropic emitter therefore has more total lumens.
        power = 4*math.pi*candela(light) if not isinstance(light.power, Dist) else light.power
        light = PointLight(light.name, light.pose, light.color, light.temperature_k, light.cast_shadows,
                           power, light.radius)
    if light_kind(light) not in caps.lights:
        fallback(light_kind(light) + ".drop")
        return None
    if isinstance(light, SpotLight) and light.cone_softness and caps.spot_profile != "cosine_power":
        action = "hard cutoff preserving axial candela" if caps.spot_profile == "cutoff" else "inner/outer angles"
        report(_item("cone_softness", f"light/{light.name}", subject, action))
    if isinstance(light, PointLight) and light.radius and not caps.soft_shadows:
        fallback("radius")
        light = replace(light, radius=0.)
    if isinstance(light, DistantLight) and light.angle and not caps.soft_shadows:
        fallback("angle")
        light = replace(light, angle=0.)
    if light.cast_shadows and not _shadows(caps, light_kind(light)):
        fallback("shadows")
        light = replace(light, cast_shadows=False)
    return light


@dataclass(frozen=True)
class _RigRules:
    sky: Background | None
    native_coupled: bool
    dome_kind: str | None
    reduce_dome: bool
    ambient: bool
    key: bool
    background_kind: str | None
    background_action: str
    bake_gradient: bool
    tint_background: bool


def _rig_rules(lighting, caps):
    dome = lighting.dome
    dome_kind = None if dome is None else _dome_kind(dome)
    reduce_dome = dome_kind is not None and dome_kind not in caps.dome
    ambient = reduce_dome and dome_kind == "texture" and "uniform" in caps.dome
    key = reduce_dome and dome_kind == "texture" and "distant" in caps.lights
    coupled = _dome_background(lighting, caps)
    sky = _background(lighting, caps)
    kind = None if sky is None else "color" if sky.color is not None else "texture"
    if sky is None or coupled:
        action = "drop"
    elif kind in caps.background:
        action = "keep"
    elif kind == "texture" and "color" in caps.background:
        action = "average"
    else:
        action = "drop"
    gradient = sky is not None and sky.gradient is not None and bool(caps.background) and not coupled
    tint = action == "keep" and kind == "texture" and lighting.background is None and tuple(dome.color) != (1., 1., 1.)
    return _RigRules(sky, coupled, dome_kind, reduce_dome, ambient, key, kind, action, gradient, tint)


def evaluate(lighting: Lighting, caps: LightingCapabilities, *, per_env: bool = True, consumer: str = "") -> list[FallbackItem]:
    """Describe required fallbacks without opening textures or sampling distributions."""
    return _rule_items(lighting, caps, _rig_rules(lighting, caps), per_env, consumer)


def _rule_items(lighting, caps, rules, per_env, consumer, *, converted_row=None):
    items: list[FallbackItem] = []

    def block(part, subject_id, fields, subject=None):
        if fields and not any(it.rule_id == f"lighting.per_env.{part}" and it.subject_id == subject_id for it in items):
            items.append(_item(f"per_env.{part}", subject_id, subject, ", ".join(fields)))

    sky = rules.sky
    if per_env:
        if "lights" not in caps.per_env:
            for light in lighting.lights:
                block("lights", f"light/{light.name}", _varying_fields(light, ("pose", "power", "illuminance")),
                      f"light {light.name!r}")
        for part, item in (("dome", lighting.dome), ("background", sky)):
            if part not in caps.per_env:
                block(part, part, _varying_fields(item, _image_fields(item)))
    lights = []
    for i, light in enumerate(lighting.lights):
        if converted_row is None:
            converted = _convert_light(light, caps, items.append)
        else:
            converted, light_items = converted_row[i]
            items.extend(light_items)
        if converted is not None:
            lights.append(converted)
            if light.temperature_k is not None:
                items.append(_item("temperature", f"light/{light.name}", f"light {light.name!r}"))
        elif per_env:
            block("lights", f"light/{light.name}", _varying_fields(light, ("pose", "power", "illuminance")),
                  f"light {light.name!r}")
    shadow_group = [light for light in lights if _shadows(caps, light_kind(light))]
    if (caps.shared_shadow_switch and any(light.cast_shadows for light in shadow_group)
            and (len(shadow_group) != len(lights) or any(not light.cast_shadows for light in shadow_group))):
        items.extend(_item("shadows", f"light/{light.name}", f"light {light.name!r}", "shadow switch is shared by all lights")
                     for light in shadow_group if light.cast_shadows)
    dome = lighting.dome
    key, ambient = rules.key, rules.ambient
    if dome is not None:
        kind = rules.dome_kind
        if rules.reduce_dome:
            action = "+".join(s for keep, s in ((ambient, "ambient"), (key, "key")) if keep) or "drop"
            items.append(_item(f"dome.{kind}.drop" if action == "drop" else f"dome.{action}", "dome"))
            if key and dome.cast_shadows is True and not _shadows(caps, "distant"):
                items.append(_item("shadows", "dome", "dome key"))
            if per_env:
                varied = _varying_fields(dome, _image_fields(dome))
                if not (key or ambient) or (key and "lights" not in caps.per_env):
                    block("dome", "dome", varied)
                elif not key and "rotation" in varied:
                    block("dome", "dome", ["rotation is lost in ambient reduction"])
        else:
            if rules.native_coupled and (not dome.visible or lighting.background is not None):
                items.append(_item("dome.visibility", "dome", detail="native sky cannot be hidden"))
            mode = caps.texture_dome_shadows if kind == "texture" else caps.uniform_dome_shadows
            if (mode != "toggle" and dome.cast_shadows is not None
                    and dome.cast_shadows != (mode == "always")):
                items.append(_item("dome.shadows.on" if mode == "always" else "dome.shadows.off", "dome"))
    maximum = caps.max_lights
    if converted_row is None and maximum is not None and len(lights) + int(key) > maximum:
        concrete = sampled_lighting(lighting, {})
        ranked = [converted for light in concrete.lights if (converted := _convert_light(light, caps, lambda _: None))]
        # Reserve one possible HDR key. Its presence/brightness can only be
        # resolved from actual texels; applied() records only the true drops.
        keep = max(0, maximum - int(key))
        for light in sorted(ranked, key=_brightness, reverse=True)[keep:]:
            items.append(_item("capacity", f"light/{light.name}", f"light {light.name!r}", f"capacity {maximum}"))
        if maximum == 0 and key:
            items.append(_item("capacity", "dome", "dome key", f"capacity {maximum}"))
    background = sky
    if background is not None:
        kind = rules.background_kind
        if rules.bake_gradient:
            items.append(_item("background.gradient", "background"))
        if rules.tint_background:
            items.append(_item("background.tint", "background"))
        action = rules.background_action
        if action != "keep":
            items.append(_item("background.average" if action == "average" else f"background.{kind}.drop",
                               "background"))
            if per_env:
                varied = _varying_fields(background, _image_fields(background))
                if action == "drop":
                    block("background", "background", varied)
                elif "rotation" in varied:
                    block("background", "background", ["rotation is lost when averaging the texture"])
    if consumer in _EXPOSURE_MAPPING:
        items.extend(_exposure_items(lights, key=key))
    return items


def _exposure_items(lights, *, key=False):
    for light in lights:
        yield _item("exposure", f"light/{light.name}", f"light {light.name!r}")
    if key:
        yield _item("exposure", "dome", detail="extracted key illuminance")


def _representative(value):
    if isinstance(value, Fixed):
        return value.value
    if isinstance(value, Choice):
        return value.options[0 if value.p is None else int(np.argmax(value.p))]
    if isinstance(value, Uniform):
        return (np.asarray(_plain(value.low)) + _plain(value.high)) * .5
    if isinstance(value, Normal):
        low = -np.inf if value.low is None else _plain(value.low)
        high = np.inf if value.high is None else _plain(value.high)
        return np.clip(_plain(value.mean), low, high)
    if isinstance(value, Dist):
        return value.sample(np.random.default_rng(0), 1)[0]
    return value


def _concrete(spec, values, row, keys):
    if spec is None:
        return None
    fields = {}
    for k in keys:
        source = getattr(spec, k, None)
        if source is None and k not in values:
            continue
        v = values[k][row] if k in values else _representative(source)
        if k == "temperature_k" and v == 0.:
            v = None
        elif k in {"color", "size"}:
            v = tuple(v)
        if k == "pose" and (not isinstance(v, Pose) or isinstance(source, Dist)):
            pose = np.asarray(_plain(v), dtype=float)
            q = pose[3:]
            n = np.linalg.norm(q)
            if not np.isfinite(pose).all() or not np.isfinite(n) or n == 0.:
                raise ValueError(f"Light {spec.name!r} needs a finite pose and nonzero quaternion")
            v = Pose(tuple(pose[:3]), tuple(q / n))
        fields[k] = v.item() if isinstance(v, np.generic) else v
    return replace(spec, **fields)


def sampled_lighting(lighting: Lighting, values, row: int = 0):
    """Read a concrete authored rig from one option's draws (no fallbacks)."""
    return replace(lighting,
                   background=_concrete(lighting.background, values.get("background", {}), row,
                                        ("texture", "rotation", "intensity")),
                   dome=_concrete(lighting.dome, values.get("dome", {}), row, ("texture", *DOME_FIELDS)),
                   lights=tuple(_concrete(light, values.get("lights", {}).get(light.name, {}), row,
                                          LIGHT_FIELDS)
                                for light in lighting.lights))


def _brightness(light):
    """Incident lux at scene origin, perpendicular to the incoming ray, weighted by RGB Y."""
    if isinstance(light, DistantLight):
        lux = light.illuminance
    else:
        p = np.asarray(light.pose.position)
        r2 = p @ p
        lux = candela(light) / max(r2, 1e-12)
        if r2 > 0 and isinstance(light, (SpotLight, RectLight, DiskLight)):
            cos_theta = float(direction(light.pose) @ (-p / math.sqrt(r2)))
            if isinstance(light, SpotLight):
                lux *= max(cos_theta, 0.) ** spot_exponent(light.cone_angle, light.cone_softness) if (
                    cos_theta >= max(0., math.cos(math.radians(light.cone_angle)))) else 0.
            else:
                lux *= max(cos_theta, 0.)
    return lux * (np.asarray(light.color) @ LUMA)


@lru_cache(maxsize=64)
def _cache_profile(caps):
    def normalize(value):
        return tuple(sorted(value)) if isinstance(value, frozenset) else value

    return tuple((field.name, normalize(getattr(caps, field.name))) for field in fields(caps))


def _ignore(item):
    pass


def _apply(lighting, caps, *, report=None, consumer=""):
    profile = _cache_profile(caps)
    rules = _rig_rules(lighting, caps)
    lights = []
    extracted_key = None
    if report is None:
        for source in lighting.lights:
            if source.temperature_k is not None:
                source = replace(source, color=temperature_rgb(source.temperature_k), temperature_k=None)
            if (light := _convert_light(source, caps, _ignore)) is not None:
                lights.append(light)
    else:
        converted = []
        for source in lighting.lights:
            items = []
            light = _convert_light(source, caps, items.append)
            converted.append((light, items))
            if source.temperature_k is not None:
                color = temperature_rgb(source.temperature_k)
                if light is not None:
                    light = replace(light, color=color, temperature_k=None)
            if light is not None:
                lights.append(light)
        # Native capacity, shadow and dome decisions are refined after the
        # texture key and the actual row's relative brightness are known.
        report.extend(item for item in _rule_items(lighting, caps, rules, False, "", converted_row=converted)
                      if item.subject_id != "dome" or item.rule_id not in {
                          "lighting.shadows", "lighting.dome.ambient", "lighting.dome.key", "lighting.dome.ambient+key"})
    background = rules.sky
    dome = lighting.dome
    native_coupled = rules.native_coupled
    if background is not None and not native_coupled:
        if rules.bake_gradient:
            background = replace(background, gradient=None, texture=bake_gradient(background.gradient, profile=profile), layout="latlong")
        if rules.tint_background:
            background = replace(background, texture=tint_texture(background.texture, background.layout, dome.color,
                                                                  profile=profile))
        if rules.background_action != "keep":
            if rules.background_action == "average":
                rgb = np.asarray(reduce_texture(background.texture, background.layout, profile=profile).average)
                if lighting.background is None:
                    rgb *= dome.color
                background = Background(color=tuple(rgb), intensity=background.intensity)
            else:
                background = None
    else:
        background = None
    if rules.reduce_dome:
        if rules.ambient or rules.key:
            reduction = reduce_texture(dome.texture, dome.layout, profile=profile)
            if reduction.key_direction is not None and rules.key:
                x, y, z = reduction.key_direction
                c, s = math.cos(dome.rotation), math.sin(dome.rotation)
                rgb = np.asarray(reduction.key_lux) * dome.color
                peak = float(rgb.max())
                key = "__dome_key"
                while key in {light.name for light in lighting.lights}:
                    key += "_"
                extracted_key = key
                lights.append(DistantLight(key, _key_pose((c*x-s*y, s*x+c*y, z)), tuple(rgb/peak) if peak else (1., 1., 1.),
                                           cast_shadows=dome.cast_shadows is not False and _shadows(caps, "distant"),
                                           illuminance=peak*dome.intensity, angle=0.))
            rgb = np.asarray(reduction.average) * dome.color
            dome = (DomeLight(color=tuple(rgb), intensity=dome.intensity, visible=False, cast_shadows=False)
                    if rules.ambient else None)
        else:
            dome = None
    if dome is not None:
        mode = caps.texture_dome_shadows if dome.texture is not None else caps.uniform_dome_shadows
        if mode != "toggle":
            shadow = mode == "always"
        else:
            shadow = dome.cast_shadows is not False  # None: occlusion on where the renderer can toggle it
        if report is not None and dome.cast_shadows is not None and dome.cast_shadows != shadow:
            report.append(_item("dome.shadows.on" if shadow else "dome.shadows.off", "dome"))
        dome = replace(dome, visible=native_coupled, cast_shadows=shadow)
    if caps.max_lights is not None and len(lights) > caps.max_lights:
        keep = set(sorted(range(len(lights)), key=lambda i: -_brightness(lights[i]))[:caps.max_lights])
        if report is not None:
            omitted = [light for i, light in enumerate(lights) if i not in keep]
            for light in omitted:
                subject_id = "dome" if light.name == extracted_key else f"light/{light.name}"
                report[:] = [item for item in report if item.subject_id != subject_id or subject_id == "dome"]
                report.append(_item("capacity", subject_id, f"light {light.name!r}", f"capacity {caps.max_lights}"))
        lights = [light for i, light in enumerate(lights) if i in keep]
    if report is not None and (rules.ambient or rules.key):
        key_applied = any(light.name == extracted_key for light in lights)
        action = "+".join(s for keep, s in ((dome is not None, "ambient"), (key_applied, "key")) if keep)
        report.append(_item(f"dome.{action}" if action else "dome.texture.drop", "dome"))
        if key_applied and lighting.dome.cast_shadows is True and not _shadows(caps, "distant"):
            report.append(_item("shadows", "dome", "dome key"))
    if report is not None and consumer in _EXPOSURE_MAPPING:
        report.extend(_exposure_items((light for light in lights if light.name != extracted_key),
                                     key=any(light.name == extracted_key for light in lights)))
    return Lighting(background, dome, tuple(lights), lighting.exposure_ev100)


@dataclass(frozen=True)
class ResolvedLighting:
    """A capability-only selection and a recipe for an environment-local native rig."""
    selection: Selection[Lighting]
    capabilities: LightingCapabilities
    backdrop_background: Background | None = None

    @property
    def lighting(self) -> Lighting:
        """Native rig at fixed values (representative values for distributions).

        Renderers use ``at`` with the actual sample. The recipe reads the *source*
        option and names first, so substitutions cannot lose the sample stream.
        """
        return self._materialize({}, 0, self.capabilities)

    def _materialize(self, values, row, caps, report=None):
        lighting = sampled_lighting(self.selection.value, values, row)
        if self.backdrop_background is not None:
            lighting = replace(lighting, background=self.backdrop_background)
        return _apply(lighting, caps, report=report, consumer=self.selection.consumer)

    @cached_property
    def resamples(self) -> bool:
        """Whether any authored field in this option can change across reloads."""
        value = self.selection.value
        return (any(_varying_fields(light, ("pose", "power", "illuminance")) for light in value.lights)
                or bool(_varying_fields(value.background, _image_fields(value.background)))
                or bool(_varying_fields(value.dome, _image_fields(value.dome))))

    def at(self, sample: SceneSample, row: int = 0, *, uncapped: bool = False) -> Lighting:
        """Native rig for a packed sample row. Only the selected textures are opened."""
        values = sample.values["_lighting"]["options"][str(self.selection.index)]
        caps = replace(self.capabilities, max_lights=None) if uncapped else self.capabilities
        return self._materialize(values, row, caps)

    def applied(self, sample: SceneSample) -> tuple[FallbackItem, ...]:
        """Distinct rules realized by at least one row in the given build sample."""
        values = sample.values["_lighting"]["options"][str(self.selection.index)]
        traced = {}
        for row in _materialization_rows(values, len(sample.env_ids)):
            items = []
            lighting = sampled_lighting(self.selection.value, values, row)
            if self.backdrop_background is not None:
                lighting = replace(lighting, background=self.backdrop_background)
            _apply(lighting, self.capabilities, report=items, consumer=self.selection.consumer)
            for item in items:
                traced.setdefault((item.rule_id, item.subject_id), replace(item, consumer=self.selection.consumer))
        return tuple(traced.values())

    def dispositions(self, sample):
        """Rows actually materialized, with their applied values and per-subject fallbacks."""
        values = sample.values["_lighting"]["options"][str(self.selection.index)]
        groups = []
        # Avoid copying a list of lights for every environment when the rig is shared.
        inputs = tuple(_leaves(values))
        by_input = {}
        for row, env in enumerate(sample.env_ids):
            key = tuple(repr(np.asarray(v[row]).tolist()) if v.dtype.hasobject else v[row].tobytes() for v in inputs)
            entry = by_input.get(key)
            if entry is None:
                fallback = []
                rig = self._materialize(values, row, self.capabilities, fallback)
                applied = asdict(rig)
                applied["lights"] = [{**row, "kind": light_kind(light)} for row, light in zip(applied["lights"], rig.lights)]
                entry = {"env_ids": [], "applied": applied, "fallbacks": [replace(item, consumer=self.selection.consumer).to_metadata() for item in fallback]}
                groups.append(entry)
                by_input[key] = entry
            entry["env_ids"].append(int(env))
        return groups


    def batch(self, sample: SceneSample, *, uncapped: bool = False) -> tuple[Lighting, ...]:
        """Materialize all rows, sharing one immutable-by-convention rig for fixed values."""
        n = len(sample.env_ids)
        if n == 0:
            return ()
        values = sample.values["_lighting"]["options"][str(self.selection.index)]

        if len(_materialization_rows(values, n)) > 1:
            return tuple(self.at(sample, i, uncapped=uncapped) for i in range(n))
        return (self.at(sample, uncapped=uncapped),) * n


def _materialization_rows(values, n):
    def varies(tree):
        return any(varies(v) if isinstance(v, dict) else np.any(v != v[0]) for v in tree.values())

    return range(n if n > 1 and varies(values) else min(1, n))


def _leaves(tree):
    for value in tree.values():
        if isinstance(value, dict):
            yield from _leaves(value)
        else:
            yield value


def resolve(value: Lighting | Alternatives[Lighting], caps: LightingCapabilities, *, consumer: str,
            override_keys: Sequence[str] = (), num_envs: int = 2) -> ResolvedLighting:
    """Choose a plan from specs alone; materialization is deferred until a build sample exists."""
    selection = choose(value, lambda lighting: evaluate(lighting, caps, per_env=num_envs > 1, consumer=consumer),
                       consumer=consumer, override_keys=override_keys)
    return ResolvedLighting(selection, caps)
