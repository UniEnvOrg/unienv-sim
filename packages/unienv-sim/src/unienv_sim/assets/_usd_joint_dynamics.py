"""Physics quantities shared by the portable USD reader and adapters."""


def physx_armature(prim, kind):
    """The effective authored scalar armature, in stage units, or ``None``.

    OvPhysX uses a positive axis value in preference to the joint-level
    seed. Zero is the axis schema fallback and does not cancel that seed.
    Read the authored API list even when PhysX plugins aren't registered.
    """
    axis = 'linear' if kind == 'prismatic' else 'angular'
    schemas = prim.GetPrimTypeInfo().GetAppliedAPISchemas()

    def authored(api, name):
        attr = prim.GetAttribute(name)
        return attr.Get() if api in schemas and attr and attr.HasAuthoredValueOpinion() else None

    value = authored('NewtonJointAPI', 'newton:armature')
    legacy = authored('PhysxJointAPI', 'physxJoint:armature')
    if value is not None and legacy is not None and value != legacy:
        raise ValueError(f'<{prim.GetPath()}>: conflicting newton:armature ({value}) and physxJoint:armature ({legacy})')
    if value is None:
        value = legacy
    override = authored(f'PhysxJointAxisAPI:{axis}', f'physxJointAxis:{axis}:armature')
    if override is not None and override != 0.:
        return float(override)
    return float(value) if value is not None else None


def _spring_scale(prim):
    """Radians per mjcPhysics revolute coordinate; slides are in metres."""
    import math
    from pxr import UsdPhysics

    if not prim.IsA(UsdPhysics.RevoluteJoint):
        return 1.
    scene = next((p for p in prim.GetStage().Traverse() if p.IsA(UsdPhysics.Scene)), None)
    if scene and scene.GetAttribute('mjc:compiler:angle').Get() == 'radian':
        return 1.
    return math.pi / 180.


def author_spring(prim, joint):
    """Author the IR values, even when overriding a referenced joint."""
    from pxr import Sdf

    # Only the rest coordinate follows compiler:angle. Stiffness is per
    # radian or metre. Never rescale an existing USD opinion a second time.
    rest = joint.springref / _spring_scale(prim) if joint.springref else 0.
    prim.CreateAttribute('mjc:stiffness', Sdf.ValueTypeNames.Float, custom=False).Set(joint.stiffness)
    prim.CreateAttribute('mjc:springref', Sdf.ValueTypeNames.Float, custom=False).Set(rest)
    prim.SetCustomDataByKey('unienvSimSpringUnits', 'usd')


def read_springref(prim, child):
    """Read in SI. Older UniEnv exports wrote raw radians without a marker."""
    rest = prim.GetAttribute('mjc:springref').Get()
    if not rest:
        return 0.
    if (prim.GetCustomDataByKey('unienvSimSpringUnits') is None and child
            and child.GetCustomDataByKey('unienvSimLink')):
        return float(rest)
    return float(rest) * _spring_scale(prim)
