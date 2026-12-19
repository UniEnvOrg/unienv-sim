"""Resolve asset sources and group compatible visual builds before simulator init."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from .._quality import quality_kwargs, scene_quality
from ..assets._resources import replace_ir
from ..assets.ir import Joint
from ..assets.loss_policy import ASSET_RULES, attaches_converted_parts
from ..assets.source_selection import consumer_keys
from ..assets.asset import Asset, Assets
from ..assets._usd_preimport import world_preparation
from ..assets.convert import AssetError
from ..assets.overrides import AssetOverrides, _patterns
from ..assets.runtime_overrides import (
    OverrideBinding,
    bind_overrides,
    validate_distributions,
)
from ..errors import UnsupportedError
from ..plugins.registry import load_symbol
from ..scene.spec import ObjectSpec, Pose
from ..scene.alternatives import SelectionError, check_override_keys
from ..state.layout import slot_asset_key, slot_entity, split_slot_assets
from .build_report import OVERRIDE_RULES
from .backdrop import BACKDROP, BackdropPlan, instance_backdrop, resolve_backdrop


def _unique(names, what):
    if any(not name or name in {"_lighting", "_physics", "_native", "_render", BACKDROP} for name in names):
        raise ValueError(f"Empty or reserved {what} name")
    if len(set(names)) != len(names):
        raise ValueError(f"Duplicate {what} names: {names}")


def _frame_sensitive(overrides):
    """Whether a patch states poses, COM or inertia in some link's own frame."""
    return bool(overrides.add_frames) or any(
        rule.com is not None or rule.inertia is not None for rule in overrides.links.values()) or any(
        rule.origin is not None for rule in (*overrides.geoms.values(), *overrides.collision_geoms.values()))


def _reframed(link, offset, ir):
    """Express ``link`` and everything posed in its frame in ``offset``'s parent frame."""
    import numpy as np

    from ..assets._kinematics import compose as _compose, rotation, tensor

    def compose(a, b):
        pose = _compose(a, b)
        return Pose(tuple(map(float, pose.position)), tuple(map(float, pose.quat)))

    inertial = link.inertial
    if inertial is not None:
        r = rotation(offset.quat)
        i = r @ tensor(inertial.inertia) @ r.T
        inertial = replace(inertial, com=tuple(float(v) for v in np.asarray(offset.position) + r @ inertial.com),
                           inertia=tuple(float(v) for v in (i[0, 0], i[1, 1], i[2, 2], i[0, 1], i[0, 2], i[1, 2])))
    link = replace(link, inertial=inertial,
                   visuals=tuple(replace(g, origin=compose(offset, g.origin)) for g in link.visuals),
                   collisions=tuple(replace(g, origin=compose(offset, g.origin)) for g in link.collisions))
    on = link.name
    return dict(
        link=link,
        joints=tuple(replace(j, origin=compose(offset, j.origin)) if j.parent == on else j for j in ir.joints),
        frames=tuple(replace(f, origin=compose(offset, f.origin)) if f.link == on else f for f in ir.frames),
        loop_closures=tuple(replace(c, anchor_a=compose(offset, c.anchor_a) if c.link_a == on else c.anchor_a,
                                    anchor_b=compose(offset, c.anchor_b) if c.link_b == on else c.anchor_b)
                            for c in ir.loop_closures))


