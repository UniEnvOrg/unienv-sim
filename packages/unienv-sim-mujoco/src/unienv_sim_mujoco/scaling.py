"""Build-time uniform scaling of native asset specs (never the scene placement)."""

import numpy as np
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.state.layout import slot_asset_key

from .model import mj


def _factor(value, key, backend):
    a = np.asarray(value)
    if a.shape not in ((), (3,)) or a.dtype.kind not in "iuf" or not np.isfinite(a).all() or np.any(a <= 0):
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} must be a positive finite scalar or Vec3")
    x = float(a.flat[0])
    if not np.all(a == x):
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} must be uniform; anisotropic Vec3 is unsupported")
    return x


def validate_scene_scales(scene, backend):
    """Reject varying or malformed scales at composition, before running any draws."""
    objects = [(obj.name, obj) for obj in scene.objects]
    objects.extend((slot_asset_key(slot.name, obj.name), obj) for slot in scene.slots for obj in slot.choices)
    for key, obj in objects:
        value = obj.scale
        if isinstance(value, Fixed):
            value = value.value
        if isinstance(value, Dist):
            raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} is structural; per-environment distributions "
                             "are unsupported (use one uniform scale per build)")
        _factor(value, key, backend)


def sampled_scale(key, values, backend):
    if "scale" not in values:
        return 1.
    packed = values["scale"]
    scale = _factor(packed[0], key, backend)
    if not np.all(packed == scale):
        raise ValueError(f"{backend}: ObjectSpec.scale on {key!r} cannot differ across environments")
    return scale


def check_built_scale(part, values, backend):
    if "scale" in values and sampled_scale(part.key, values, backend) != part.scale:
        raise ValueError(f"{backend}: changing ObjectSpec.scale on {part.key!r} requires a full reload")


def _rescale_fixed_tendon(spec, tendon, wraps, slide_factors):
    # The bindings expose wrap coefficients read-only. Rebuild the fixed path,
    # keeping its name (references are by name) and authored fields.
    fields = ("name", "stiffness", "springlength", "springyield", "damping", "frictionloss", "solref_friction",
              "solimp_friction", "armature", "limited", "actfrclimited", "range", "actfrcrange", "margin",
              "solref_limit", "solimp_limit", "material", "width", "rgba", "group", "userdata", "info")
    attrs = {name: getattr(tendon, name) for name in fields}
    for name, value in attrs.items():
        if isinstance(value, np.ndarray):
            attrs[name] = value.copy()
    attrs["userdata"] = list(attrs["userdata"])
    default = tendon.default()
    spec.delete(tendon)
    tendon = spec.add_tendon(default=default, **attrs)
    for name, coef in wraps:
        tendon.wrap_joint(name, coef / slide_factors.get(name, 1.))


