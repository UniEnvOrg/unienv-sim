"""Kit-only contact generation margin for free convex rigid bodies."""


def _eligible(root, shapes):
    from pxr import Usd, UsdGeom, UsdPhysics

    body = UsdPhysics.RigidBodyAPI(root)
    if not body:
        return False
    dynamic = body.GetRigidBodyEnabledAttr()
    kinematic = body.GetKinematicEnabledAttr()
    if not dynamic.Get() or dynamic.GetNumTimeSamples() or kinematic.Get() or kinematic.GetNumTimeSamples():
        return False
    count = 0
    for prim in Usd.PrimRange(root, Usd.TraverseInstanceProxies()):
        if not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr()
        approx = prim.GetAttribute("physics:approximation")
        offset = prim.GetAttribute("physxCollision:contactOffset")
        if (not prim.IsA(UsdGeom.Mesh) or not enabled.Get() or enabled.GetNumTimeSamples()
                or not approx or approx.Get() != "convexHull" or approx.GetNumTimeSamples()
                or (offset and offset.HasAuthoredValueOpinion())):
            return False
        count += 1
    return count == shapes > 0


def apply_convex_floor(stage, view, floor):
    """Never assume USD traversal order matches the cooked shape array."""
    import numpy as np
    import warp as wp

    # PhysX can include even disabled meshes in max_shapes. Only write a
    # complete, homogeneous view: no padding, mixtures or authored offsets.
    paths = view.prim_paths
    if len(paths) != view.count or not all(_eligible(stage.GetPrimAtPath(path), view.max_shapes) for path in paths):
        return
    offsets = view.get_contact_offsets().numpy()
    if np.any(offsets < floor):
        values = wp.array(np.maximum(offsets, floor), dtype=wp.float32, device="cpu")
        indices = wp.array(np.arange(view.count), dtype=wp.int32, device="cpu")
        view.set_contact_offsets(values, indices)