def _world_attachment(asset, entity, physics):
    """Find a removable attachment, never an internal joint of a physical base."""
    ir = asset._canonical_ir
    if ir.root != "world" or ir.scene_base is not None:
        return None

    def refuse(reason):
        message = (f"Dynamic object {entity!r}: {reason}; expected an empty world link with one fixed or floating "
                   "joint to the object. Use ObjectSpec(fixed=True) to retain the world attachment.")
        item = ASSET_RULES.decide("asset.joint_type.unsupported", f"entity/{entity}", subject=entity,
                                  detail=message, consumer=f"{physics}:physics" if physics else None, role="physics")
        raise UnsupportedError(message, items=(item,))

    root = next(link for link in ir.links if link.name == ir.root)
    if (root.inertial or root.visuals or root.collisions or any(f.link == ir.root for f in ir.frames)
            or any(ir.root in (loop.link_a, loop.link_b) for loop in ir.loop_closures)):
        refuse("cannot drop a non-empty or constrained world link")
    edges = [joint for joint in ir.joints if joint.parent == ir.root]
    if len(edges) != 1:
        refuse(f"world link has {len(edges)} branches")
    edge, = edges
    if edge.type not in ("fixed", "floating"):
        refuse(f"non-fixed {edge.type} joint {edge.name!r} attaches {edge.child!r} directly to world")
    patch = asset.overrides
    world_rules = _patterns(patch.links, (ir.root,), "links", lambda *_: None)[ir.root]
    if (ir.root in patch.links or edge.name in patch.joints or edge.name in patch.actuators
            or any(rule.com is not None or rule.inertia is not None for rule in world_rules)
            or any(f.link == ir.root for f in patch.add_frames)):
        refuse("an override references the world frame or its attachment")
    for filt in (ir.collision_filter, patch.collision_filter):
        if filt and (any(ir.root in group for group in filt.groups.values())
                     or any(ir.root in pair for pair in filt.exclude_pairs)):
            refuse("a collision constraint references the world link")
    # Use the origin after static whole-asset scaling, before per-instance draws.
    return next(j for j in asset.ir.joints if j.name == edge.name)


def _free_object(asset, entity, physics):
    """Return the physical subtree and any world edge folded into its initial pose."""
    # A standalone USD placement or a world weld is superseded by ObjectSpec.
    # Export the physical subtree, never a native file that reintroduces it.
    ir = asset._canonical_ir
    attachment = _world_attachment(asset, entity, physics)
    base = attachment or ir.standalone_scene_base
    if base is None or any(f.link == ir.root for f in ir.frames):
        return asset, None  # True scene wrappers still go through the typed refusal.
    joints, frames, loops = ir.joints, ir.frames, ir.loop_closures
    links = tuple(link for link in ir.links if link.name != ir.root)
    if attachment is None and base.origin != Pose():
        # The wrapper places the physical link at an offset from the package
        # frame (e.g. a Y-up source below a Z-up origin). Fold that offset into
        # the link so its frame is the package frame: ObjectSpec.pose and
        # root_pose then mean the same placement as for a fixed instance.
        if _frame_sensitive(asset.overrides):
            return asset, None  # Those patches name poses in the unfolded link frame.
        moved = _reframed(next(link for link in links if link.name == base.child), base.origin, ir)
        links = tuple(moved['link'] if link.name == base.child else link for link in links)
        joints, frames, loops = moved['joints'], moved['frames'], moved['loop_closures']
    physical = replace_ir(ir, root=base.child, scene_base=None, links=links, frames=frames, loop_closures=loops,
                          joints=tuple(joint for joint in joints if joint.name != base.name))
    result = Asset(physical, overrides=asset.overrides)
    if asset._alias_manifest:
        result._alias_manifest = asset._alias_manifest
        result._manifest = asset.manifest
    return result, attachment


def _sources(scene, *, physics=None, root_attachments=None):
    from ..assets.deformables import prepare_deformable_asset, validate_deformable

    entities = (*scene.robots, *scene.objects)
    refs = [(s.name, s) for s in entities]
    for slot in scene.slots:
        refs.extend((f"{slot.name}/{obj.name}", obj) for obj in slot.choices)
    _unique([name for name, _ in refs] + [s.name for s in (*scene.slots, *scene.deformables)], "asset entity")
    assets = {}
    paths, prepared = {}, {}
    for name, entity in refs:
        try:
            if isinstance(entity.asset, Asset):
                asset = entity.asset
            elif isinstance(entity.asset, (str, Path)):
                # Repeated instances share the parsed source. Apply their own
                # overrides below, and start fresh on every new scene freeze.
                source = Path(entity.asset).expanduser().absolute()
                if source not in paths:
                    paths[source] = Asset.load(entity.asset)
                asset = paths[source]
            else:
                asset = Asset.load(entity.asset)
        except AssetError as exc:
            if physics is None:
                raise
            item = ASSET_RULES.decide("asset.source_unavailable", f"entity/{name}", subject=name,
                                      detail=str(exc), consumer=f"{physics}:physics", role="physics")
            raise SelectionError(str(item), items=(item,)) from exc
        patch = getattr(entity, "overrides", None)
        free_object = isinstance(entity, ObjectSpec) and not entity.fixed
        key = (asset, id(patch), free_object)
        if key not in prepared:
            authored = asset.with_overrides(patch) if patch is not None else asset
            # ObjectSpec.mass is a total mass after scene scaling (possibly
            # sampled). The adapter's existing mass override scales this
            # positive inertial baseline and its tensor together.
            # Finalize the same canonical IR for simulation and render-only
            # playback, before backend selection or recording fingerprints.
            authored = authored._with_programmatic_inertia()
            prepared[key] = _free_object(authored, name, physics) if free_object else (authored, None)
        asset, attachment = prepared[key]
        assets[name] = asset
        if root_attachments is not None and attachment is not None:
            root_attachments[name] = attachment
        if not getattr(entity, "fixed", getattr(entity, "fixed_base", False)):
            loose = asset.ir.provenance.mesh if asset.ir.provenance is not None else None
            if loose is not None and (loose.collision == "mesh" or any(link.inertial is None for link in asset.ir.links)):
                raise ValueError(f"{name!r}: a loose mesh with triangle collision or no solid inertia must be fixed; "
                                 "use convex collision and a closed surface for a movable object")
    for deformable in scene.deformables:
        assets[deformable.name] = asset = prepare_deformable_asset(deformable)
        validate_deformable(deformable, asset.ir, assets, {e.name for e in entities})
    return assets


