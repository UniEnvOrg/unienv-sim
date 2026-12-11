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

    value = authored(f'PhysxJointAxisAPI:{axis}', f'physxJointAxis:{axis}:armature')
    if value is not None and value != 0.:
        return float(value)
    value = authored('PhysxJointAPI', 'physxJoint:armature')
    return float(value) if value is not None else None
