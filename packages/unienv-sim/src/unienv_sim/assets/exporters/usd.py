"""USD PreviewSurface and simulator-neutral UsdPhysics export."""
from __future__ import annotations

import json
import math

import numpy as np

from ...scene.spec import Pose
from .._export_quality import quality_export
from ...state.kinematics import joint_motion_pose, link_pose_map
from .._kinematics import compose, inverse, quaternion, tensor
from .._usd_joint_dynamics import author_spring
from .._usd_preimport import prepare_usd_import
from ..convert import AssetError, Diagnostic
from ..ir import Box, Capsule, Cylinder, MINIMAL_LINK_INERTIAL, Plane, SCALAR_JOINT_TYPES, Sphere
from .primitives import Output, collision_groups_exclude, groups_for, usd_identifier
from ._glass import glass_rgba
from ._mesh import collision_mesh, material, material_color, uv_for, visuals


# MJCF import records compiled values even for unauthored properties. Preserve
# the target's contact defaults (notably Lab's 1 cm gap) unless tuned.
_MJC_GEOM_DEFAULTS = {
    "solref": (.02, 1.), "solimp": (.9, .95, .001, .5, 2.), "priority": 0,
    "condim": 3, "margin": 0., "gap": 0., "solmix": 1.,
}


def _mjc_contact_overrides(native):
    collider, material = {}, {}
    for key, value in native.items():
        if key == "friction":
            _, torsional, rolling = value
            if not math.isclose(torsional, .005, rel_tol=0., abs_tol=1e-12):
                material["torsionalfriction"] = torsional
            if not math.isclose(rolling, .0001, rel_tol=0., abs_tol=1e-12):
                material["rollingfriction"] = rolling
        elif key in _MJC_GEOM_DEFAULTS:
            default = _MJC_GEOM_DEFAULTS[key]
            if not np.allclose(value, default, rtol=0., atol=1e-12):
                collider[key] = value
    return collider, material


_COMPLIANCE = {"compliant_contact_stiffness": "physxMaterial:compliantContactStiffness",
               "compliant_contact_damping": "physxMaterial:compliantContactDamping"}


class USDExporter:
    target = "usd"
    version = "18"  # author sampler addressing on all UsdUVTexture nodes

    def cache_tags(self, ir, role):
        glass = any(_has_openpbr(g.material) for link in ir.links for g in link.visuals)
        tags = ("openpbr-glass-v2",) if glass else ()
        if role == "render":
            return tags
        if any(j.armature and j.type in SCALAR_JOINT_TYPES for j in ir.joints):
            tags += ("newton-armature-v1",)
        if any(j.springref and j.type in ("revolute", "continuous") for j in ir.joints):
            tags += ("mjc-springref-usd-v1",)
        if any(g.contact.backends.get("physx", {}).keys() & _COMPLIANCE.keys()
               for link in ir.links for g in link.collisions):
            return tags + ("mjc-contact-v2", "physx-compliance-v1")
        for link in ir.links:
            for geom in link.collisions:
                native = geom.contact.backends.get("mujoco")
                if native and any(_mjc_contact_overrides(native)):
                    return tags + ("mjc-contact-v2",)
        return tags

    @quality_export
    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        return self._export(ir, out_dir, role=role, proxy_visuals=proxy_visuals, filename="asset.usda")

    @quality_export
    def export_cached(self, ir, out_dir, *, role=None, proxy_visuals=False):
        # Cache consumers need a USD stage, not human-readable source. Keep
        # direct asset/scene export in text form for reproducible inspection.
        return self._export(ir, out_dir, role=role, proxy_visuals=proxy_visuals, filename="asset.usdc")

    def _export(self, ir, out_dir, *, role, proxy_visuals, filename):
        out = Output(ir, out_dir, role, proxy_visuals, self.target)
        try:
            stage = new_stage(out, filename)
            add_asset(stage, out, "/World/Asset")
            path = finish(stage, out, filename)
        except AssetError:
            raise
        except Exception as exc:
            raise out.fail("USD_EXPORT", exc) from exc
        return out.result(path)


def new_stage(out, filename):
    prepare_usd_import()
    from pxr import Usd, UsdGeom

    out.path(filename)
    # CreateNew refuses an existing registered layer (even on overwrite). An
    # anonymous stage avoids that and keeps authored asset paths relative.
    stage = Usd.Stage.CreateInMemory(filename)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    world = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(world.GetPrim())
    return stage