def _alias_scales(scene, assets, backend):
    """Plan one effective scene for validation, sampling, simulation and rendering."""
    import math
    from numbers import Real

    from ..scene.dist import Dist, Fixed
    from ._runtime_writes import scale_refusal

    if not any(asset._alias_manifest for asset in assets.values()):
        return scene, {}
    factors = {}
    for robot in scene.robots:
        if assets[robot.name].intrinsic_scale != 1 or assets[robot.name].intrinsic_mass is not None:
            raise ValueError(f"{robot.name}: a scaled alias requires ObjectSpec, not RobotSpec")

    def scaled(obj, key):
        asset = assets[key]
        if not asset._alias_manifest:
            return obj
        factor = asset.intrinsic_scale
        value = obj.scale.value if isinstance(obj.scale, Fixed) else obj.scale
        if isinstance(value, Dist):
            raise scale_refusal(backend, key)

        def multiply(x):
            if not isinstance(x, Real) or isinstance(x, bool):
                raise TypeError(f"{key}: expected a numeric object scale")
            return x * factor

        effective = tuple(map(multiply, value)) if isinstance(value, (tuple, list)) else multiply(value)
        # alias.mass is the listing mass at package size; ObjectSpec.scale on top preserves that density.
        mass = obj.mass
        if mass is None and asset.intrinsic_mass is not None:
            mass = asset.intrinsic_mass * (math.prod(value) if isinstance(value, (tuple, list)) else value ** 3)
        source = "object_spec" if obj.mass is not None else "alias_listing" if mass is not None else "density_scaled"
        factors[key] = {"intrinsic_scale": factor, "object_scale": value, "effective_scale": effective,
                        "intrinsic_mass": asset.intrinsic_mass, "mass_source": source}
        if factor == 1 and mass is obj.mass:
            return obj
        return replace(obj, scale=Fixed(effective) if isinstance(obj.scale, Fixed) else effective, mass=mass)

    objects = [scaled(obj, obj.name) for obj in scene.objects]
    slots = [replace(slot, choices=[scaled(obj, slot_asset_key(slot.name, obj.name)) for obj in slot.choices])
             for slot in scene.slots]
    return (replace(scene, objects=objects, slots=slots) if factors else scene), factors


def _quality_options(scene):
    scene_quality(scene)
    options = {}
    refs = [(ent.name, ent) for ent in (*scene.robots, *scene.objects)]
    refs.extend((f"{slot.name}/{obj.name}", obj) for slot in scene.slots for obj in slot.choices)
    for name, entity in refs:
        fixed = getattr(entity, 'fixed_base', getattr(entity, 'fixed', False))
        options[name] = quality_kwargs(*scene_quality(scene, entity), static=fixed)
    return options


