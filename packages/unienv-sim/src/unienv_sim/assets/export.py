"""Export a single sampled environment, or store the editable scene as IR JSON."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import fields, replace
import json
import math
from pathlib import Path
import shutil
from typing import Literal, Optional, Union

import numpy as np

from .._quality import Quality, quality_details, scene_quality, scene_quality_floors
from ._export_quality import prepared_quality
from ..scene._codec import encode as encode_scene
from ..scene.alternatives import Alternatives, as_alternatives
from ..scene.lighting_math import (candela, direction, diffuse_gain, light_kind, sampled_lighting, spot_exponent,
                                   temperature_rgb)
from ..scene.spec import DiskLight, DistantLight, Intrinsics, ObjectSpec, PointLight, Pose, RectLight, RobotSpec, SceneSpec, SpotLight
from ..state.kinematics import joint_motion_pose, link_pose_map
from ._kinematics import compose, rotation
from ._resources import replace_ir
from .scaling import scale_ir
from ._scene_sample import OneEnv
from .asset import Asset
from .convert import AssetError, Diagnostic, ExportResult, get_exporter
from .exporters.primitives import Output, usd_identifier
from .ir import AssetIR, CollisionFilter, Inertial

SceneTarget = Literal["mjcf", "usd", "urdf+glb", "ir-json"]


def export_scene(scene: SceneSpec, target: SceneTarget, out_dir: Union[str, Path], *,
                 env_id: int = 0, seed: Optional[int] = None, visual_quality: Optional[Quality] = None,
                 collision_quality: Optional[Quality] = None) -> ExportResult:
    """Write one sampled scene. IR JSON also retains the editable scene and all slot choices."""
    if target not in ("mjcf", "usd", "urdf+glb", "ir-json"):
        raise ValueError(f"Unsupported scene target {target!r}")
    if visual_quality is not None or collision_quality is not None:
        scene = replace(scene, visual_quality=scene.visual_quality if visual_quality is None else visual_quality,
                        collision_quality=scene.collision_quality if collision_quality is None else collision_quality)
    out = Output(AssetIR("scene", "world", ()), out_dir, None, False, target)
    try:
        with ExitStack() as stack:
            sampler = OneEnv(scene, env_id, seed)
            entities = list(_entities(scene, sampler, out, stack))
            if target == "mjcf":
                main = _mjcf(scene, out, entities, sampler)
            elif target == "usd":
                main = _usd(scene, out, entities, sampler)
            else:
                main = _manifest(scene, out, entities, env_id, seed, sampler)
            if target != "ir-json":
                for deformable in scene.deformables:
                    out.loss("deformable", deformable.name, "only rigid scene entities are written")
                for splat in scene.splats:
                    out.loss("splat", splat.name, "no portable Gaussian splat representation")
            return out.result(main)
    except (AssetError, ImportError):
        raise
    except Exception as exc:
        raise out.fail("SCENE_EXPORT", exc) from exc


def _asset(source):
    return source if isinstance(source, Asset) else Asset.load(source)


def _entities(scene, sampler, out, stack):
    def lower(name, ir, spec, fixed):
        requested = scene_quality(scene, spec, apply_floors=False)
        floors = scene_quality_floors(spec)
        presets = scene_quality(scene, spec)
        if requested != ('lossless', 'lossless') or any(floor is not None for floor in floors):
            out.diagnostics.append(Diagnostic('info', 'EXPORT_QUALITY', quality_details(requested, floors, presets),
                                              element=name, stage='export', target=out.target))
        simplified, losses, diagnostics = stack.enter_context(prepared_quality(ir, None, out.target, *requested,
                                                                      static=fixed, entity_floors=floors))
        out.losses.extend(replace(loss, item=f'{name}/{loss.item}') for loss in losses)
        out.diagnostics.extend(replace(d, element=f'{name}/{d.element}') for d in diagnostics)
        return simplified

    scene_quality(scene)
    for spec in (*scene.robots, *scene.objects, *scene.slots):
        name = spec.name
        values = sampler.values.get(name, {})
        choice = None
        placement = Pose()
        if not isinstance(spec, (ObjectSpec, RobotSpec)):
            choice = sampler.choice(spec)
            placement = sampler.pose(spec.pose, values.get("pose"))
            spec = spec.choices[choice]
            values = values.get("choices", {}).get(spec.name, {})
        asset = _asset(spec.asset)
        base = sampler.leaf(asset.overrides)
        asset = Asset(asset._canonical_ir, overrides=base)  # only canonical IR is exported
        if spec.overrides:
            asset = asset.with_overrides(sampler.leaf(spec.overrides, values.get("overrides")))
        ir = asset.ir
        out.diagnostics.extend(asset.diagnostics)
        if isinstance(spec, RobotSpec):
            pose = sampler.pose(spec.base_pose, values.get("base_pose"))
            q = sampler.leaf(spec.initial_joint_positions, values.get("initial_joint_positions"))
            valid = {j.name for j in ir.movable_joints if j.type in ("revolute", "continuous", "prismatic")}
            if q.keys() - valid:
                raise ValueError(f"{name}: unsupported initial joint positions {sorted(q.keys() - valid)}")
            yield name, lower(name, ir, spec, spec.fixed_base), pose, spec.fixed_base, q, choice, 1.
        else:
            pose = compose(placement, sampler.pose(spec.pose, values.get("pose")))
            scale = sampler.leaf(spec.scale, values.get("scale"))
            if isinstance(scale, (tuple, list)) and len(scale) == 3 and len(set(scale)) == 1:
                scale = scale[0]
            if isinstance(scale, (int, float)):
                # URDF and IR JSON manifest already carry scale metadata. Bake only once.
                if out.target in ("usd", "mjcf"):
                    ir = scale_ir(ir, scale, preserve_density=True)
            elif out.target in ("mjcf", "usd"):
                out.loss("scale", name, "anisotropic scale is not baked into rigid kinematics")
            mass, friction, restitution = (sampler.leaf(getattr(spec, field), values.get(field))
                                           for field in ("mass", "friction", "restitution"))
            ir = _object_physics(ir, mass, friction, restitution, out)
            yield name, lower(name, ir, spec, spec.fixed), pose, spec.fixed, {}, choice, scale


def _object_physics(ir, mass, friction, restitution, out):
    params = {k: v for k, v in {"friction": friction, "restitution": restitution}.items() if v is not None}
    total = sum(l.inertial.mass for l in ir.links if l.inertial)
    if mass is not None and mass <= 0:
        raise ValueError("object mass must be positive")
    if mass is not None and total == 0:
        out.loss("object_mass", ir.name, "no authored inertia; applied mass using aggregate geometry bounds", "approximated")
        from .exporters._mesh import geometry

        ctx = Output(ir, out.root, None, False, out.target)
        world = link_pose_map(ir)
        points = []
        for link in ir.links:
            for g in link.collisions or link.visuals:
                p = compose(world[link.name], g.origin)
                points.extend(m.vertices @ rotation(p.quat).T + p.position for m in geometry(ctx, g.geometry))
        out.losses.extend(ctx.losses)
        xyz = np.concatenate(points) if points else np.array([[-.01]*3, [.01]*3])
        lo, hi = xyz.min(axis=0), xyz.max(axis=0)
        dims = np.maximum(hi-lo, .0001)
        central = mass / 12 * (np.sum(dims*dims) - dims*dims)
        fallback = Inertial(mass, tuple((hi+lo)/2), (*central, 0., 0., 0.), "computed")
    else:
        fallback = None
    links = []
    for l in ir.links:
        i = l.inertial
        if mass is not None and total > 0 and i:
            i = replace(i, mass=i.mass * mass/total, inertia=tuple(v * mass/total for v in i.inertia))
        elif fallback and l.name == ir.root:
            i = fallback
        collisions = tuple(replace(g, contact=replace(g.contact, **params)) for g in l.collisions) if params else l.collisions
        links.append(replace(l, inertial=i, collisions=collisions))
    return replace_ir(ir, links=tuple(links))


def _with_asset(out, ir):
    child = Output(ir, out.root, None, False, out.target)
    child.files, child.losses, child.diagnostics = out.files, out.losses, out.diagnostics
    child._file_set, child._loss_set = out._file_set, out._loss_set
    child.memo = out.memo
    if ir.deformable_rest:
        child.loss("deformable_rest", ir.name, "only rigid scene entities are written")
    return child


def _cameras(scene, sampler, out):
    for camera in scene.cameras:
        sampled = sampler.values.get(camera.name, {})
        p = sampler.pose(camera.pose, sampled.get("pose"))
        intrinsics = camera.intrinsics
        if not isinstance(intrinsics, Intrinsics):
            w, h = camera.resolution
            intrinsics = Intrinsics(h/2 / math.tan(math.pi/8), h/2 / math.tan(math.pi/8), w/2, h/2)
            out.loss("camera_intrinsics", camera.name, f"unknown preset {camera.intrinsics!r}; using 45° vertical FoV", "approximated")
        yield camera, compose(p, Pose(quat=(0, 1, 0, 0))), intrinsics  # OpenCV -> graphics


def _export_lighting(scene, sampler, out):
    options = as_alternatives(scene.lighting)
    index = options.ranked()[0]
    if isinstance(scene.lighting, Alternatives):
        out.loss("lighting_alternatives", "scene", f"only highest ranked option {options.options[index].label()} is exported")
    values = sampler.values["_lighting"]["options"][str(index)]
    return sampled_lighting(options.options[index].value, values)


def _color(light):
    return light.color if light.temperature_k is None else temperature_rgb(light.temperature_k)


def _physics_export_options(scene):
    """Read adapter settings from scene groups, keeping their original loss names."""
    for backend, options in scene.physics.backends.items():
        for key, value in options.items():
            if key == "adapter" and isinstance(value, Mapping):
                for field, setting in value.items():
                    yield backend, field, setting
            else:
                yield backend, key, value


def _mjcf(scene, out, entities, sampler):
    import mujoco as mj

    from .exporters import mjcf

    spec = mjcf.new_spec(out)
    spec.option.gravity = scene.physics.gravity
    for backend, key, value in _physics_export_options(scene):
        if backend == "mujoco" and key in ("timestep", "iterations", "tolerance", "ls_iterations", "impratio"):
            setattr(spec.option, key, value)
        else:
            out.loss("physics_option", f"{backend}.{key}", "not mapped to MJCF scene options")
    # Allocate masks for all entities together. Group names are asset-local;
    # cross-entity geom pairs therefore collide unless native MuJoCo weld rules apply.
    from ._rename import rename_ir

    combined = []
    for index, (name, ir, *_) in enumerate(entities):
        prefix = f"e{index}_{usd_identifier(name)}__"
        temp = rename_ir(ir, {}, {l.name: prefix+l.name for l in ir.links})
        f = temp.collision_filter
        links = tuple(replace(l, collisions=tuple(replace(g, groups=tuple(prefix+x for x in g.groups))
                                                   for g in l.collisions)) for l in temp.links)
        combined.append((links, {prefix+g: names for g, names in f.groups.items()},
                         tuple((prefix+a, prefix+b) for a, b in f.group_exclusions),
                         (*f.exclude_pairs, *((j.parent, j.child) for j in temp.joints if not f.parent_child_collisions))))
    pseudo = replace_ir(out.ir, links=tuple(l for links, _, _, _ in combined for l in links),
                        collision_filter=CollisionFilter({g: v for _, groups, _, _ in combined for g, v in groups.items()},
                                                         tuple(p for _, _, groups, _ in combined for p in groups),
                                                         tuple(p for _, _, _, pairs in combined for p in pairs), True))
    masks, excluded = mjcf.collision_masks(_with_asset(out, pseudo))
    mounted, initial = {}, {}
    for index, (name, ir, pose, fixed, q, _, _) in enumerate(entities):
        prefix = f"e{index}_{usd_identifier(name)}__"
        asset_masks = {(l.name, i): masks[prefix+l.name, i] for l in ir.links for i, _ in enumerate(l.collisions)}
        asset_excludes = [(a[len(prefix):], b[len(prefix):]) for a, b in excluded if a.startswith(prefix) and b.startswith(prefix)]
        # Re-reference the scalar coordinates at the sampled startup pose. This
        # keeps the absolute limits and equality equations, unlike just changing ref.
        posed_ir = replace_ir(ir, joints=tuple(
            replace(j, origin=compose(j.origin, joint_motion_pose(j, q[j.name])), default_position=q[j.name]) if j.name in q else j
            for j in ir.joints))
        bodies = mjcf.add_asset(spec, _with_asset(out, posed_ir), pose=pose, prefix=prefix, fixed=fixed,
                                collision_policy=(asset_masks, asset_excludes))
        mounted.update({(name, link): body for link, body in bodies.items()})
        initial.update({prefix+j: v for j, v in q.items()})
    for camera, pose, k in _cameras(scene, sampler, out):
        parent = mounted[tuple(camera.mount)] if camera.mount else spec.worldbody
        w, h = camera.resolution
        parent.add_camera(name=camera.name, pos=pose.position, quat=pose.quat, resolution=(w, h),
                          sensor_size=(w, h), focal_pixel=(k.fx, k.fy), principal_pixel=(k.cx-w/2, h/2-k.cy))
    if scene.cameras:
        near = min(c.near for c in scene.cameras)
        far = max(c.far for c in scene.cameras)
        model = spec.compile()
        extent = model.stat.extent or 1.
        spec.visual.map.znear, spec.visual.map.zfar = near/extent, far/extent
        if any((c.near, c.far) != (near, far) for c in scene.cameras):
            out.loss("camera_clipping", "scene", "MJCF shares a scene-wide clipping range", "approximated")
    lighting = _export_lighting(scene, sampler, out)
    spec.visual.headlight.active = 0
    for i, light in enumerate(lighting.lights):
        if isinstance(light, (RectLight, DiskLight)):
            out.loss("light", light.name, "area light represented by a cosine-falloff spot", "approximated")
            light = SpotLight(light.name, light.pose, light.color, light.temperature_k, light.cast_shadows,
                              light.power, cone_angle=90., cone_softness=1.)
        kind = {"distant": "DIRECTIONAL", "point": "POINT", "spot": "SPOT"}[light_kind(light)]
        strength = light.illuminance if isinstance(light, DistantLight) else candela(light)
        spec.worldbody.add_light(name=f"Light_{i}", type=mj.mjtLightType.__members__[f"mjLIGHT_{kind}"],
                                 pos=light.pose.position, dir=direction(light.pose), castshadow=light.cast_shadows,
                                 diffuse=np.asarray(_color(light))*diffuse_gain(strength, lighting.exposure_ev100),
                                 attenuation=(1., 0., 0.) if isinstance(light, DistantLight) else (0., 0., 1.),
                                 **(dict(cutoff=light.cone_angle, exponent=spot_exponent(light.cone_angle, light.cone_softness))
                                    if isinstance(light, SpotLight) else {}))
    if lighting.dome is not None:
        out.loss("dome", "scene", "portable MJCF export omits scene dome lighting")
    if lighting.background is not None:
        out.loss("background", "scene", "portable MJCF export omits the scene background")
    if initial:
        model = spec.compile()
        qpos = model.qpos0.copy()
        for joint, value in initial.items():
            qpos[model.jnt_qposadr[model.joint(joint).id]] = value
        spec.add_key(name="initial", qpos=qpos)
    return mjcf.finish(spec, out, "scene.xml")


def _usd(scene, out, entities, sampler):
    from .exporters import usd

    stage = usd.new_stage(out, "scene.usda")
    from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdPhysics

    physics = UsdPhysics.Scene.Define(stage, "/World/Physics")
    g = np.array(scene.physics.gravity)
    norm = float(np.linalg.norm(g))
    physics.CreateGravityMagnitudeAttr(norm)
    physics.CreateGravityDirectionAttr(usd.vector(g/norm if norm else (0, 0, -1)))
    for backend, key, _ in _physics_export_options(scene):
        out.loss("physics_option", f"{backend}.{key}", "not mapped to standard UsdPhysics")
    mounted = {}
    for index, (name, ir, pose, fixed, q, _, _) in enumerate(entities):
        base = f"/World/E{index}_{usd_identifier(name)}"
        paths = usd.add_asset(stage, _with_asset(out, ir), base, pose=pose, fixed=fixed, initial_positions=q)
        mounted.update({(name, link): path for link, path in paths.items()})
    for i, (camera, pose, k) in enumerate(_cameras(scene, sampler, out)):
        parent = mounted[tuple(camera.mount)] if camera.mount else "/World"
        cam = UsdGeom.Camera.Define(stage, f"{parent}/Camera_{i}_{usd_identifier(camera.name)}")
        cam.GetPrim().SetDisplayName(camera.name)
        usd.transform(cam, pose)
        w, h = camera.resolution
        f = 10.
        cam.CreateFocalLengthAttr(f)
        cam.CreateHorizontalApertureAttr(w*f/k.fx)
        cam.CreateVerticalApertureAttr(h*f/k.fy)
        cam.CreateHorizontalApertureOffsetAttr((w/2-k.cx)*f/k.fx)
        cam.CreateVerticalApertureOffsetAttr((k.cy-h/2)*f/k.fy)
        cam.CreateClippingRangeAttr(Gf.Vec2f(camera.near, camera.far))
    lighting = _export_lighting(scene, sampler, out)
    for i, light in enumerate(lighting.lights):
        cls = {DistantLight: UsdLux.DistantLight, RectLight: UsdLux.RectLight, DiskLight: UsdLux.DiskLight,
               PointLight: UsdLux.SphereLight, SpotLight: UsdLux.SphereLight}[type(light)]
        prim = cls.Define(stage, f"/World/Light_{i}")
        prim.GetPrim().SetDisplayName(light.name)
        usd.transform(prim, light.pose)
        prim.CreateColorAttr(usd.vector(_color(light)))
        if isinstance(light, DistantLight):
            prim.CreateIntensityAttr(light.illuminance)
            prim.CreateAngleAttr(light.angle)
        else:
            prim.CreateIntensityAttr(light.power)
            prim.CreateNormalizeAttr(True)
            if isinstance(light, (PointLight, DiskLight)):
                prim.CreateRadiusAttr(light.radius)
            if isinstance(light, PointLight):
                prim.CreateTreatAsPointAttr(light.radius == 0.)
            if isinstance(light, RectLight):
                prim.CreateWidthAttr(light.size[0])
                prim.CreateHeightAttr(light.size[1])
            if isinstance(light, SpotLight):
                shaping = UsdLux.ShapingAPI.Apply(prim.GetPrim())
                shaping.CreateShapingConeAngleAttr(light.cone_angle)
                shaping.CreateShapingConeSoftnessAttr(light.cone_softness)
        UsdLux.ShadowAPI.Apply(prim.GetPrim()).CreateShadowEnableAttr(light.cast_shadows)
    if lighting.dome is not None:
        source = lighting.dome
        dome = UsdLux.DomeLight.Define(stage, "/World/Environment")
        if source.texture is not None:
            path = out.resource(Path(source.texture).suffix)
            shutil.copyfile(source.texture, path)
            dome.CreateTextureFileAttr(Sdf.AssetPath("./" + path.relative_to(out.root).as_posix()))
            dome.CreateTextureFormatAttr("latlong" if source.layout == "latlong" else "mirroredBall")
            if source.layout != "latlong":
                out.loss("dome.layout", "scene", "UsdLux has no cubemap cross texture format; renderer-specific import required")
                dome.GetTextureFormatAttr().Clear()
        dome.CreateColorAttr(usd.vector(source.color))
        dome.CreateIntensityAttr(source.intensity)
        if source.cast_shadows is not None:
            UsdLux.ShadowAPI.Apply(dome.GetPrim()).CreateShadowEnableAttr(source.cast_shadows)
        if not source.visible:
            out.loss("dome.visibility", "scene", "portable UsdLux does not separate dome visibility from lighting")
        theta = source.rotation
        usd.transform(dome, Pose(quat=(math.cos(theta/2), 0, 0, math.sin(theta/2))))
    if lighting.background is not None:
        out.loss("background", "scene", "portable USD export omits the non-lighting background")
    return usd.finish(stage, out, "scene.usda")


def _manifest(scene, out, entities, env_id, seed, sampler):
    target = out.target
    exporter = get_exporter(target)
    placements = []

    def register(result):
        out.files.extend(p for p in result.files if p not in out.files)
        out.losses.extend(result.loss.entries)
        out.diagnostics.extend(result.diagnostics)
        return result.path.relative_to(out.root).as_posix()

    # Quality was applied before assembling the scene. Do not re-report
    # the scoped parts at the IR exporter's default lossless preset.
    write = exporter._write if target == "ir-json" else exporter.export
    for i, (name, ir, pose, fixed, q, choice, scale) in enumerate(entities):
        path = register(write(ir, out.root / "entities" / f"{i}_{usd_identifier(name)}"))
        placements.append(dict(name=name, file=path, pose=dict(position=pose.position, quat=pose.quat), fixed=fixed,
                               initial_joint_positions=q, choice=choice, scale=scale))
    data = dict(version=1, env_id=int(env_id), seed=seed, control_dt=scene.control_dt,
                entities=placements, physics=encode_scene(scene.physics))
    if target == "ir-json":
        from .exporters.ir_json import IRJSONExporter
        from ..scene.dist import Choice, Fixed
        from ..scene.alternatives import Alternatives
        from .ir import Mesh

        def asset_resources(patch):
            """References which appear only in editable overrides, not the base IR."""
            def paths(value):
                if isinstance(value, Choice):
                    yield from value.options
                elif isinstance(value, Fixed):
                    yield value.value
                elif value is not None:
                    yield value

            for link_patch in (*patch.links.values(), *patch.geoms.values(), *patch.collision_geoms.values()):
                geom = getattr(link_patch, "geometry", None)
                if isinstance(geom, Mesh):
                    yield geom.path
                material = link_patch.material
                candidates = (o.value for o in material.options) if isinstance(material, Alternatives) else (material,)
                for candidate in candidates:
                    if candidate is not None:
                        for f in fields(candidate):
                            if f.name.endswith("_texture"):
                                yield from paths(getattr(candidate, f.name))

        count = 0

        def bundle(spec):
            nonlocal count
            asset = _asset(spec.asset)
            count += 1
            patch = getattr(spec, "overrides", None)
            overrides = asset.with_overrides(patch).overrides if patch else asset.overrides
            source = register(IRJSONExporter()._write(asset._canonical_ir, out.root / "assets" / str(count),
                                                       extra_refs=asset_resources(overrides)))
            if asset._supplied:
                out.loss("supplied_source", spec.name, "editable scene uses the canonical IR, not backend-native variants")
            return replace(spec, asset=source, **({"overrides": overrides} if hasattr(spec, "overrides") else {}))
        editable = replace(scene, robots=tuple(map(bundle, scene.robots)), objects=tuple(map(bundle, scene.objects)),
                           slots=tuple(replace(s, choices=tuple(map(bundle, s.choices))) for s in scene.slots),
                           deformables=tuple(map(bundle, scene.deformables)))
        resources = {}

        def transfer(ref):
            if ref in resources:
                return resources[ref]
            source = Path(ref)
            dest = out.resource(source.suffix)
            shutil.copyfile(source, dest)
            serialized = dest.relative_to(out.root).as_posix()
            resources[ref] = serialized
            return serialized

        def bundle_map(spec):
            if spec is None or spec.texture is None:
                return spec
            ref = spec.texture
            if isinstance(ref, Choice):
                ref = replace(ref, options=tuple(map(transfer, ref.options)))
            elif isinstance(ref, Fixed):
                ref = replace(ref, value=transfer(ref.value))
            else:
                ref = transfer(ref)
            return replace(spec, texture=ref)

        def bundle_lighting(lighting):
            return replace(lighting, background=bundle_map(lighting.background), dome=bundle_map(lighting.dome))

        lighting = editable.lighting
        if isinstance(lighting, Alternatives):
            lighting = replace(lighting, options=tuple(replace(o, value=bundle_lighting(o.value)) for o in lighting.options))
        else:
            lighting = bundle_lighting(lighting)
        editable = replace(editable, lighting=lighting, splats=tuple(replace(s, file=transfer(s.file)) for s in editable.splats))
        data["scene"] = editable.to_dict()
        data["resources"] = resources
    else:
        for c, pose, k in _cameras(scene, sampler, out):
            # Manifest does not define renderer camera and light schemas.
            out.loss("camera", c.name, "URDF scene manifest is placement-only")
        lighting = _export_lighting(scene, sampler, out)
        for part in ("dome", "background"):
            if getattr(lighting, part) is not None:
                out.loss(part, "scene", "URDF scene manifest is placement-only")
        for light in lighting.lights:
            out.loss("light", light.name, "URDF scene manifest is placement-only")
    main = out.path("scene.json")
    main.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    return main