def finish(stage, out, filename="asset.usda"):
    prepare_usd_import()
    from pxr import Sdf, Usd, UsdPhysics

    path = out.path(filename)
    if not stage.GetRootLayer().Export(str(path)):
        raise out.fail("USD_WRITE", path)
    opened = Usd.Stage.Open(str(path))
    if not opened or not opened.GetDefaultPrim():
        raise out.fail("USD_OPEN", "exported stage or default prim cannot be opened")
    for prim in opened.Traverse():
        if prim.IsA(UsdPhysics.Joint):
            joint = UsdPhysics.Joint(prim)
            for target in (*joint.GetBody0Rel().GetTargets(), *joint.GetBody1Rel().GetTargets()):
                if not opened.GetPrimAtPath(target):
                    raise out.fail("USD_JOINT_TARGET", f"{prim.GetPath()} refers to invalid prim {target}")
        for attr in prim.GetAttributes():
            if str(attr.GetTypeName()) == "asset":
                ref = attr.Get()
                if ref and ref.path and not ref.resolvedPath:
                    raise out.fail("USD_ASSET_PATH", f"unresolved asset {ref.path} on {attr.GetPath()}")
    parse = getattr(UsdPhysics, "UsdPhysicsLoadStageFromPrimRange", None)
    if parse is not None:
        for paths, descriptions in parse(opened, [Sdf.Path.absoluteRootPath], []).values():
            for prim_path, description in zip(paths, descriptions):
                if not description.isValid:
                    raise out.fail("USD_PHYSICS_INVALID", f"UsdPhysics rejected {prim_path}")
    out.diagnostics.append(Diagnostic("info", "USD_STAGE_VALIDATED",
                                      "Reopened stage; checked joint and asset references and available physics validation"))
    return path


def vector(values):
    from pxr import Gf

    return Gf.Vec3f(*map(float, values))


def quat(values):
    from pxr import Gf

    w, x, y, z = map(float, values)
    return Gf.Quatf(w, Gf.Vec3f(x, y, z))


def transform(prim, pose, scale=None):
    from pxr import Gf, UsdGeom

    x = UsdGeom.Xformable(prim)
    x.AddTranslateOp().Set(Gf.Vec3d(*map(float, pose.position)))
    # A Quatf's real component rounds to 1 for small but meaningful angles.
    # Some USD transform evaluation paths then treat it as an identity rotation.
    q = np.asarray(pose.quat, dtype=float)
    w, xq, yq, zq = map(float, q / np.linalg.norm(q))
    x.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Quatd(w, Gf.Vec3d(xq, yq, zq)))
    if scale is not None:
        x.AddScaleOp(UsdGeom.XformOp.PrecisionFloat).Set(vector(scale))


def author_keyframes(prim, ir):
    # A single value replaces the full declaration across USD reference layers.
    # This does not author native joint targets or change the initial pose.
    prim.SetCustomDataByKey("unienvSimKeyframes", json.dumps(
        {"poses": {name: {joint: float(value) for joint, value in values.items()}
                   for name, values in ir.keyframes.items()},
         "default": ir.default_keyframe}, allow_nan=False))