def _assets(assets, backend, role, *, variant=None, authored_materials=False, quality=None):
    result, handles = {}, {}
    for name, asset in assets.items():
        # Within one consumer the same Asset has identical selection, target
        # versions and overrides. Build a handle once for its instances.
        options = quality.get(name, {}) if quality else {}
        key = (id(asset), tuple(options.items()))
        if key not in handles:
            handles[key] = (asset.handle(backend, role, variant=variant, **options)
                            if variant and (asset.needs_variant_resolution or authored_materials)
                            else asset.handle(backend, role, **options))
        result[name] = handles[key]
    return Assets(result, role)


def _ranked_render_assets(assets, backend, caps, variants, default, backdrops, *, quality=None):
    """Resolve before simulator init, grouping variants that can share one visual build."""
    variants = tuple(variants) or (default,)
    if default in variants:
        variants = (default, *(v for v in variants if v != default))
    by_variant = {v: _assets(assets, backend, "render", variant=v,
                             authored_materials=caps.for_variant(v).resolve_authored_materials, quality=quality) for v in variants}
    groups = {}
    for variant, handles in by_variant.items():
        signature = [caps.for_variant(variant).render_only]
        for entity, handle in handles.items():
            if handle.needs_variant_resolution:
                handle.prepare()
                # Identity is only needed to compare different variants. For
                # inline room meshes this hashes millions of coordinates.
                if len(by_variant) > 1:
                    signature.append(handle.representation_key())
        backdrop = backdrops.get(variant)
        if backdrop is not None:
            # An instance shares its static geometry across variants. HDRIs are
            # already materialized separately by each variant's lighting plan.
            geometry = instance_backdrop(backdrop)
            signature.append(backdrop.selection.index if "mesh_pose" in geometry or "splat" in geometry else None)
            if backdrop.handle is not None:
                if len(by_variant) > 1:
                    signature.append(backdrop.handle.representation_key())
                handles = by_variant[variant] = Assets({**handles, BACKDROP: backdrop.handle}, "render")
        groups.setdefault(tuple(signature), []).append(variant)
    # Regular variants keep the first (potentially fused) instance.
    return tuple(tuple(group) for key, group in sorted(groups.items(), key=lambda item: item[0][0])), by_variant


@dataclass(frozen=True)
class _AssetPlan:
    handles: dict[str, tuple[Assets, Assets]]
    asset_overrides: dict[str, AssetOverrides]
    override_plans: dict[str, tuple[OverrideBinding, ...]]
    split: frozenset[str]
    backdrops: dict[str, dict[str, BackdropPlan]]
    variants: dict[str, dict[str, Assets]]
    groups: dict[str, tuple[tuple[str, ...], ...]]
    alias_scales: dict[str, dict]
    root_attachments: dict[str, Joint]


def _source_handles(scene, spec, render, hosts, device, ledger, *, simulate):
    quality = _quality_options(scene)
    physics = spec.name
    render_specs, override_keys = render.specs, render.override_keys
    p_host, r_hosts = hosts.physics, hosts.render
    preparation = {name: selection.prepare_assets for name, selection in {**render_specs, physics: spec}.items()
                   if (p_host if name == physics else r_hosts[name]) is None and selection.prepare_assets is not None}
    prepared = set()

    def prepare(name):
        if name not in prepared:
            load_symbol(preparation[name])(device=device)
            prepared.add(name)

    def prepare_usd():
        for name in preparation:
            prepare(name)

    # Discover manifests and recipes without starting a runtime. Prepare before
    # the first USD import, including one nested in a part or a resolver result.
    attachments = {}
    if preparation:
        token = world_preparation.set(prepare_usd)
        try:
            assets = _sources(scene, physics=physics, root_attachments=attachments)
        finally:
            world_preparation.reset(token)
    else:
        assets = _sources(scene, physics=physics, root_attachments=attachments)
    scene, factors = _alias_scales(scene, assets, physics)
    ranked = any(asset.needs_variant_resolution for asset in assets.values())
    composed = any(asset.composition is not None for asset in assets.values())
    for name in preparation:
        attachment = (composed and name == physics and any(attaches_converted_parts(name, "physics", target)
                                                            for target in spec.physics.asset_targets))
        if ranked or attachment:
            # Composite validation can resolve per-part target files before the
            # world builds, even when no source selection is ranked.
            prepare(name)
    if spec.physics.validate_scene is not None:
        load_symbol(spec.physics.validate_scene)(scene, _assets(assets, physics, "physics", quality=quality))
    from ..assets.materials import replacements, validate_replacement
    for entity, asset in assets.items():
        for selector, material in replacements(asset.overrides):
            what = f"{entity}: material override {selector}"
            validate_replacement(material, what)
            check_override_keys(material, override_keys, what=what)
        if simulate:
            try:
                validate_distributions(asset.overrides, entity, physics, spec.physics.capabilities.per_env_overrides)
            except ValueError as exc:
                ledger.add(OVERRIDE_RULES.decide("override.unsupported", f"entity/{entity}", subject=entity,
                                                 detail=str(exc), consumer=f"{physics}:physics", role="physics"))
                raise
    handles = {name: (_assets(assets, name, "physics", quality=quality), _assets(assets, name, "render", quality=quality))
               for name in sorted({physics, *render_specs})}
    for entity, handle in handles[physics][0].items():
        asset = assets[entity]
        if simulate and (asset.has_alternatives or not spec.physics.asset_targets
                         or asset._permits_collision_variant(handle.source_key, "physics")
                         or handle.needs_physics_preflight()):
            try:
                handle.prepare()
            except SelectionError as exc:
                items = tuple(replace(item, subject_id=f"entity/{entity}/{item.subject_id}") for item in exc.items)
                raise SelectionError(f"Asset for {entity!r}: {exc}", items=items) from exc
    return scene, assets, handles, factors, attachments


