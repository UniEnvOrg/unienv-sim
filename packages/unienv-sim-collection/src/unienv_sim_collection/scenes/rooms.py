"""Build fixed room shells and articulated fixtures from pinned layout packages."""
from dataclasses import dataclass, field, replace
import logging
from math import cos, isfinite, sin
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, Mapping

from unienv_sim.assets.importers.primitives import compose_pose, inverse, quat_product
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.scene import ObjectSpec, Pose, RobotSpec
from unienv_sim.state.kinematics import compose_pose as batched_compose_pose

from ._room_finishes import desk_finishes, desk_geoms, recorded_desks, sampled_table

if TYPE_CHECKING:
    from unienv_sim_assets.layout import Workstation


@dataclass(frozen=True)
class RoomReceptacle:
    """Oriented box, with a pose relative to the named fixture link or its root."""
    entity: str
    link: str
    pose: Pose
    size: tuple[float, float, float]


@dataclass(frozen=True)
class RoomHandle:
    world: object
    ref: str
    shell: str
    fixtures: Mapping[str, str]
    receptacles: Mapping[str, RoomReceptacle]

    objects: Mapping[str, str] = field(default_factory=dict)
    workstations: tuple["Workstation", ...] = ()

    def receptacle_pose(self, name, state=None):
        """World pose of the receptacle per environment, in packed XYZ/WXYZ order."""
        region = self.receptacles[name]
        ir = self.world.asset_ir(region.entity)
        index = next(i for i, link in enumerate(ir.links) if link.name == region.link)
        body = self.world.body_poses(region.entity, state)[:, index]
        xp = self.world.backend
        local = xp.asarray((*region.pose.position, *region.pose.quat), dtype=body.dtype, device=self.world.device)
        return batched_compose_pose(body, local, xp)


def _worktop_geoms(ir, pose, q, heights):
    """Collision faces at the reserved surface height, not legs or moving drawers."""
    import numpy as np
    from unienv_sim.assets import Box, Cylinder, Mesh, TriangleMesh
    from unienv_sim.assets.importers.primitives import rotation
    from unienv_sim.state.kinematics import link_pose_map

    ir = ir.with_pinned_scene_base() if ir.standalone_scene_base else ir
    poses = link_pose_map(ir, q, root=pose)
    fixed = {ir.root}
    for joint in ir.joints:
        if joint.type == 'fixed' and joint.parent in fixed:
            fixed.add(joint.child)
    for link in ir.links:
        if link.name not in fixed:
            continue
        for geom in link.collisions:
            world = compose_pose(poses[link.name], geom.origin)
            up = rotation(world.quat)[2]
            shape = geom.geometry
            if isinstance(shape, Box):
                extent = abs(up) @ shape.size / 2
            elif isinstance(shape, Cylinder):
                extent = abs(up[2]) * shape.length / 2 + np.linalg.norm(up[:2]) * shape.radius
            elif isinstance(shape, (Mesh, TriangleMesh)):
                from ..tasks._fixtures import _vertices
                extent = np.max(_vertices(shape, ir) @ up)
            else:
                continue
            # Match G13 collision heights to 1 mm across coplanar counter pieces.
            if any(abs(world.position[2] + extent - z) <= .001 for z in heights):
                yield f'{link.name}/{geom.name}'


def _worktop_overrides(keys, package, physics):
    from unienv_sim.assets.overrides import GeomOverride
    from unienv_sim.physics.materials import MATERIALS
    from ._work_surfaces import reviewed_material

    material = reviewed_material(package)
    overrides = {}
    for key in keys:
        source = physics['contacts'][key]['friction']['source']
        prefix = 'derived:material_class:'
        name = source.removeprefix(prefix) if source.startswith(prefix) else material
        if name not in MATERIALS:
            logging.getLogger(__name__).debug('%s %s: no reviewed material; keeping baked friction', package['id'], key)
            continue
        overrides[key] = GeomOverride(friction=MATERIALS[name].dynamic_friction)
    return overrides