def add_asset(stage, out, base, *, pose=Pose(), fixed=True, initial_positions=None):
    out.require_supported_drives()
    from pxr import Sdf, UsdGeom, UsdPhysics

    out.report_equality_tuning_loss()
    ir = out.ir
    xf = UsdGeom.Xform.Define(stage, base)
    transform(xf, pose)
    by_child = {j.child: j for j in ir.joints}
    poses = link_pose_map(ir, initial_positions)
    paths, shape_groups = {}, {}
    # Rigid body xforms are siblings: USD rigid bodies must not nest. Render-only
    # exports instead author the hierarchy as nested local transforms.
    scene = ir.scene_base_joint
    mobile = ir.mobile_links if scene is not None else None
    articulated = any(joint is not scene for joint in ir.movable_joints) and out.physics
    joint_paths = base + "/Joints"
    if out.physics:
        if ir.keyframes or ir.default_keyframe is not None:
            author_keyframes(xf.GetPrim(), ir)
        UsdGeom.Scope.Define(stage, joint_paths)
        if scene is None and articulated and not fixed:
            UsdPhysics.ArticulationRootAPI.Apply(xf.GetPrim())
    for i, link in enumerate(ir.links):
        joint = by_child.get(link.name)
        parent = base if out.physics or joint is None else paths[joint.parent]
        path = f"{parent}/L{i}_{usd_identifier(link.name)}"
        paths[link.name] = path
        prim = UsdGeom.Xform.Define(stage, path).GetPrim()
        prim.SetDisplayName(link.name)
        prim.SetCustomDataByKey("unienvSimLink", True)
        link_pose = poses[link.name]
        if not out.physics and joint is not None:
            link_pose = compose(inverse(poses[joint.parent]), link_pose)
        transform(prim, link_pose)
        if out.physics:
            if scene is not None:
                if link.name == ir.root:
                    prim.SetCustomDataByKey('unienvSimSceneRoot', True)
                elif joint is scene or link.name not in mobile:
                    # Store graph identity for portable reimport; these are
                    # placement/static transforms, not native constraints.
                    prim.SetCustomDataByKey('unienvSimSceneParent', joint.parent)
                    prim.SetCustomDataByKey('unienvSimSceneJoint', joint.name)
                    if joint is scene:
                        prim.SetCustomDataByKey('unienvSimSceneBase', True)
            dynamic = (articulated or not fixed) if mobile is None else link.name in mobile
            if dynamic:
                UsdPhysics.RigidBodyAPI.Apply(prim)
            if link.gravity_compensation:
                prim.CreateAttribute("mjc:gravcomp", Sdf.ValueTypeNames.Float, custom=False).Set(link.gravity_compensation)
            if scene is not None and articulated and link.name == scene.child:
                UsdPhysics.ArticulationRootAPI.Apply(prim)
            inertial = MINIMAL_LINK_INERTIAL if link.fixed_massless else link.inertial
            if inertial and (scene is None or dynamic):
                if link.fixed_massless:
                    out.loss("inertia", link.name, "authored the common floor for an explicitly massless fixed link", "approximated")
                mass = UsdPhysics.MassAPI.Apply(prim)
                principal, axes = np.linalg.eigh(tensor(inertial.inertia))
                if np.linalg.det(axes) < 0:
                    axes[:, 0] *= -1
                mass.CreateMassAttr(inertial.mass)
                mass.CreateCenterOfMassAttr(vector(inertial.com))
                mass.CreateDiagonalInertiaAttr(vector(principal))
                mass.CreatePrincipalAxesAttr(quat(quaternion(axes)))
            for g, geom in enumerate(link.collisions):
                geo = collision_geometry(stage, out, f"{path}/C{g}_{usd_identifier(geom.name)}", geom,
                                         analytic_plane=scene is not None and link.name not in mobile)
                shape_groups[geo.GetPath()] = groups_for(ir.collision_filter, link.name, geom)
        if out.visual:
            for g, geom in enumerate(link.visuals):
                for k, mesh in enumerate(visuals(out, geom)):
                    geo = mesh_prim(stage, f"{path}/V{g}_{k}_{usd_identifier(geom.name)}", mesh, textured=True)
                    geo.GetPrim().SetDisplayName(geom.name)
                    transform(geo, geom.origin)
                    bind_material(stage, out, geo, geom, mesh)
    for i, frame in enumerate(ir.frames):
        mount = UsdGeom.Xform.Define(stage, f"{paths[frame.link]}/F{i}_{usd_identifier(frame.name)}")
        mount.GetPrim().SetDisplayName(frame.name)
        transform(mount, frame.origin)
    if not out.physics:
        for j in ir.movable_joints:
            out.loss("render_joint_projection", j.name, "render hierarchy is authored at the requested configuration", "approximated")
        return paths
    if scene is None and articulated and fixed:
        fixed_joint = UsdPhysics.FixedJoint.Define(stage, joint_paths + "/FixedBase")
        set_joint(fixed_joint, None, paths[ir.root], pose, Pose(), collision=False)
        UsdPhysics.ArticulationRootAPI.Apply(fixed_joint.GetPrim())
    for i, j in enumerate(ir.joints):
        if scene is not None and (j is scene or j.child not in mobile):
            continue  # the transforms of anchored links already carry their fixed edges
        make_joint(stage, out, f"{joint_paths}/J{i}_{usd_identifier(j.name)}", paths, j, (initial_positions or {}).get(j.name))
    for i, closure in enumerate(ir.loop_closures):
        cls = UsdPhysics.SphericalJoint if closure.kind == "point" else UsdPhysics.FixedJoint
        joint = cls.Define(stage, f"{joint_paths}/Loop{i}_{usd_identifier(closure.name)}")
        joint.CreateExcludeFromArticulationAttr(True)
        joint.GetPrim().SetDisplayName(closure.name)
        # When one endpoint is scenery it has no rigid-body API. UsdPhysics
        # resolves this as a static endpoint; retain its frame and link path.
        set_joint(joint, paths[closure.link_a], paths[closure.link_b], closure.anchor_a, closure.anchor_b, collision=True)
    for t in ir.tendons:
        out.loss("tendon", t.name, "no standard UsdPhysics tendon")
    for c in ir.couplings:
        out.loss("joint_coupling", c.follower, "no standard UsdPhysics joint coupling")
    collisions(stage, base, ir, paths, shape_groups)
    return paths


def set_joint(joint, a, b, p0, p1, *, collision):
    if a:
        joint.CreateBody0Rel().SetTargets([a])
    joint.CreateBody1Rel().SetTargets([b])
    joint.CreateLocalPos0Attr(vector(p0.position))
    joint.CreateLocalPos1Attr(vector(p1.position))
    joint.CreateLocalRot0Attr(quat(p0.quat))
    joint.CreateLocalRot1Attr(quat(p1.quat))
    joint.CreateCollisionEnabledAttr(collision)