def _plan_backdrops(scene, render):
    routes, render_specs, capabilities, plans = render.routes, render.specs, render.capabilities, render.lighting
    backdrop_plans, backdrop_assets = {}, {}
    if scene.backdrop is not None:
        outputs_by_route = {}
        for route_outputs in routes.values():
            for output, route in route_outputs.items():
                if route is not None:
                    outputs_by_route.setdefault(route, set()).add(output)
            if "rgb_debug" in route_outputs and route_outputs["rgb_debug"] is None:
                # An RGB-only backdrop cannot be composed against unrelated depth.
                outputs_by_route[route_outputs["rgb"]].add("rgb_debug")

        def backdrop_asset(option):
            if id(option) not in backdrop_assets:
                backdrop_assets[id(option)] = option.asset if isinstance(option.asset, Asset) else Asset.load(option.asset)
            return backdrop_assets[id(option)]

        for (name, variant), outputs in sorted(outputs_by_route.items()):
            spec_for = render_specs[name]
            caps = capabilities[name]
            plan = resolve_backdrop(scene.backdrop, caps.for_variant(variant), plans[name][variant],
                                    backend=name, variant=variant, keys=consumer_keys(name, "render", spec_for.families, variant),
                                    outputs=outputs, asset_for=backdrop_asset, visual_quality=scene.visual_quality)
            backdrop_plans.setdefault(name, {})[variant] = plan
            if background := instance_backdrop(plan).get("background"):
                plans[name][variant] = replace(plans[name][variant], backdrop_background=background)
    return backdrop_plans