def baked_asset(asset, physics, *, worktops=()):
    """Fill baked missing values; optionally apply the station contact law to native worktops."""
    from unienv_sim.assets import Asset
    from unienv_sim.assets._resources import replace_ir

    links = []
    for link in asset.ir.links:
        inertial = link.inertial
        if inertial:
            mass = physics['mass'][link.name]['kg']
            if mass != inertial.mass:
                if inertial.source != 'computed' or inertial.mass <= 0:
                    raise ValueError(f'{link.name}: cannot override authored mass')
                inertial = replace(inertial, mass=mass, inertia=tuple(v * mass/inertial.mass for v in inertial.inertia))
        geoms = []
        for geom in link.collisions:
            path = f'{link.name}/{geom.name}'
            values = physics['contacts'][path]
            params = geom.contact
            for key, row in values.items():
                current = getattr(params, key)
                if current is None:
                    params = replace(params, **{key: row['value']})
                elif current != row['value']:
                    raise ValueError(f'{geom.name}: cannot override authored {key}')
            if path in worktops:
                from .table import _tuned_top_contact
                # An authored solref disables portable restitution in the exporter.
                # Keep the direct mapping (including e=0) and its paired impedance.
                solref = params.backends.get('mujoco', {}).get('solref')
                if (solref is None and params.restitution is None) or (solref and solref[0] > 0):
                    params = _tuned_top_contact(params)
            geoms.append(replace(geom, contact=params))
        links.append(replace(link, inertial=inertial, collisions=tuple(geoms)))
    if links == list(asset.ir.links):
        return asset
    return Asset(replace_ir(asset.ir, links=tuple(links)))


def _layer(layout, version, keep_out):
    from unienv_sim import MeshBackdrop
    from unienv_sim.recording import VisualLayer
    from unienv_sim_procgen import dress_room

    dressing = dress_room(layout, version=version, keep_out=keep_out)
    return VisualLayer(MeshBackdrop(dressing.asset, semantic='room_dressing'), dressing.lighting,
                       {'shell': 'shell', 'fingerprint': dressing.shell_fingerprint}, dressing.manifest)


def room_visual_layer(layout, recorded_scene, *, version='v1', keep_out=None):
    """Bind the baked recipe to a recorded procedural room for EpisodeRenderer.

    V2 ``keep_out`` takes (xyz_min, xyz_max) pairs in the room frame; undo
    the recorded shell pose before supplying world-space reservations.
    V2 also styles recorded default-material work tables, without changing
    their contacts. Sampled and custom work surfaces are retained. V3
    keeps V2's room and additionally styles reviewed desk work surfaces that
    still have their original package material. V4 also covers shell trim
    to avoid coplanar faces. Replay defaults to V1 for legacy recordings.
    """
    from unienv_sim.recording import recorded_replay_fingerprint

    layer = _layer(layout, version, keep_out)
    shell = next((o for o in recorded_scene.objects if o.name == 'shell' and o.fixed), None)
    if shell is None or recorded_replay_fingerprint(shell.asset, version=3) != layer.bind['fingerprint']:
        raise ValueError('Recorded shell fingerprint does not match layout')
    if version in ('v2', 'v3', 'v4'):
        from unienv_sim_assets.layout import decode_layout

        recipe = decode_layout(layout, pinned=True) if isinstance(layout, dict) else layout
        materials = table_visual_materials(recipe, recorded_scene)
        if version in ('v3', 'v4'):
            materials.update(recorded_desks(recipe, recorded_scene, layer.manifest['desk_finishes']))
        layer = replace(layer, visual_materials=materials)
    return replace(layer, backdrop=replace(layer.backdrop, pose=shell.pose))


def _sampled_finish(layout, name):
    from ._table_parts import _batch

    finish, frame = sampled_table(layout, name)
    # Use the kitchen block's walnut stock, without the detailed stave geometry.
    grain = 'walnut' if finish == 'butcher_block' else finish
    return finish, {'top': _batch('top', grain, (0., 0.)).material,
                    '*': _batch('frame', frame, (0., 0.)).material}


