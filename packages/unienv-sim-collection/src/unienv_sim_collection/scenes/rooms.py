"""Build fixed room shells and articulated fixtures from pinned layout packages."""
from dataclasses import dataclass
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

    def receptacle_pose(self, name, state=None):
        """World pose of the receptacle per environment, in packed XYZ/WXYZ order."""
        region = self.receptacles[name]
        ir = self.world.asset_ir(region.entity)
        index = next(i for i, link in enumerate(ir.links) if link.name == region.link)
        body = self.world.body_poses(region.entity, state)[:, index]
        xp = self.world.backend
        local = xp.asarray((*region.pose.position, *region.pose.quat), dtype=body.dtype, device=self.world.device)
        return batched_compose_pose(body, local, xp)


def build_room(world, layout_ref, *, offset=Pose()) -> RoomHandle:
    """Contribute a versioned room before freeze, using SI units and Z-up.

    ``offset`` maps the whole room into world coordinates. Each placement's yaw
    acts about room +Z before its authored local orientation. The canonical
    scene reset restores authored open fractions and zero joint velocity only
    on the reset rows; no separate room step or reset hook is needed.
    """
    from unienv_sim_assets import load, resolve
    from unienv_sim_assets.layout import LAYOUT_FILE, read_layout

    if world.scene.frozen:
        raise RuntimeError('Cannot contribute a room after the scene is frozen')
    package = resolve(layout_ref)
    # The resolver has validated the package identity and metadata. The only
    # layout input interpreted by the room builder is the recipe itself.
    if not package.id.startswith('layouts/'):
        raise ValueError(f'{layout_ref!r} is not a layout package')
    recipe = read_layout(package.path / LAYOUT_FILE, pinned=True)
    # Do not partially mutate the scene if a name, pinned part or joint is bad.
    if duplicates := set(recipe.parts) & world.scene.owners.keys():
        raise ValueError(f'Room entity names already in use: {sorted(duplicates)}')
    assets, specs = {}, []
    for placement in recipe.placements:
        if placement.ref not in assets:
            part = resolve(placement.ref)
            _, metadata = read_local_package(part.path)
            assets[placement.ref] = metadata.get('kind'), load(part.ref)
        kind, asset = assets[placement.ref]
        q = recipe.validate_asset(placement, kind, asset.ir)
        yaw = placement.yaw * .5
        rotation = quat_product((cos(yaw), 0., 0., sin(yaw)), placement.pose.quat)
        pose = compose_pose(offset, Pose(placement.pose.position, rotation))
        specs.append(RobotSpec(placement.name, asset, base_pose=pose, fixed_base=True, initial_joint_positions=q)
                     if asset.ir.movable_joints else ObjectSpec(placement.name, asset, pose=pose, fixed=True))
    roots = {spec.name: spec.asset.ir.root for spec in specs}
    receptacles = {name: RoomReceptacle(r.entity, r.link or roots[r.entity], r.pose, r.size)
                   for name, r in recipe.receptacles.items()}
    for spec in specs:
        world.scene.add(spec, owner=f'room:{package.id}')
    return RoomHandle(world, package.ref, recipe.shell.name,
                      MappingProxyType({p.name: p.name for p in recipe.fixtures}), MappingProxyType(receptacles))