def make_joint(stage, out, path, paths, j, initial_position=None):
    from pxr import Gf, Sdf, UsdPhysics as p

    joint_type = {"revolute": p.RevoluteJoint, "continuous": p.RevoluteJoint, "prismatic": p.PrismaticJoint,
                  "fixed": p.FixedJoint, "spherical": p.SphericalJoint, "floating": p.Joint, "planar": p.Joint}
    cls = joint_type[j.type]
    joint = cls.Define(stage, path)
    prim = joint.GetPrim()
    prim.SetDisplayName(j.name)
    if out.physics and j.friction_hold:
        prim.SetCustomDataByKey("unienvSimFrictionHold", True)
    if out.physics and j.actuator_gravity_compensation:
        prim.CreateAttribute("mjc:actuatorgravcomp", Sdf.ValueTypeNames.Bool, custom=False).Set(True)
        if j.limits and j.limits.effort is not None:
            # UsdPhysics has no joint-level force range; preserve the SI
            # interval for adapters that can enforce an actuator clamp.
            bounds = j.limits.effort_range or (-j.limits.effort, j.limits.effort)
            prim.SetCustomDataByKey("unienvSimActuatorForceRange", Gf.Vec2d(*bounds))
    if out.physics and (j.stiffness or j.springref):
        # Revolute rest angles follow mjc:compiler:angle (degrees by default).
        author_spring(prim, j)
    pivot = getattr(j, "pivot", (0.,)*3)
    scalar = j.type in ("revolute", "continuous", "prismatic")
    angular = j.type != "prismatic"
    angle_factor = 180 / math.pi if angular else 1.
    if scalar or j.type in ("spherical", "planar"):
        # Build like-oriented joint frames whose X axes match the IR's axis.
        x = np.asarray(j.axis) / np.linalg.norm(j.axis)
        auxiliary = np.eye(3)[np.argmin(np.abs(x))]
        y = np.cross(auxiliary, x)
        y /= np.linalg.norm(y)
        local = Pose(tuple(pivot), quaternion(np.column_stack((x, y, np.cross(x, y)))))
        origin = compose(j.origin, joint_motion_pose(j, 0.)) if scalar else j.origin
        p0, p1 = compose(origin, local), local
        if j.type != "planar":
            joint.CreateAxisAttr("X")
    else:
        p0, p1 = j.origin, Pose()
    # The IR default blocks non-world parent-child pairs. Explicit pairs are
    # handled separately via FilteredPairsAPI, including explicit world pairs.
    collision = out.ir.collision_filter.parent_child_collisions or j.parent == "world"
    set_joint(joint, paths[j.parent], paths[j.child], p0, p1, collision=collision)
    if j.type == "planar":
        for axis in ("transX", "rotY", "rotZ"):
            limit = p.LimitAPI.Apply(joint.GetPrim(), axis)
            limit.CreateLowAttr(1.)
            limit.CreateHighAttr(-1.)  # UsdPhysics: lower > upper locks this axis.
        out.loss("joint_type", j.name, "planar joint expressed as a generic D6 constraint", "approximated")
    if j.type == "floating":
        joint.CreateExcludeFromArticulationAttr(True)
        out.loss("articulation_membership", j.name, "free joint emitted as a generic unconstrained joint outside the articulation", "approximated")
    if j.limits:
        lo, hi = j.limits.lower, j.limits.upper
        if scalar and j.type != "continuous":
            if math.isfinite(lo):
                joint.CreateLowerLimitAttr(float(lo * angle_factor))
            if math.isfinite(hi):
                joint.CreateUpperLimitAttr(float(hi * angle_factor))
        elif j.type == "spherical" and math.isfinite(hi) and lo == 0:
            joint.CreateConeAngle0LimitAttr(float(hi * angle_factor))
            joint.CreateConeAngle1LimitAttr(float(hi * angle_factor))
            out.loss("joint_limits", j.name, "isotropic cone limit does not constrain twist", "approximated")
        elif math.isfinite(lo) or math.isfinite(hi):
            out.loss("joint_limits", j.name, "limits unsupported for this joint type")
        if j.limits.velocity is not None:
            out.loss("joint_velocity_limit", j.name, "no standard velocity clamp")
        if j.limits.effort is not None and not j.actuator_gravity_compensation:
            out.loss("joint_effort_limit", j.name, "no joint-level effort limit; a drive may have a force limit")
    if j.armature and scalar:
        prim = joint.GetPrim()
        prim.AddAppliedSchema("NewtonJointAPI")
        prim.CreateAttribute("newton:armature", Sdf.ValueTypeNames.Float, custom=False).Set(j.armature)
    elif j.armature:
        out.loss("joint_armature", j.name, "armature export requires a scalar joint")
    if j.friction and scalar:
        # The per-axis absolute efforts (N or N*m in this metre/kg layer)
        # are distinct from the older dimensionless physxJoint coefficient.
        prim = joint.GetPrim()
        inst = "angular" if angular else "linear"
        prim.AddAppliedSchema(f"PhysxJointAxisAPI:{inst}")
        for mode in ("static", "dynamic"):
            prim.CreateAttribute(f"physxJointAxis:{inst}:{mode}FrictionEffort", Sdf.ValueTypeNames.Float,
                                 custom=False).Set(j.friction)
    elif j.friction:
        out.loss("joint_friction", j.name, "absolute friction export requires a scalar joint")
    actuators = [a for a in out.ir.actuators if a.joint == j.name]
    used = False
    for a in actuators:
        if used or not scalar or a.kind == "effort":
            out.loss("actuator", a.name, "only one scalar position/velocity drive per joint is supported")
            continue
        drive = p.DriveAPI.Apply(joint.GetPrim(), "angular" if angular else "linear")
        drive.CreateTypeAttr("force")
        if a.kind == "position":
            drive.CreateStiffnessAttr(float(a.kp / angle_factor))
        drive.CreateDampingAttr(float(((a.kd or a.kp) if a.kind == "velocity" else a.kd) / angle_factor))
        if angular and (a.kp or a.kd):
            out.loss("angular_drive_gain", a.name, "mapped per-radian gains to USD per-degree gains", "approximated")
        # IR effort_bias is the drive's constant generalized force at q=0,
        # not at the startup coordinate. Encode it as a physical target offset.
        if a.effort_bias and a.kind == "position" and a.kp:
            drive.CreateTargetPositionAttr(float(a.effort_bias / a.kp * angle_factor))
        elif a.effort_bias and a.kind == "velocity" and (a.kd or a.kp):
            drive.CreateTargetVelocityAttr(float(a.effort_bias / (a.kd or a.kp) * angle_factor))
        elif a.effort_bias:
            out.loss("actuator_transmission", a.name, "zero drive gain cannot encode a constant effort bias")
        joint.GetPrim().SetCustomDataByKey("unienvSimActuatorName", a.name)
        if a.effort_limit is not None:
            drive.CreateMaxForceAttr(float(a.effort_limit))
        if a.gear != 1. or a.control_scale != 1.:
            out.loss("actuator_transmission", a.name, "USD stores the physical joint gain, not transmission coordinates")
        if a.velocity_limit is not None or a.ctrl_range is not None:
            out.loss("actuator_limits", a.name, "USD drive does not clamp control targets or velocity")
        used = True
    if j.damping:
        if scalar and not used:
            drive = p.DriveAPI.Apply(joint.GetPrim(), "angular" if angular else "linear")
            drive.CreateTypeAttr("force")
            drive.CreateDampingAttr(float(j.damping / angle_factor))
            # UsdPhysics has no separate passive scalar-joint damping. Use a
            # zero-target force drive, tagged to restore the original IR role.
            joint.GetPrim().SetCustomDataByKey("unienvSimPassiveDamping", True)
        else:
            out.loss("joint_damping", j.name, "no independent passive damping on this joint")