def table_visual_materials(layout, recorded_scene) -> dict:
    """Replay equivalent of table_finish='sampled', without changing contact.

    Return VisualLayer.visual_materials for the recorded fallback box tables.
    Leave furniture, absent reservations and explicit detailed tables alone.
    """
    from unienv_sim_assets.layout import decode_layout

    from .table import _LEGS, _TOP

    recipe = decode_layout(layout, pinned=True) if isinstance(layout, dict) else layout
    fixed = {obj.name: obj for obj in recorded_scene.objects if obj.fixed}
    materials = {}
    for station in getattr(recipe, 'workstations', ()):
        if station.mode != 'table' or station.surface.name not in fixed:
            continue
        name = station.surface.name
        visuals = {v.name: v.material for link in fixed[name].asset.ir.links for v in link.visuals}
        if visuals == dict.fromkeys(('leg_sw', 'leg_se', 'leg_nw', 'leg_ne'), _LEGS) | {'top': _TOP}:
            materials[name] = _sampled_finish(recipe, name)[1]
    return materials


def build_room(world, layout_ref, *, offset=Pose(), freeze_fixtures=(), keep_live=(), table_recipes=None,
               table_finish: Literal['sampled'] | None = None, desk_finish: Literal['sampled'] | None = None,
               tuned_contact=True, dressing: Literal['v1', 'v2', 'v3', 'v4'] | None = None, keep_out=None) -> RoomHandle:
    """Contribute a versioned room before freeze, using SI units and Z-up.

    ``offset`` maps the whole room into world coordinates. Each placement's yaw
    acts about room +Z before its authored local orientation. The canonical
    scene reset restores authored open fractions and zero joint velocity only
    on the reset rows; no separate room step or reset hook is needed.

    ``dressing="v1"`` adds render-only wall finishes, trim and calibrated
    lighting (requires unienv-sim-procgen). ``"v2"`` also adds glazing,
    fixtures and kitchen details. Its optional ``keep_out`` boxes are pairs
    of xyz minima and maxima in metres in the room frame, before ``offset``.
    ``"v3"`` keeps V2's room choices and protects sunlit highlights.
    ``"v4"`` adds trim clearance without changing the physical shell.
    None keeps the baked visuals. Request table and desk finishes separately
    when building a live room.

    ``desk_finish="sampled"`` changes only the slab visual of a reviewed
    furniture desk used as a workstation surface. Its original contact class
    and the station reservation are unchanged. None keeps the package look.

    ``table_recipes`` maps table-mode station surface names to TableRecipes.
    Overall dimensions and support-box thickness must match the layout.
    ``table_finish='sampled'`` gives the remaining box tables deterministic
    program-weighted CC0 finishes and corresponding sliding friction. This
    does not alter station records, geometry or placement randomness.

    For furniture-mode stations, fixed top colliders on every support in the
    run get the reviewed material's sliding friction. Native worktops use the
    same 4 ms contact as tables; portable restitution keeps its direct law.
    ``tuned_contact=False`` preserves baked furniture contacts and disables
    tuning on procedural tables, including explicit ``table_recipes``.

    ``freeze_fixtures`` selects fixture names (or ``"all"``), minus the names
    in ``keep_live``. Selected joints are welded at the layout pose and lose
    their state entries. Entity names, link poses and receptacles are preserved.
    """
    from unienv_sim.assets import AssetOverrides, JointOverride
    from unienv_sim_assets import load, resolve
    from unienv_sim_assets.layout import LAYOUT_FILE, ProceduralShell, RoomLayoutV2, decode_layout, read_layout

    if desk_finish not in (None, 'sampled'):
        raise ValueError("desk_finish must be None or 'sampled'")
    if table_finish not in (None, 'sampled'):
        raise ValueError("table_finish must be None or 'sampled'")
    if not isinstance(tuned_contact, bool):
        raise ValueError('tuned_contact must be a boolean')
    if world.scene.frozen:
        raise RuntimeError('Cannot contribute a room after the scene is frozen')
    if isinstance(layout_ref, dict):
        recipe = decode_layout(layout_ref, pinned=True)
        if not isinstance(recipe, RoomLayoutV2):
            raise ValueError('Inline recipes require a pinned v2 or v3 layout')
        ref = recipe.generator['catalog_snapshot']
        owner = 'room:shell'
    else:
        package = resolve(layout_ref)
        if not package.id.startswith('layouts/'):
            raise ValueError(f'{layout_ref!r} is not a layout package')
        recipe = read_layout(package.path / LAYOUT_FILE, pinned=True)
        ref, owner = package.ref, f'room:{package.id}'
    valid = {p.name for p in recipe.fixtures}

    def fixture_names(names):
        return {names} if isinstance(names, str) else set(names)

    selected = valid if freeze_fixtures == "all" else fixture_names(freeze_fixtures)
    live = fixture_names(keep_live)
    unknown = (selected | live) - valid
    if unknown:
        raise ValueError(f"Unknown fixtures: {sorted(unknown)}; valid fixtures: {sorted(valid)}")
    frozen = selected - live
    stations = tuple(_transform_station(s, offset) for s in getattr(recipe, 'workstations', ()))
    heights = {}
    for station in stations:
        if tuned_contact and station.mode == 'furniture':
            for name in station.supports:
                heights.setdefault(name, set()).add(station.top.z)
    tables = [s.surface for s in stations if s.mode == 'table']
    names = {'shell'} | {p.name for p in recipe.placements} | {t.name for t in tables}
    if duplicates := names & world.scene.owners.keys():
        raise ValueError(f'Room entity names already in use: {sorted(duplicates)}')
    assets, specs = {}, []
    rig = None
    if isinstance(recipe, RoomLayoutV2):
        from .shell import lighting, procedural_shell
        if dressing is None:
            rig = lighting(recipe.lighting, offset)
        if isinstance(recipe.shell, ProceduralShell):
            specs.append(ObjectSpec('shell', procedural_shell(recipe), pose=offset, fixed=True))
    desks = desk_finishes(recipe) if desk_finish else {}
    for placement in recipe.placements:
        if placement.ref not in assets:
            part = resolve(placement.ref)
            _, metadata = read_local_package(part.path)
            assets[placement.ref] = metadata, load(part.ref)
        package, asset = assets[placement.ref]
        kind = package.get('kind')
        q = recipe.validate_asset(placement, kind, asset.ir)
        yaw = placement.yaw * .5
        rotation = quat_product((cos(yaw), 0., 0., sin(yaw)), placement.pose.quat)
        pose = compose_pose(offset, Pose(placement.pose.position, rotation))
        overrides = None
        if isinstance(recipe, RoomLayoutV2):
            physics = recipe.physics[placement.name]
            keys = ()
            if placement.name in heights:
                keys = tuple(_worktop_geoms(asset.ir, pose, q, heights[placement.name]))
                if geoms := _worktop_overrides(keys, package, physics):
                    overrides = AssetOverrides(collision_geoms=geoms)
            asset = baked_asset(asset, physics, worktops=keys)
        if placement.name in desks:
            overrides = replace(overrides or AssetOverrides(), geoms=desk_geoms(placement.ref, desks[placement.name]))
        if kind == 'fixture' and asset.ir.movable_joints:
            if placement.name in frozen:
                # fixed_base already pins the free placement edge of a standalone USD actor.
                base = asset.ir.standalone_scene_base
                overrides = replace(overrides or AssetOverrides(), joints={
                    j.name: JointOverride(fixed=True, default_position=q.get(j.name))
                    for j in asset.ir.movable_joints if j is not base})
                q = {}
            specs.append(RobotSpec(placement.name, asset, base_pose=pose, fixed_base=True,
                                   initial_joint_positions=q, overrides=overrides))
        else:
            specs.append(ObjectSpec(placement.name, asset, pose=pose, fixed=not placement.dynamic, overrides=overrides))
    if tables or table_recipes:
        from .table import TableRecipe, _table_spec
        variants = table_recipes or {}
        if unknown := set(variants) - {t.name for t in tables}:
            raise ValueError(f'Unknown workstation tables: {sorted(unknown)}')
        for t in tables:
            variant = variants.get(t.name, TableRecipe(t.size, t.top, t.leg, tuned_contact=t.tuned_contact))
            if not tuned_contact:
                variant = replace(variant, tuned_contact=False)
            if tuple(variant.size) != tuple(t.size) or variant.top != t.top:
                raise ValueError(f'{t.name}: table recipe changes the baked support box')
            finish = _sampled_finish(recipe, t.name) if table_finish and t.name not in variants else None
            specs.append(_table_spec(t.name, variant, t.pose, box_finish=finish))
    roots = {}
    for spec in specs:
        ir = spec.asset.ir
        base = ir.standalone_scene_base if isinstance(spec, ObjectSpec) and not spec.fixed else None
        roots[spec.name] = base.child if base else ir.root
    receptacles = {name: RoomReceptacle(r.entity, r.link or roots[r.entity], r.pose, r.size)
                   for name, r in recipe.receptacles.items()}
    if dressing is not None:
        backdrop, rig = _layer(recipe, dressing, keep_out).at_pose(world.scene.backdrop, offset)
        world.scene.set_backdrop(backdrop, owner=owner)
    if rig is not None:
        world.scene.set_lighting(rig, owner=owner)
    for spec in specs:
        world.scene.add(spec, owner=owner)
    return RoomHandle(world, ref, recipe.shell.name,
                      MappingProxyType({p.name: p.name for p in recipe.fixtures}), MappingProxyType(receptacles),
                      MappingProxyType({p.name:p.name for p in getattr(recipe, 'objects', ())}), stations)


