"""Build worlds and environments from scene and plugin contracts."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

import numpy as np

from unienv_interface.world import CombinedWorldNode, WorldEnv, WorldNode
from unienv_interface.utils.control_util import is_integer_multiple

from ..assets.asset import Asset, Assets
from ..scene.spec import SceneSpec
from .pipeline import RenderPipeline, _routes
from .sim_world import SimWorld


def _unique(names, what):
    if any(not name or name in {"_lighting", "_native"} for name in names):
        raise ValueError(f"Empty or reserved {what} name")
    if len(set(names)) != len(names):
        raise ValueError(f"Duplicate {what} names: {names}")


def _sources(scene):
    entities = (*scene.robots, *scene.objects, *scene.deformables)
    refs = [(s.name, s.asset) for s in entities]
    for slot in scene.slots:
        refs.extend((f"{slot.name}/{obj.name}", obj.asset) for obj in slot.choices)
    _unique([name for name, _ in refs] + [s.name for s in scene.slots], "asset entity")
    return {name: source if isinstance(source, Asset) else Asset.load(source) for name, source in refs}


def _assets(assets, backend):
    return tuple(Assets({name: asset.handle(backend, role) for name, asset in assets.items()}, role)
                 for role in ("physics", "render"))


def _physics_checks(scene, spec, num_envs, device):
    caps = spec.physics.capabilities
    if num_envs > 1 and caps.parallel_envs == "single":
        raise ValueError(f"Backend {spec.name!r} supports only one environment")
    if device is not None:
        kind = getattr(device, "platform", str(device).split(":")[0])
        if kind not in caps.devices:
            raise ValueError(f"Backend {spec.name!r} does not support device {device!r}; offers {caps.devices}")
    for slot in scene.slots:
        if slot.mode not in {None, "native", "park", "reload"}:
            raise ValueError(f"Unknown slot mode {slot.mode!r} on {slot.name!r}")
        if slot.mode == "native" and not caps.heterogeneous_slots:
            raise ValueError(f"Backend {spec.name!r}: heterogeneous_slots needed by {slot.name!r}")
        if not slot.choices:
            raise ValueError(f"Slot {slot.name!r} needs at least one choice")
        _unique([c.name for c in slot.choices], f"{slot.name} choice")
    for entity in scene.deformables:
        if entity.representation == "particles":
            if not caps.particles:
                raise ValueError(f"Backend {spec.name!r}: particles needed by {entity.name!r}")
        elif entity.representation not in caps.deformables:
            raise ValueError(f"Backend {spec.name!r}: {entity.representation} deformables needed by {entity.name!r}")


def make_world(
    scene: SceneSpec,
    *,
    physics: str,
    render: Optional[str] = None,
    num_envs: int = 1,
    device: Any = None,
    seed: Optional[int] = None,
    physics_host: Optional[str] = None,
    render_host: Optional[str] = None,
    render_mask: Any = None,
    options: Optional[Mapping[str, Any]] = None,
) -> SimWorld:
    """Compose declared roles without importing simulator implementations until the checks pass.

    ``render`` is the default backend (omitted: use physics if it has a render role).
    Camera outputs can select additional backends or renderer variants. The world
    is built on the first reset. Remote hosts are not implemented yet.
    """
    from ..plugins.registry import _load, get_backend

    if not isinstance(num_envs, (int, np.integer)) or num_envs < 1:
        raise ValueError("num_envs must be a positive integer")
    if not np.isfinite(scene.control_dt) or scene.control_dt <= 0:
        raise ValueError("Scene control_dt must be finite and positive")
    _unique([*scene.entity_names(), *(s.name for s in scene.cameras), *(s.name for s in scene.splats)], "scene")
    spec = get_backend(physics)
    if not spec.physics:
        raise ValueError(f"Backend {physics!r} has no physics role")
    _physics_checks(scene, spec, num_envs, device)

    default = render if render is not None else (physics if spec.render else None)
    render_specs = {}
    if default is not None:
        render_specs[default] = get_backend(default)
    for camera in scene.cameras:
        if camera.period is not None and (not np.isfinite(camera.period) or camera.period < scene.control_dt):
            raise ValueError(f"Camera {camera.name!r} period must be at least one control step")
        if min(camera.resolution) <= 0:
            raise ValueError(f"Camera {camera.name!r} resolution must be positive")
        for selector in camera.outputs.values():
            if selector is not None and selector != "overlay":
                name = selector.partition(".")[0]
                if name not in render_specs:
                    render_specs[name] = get_backend(name)
    for name, r in render_specs.items():
        if not r.render:
            raise ValueError(f"Backend {name!r} has no render role")
        if name == physics and r.render.renderer != spec.physics.world:
            raise ValueError(f"Backend {name!r} must declare one implementation class for fused roles")
    capabilities = {name: r.render.capabilities for name, r in render_specs.items()}
    _routes(scene, capabilities, default, num_envs)
    if physics_host is not None or render_host is not None:
        raise NotImplementedError("Remote simulator hosting is not implemented by this composer")
    if spec.physics.world_type != "world":
        raise NotImplementedError(f"Backend {physics!r}: {spec.physics.world_type!r} SimWorld adapter is not implemented")

    assets = _sources(scene)
    handles = {name: _assets(assets, name) for name in {physics, *render_specs}}
    for entity, handle in handles[physics][0].items():
        ir = handle.ir
        for feature in ("loop_closures", "tendons"):
            if getattr(ir, feature) and not getattr(spec.physics.capabilities, feature):
                raise ValueError(f"Backend {physics!r}: {feature} needed by {entity!r}")
    for slot in scene.slots:
        for obj in slot.choices:
            ir = handles[physics][0][f"{slot.name}/{obj.name}"].ir
            if len(ir.links) != 1 or ir.movable_joints:
                raise ValueError(f"Slot {slot.name!r}: varying articulated/link schemas are not supported; "
                                 f"choice {obj.name!r} must be a rigid one-link asset")

    world_class = _load(spec.physics.world)
    if not issubclass(world_class, SimWorld):
        raise TypeError(f"{spec.physics.world} must implement SimWorld")
    merged = {**scene.physics.backends.get(physics, {}), **(options or {})}
    world = world_class(scene, num_envs=num_envs, device=device, seed=seed, options=merged)
    world.backend_name = physics
    world.capabilities = spec.physics.capabilities
    world.slot_modes = {s.name: s.mode or ("native" if world.capabilities.heterogeneous_slots else "park")
                        for s in scene.slots}
    if "park" in world.slot_modes.values() and world_class.park_slot_choice is SimWorld.park_slot_choice:
        raise ValueError(f"Backend {physics!r} does not implement park-mode slots")
    if world.world_timestep is None or not is_integer_multiple(scene.control_dt, world.world_timestep):
        raise ValueError(f"Backend {physics!r} timestep {world.world_timestep} does not divide {scene.control_dt}")
    world.physics_assets, world.visual_assets = handles[physics]
    renderers = {}
    if physics in render_specs:
        world.roles = frozenset({"physics", "render"})
    for name, r in render_specs.items():
        renderers[name] = world if name == physics else _load(r.render.renderer)(num_envs=num_envs, device=device)
    world.render_pipeline = RenderPipeline(world, renderers, render_mask=render_mask,
                                           default=default, capabilities=capabilities, assets=handles)
    return world


def make_env(world: SimWorld, nodes: Iterable[WorldNode], *, render_mode: Optional[str] = "auto") -> WorldEnv:
    """Compose nodes at the scene control rate, promoting the task's success info."""
    from ..nodes.task import TaskNode

    nodes = list(nodes)
    descendants = [n for node in nodes for n in node.get_nodes_by_fn(lambda n: True)]
    matching = world.roles | frozenset(world.render_pipeline.renderers if world.render_pipeline else ())
    accepted = []
    for node in nodes:
        if node.world is not world:
            raise ValueError(f"Node {node.name!r} belongs to a different world")
        compatible = getattr(node, "backends", None)
        if compatible and not ({world.backend_name} | matching).intersection(compatible):
            if getattr(node, "required", True):
                raise ValueError(f"Node {node.name!r} requires one of {sorted(compatible)}")
            continue
        accepted.append(node)
    tasks = [task for task in descendants if isinstance(task, TaskNode)]
    if len(tasks) > 1:
        raise ValueError("Exactly one TaskNode may own info['success']")

    # CombinedWorldNode chooses the largest requested period as its control rate.
    # A root clock sets that contract even for passive or empty user node lists.
    clock = WorldNode()
    clock.world, clock.name, clock.control_timestep = world, "_sim_clock", world.scene.control_dt
    for node in accepted:
        if node.control_timestep is not None and node.control_timestep > world.scene.control_dt:
            raise ValueError(f"Node {node.name!r} would change the scene control rate")
    if accepted:
        combined = CombinedWorldNode("combined", accepted, render_mode=render_mode, root_node=clock,
                                     promote_keys={"info": ["success"]})
    else:
        combined = CombinedWorldNode("combined", [clock], render_mode=render_mode, promote_keys={"info": ["success"]})
    return WorldEnv(world, combined)
