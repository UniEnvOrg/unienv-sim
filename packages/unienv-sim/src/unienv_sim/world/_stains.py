"""Device-native render leaves, including when no renderer is attached."""


def reset_masks(world, rows=None):
    xp = world.backend
    if rows is None:
        world._stain_masks = {s.name: xp.full((world.batch_size, *s.shape), 255, dtype=xp.uint8,
                                              device=world.device) for s in world.scene.stains}
    else:
        for name, mask in world._stain_masks.items():
            mask[rows] = 255
            dirty(world, name)


def dirty(world, name):
    pipe = world.render_pipeline
    if pipe is not None:
        for renderer in (*pipe.renderers.values(), *pipe._routed_renderers.values()):
            pipe._runtime_dirty.setdefault(renderer, set()).add(name)


def snapshot(world, ids):
    return {name: {"mask": value[ids]} for name, value in world._stain_masks.items()}


def prepare_masks(world, packet, ids):
    updates = {}
    for name, entry in packet.items():
        if name not in world._stain_masks or set(entry) != {"mask"}:
            raise ValueError(f"Unknown render state field {name!r}; expected cameras, options, optics or a stain mask")
        value = world.backend.asarray(entry["mask"], device=world.device)
        shape = world._stain_masks[name].shape
        if value.shape == shape:
            value = value[ids]
        if value.shape != (len(ids), *shape[1:]) or value.dtype != world.backend.uint8 or bool(
                world.backend.any((value != 0) & (value != 255))):
            raise ValueError(f"{name}: expected binary 0/255 uint8 mask rows with shape {shape[1:]}")
        updates[name] = value
    return updates


def restore_masks(world, updates, ids):
    for name, value in updates.items():
        world._stain_masks[name][ids] = value
        dirty(world, name)