def crease_normals(vertices, faces, cos_limit=.8):
    """Face-corner normals: each corner averages (area-weighted) only the faces at its vertex whose normal is
    within the crease angle of its own face, so hard edges stay sharp and curved surfaces stay smooth."""
    vertices, faces = np.asarray(vertices, dtype=float), np.asarray(faces, dtype=np.int64)
    weighted = np.cross(vertices[faces[:, 1]] - vertices[faces[:, 0]], vertices[faces[:, 2]] - vertices[faces[:, 0]])
    unit = weighted / np.maximum(np.linalg.norm(weighted, axis=1, keepdims=True), 1e-30)
    corner_vertex, corner_face = faces.ravel(), np.repeat(np.arange(len(faces)), 3)
    order = np.argsort(corner_vertex, kind="stable")
    degree = np.bincount(corner_vertex, minlength=len(vertices))
    start = np.cumsum(degree) - degree
    d = degree[corner_vertex[order]]                      # pairs per sorted corner
    rows = np.repeat(order, d)                            # corner receiving a contribution
    offsets = np.arange(d.sum()) - np.repeat(np.cumsum(d) - d, d)
    cols = order[np.repeat(start[corner_vertex[order]], d) + offsets]   # corner sharing its vertex
    keep = np.einsum("ij,ij->i", unit[corner_face[rows]], unit[corner_face[cols]]) > cos_limit
    normals = np.zeros((len(corner_vertex), 3))
    np.add.at(normals, rows[keep], weighted[corner_face[cols[keep]]])
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.where(length > 0, normals / np.maximum(length, 1e-30), unit[corner_face])
    return normals.astype(np.float32)


