"""Exclude contacts between separately imported Newton fixed welds."""
from collections import defaultdict
from itertools import chain, combinations, product


def _welds(builder):
    from newton import BodyFlags, JointType

    children = defaultdict(list)
    for joint, kind in enumerate(builder.joint_type):
        if kind == JointType.FIXED and builder.joint_enabled[joint]:
            children[builder.joint_parent[joint]].append(builder.joint_child[joint])
    # A fixed-base articulation welds to world (-1), whereas each kinematic
    # free body is an independent locked weld. Never cross a movable joint.
    roots = [-1, *(i for i, flags in enumerate(builder.body_flags) if flags & BodyFlags.KINEMATIC)]
    welds = {}
    for root in roots:
        pending = [root]
        while pending:
            body = pending.pop()
            if body not in welds:
                welds[body] = root
                pending.extend(children.get(body, ()))
    return welds


def filter_immovable(builder):
    """Apply whole-body filters per world and return prototype pair counts."""
    from newton import ShapeFlags

    welds = _welds(builder)
    worlds = defaultdict(lambda: defaultdict(list))
    for i, body in enumerate(builder.shape_body):
        if body in welds and builder.shape_flags[i] & ShapeFlags.COLLIDE_SHAPES:
            worlds[builder.shape_world[i]][body].append(i)
    body_pairs, shape_pairs = set(), 0
    shared = worlds.get(-1, {})
    for world, bodies in worlds.items():
        # Pair global shapes with each clone, but global/global only once.
        pairs = combinations(bodies.items(), 2)
        if world != -1 and shared:
            pairs = chain(pairs, product(bodies.items(), shared.items()))
        for (a, left), (b, right) in pairs:
            if welds[a] == welds[b]:
                continue
            # SolverMuJoCo emits a body exclude only when every collidable
            # shape combination is filtered. Newton's pipeline uses these too.
            for i, j in product(left, right):
                builder.add_shape_collision_filter_pair(i, j)
            if world in (-1, 0):
                # Both shared and clone-local static shapes can have body -1.
                body_pairs.add((min(a, b), max(a, b)))
                shape_pairs += len(left) * len(right)
    return len(body_pairs), shape_pairs


def reset_with_filters(world):
    """Lab imports assets separately: cross-asset USD filteredPairs can't resolve."""
    from isaaclab.physics import PhysicsEvent
    from isaaclab_newton.physics import NewtonBuilderCfg
    from unienv_sim.world.native_options import effective_native_options, publish

    from ._native_options import NEWTON_NATIVECCD
    from ._newton_capacity import park_prototype, size_initial_contacts

    sim = world.native

    def on_model_init(_):
        builder = sim.get_or_create_backend(NewtonBuilderCfg(physics_cfg=sim.cfg.physics))
        physics = effective_native_options(world)['physics']
        # MJWarp 4.1's generic CCD can lose all four points on a resting box.
        # Prefer the dedicated box-box path. Skip VBD and Newton contacts.
        if physics.get(NEWTON_NATIVECCD) is not None:
            builder.custom_attributes['mujoco:flag_nativeccd'].values[0] = physics[NEWTON_NATIVECCD]
        park_prototype(world, builder)
        bodies, shapes = filter_immovable(builder)
        publish(world, 'physics', {**physics,
                                   'newton_immovable_pair_count': bodies,
                                   'newton_immovable_shape_pair_count': shapes})

    handle = sim.backend_manager.register_callback(on_model_init, PhysicsEvent.MODEL_INIT)
    try:
        sim.reset()
        size_initial_contacts(world)
    finally:
        handle.deregister()
