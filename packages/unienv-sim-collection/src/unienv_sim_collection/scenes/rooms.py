"""Build fixed room shells and articulated fixtures from pinned layout packages."""
from dataclasses import dataclass, field, replace
from math import cos, sin
from types import MappingProxyType
from typing import Mapping

from unienv_sim.assets.importers.primitives import compose_pose, quat_product
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.scene import ObjectSpec, Pose, RobotSpec
from unienv_sim.state.kinematics import compose_pose as batched_compose_pose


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

    def receptacle_pose(self, name, state=None):
        """World pose of the receptacle per environment, in packed XYZ/WXYZ order."""
        region = self.receptacles[name]
        ir = self.world.asset_ir(region.entity)
        index = next(i for i, link in enumerate(ir.links) if link.name == region.link)
        body = self.world.body_poses(region.entity, state)[:, index]
        xp = self.world.backend
        local = xp.asarray((*region.pose.position, *region.pose.quat), dtype=body.dtype, device=self.world.device)
        return batched_compose_pose(body, local, xp)


def baked_asset(asset, physics):
    """Apply only the baked missing values; never resample or consult density tables."""
    from unienv_sim.assets import Asset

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
            values = physics['contacts'][f'{link.name}/{geom.name}']
            params = geom.contact
            for key, row in values.items():
                current = getattr(params, key)
                if current is None:
                    params = replace(params, **{key: row['value']})
                elif current != row['value']:
                    raise ValueError(f'{geom.name}: cannot override authored {key}')
            geoms.append(replace(geom, contact=params))
        links.append(replace(link, inertial=inertial, collisions=tuple(geoms)))
    if links == list(asset.ir.links):
        return asset
    return Asset(replace(asset.ir, links=tuple(links)))


def build_room(world, layout_ref, *, offset=Pose()) -> RoomHandle:
    """Contribute a versioned room before freeze, using SI units and Z-up.

    ``offset`` maps the whole room into world coordinates. Each placement's yaw
    acts about room +Z before its authored local orientation. The canonical
    scene reset restores authored open fractions and zero joint velocity only
    on the reset rows; no separate room step or reset hook is needed.
    """
    from unienv_sim_assets import load, resolve
    from unienv_sim_assets.layout import LAYOUT_FILE, ProceduralShell, RoomLayoutV2, decode_layout, read_layout

    if world.scene.frozen:
        raise RuntimeError('Cannot contribute a room after the scene is frozen')
    if isinstance(layout_ref, dict):
        recipe = decode_layout(layout_ref, pinned=True)
        if not isinstance(recipe, RoomLayoutV2):
            raise ValueError('Inline recipes require a pinned v2 layout')
        ref = recipe.generator['catalog_snapshot']
        owner = 'room:shell'
    else:
        package = resolve(layout_ref)
        if not package.id.startswith('layouts/'):
            raise ValueError(f'{layout_ref!r} is not a layout package')
        recipe = read_layout(package.path / LAYOUT_FILE, pinned=True)
        ref, owner = package.ref, f'room:{package.id}'
    if duplicates := ({'shell'} | {p.name for p in recipe.placements}) & world.scene.owners.keys():
        raise ValueError(f'Room entity names already in use: {sorted(duplicates)}')
    assets, specs = {}, []
    rig = None
    if isinstance(recipe, RoomLayoutV2):
        from .shell import build_shell, lighting, surface
        rig = lighting(recipe.lighting, offset)
        if isinstance(recipe.shell, ProceduralShell):
            phys = recipe.physics['shell']
            materials = {k: surface(v, k, phys[k]['class']) for k,v in recipe.materials.items()}
            specs.append(ObjectSpec('shell', build_shell(recipe.shell, materials, phys), pose=offset, fixed=True))
    for placement in recipe.placements:
        if placement.ref not in assets:
            part = resolve(placement.ref)
            _, metadata = read_local_package(part.path)
            assets[placement.ref] = metadata.get('kind'), load(part.ref)
        kind, asset = assets[placement.ref]
        q = recipe.validate_asset(placement, kind, asset.ir)
        if isinstance(recipe, RoomLayoutV2):
            asset = baked_asset(asset, recipe.physics[placement.name])
        yaw = placement.yaw * .5
        rotation = quat_product((cos(yaw), 0., 0., sin(yaw)), placement.pose.quat)
        pose = compose_pose(offset, Pose(placement.pose.position, rotation))
        if kind == 'fixture' and asset.ir.movable_joints:
            specs.append(RobotSpec(placement.name, asset, base_pose=pose, fixed_base=True, initial_joint_positions=q))
        else:
            specs.append(ObjectSpec(placement.name, asset, pose=pose, fixed=not placement.dynamic))
    roots = {}
    for spec in specs:
        ir = spec.asset.ir
        base = ir.standalone_scene_base if isinstance(spec, ObjectSpec) and not spec.fixed else None
        roots[spec.name] = base.child if base else ir.root
    receptacles = {name: RoomReceptacle(r.entity, r.link or roots[r.entity], r.pose, r.size)
                   for name, r in recipe.receptacles.items()}
    if rig is not None:
        world.scene.set_lighting(rig, owner=owner)
    for spec in specs:
        world.scene.add(spec, owner=owner)
    return RoomHandle(world, ref, recipe.shell.name,
                      MappingProxyType({p.name: p.name for p in recipe.fixtures}), MappingProxyType(receptacles),
                      MappingProxyType({p.name:p.name for p in getattr(recipe, 'objects', ())}))