def mesh_prim(stage, path, data, *, textured=False):
    from pxr import Sdf, UsdGeom, Vt

    mesh = UsdGeom.Mesh.Define(stage, path)
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(data.vertices, dtype=np.float32)))
    mesh.CreateExtentAttr(Vt.Vec3fArray.FromNumpy(np.asarray(data.bounds, dtype=np.float32)))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(data.faces), 3, dtype=np.int32)))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.asarray(data.faces, dtype=np.int32).ravel()))
    if textured:
        if material(data) is not None:
            uv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex")
            uv.Set(Vt.Vec2fArray.FromNumpy(np.asarray(uv_for(data), dtype=np.float32)))
        authored = data._cache.cache.get("vertex_normals")
        if authored is not None:
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(authored, dtype=np.float32)))
            mesh.SetNormalsInterpolation("vertex")
        else:
            # Primitives and meshes without normals (STL): averaging every face at a shared vertex would
            # round a box into a blob, so only nearby faces smooth a corner, as MuJoCo does.
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(crease_normals(data.vertices, data.faces)))
            mesh.SetNormalsInterpolation("faceVarying")
        if data.visual.kind == "vertex":
            rgba = data.visual.vertex_colors.astype(np.float32) / 255
            mesh.CreateDisplayColorPrimvar("vertex").Set(Vt.Vec3fArray.FromNumpy(rgba[:, :3].copy()))
            mesh.CreateDisplayOpacityPrimvar("vertex").Set(Vt.FloatArray.FromNumpy(rgba[:, 3].copy()))
    return mesh


def collision_geometry(stage, out, path, geom, *, analytic_plane=False):
    from pxr import UsdGeom, UsdPhysics

    shape = geom.geometry
    scale = None
    if isinstance(shape, Box):
        geo = UsdGeom.Cube.Define(stage, path)
        geo.CreateSizeAttr(1.)
        scale = shape.size
    elif isinstance(shape, Sphere):
        geo = UsdGeom.Sphere.Define(stage, path)
        geo.CreateRadiusAttr(shape.radius)
    elif analytic_plane and isinstance(shape, Plane):
        geo = UsdGeom.Plane.Define(stage, path)
        geo.CreateAxisAttr('Z')
        geo.CreateWidthAttr(float(shape.size[0]))
        geo.CreateLengthAttr(float(shape.size[1]))
    elif isinstance(shape, (Cylinder, Capsule)):
        cls = UsdGeom.Cylinder if isinstance(shape, Cylinder) else UsdGeom.Capsule
        geo = cls.Define(stage, path)
        geo.CreateRadiusAttr(shape.radius)
        geo.CreateHeightAttr(shape.length)
        geo.CreateAxisAttr("Z")
    else:
        geo = mesh_prim(stage, path, collision_mesh(out, shape))
        requested = {"convex_hull": "convexHull", "convex_decomposition": "convexDecomposition", "mesh": "none"}.get(geom.mesh_approximation)
        approx = "none" if isinstance(shape, Plane) else requested or "convexHull"
        UsdPhysics.MeshCollisionAPI.Apply(geo.GetPrim()).CreateApproximationAttr(approx)
        if not requested and not isinstance(shape, Plane):
            out.loss("mesh_collision", geom.name, "represented as a convex hull for dynamic bodies", "approximated")
    transform(geo, geom.origin, scale)
    geo.CreateVisibilityAttr("invisible")
    prim = geo.GetPrim()
    prim.SetDisplayName(geom.name)
    UsdPhysics.CollisionAPI.Apply(prim)
    _contact_properties(stage, out, prim, geom)
    return geo