def scale_spec(spec, scale, key, *, preserve_density=True):
    """Scale the in-memory native asset, including authored MJCF fields not in IR.

    Density is conserved: mass scales by s³ and inertia by s⁵. For
    shell-inferred inertia, adjust areal density to retain the same mass scaling.
    Lengths are scaled before attachment and the caller's placement is untouched.
    """
    if scale == 1.:
        return
    if spec.hfields or any(g.type == mj.mjtGeom.mjGEOM_SDF for g in spec.geoms):
        raise ValueError(f"MuJoCo asset {key!r}: scaling height fields or SDF geoms is unsupported")
    mass_scale = scale**3 if preserve_density else 1.
    inertia_scale = mass_scale * scale**2
    for body in spec.bodies:
        body.pos[:] *= scale
        body.ipos[:] *= scale
        body.mass *= mass_scale
        body.inertia[:] *= inertia_scale
        body.fullinertia[:] *= inertia_scale
    for frame in spec.frames:
        frame.pos[:] *= scale
    for mesh in spec.meshes:
        # MJCF subtracts refpos before applying mesh.scale. It is in source units.
        mesh.scale[:] *= scale
    shell_meshes = {mesh.name for mesh in spec.meshes if mesh.inertia == mj.mjtMeshInertia.mjMESH_INERTIA_SHELL}
    for geom in spec.geoms:
        geom.pos[:] *= scale
        geom.fromto[:] *= scale
        geom.size[:] *= scale
        geom.margin *= scale
        geom.gap *= scale
        geom.solimp[2] *= scale
        geom.friction[1:] *= scale
        geom.mass *= mass_scale  # unset (NaN) keeps density-derived mass
        if geom.typeinertia == mj.mjtGeomInertia.mjINERTIA_SHELL or geom.meshname in shell_meshes:
            geom.density *= scale
        if not preserve_density:
            geom.density /= scale**3
    for pair in spec.pairs:
        pair.margin *= scale
        pair.gap *= scale
        pair.solimp[2] *= scale
        pair.friction[2:] *= scale
    for site in spec.sites:
        site.pos[:] *= scale
        site.fromto[:] *= scale
        site.size[:] *= scale
    for camera in spec.cameras:
        camera.pos[:] *= scale
        if camera.proj == mj.mjtProjection.mjPROJ_ORTHOGRAPHIC:
            camera.fovy *= scale
    for light in spec.lights:
        light.pos[:] *= scale
        light.range *= scale
        light.bulbradius *= scale

    slide_factors = {joint.name: scale for joint in spec.joints if joint.type == mj.mjtJoint.mjJNT_SLIDE}
    for joint in spec.joints:
        joint.pos[:] *= scale
        if joint.name in slide_factors:
            joint.ref *= scale
            joint.springref *= scale
            joint.range[:] *= scale
            joint.margin *= scale
            joint.solimp_limit[2] *= scale

    tendon_factors = {}
    for tendon in spec.tendons:
        tendon.width *= scale
        if tendon.path and tendon.path[0].type == mj.mjtWrap.mjWRAP_JOINT:
            # Keep fixed tendon coordinates/gains in authored units: rescale
            # each contributing translation coefficient, not the whole tendon.
            wraps = [(wrap.target.name, wrap.coef) for wrap in tendon.path]
            if any(name in slide_factors for name, _ in wraps):
                _rescale_fixed_tendon(spec, tendon, wraps, slide_factors)
        else:
            tendon_factors[tendon.name] = scale
            tendon.range[:] *= scale
            tendon.margin *= scale
            tendon.solimp_limit[2] *= scale
            tendon.springlength[tendon.springlength != -1.] *= scale  # -1: auto
            tendon.springyield *= scale
    for eq in spec.equalities:
        if eq.type in (mj.mjtEq.mjEQ_JOINT, mj.mjtEq.mjEQ_TENDON):
            factors = slide_factors if eq.type == mj.mjtEq.mjEQ_JOINT else tendon_factors
            f1, f2 = factors.get(eq.name1, 1.), factors.get(eq.name2, 1.)
            eq.data[:5] *= f1 / f2**np.arange(5)
            eq.solimp[2] *= f1
        elif eq.type in (mj.mjtEq.mjEQ_CONNECT, mj.mjtEq.mjEQ_WELD):
            if eq.objtype != mj.mjtObj.mjOBJ_SITE:
                eq.data[:6] *= scale
            eq.solimp[2] *= scale
            if eq.type == mj.mjtEq.mjEQ_WELD:
                eq.data[10] *= scale  # torque/force weighting is a length
        else:
            raise ValueError(f"MuJoCo asset {key!r}: scaling equality {eq.type.name} is unsupported")
    for drive in spec.actuators:
        if drive.trntype in (mj.mjtTrn.mjTRN_JOINT, mj.mjtTrn.mjTRN_JOINTINPARENT):
            factor = slide_factors.get(drive.target, 1.)
        elif drive.trntype == mj.mjtTrn.mjTRN_TENDON:
            factor = tendon_factors.get(drive.target, 1.)
        else:
            continue  # the portable physics adapter checks supported transmissions
        drive.lengthrange[:] *= factor
        if drive.biastype == mj.mjtBias.mjBIAS_AFFINE and (drive.biasprm[1] or drive.biasprm[2]):
            drive.ctrlrange[:] *= factor  # position/velocity servo, not an effort command
