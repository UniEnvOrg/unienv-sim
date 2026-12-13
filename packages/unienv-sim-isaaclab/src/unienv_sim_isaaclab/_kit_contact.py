"""Kit-only contact generation margin for free convex rigid bodies."""


def _skip_reason(root, shapes):
    from pxr import Usd, UsdGeom, UsdPhysics

    body = UsdPhysics.RigidBodyAPI(root)
    if not body:
        return "kinematic"
    dynamic = body.GetRigidBodyEnabledAttr()
    kinematic = body.GetKinematicEnabledAttr()
    if not dynamic.Get() or dynamic.GetNumTimeSamples() or kinematic.Get() or kinematic.GetNumTimeSamples():
        return "kinematic"
    count = 0
    for prim in Usd.PrimRange(root, Usd.TraverseInstanceProxies()):
        if not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr()
        if not enabled.Get() or enabled.GetNumTimeSamples():
            return "disabled_shape"
        approx = prim.GetAttribute("physics:approximation")
        if not prim.IsA(UsdGeom.Mesh) or not approx or approx.Get() != "convexHull" or approx.GetNumTimeSamples():
            return "not_convex_hull"
        offset = prim.GetAttribute("physxCollision:contactOffset")
        if offset and offset.HasAuthoredValueOpinion():
            return "authored_offset"
        count += 1
    return None if count == shapes > 0 else "shape_count"


def apply_convex_floor(stage, view, floor) -> str | None:
    """Return None if offsets were raised, otherwise the first reason for skipping this body."""
    if not floor:
        return "disabled"
    # PhysX can include even disabled meshes in max_shapes. Only write a
    # complete, homogeneous view: no padding, mixtures or authored offsets.
    paths = view.prim_paths
    if not paths or len(paths) != view.count:
        return "shape_count"
    for path in paths:
        if reason := _skip_reason(stage.GetPrimAtPath(path), view.max_shapes):
            return reason

    import numpy as np
    import warp as wp

    offsets = view.get_contact_offsets().numpy()
    if not np.any(offsets < floor):
        return "already_at_floor"
    values = wp.array(np.maximum(offsets, floor), dtype=wp.float32, device="cpu")
    indices = wp.array(np.arange(view.count), dtype=wp.int32, device="cpu")
    view.set_contact_offsets(values, indices)
    return None