def _contact_properties(stage, out, prim, geom):
    from pxr import Sdf, UsdPhysics, UsdShade, Vt

    params = geom.contact
    native = params.backends.get("mujoco", {})
    collider, material = _mjc_contact_overrides(native)
    dynamic = params.friction
    static = params.backends.get("usd", {}).get("static_friction", params.friction)
    px = params.backends.get("physx", {})
    compliance = px.keys() & _COMPLIANCE.keys()
    if static is not None or dynamic is not None or params.restitution is not None or material or compliance:
        mat = UsdShade.Material.Define(stage, prim.GetPath().AppendChild("PhysicsMaterial"))
        api = UsdPhysics.MaterialAPI.Apply(mat.GetPrim())
        if static is not None:
            api.CreateStaticFrictionAttr(static)
        if dynamic is not None:
            api.CreateDynamicFrictionAttr(dynamic)
        if params.restitution is not None:
            api.CreateRestitutionAttr(params.restitution)
        if compliance:
            if compliance != _COMPLIANCE.keys() or params.restitution not in (None, 0.):
                raise ValueError("PhysX compliance requires stiffness and damping without restitution")
            prim_mat = mat.GetPrim()
            prim_mat.AddAppliedSchema("PhysxMaterialAPI")
            prim_mat.CreateAttribute("physxMaterial:compliantContactAccelerationSpring",
                                     Sdf.ValueTypeNames.Bool, custom=False).Set(False)
            for key, attr in _COMPLIANCE.items():
                prim_mat.CreateAttribute(attr, Sdf.ValueTypeNames.Float, custom=False).Set(px[key])
        # Newton reads the two additional coefficients on the bound material.
        for key, value in material.items():
            mat.GetPrim().CreateAttribute(f"mjc:{key}", Sdf.ValueTypeNames.Double, custom=False).Set(value)
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat, materialPurpose="physics")

    types = Sdf.ValueTypeNames
    for key, value in collider.items():
        if key in ("solref", "solimp"):
            attr_type, value = types.DoubleArray, Vt.DoubleArray(value)
        else:
            attr_type = types.Int if key in ("priority", "condim") else types.Double
        prim.CreateAttribute(f"mjc:{key}", attr_type, custom=False).Set(value)
    # Preserve the v18 loss report for fields still omitted, including on cache hits.
    for backend, values in params.backends.items():
        for key in values:
            if backend == "mujoco" and (key in collider or (key == "friction" and material)):
                continue
            if backend == "physx" and key in compliance:
                continue
            if (backend, key) != ("usd", "static_friction"):
                out.loss("contact_parameter", geom.name, f"{backend}.{key} is not a UsdPhysics property")


def collisions(stage, base, ir, links, shapes):
    from pxr import UsdPhysics

    filt = ir.collision_filter
    pairs = {name: set() for name in links}
    excluded = set(filt.exclude_pairs)
    if not filt.parent_child_collisions:
        # PhysX articulations ignore the joint's collisionEnabled attribute.
        excluded.update((j.parent, j.child) for j in ir.joints if j.parent != "world")
    for a, b in excluded:
        pairs[a].add(links[b])
        pairs[b].add(links[a])
    for link, values in pairs.items():
        if values:
            UsdPhysics.FilteredPairsAPI.Apply(stage.GetPrimAtPath(links[link])).CreateFilteredPairsRel().SetTargets(sorted(values))
    signatures = {}
    for path, groups in shapes.items():
        signatures.setdefault(groups, []).append(path)
    groups = {}
    for i, (members, paths) in enumerate(signatures.items()):
        group = UsdPhysics.CollisionGroup.Define(stage, f"{base}/CollisionGroup_{i}")
        group.GetCollidersCollectionAPI().CreateIncludesRel().SetTargets(paths)
        groups[members] = group
    for members, group in groups.items():
        exclude = [other.GetPath() for sig, other in groups.items() if collision_groups_exclude(filt.group_exclusions, members, sig)]
        if exclude:
            group.CreateFilteredGroupsRel().SetTargets(exclude)


def bind_material(stage, out, geo, geom, mesh):
    from pxr import UsdShade as s

    mat = material(mesh)
    if mat is None:
        return
    pbr = geom.material
    rgba = pbr.base_color if pbr else material_color(mat)
    mode = (mat.alphaMode or "opaque").lower()
    base = mat.baseColorTexture
    if pbr and pbr.transmission > 0.:
        rgba, base = glass_rgba(out, geom, mat.metallicRoughnessTexture, base)
        mode = "blend"
    metal = mat.metallicFactor if mat.metallicFactor is not None else 1.
    rough = mat.roughnessFactor if mat.roughnessFactor is not None else 1.
    emissive = tuple(mat.emissiveFactor) if mat.emissiveFactor is not None else (0.,)*3
    # A portable override on a glTF mesh replaces its embedded textures.
    source_material = not pbr or (pbr.source and (pbr.source.element_path or "").startswith("glTF/"))
    wraps = mesh.metadata.get("gltf_wraps", {}) if source_material else {}

    textures = {}
    for field in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
        img = base if field == "baseColorTexture" else getattr(mat, field)
        if img is not None:
            png = out.png(img, "RGBA" if "A" in img.getbands() else "RGB")
            textures[field] = "./" + png.relative_to(out.root).as_posix()
    surface = preview_surface(stage, str(geo.GetPath()) + "/Surface", rgba=rgba, metal=metal, rough=rough,
                              emissive=emissive, textures=textures, wraps=wraps, mode=mode, cutoff=mat.alphaCutoff,
                              base_alpha=base is not None and "A" in base.getbands(),
                              ior=pbr.ior if pbr and pbr.transmission > 0. else None)
    if _has_openpbr(pbr):
        _glass_surface(surface, pbr)
    s.MaterialBindingAPI.Apply(geo.GetPrim()).Bind(surface)
    if mat.doubleSided:
        geo.CreateDoubleSidedAttr(True)


def _has_openpbr(material):
    # Keep Preview when a uniform tint would discard a colour map or cutout.
    return (material is not None and material.transmission > 0. and not material.base_color_texture
            and not material.opacity_texture and material.base_color[3] == 1.)