def _check_physics_assets(spec, handles, scene, *, simulate=True):
    physics = spec.name
    def refuse_asset(feature, entity, message):
        item = ASSET_RULES.decide(f"asset.{feature}.unsupported", f"entity/{entity}", subject=entity,
                                  detail=message, consumer=f"{physics}:physics", role="physics")
        raise UnsupportedError(message, items=(item,))

    fixed = {e.name: e.fixed_base for e in scene.robots}
    fixed.update((e.name, e.fixed) for e in scene.objects)
    fixed.update((slot_asset_key(slot.name, choice.name), choice.fixed) for slot in scene.slots for choice in slot.choices)
    for entity, handle in handles[physics][0].items():
        ir = handle.ir
        if simulate and entity in fixed:
            # A fixed scene placement only restrains the root's fixed-joint
            # island. Descendants of a movable joint still need mass properties.
            stationary = set()
            if fixed[entity]:
                children = {}
                for joint in ir.joints:
                    if joint.type == 'fixed':
                        children.setdefault(joint.parent, []).append(joint.child)
                pending = [ir.root]
                while pending:
                    link = pending.pop()
                    if link not in stationary:
                        stationary.add(link)
                        pending.extend(children.get(link, ()))
            undefined_mass = [l.name for l in ir.links if l.name not in stationary and l.collisions
                              and l.inertial is None and not l.fixed_massless]
            if undefined_mass:
                path = handle.input_path
                supplied_usd = path is not None and path.suffix.lower() in ('.usd', '.usda', '.usdc', '.usdz')
                if supplied_usd:
                    handle.prepare()
                if not (supplied_usd and handle.native):
                    raise ValueError(f'{entity!r}: moving colliders lack usable mass properties: {undefined_mass}. '
                                     'Author explicit mass and inertia or repair the source collision volume.')
        caps = spec.physics.capabilities
        if ir.scene_base is not None and not fixed.get(entity, True):
            refuse_asset('joint_type', entity, f'{entity!r}: the scene wrapper must have an anchored world root (fixed_base=True)')
        missing = sorted({joint.type for joint in ir.movable_joints
                          if not (caps.scene_base_lowering and joint.name == ir.scene_base)}
                         & caps.unsupported_internal_joints)
        if missing:
            refuse_asset("joint_type", entity,
                         f"Backend {physics!r}: unsupported internal joint coordinates {missing} in {entity!r}")
        pid = [act.name for act in ir.actuators if act.kind == 'pid']
        if pid and 'pid' not in (caps.actuator_kinds or ()):
            refuse_asset('actuator', entity, f"Backend {physics!r}: unsupported native PID actuators {pid} in {entity!r}")
        for feature, label, have, wanted in (
            ("actuator", "actuator", caps.actuator_kinds, {a.kind for a in ir.actuators}),
            ("loop_closure", "loop closure", caps.loop_closure_kinds, {c.kind for c in ir.loop_closures}),
            ("tendon", "tendon", caps.tendon_kinds, {"fixed"} if ir.tendons else set()),
        ):
            if have is not None and (missing_kinds := wanted - have):
                if not have and feature != "actuator":
                    refuse_asset(feature, entity, f"Backend {physics!r}: {feature}s needed by {entity!r}")
                refuse_asset(feature, entity,
                             f"Backend {physics!r}: unsupported {label} kinds {sorted(missing_kinds)} in {entity!r}")


def _plan_assets(scene, spec, render, hosts, device, ledger, *, simulate, playback_assets=None):
    physics = spec.name
    capabilities, plans = render.capabilities, render.lighting
    scene, assets, handles, factors, attachments = _source_handles(scene, spec, render, hosts, device, ledger, simulate=simulate)
    # Replay validates the original physics handles before supplying any
    # presentation-only assets. Never change canonical handles or overrides.
    visuals = playback_assets(handles[physics][0], assets) if playback_assets else assets
    backdrop_plans = _plan_backdrops(scene, render)
    render_asset_variants, render_groups = {}, {}
    if (visuals is not assets or backdrop_plans or any(asset.needs_variant_resolution for asset in visuals.values())
            or any(c.resolve_authored_materials or c.render_only for caps in capabilities.values() for c in (caps, *caps.variants.values()))):
        for name, caps in capabilities.items():
            if visuals is assets and name not in plans and not any(a.needs_variant_resolution for a in assets.values()):
                continue
            groups, by_variant = _ranked_render_assets(visuals, name, caps, tuple(plans.get(name, {})),
                                                      caps.renderers[0], backdrop_plans.get(name, {}),
                                                      quality=_quality_options(scene))
            handles[name] = (handles[name][0], by_variant[groups[0][0]])
            render_asset_variants[name], render_groups[name] = by_variant, groups
    _check_physics_assets(spec, handles, scene, simulate=simulate)
    override_plans = {entity: bind_overrides(handle.ir, assets[entity].overrides, entity)
             for entity, handle in handles[physics][0].items()} if simulate else {}
    split = split_slot_assets(scene, handles[physics][0])
    _unique([*scene.entity_names(), *(camera.name for camera in scene.cameras), *(s.name for s in scene.splats),
             *(element.name for element in scene.native_elements),
             *(slot_entity(slot.name, obj.name) for slot in scene.slots if slot.name in split for obj in slot.choices)],
            "scene/state entity")
    return scene, _AssetPlan(handles, {entity: asset.overrides for entity, asset in assets.items()},
                             override_plans, split, backdrop_plans, render_asset_variants, render_groups, factors, attachments)
