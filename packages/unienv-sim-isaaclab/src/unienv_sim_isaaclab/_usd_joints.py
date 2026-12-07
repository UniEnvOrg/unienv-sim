"""Joint coordinate mapping shared by USD physics and tendon authoring."""
from pxr import UsdPhysics


def joint_axis(prim):
    if prim.IsA(UsdPhysics.PrismaticJoint):
        return "trans" + UsdPhysics.PrismaticJoint(prim).GetAxisAttr().Get()
    if prim.IsA(UsdPhysics.RevoluteJoint):
        return "rot" + UsdPhysics.RevoluteJoint(prim).GetAxisAttr().Get()
    raise NotImplementedError(f"Isaac mimic requires scalar joints: {prim.GetPath()}")