def _glass_surface(surface, material):
    """Keep the universal Preview fallback; let MaterialX readers refract instead of alpha blending."""
    from pxr import Sdf, UsdShade

    shader = UsdShade.Shader.Define(surface.GetPrim().GetStage(), surface.GetPath().AppendChild("Glass"))
    shader.CreateIdAttr("ND_open_pbr_surface_surfaceshader")
    types = Sdf.ValueTypeNames
    shader.CreateInput("transmission_weight", types.Float).Set(material.transmission)
    # Light crosses two interfaces per wall. Apply the linear tint once per wall.
    tint = vector(math.sqrt(max(0., c)) for c in material.base_color[:3])
    shader.CreateInput("transmission_color", types.Color3f).Set(tint)
    shader.CreateInput("specular_ior", types.Float).Set(material.ior)
    shader.CreateInput("specular_roughness", types.Float).Set(material.roughness)
    surface.CreateSurfaceOutput("mtlx").ConnectToSource(shader.ConnectableAPI(), "surface")


def preview_surface(stage, path, *, rgba, metal, rough, emissive, textures, wraps=None,
                    mode="opaque", cutoff=None, base_alpha=False, ior=None):
    """Author the same USD shader graph for exported and live render-only meshes."""
    from pxr import Gf, Sdf, UsdShade as s

    types = Sdf.ValueTypeNames
    surface = s.Material.Define(stage, path)
    shader = s.Shader.Define(stage, path + "/Preview")
    shader.CreateIdAttr("UsdPreviewSurface")
    surface.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    uv = s.Shader.Define(stage, path + "/UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    if ior is not None:
        shader.CreateInput("ior", types.Float).Set(ior)
    shader.CreateInput("diffuseColor", types.Color3f).Set(vector(rgba[:3]))
    shader.CreateInput("metallic", types.Float).Set(metal)
    shader.CreateInput("roughness", types.Float).Set(rough)
    shader.CreateInput("emissiveColor", types.Color3f).Set(vector(emissive))
    if mode != "opaque":
        shader.CreateInput("opacity", types.Float).Set(float(rgba[3]))
        if mode == "mask":
            shader.CreateInput("opacityThreshold", types.Float).Set(float(cutoff if cutoff is not None else .5))

    def texture(name, field, color_space, scale=(1.,)*4, bias=None):
        tex = s.Shader.Define(stage, path + "/" + name)
        tex.CreateIdAttr("UsdUVTexture")
        # UsdUVTexture's useMetadata falls back to black outside the tile.
        # OBJ and glTF default to repeating, as do portable PBR materials.
        wrap_s, wrap_t = (wraps or {}).get(field, ("repeat", "repeat"))
        tex.CreateInput("wrapS", types.Token).Set(wrap_s)
        tex.CreateInput("wrapT", types.Token).Set(wrap_t)
        tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath(textures[field]))
        tex.CreateInput("sourceColorSpace", types.Token).Set(color_space)
        tex.CreateInput("st", types.Float2).ConnectToSource(uv.ConnectableAPI(), "result")
        tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(*map(float, scale)))
        if bias:
            tex.CreateInput("bias", types.Float4).Set(Gf.Vec4f(*bias))
        tex.CreateOutput("rgb", types.Float3)
        for name in ("r", "g", "b", "a"):
            tex.CreateOutput(name, types.Float)
        return tex.ConnectableAPI()

    if "baseColorTexture" in textures:
        tex = texture("BaseColor", "baseColorTexture", "sRGB", rgba)
        shader.CreateInput("diffuseColor", types.Color3f).ConnectToSource(tex, "rgb")
        if mode != "opaque" and base_alpha:
            shader.CreateInput("opacity", types.Float).ConnectToSource(tex, "a")
    if "metallicRoughnessTexture" in textures:
        tex = texture("MetalRough", "metallicRoughnessTexture", "raw", (1., rough, metal, 1.))
        shader.CreateInput("metallic", types.Float).ConnectToSource(tex, "b")
        shader.CreateInput("roughness", types.Float).ConnectToSource(tex, "g")
    if "normalTexture" in textures:
        tex = texture("Normal", "normalTexture", "raw", (2., 2., 2., 1.), (-1., -1., -1., 0.))
        shader.CreateInput("normal", types.Normal3f).ConnectToSource(tex, "rgb")
    if "occlusionTexture" in textures:
        tex = texture("Occlusion", "occlusionTexture", "raw")
        shader.CreateInput("occlusion", types.Float).ConnectToSource(tex, "r")
    if "emissiveTexture" in textures:
        tex = texture("Emissive", "emissiveTexture", "sRGB", (*emissive, 1.))
        shader.CreateInput("emissiveColor", types.Color3f).ConnectToSource(tex, "rgb")
    return surface