def _transform_station(ws, offset):
    """Transport planar layout data and oriented reservations into the world."""
    from .table import _heading
    _heading(offset)  # A transformed floor must still be horizontal.
    if offset == Pose():
        return ws

    def points(xys):
        return tuple(compose_pose(offset, Pose((*xy, 0.))).position[:2] for xy in xys)

    def place(row):
        return replace(row, pose=compose_pose(offset, row.pose))

    top = replace(ws.top, z=ws.top.z + offset.position[2], edge=points(ws.top.edge), free=points(ws.top.free))
    return replace(ws, base=place(ws.base), top=top, floor_z=offset.position[2], footprint=points(ws.footprint),
                   mounts=tuple(map(place, ws.mounts)),
                   approach=place(ws.approach), swept=tuple(map(place, ws.swept)),
                   surface=place(ws.surface) if ws.mode == 'table' else ws.surface)


def _lift_visuals(sites, height, foot, foot_radius, r, sleeve_top):
    """Turn the six axial profiles in stand coordinates, batching like finishes."""
    from unienv_sim.assets.ir import PBRMaterial
    from ._table_parts import _batch

    paint = _batch('powder', 'powder_coat', (.37, .13), (.31, .36, .415))
    # Fine satin powder coat: quarter the stock tile pitch on this hardware.
    paint.tile /= 4
    # Mesh.turned maps U (the brush direction) along Z, V around the perimeter.
    steel = _batch('tube', 'brushed_stainless', (.33, .53))
    plastic = PBRMaterial('collar', (.045, .052, .061, 1.), roughness=.34, classic=(.35, .48, 0.))
    rubber = PBRMaterial('rubber', (.021, .023, .026, 1.), roughness=.8)
    collar = _batch('collar', plastic, (0., 0.))
    pad = _batch('leveling', rubber, (0., 0.))
    s, f, h = sleeve_top, foot_radius, height
    bevel = min(.001, r / 4, f / 20)
    for _, xy in sites:
        center = (*xy, 0.)
        # The leveling ring is recessed into the underside, not below the floor.
        pad.turned(center, ((.006, f - 15*bevel), (.001, f - 15*bevel), (0., f - 14*bevel),
                            (0., f - 2*bevel), (.001, f - bevel), (.005, f - bevel),
                            (.006, f - 2*bevel)), segments=80, caps=False)
        paint.turned(center, ((.006, f - bevel), (.007, f), (foot - .002, f),
                              (foot, f - 2*bevel)), segments=80)
        paint.turned(center, ((foot, r + .009), (foot + .001, r + .010),
                              (s, r + .010)), segments=64, caps=False)
        collar.turned(center, ((s - .020, r + .010), (s - .020, r + .013),
                               (s - .019, r + .014), (s - .004, r + .014),
                               (s - .002, r + .013), (s, r + .010),
                               (s, r + .001), (s - .001, r)), segments=64, caps=False)
        steel.turned(center, ((s - .020, r), (h - .010, r)), segments=64, caps=False)
        paint.turned(center, ((h - .010, r - bevel/2), (h - .0095, r),
                              (h - .001, r), (h, r - bevel)), segments=64)
    return tuple(batch.visual() for batch in (paint, steel, collar, pad))


