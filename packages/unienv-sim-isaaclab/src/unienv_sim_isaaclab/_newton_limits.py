"""Carry MJCF scalar stop dynamics across Newton's USD bridge."""
import math

from pxr import Sdf, Vt

from unienv_sim.assets.importers.primitives import name_for


# MuJoCo's joint defaults. Letting Newton synthesize solref from its generic
# 1e4/10 gains instead makes the reference depend on the reflected inertia.
_DEFAULT = ((.02, 1.), (.9, .95, .001, .5, 2.))


def _mjcf_limits(handle):
    """Read inherited settings, including defaults on the parts of a graft."""
    if composition := handle.composition:
        parts = {name: _mjcf_limits(part) for name, part in composition.parts.items()}
        return {name: parts[part][local] for name, (part, local) in composition.names.items()
                if local in parts[part]}
    # A supplied USD can have a separate canonical MJCF file. Its names
    # are canonical already; aliases apply only to the selected source.
    for path, aliases in ((handle.source_path, handle.joint_map), (getattr(handle, 'canonical_source_path', None), {})):
        if path is not None and path.suffix.lower() in ('.xml', '.mjcf'):
            break
    else:
        return {}

    import mujoco

    # MjSpec resolves includes and class inheritance without compiling meshes.
    spec = mujoco.MjSpec.from_file(str(path))
    used = {joint.name for joint in spec.joints if joint.name}
    settings = {}
    for i, joint in enumerate(spec.joints):
        name = joint.name or name_for(f'__mj_joint_{i}', used)
        settings[aliases.get(name, name)] = (tuple(joint.solref_limit), tuple(joint.solimp_limit))
    return settings


def author_limits(handle, prims):
    """Return the number of joints filled on the template (not the clone count)."""
    settings = None
    count = 0
    for joint in handle.ir.movable_joints:
        if joint.type not in ('revolute', 'prismatic') or not joint.limits:
            continue
        if not (math.isfinite(joint.limits.lower) and math.isfinite(joint.limits.upper)):
            continue
        prim = prims[joint.name]
        if any(prim.GetAttribute(key).HasAuthoredValueOpinion()
               for key in ('newton:limitStiffness', 'newton:limitDamping')):
            continue  # Explicit native gains own the stop law.
        changed = False
        for index, key in enumerate(('mjc:solreflimit', 'mjc:solimplimit')):
            if prim.GetAttribute(key).HasAuthoredValueOpinion():
                continue
            if settings is None:
                settings = _mjcf_limits(handle)
            values = settings.get(joint.name, _DEFAULT)[index]
            prim.CreateAttribute(key, Sdf.ValueTypeNames.DoubleArray, custom=False).Set(Vt.DoubleArray(values))
            changed = True
        count += changed
    return count
