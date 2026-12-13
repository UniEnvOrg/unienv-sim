"""PhysX contact generation margin for free convex rigid bodies."""


def _skip_reason(root, shapes):
    from pxr import Usd, UsdGeom, UsdPhysics

    body = UsdPhysics.RigidBodyAPI(root)
    if not body:
        return "kinematic"
    dynamic = body.GetRigidBodyEnabledAttr()
    kinematic = body.GetKinematicEnabledAttr()
    if not dynamic.Get() or dynamic.GetNumTimeSamples() or kinematic.Get() or kinematic.GetNumTimeSamples():
        return "kinematic"
    count = active = 0
    for prim in Usd.PrimRange(root, Usd.TraverseInstanceProxies()):
        if not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        count += 1
        offset = prim.GetAttribute("physxCollision:contactOffset")
        if offset and offset.HasAuthoredValueOpinion():
            return "authored_offset"
        enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr()
        if enabled.GetNumTimeSamples():
            return "disabled_shape"
        if not enabled.Get():
            continue
        active += 1
        if any(prim.IsA(kind) for kind in (UsdGeom.Cube, UsdGeom.Sphere, UsdGeom.Capsule, UsdGeom.Cylinder)):
            continue
        approx = prim.GetAttribute("physics:approximation")
        if not prim.IsA(UsdGeom.Mesh) or not approx or approx.Get() != "convexHull" or approx.GetNumTimeSamples():
            return "not_convex_hull"
    if not active:
        return "disabled_shape"
    return None if count == shapes else "shape_count"


def apply_convex_floor(stage, view, floor, *, ovphysx=False) -> str | None:
    """Return None if offsets were raised, otherwise the first reason for skipping this body."""
    if not floor:
        return "disabled"
    # PhysX can cook disabled meshes too. Raise all slots without assuming
    # USD order, but only if every clone accounts for the full native row.
    attr = "rigid_body_contact_offset"
    if ovphysx:
        binding = view.try_binding_for(attr)
        if binding is None or len(binding.shape) != 2:
            return "shape_count"
        count, shapes = binding.shape
        paths = binding.prim_paths
    else:
        count, shapes = view.count, view.max_shapes
        paths = view.prim_paths
    if not paths or len(paths) != count or count != view.count:
        return "shape_count"
    for path in paths:
        if reason := _skip_reason(stage.GetPrimAtPath(path), shapes):
            return reason

    import numpy as np
    import warp as wp

    offsets = (view.get_attribute(attr) if ovphysx else view.get_contact_offsets()).numpy()
    if not np.any(offsets < floor):
        return "already_at_floor"
    values = wp.array(np.maximum(offsets, floor), dtype=wp.float32, device="cpu")
    if ovphysx:
        view.set_attribute(attr, values)
    else:
        indices = wp.array(np.arange(count), dtype=wp.int32, device="cpu")
        view.set_contact_offsets(values, indices)
    return None