def workstation_stand(world, ws: "Workstation", *, name: str, column_radius=.076, foot_radius=.2,
                      mount_offset=.015, height_range=(.55, 1.3),
                      style: Literal['plain', 'lift'] = 'plain', sleeve_top: float | None = None):
    """Install one fixed stand. Mount each robot separately at ``mount.pose``
    for ``mount in ws.mounts``, or at ``ws.base.pose`` when there are no mounts.

    Defaults replace Marvin's packaged stand, ending 15 mm below the robot
    datum. Bare arms use their own stand kwargs with zero mounting offset.

    Both styles collide as a 25 mm foot disc and a column of radius r =
    column_radius from the disc to the mount. ``lift`` adds two cylinders:
    a sleeve (r + 10 mm) from the foot top to ``sleeve_top`` above the
    floor and a collar (r + 14 mm) covering its uppermost 20 mm. The
    sleeve ends 80 mm below minimum column height unless set lower to
    clear a projecting base (101 mm below for the iiwa 14).
    The 6 mm rubber leveling ring is within the foot; the flush 10 mm
    powder-coated band and exposed inner tube use the column collider.
    This is a fixed stand sized at build time, not a moving joint.
    """
    from unienv_sim import Asset
    from unienv_sim.assets.ir import AssetIR, CollisionGeom, Cylinder, Link, PBRMaterial, VisualGeom

    height = ws.base.z - ws.floor_z - mount_offset
    foot = .025
    if not all(isfinite(r) and r > 0 for r in (foot_radius, column_radius)):
        raise ValueError('Stand radii must be finite and positive')
    low, high = height_range
    if height <= foot or not low - 1e-9 <= height <= high + 1e-9:
        raise ValueError('Outside the stand column height range')
    if style not in ('plain', 'lift'):
        raise ValueError(f'Unknown stand style {style!r}')
    if sleeve_top is None:
        sleeve_top = low - .080
    if style == 'lift' and not foot + .020 <= sleeve_top <= low - .080:
        raise ValueError('Stand height range cannot accommodate the sleeve and collar')
    # Keep the single stand's origin and geom names. For a pair, express
    # both columns in the common base frame, including any room offset.
    sites = [('', (0., 0.))]
    if ws.mounts:
        local = inverse(ws.base.pose)
        sites = [('_' + m.name, compose_pose(local, m.pose).position[:2]) for m in ws.mounts]
    pieces = []
    for suffix, xy in sites:
        pieces.append(('foot' + suffix, Cylinder(foot_radius, foot), Pose((*xy, foot / 2))))
        pieces.append(('column' + suffix, Cylinder(column_radius, height - foot), Pose((*xy, (height + foot) / 2))))
        if style == 'lift':
            pieces.append(('sleeve' + suffix, Cylinder(column_radius + .010, sleeve_top - foot),
                           Pose((*xy, (sleeve_top + foot) / 2))))
            pieces.append(('collar' + suffix, Cylinder(column_radius + .014, .020),
                           Pose((*xy, sleeve_top - .010))))
    if style == 'lift':
        visuals = _lift_visuals(sites, height, foot, foot_radius, column_radius, sleeve_top)
    else:
        finish = PBRMaterial(name='stand', base_color=(.24, .25, .27, 1.), metallic=.72, roughness=.44)
        visuals = tuple(VisualGeom(k, c, p, finish) for k, c, p in pieces)
    link = Link('base', visuals=visuals,
                collisions=tuple(CollisionGeom(k, c, p) for k, c, p in pieces))
    pose = Pose((*ws.base.pose.position[:2], ws.floor_z), ws.base.pose.quat)
    world.scene.add_object(ObjectSpec(name, Asset(AssetIR(name, 'base', (link,))), pose=pose, fixed=True),
                           owner='base')
    return name
