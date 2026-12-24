"""Contact headroom for MJWarp, standalone or via Newton's MuJoCo solver."""


def collider_bodies(model):
    """Collidable geometry mask and one body id per moving collider, including welded children."""
    collidable = (model.geom_contype | model.geom_conaffinity) != 0
    moving = model.body_dofnum[model.body_weldid[model.geom_bodyid]] > 0
    return collidable, model.geom_bodyid[collidable & moving]


def contact_floor(moving_count: int) -> int:
    """Headroom for contacts not present at startup, not a worst-case bound."""
    return min(256, max(128, 2 * moving_count))
