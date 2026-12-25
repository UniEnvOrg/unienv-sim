"""UsdPhysics, UsdPreviewSurface, OmniPBR and OmniGlass import through the composed USD stage."""

from collections import defaultdict
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
import json
from itertools import chain
from math import atan2, isfinite, pi
import os
from pathlib import Path
import re

import numpy as np

from ...scene.spec import Pose
from .._usd_joint_dynamics import physx_armature, read_springref
from .._usd_preimport import prepare_usd_import
from ..convert import AssetError, NativeDiagnostic, native_exception
from ..ir import (Actuator, AssetIR, Box, Capsule, CollisionFilter, CollisionGeom, ContactParams,
                  Cylinder, Ellipsoid, Frame, Inertial, Joint, JointLimits, Link, LoopClosure, Provenance,
                   PBRMaterial, Plane, SCALAR_JOINT_TYPES, Sphere, TextureSample, TriangleMesh, VisualGeom, find_scene_base)
from ..repair import derive_missing_inertia, inertia_from_collisions
from .primitives import Findings, Location, compose_pose, inverse, name_for, rotation, tensor_components, vec


# Bound the temporary Python lists at the immutable IR boundary. NumPy
# owns the face and corner streams while they are being gathered/reindexed.
_MESH_BATCH = 8192


def _tuple_rows(array):
    return tuple(chain.from_iterable(map(tuple, array[i:i + _MESH_BATCH].tolist())
                                     for i in range(0, len(array), _MESH_BATCH)))


def _tuple_corners(array):
    if array is None:
        return ()
    def batches():
        for i in range(0, len(array), _MESH_BATCH):
            batch = array[i:i + _MESH_BATCH]
            yield from zip(*(map(tuple, batch[:, j].tolist()) for j in range(3)))

    return tuple(batches())


@dataclass
class _MeshArrays:
    vertices: np.ndarray
    faces: np.ndarray
    normals: np.ndarray | None
    texcoords: np.ndarray | None

    def to_mesh(self):
        return TriangleMesh(_tuple_rows(self.vertices), _tuple_rows(self.faces),
                            _tuple_corners(self.normals), _tuple_corners(self.texcoords))


def _uv_affine(sx, sy, dx, dy, degrees, *, omnipbr=False):
    """Static sampler transform in st space, both pivots at the origin."""
    angle = np.deg2rad(degrees)
    c, si = np.cos(angle), np.sin(angle)
    if omnipbr:
        # SimReady OmniPBR_ClearCoat.mdl:51–79, 540–547: column-major
        # scale * rotate, clockwise Z, translation in the fourth column.
        affine = np.array(((sx*c, sx*si, dx), (-sy*si, sy*c, dy)))
    else:  # UsdTransform2d: scale, counterclockwise rotation, translation.
        affine = np.array(((sx*c, -sy*si, dx), (sx*si, sy*c, dy)))
    affine[np.abs(affine) < 1e-14] = 0.
    return affine


class USDImporter:
    formats = ("usd", "usda", "usdc", "usdz")
    version = "37"  # OmniGlass transmission and IOR
    _with_omnipbr = "36"
    _with_reflected_endpoints = "33"
    _with_closed_scene_base = "35"
    _with_nonsimple_fan_quad = "34"  # Includes v33 reflected endpoints and v32 texture edits.
    _with_mesh_texture_edits = "32"
    _with_friction_hold = "31"
    _with_subset_only_bindings = "30"
    _with_extended_textures = "29"
    _with_zero_area_subset_face = "28"
    _with_armature = "27"
    _with_warped_fan_quad = "26"
    _with_repeated_fan_corner = "25"
    _with_zero_area_render_quads = "24"
    _with_zero_packed_scalar = "22"
    _without_zero_packed_scalar = "21"
    _without_collapsed_quads = "20"
    _without_material_subsets = "19"

    def load(self, path: Path):
        return _read_stage(Findings(path))


def _scene_timesteps(stage, physics):
    """Physics step opinions, not the stage's animation timeCodesPerSecond."""
    values = []
    for prim in stage.Traverse():
        if not prim.IsA(physics.Scene):
            continue
        for name in ('physxScene:timeStepsPerSecond', 'timeStepsPerSecond'):
            attr = prim.GetAttribute(name)
            if attr and attr.HasAuthoredValueOpinion():
                hz = attr.Get()
                values.append(1. / hz if isinstance(hz, (float, int)) and isfinite(hz) and hz > 0 else 0.)
    return tuple(sorted(set(values)))


def read_stage(stage, *, root=None, subtree=None, articulation=False, joint_collision=None) -> AssetIR:
    """Read an effective USD stage, using joint anchors for articulations.

    Set ``joint_collision`` to whether the consumer honors per-joint collision
    flags. By default they apply to ordinary joints but not articulations.
    """
    path = stage.GetRootLayer().realPath or "<in-memory-usd>"
    return _read_stage(Findings(path), stage, root=root, subtree=subtree, articulation=articulation,
                       joint_collision=joint_collision).ir


def _read_stage(f, stage=None, *, root=None, subtree=None, articulation=False, joint_collision=None):
    if stage is None:
        prepare_usd_import()
    try:
        from pxr import Gf, Tf, Usd, UsdGeom, UsdPhysics, UsdShade
    except ImportError as exc:
        f.add("error", "USD_DEPENDENCY_UNAVAILABLE", str(exc), None, "Install unienv-sim[usd].")
        f.check()
    try:
        with _capture_usd(f, Tf):
            file_backed = stage is None
            if file_backed:
                stage = Usd.Stage.Open(str(f.path))
            if not stage:
                raise ValueError("could not open the composed stage")
            for error in stage.GetCompositionErrors():
                text = str(error)
                f.add("error", "USD_COMPOSITION_ERROR", "could not compose USD layer or prim", _native_loc(text),
                      "Resolve the referenced layers and prim paths before importing this USD stage.",
                      native=(NativeDiagnostic("OpenUSD Pcp", text),))
            f.check()
            result = _Reader(f, stage, Gf, Usd, UsdGeom, UsdPhysics, UsdShade, subtree, articulation,
                             not articulation if joint_collision is None else joint_collision).load(
                                 file_backed, root)
            timesteps = _scene_timesteps(stage, UsdPhysics) if file_backed else ()
        f.check()
        return replace(result, diagnostics=tuple(f.diagnostics), source_timesteps=timesteps)
    except AssetError as exc:
        if exc.diagnostics == tuple(f.diagnostics):
            raise
        f.check()
        raise
    except Exception as exc:
        f.add("error", "USD_READ_ERROR", "could not read USD stage", _native_loc(str(exc)),
              "Check the USD stage and make sure all referenced layers and assets are available.",
              native=native_exception("OpenUSD", exc))
        f.check()


@contextmanager
def _capture_usd(f, tf):
    # DiagnosticTrap is the Python-facing Tf diagnostic delegate. Clear it after
    # reading so diagnostics are not reposted to stderr at scope exit.
    trap_factory = getattr(tf, "DiagnosticTrap", None)
    with (trap_factory() if trap_factory else nullcontext()) as trap:
        try:
            yield
        finally:
            if trap is not None:
                for severity, code, values in (("error", "USD_NATIVE_ERROR", trap.GetErrors()),
                                               ("warning", "USD_NATIVE_WARNING", trap.GetWarnings()),
                                               ("info", "USD_NATIVE_STATUS", trap.GetStatuses())):
                    for value in values:
                        text = str(value)
                        f.add(severity, code, value.commentary, _native_loc(value.commentary),
                              "Inspect the indicated layer, prim or USD schema.",
                              native=(NativeDiagnostic("OpenUSD Tf", text),))
                trap.Clear()


def _native_loc(text):
    # Sdf parser diagnostics can name the USDA location as :line:col: before
    # the layer. Do not confuse Tf's C++ source context with the authored file.
    parser = re.search(r"(?:^|['\"])([^'\"\n]+?):(\d+):(\d+):\s+parse error", text)
    layer = re.search(r"(?:of layer|in layer|for layer) @([^@]+)@", text)
    prim = re.search(r"<(/[^>]*)>", text)
    return Location(prim[1] if prim else "/", int(parser[2]) if parser else None,
                    parser[1] if parser else layer[1] if layer else None, int(parser[3]) if parser else None)


def _loc(prim):
    stack = prim.GetPrimStack() if prim else ()
    spec = stack[0] if stack else None
    layer = spec.layer if spec is not None else None
    # Sdf.PrimSpec in usd-core does not expose source line numbers for most
    # layers. Retain the strongest spec's layer identifier when no path exists.
    line = getattr(spec, "lineNumber", None) if spec is not None else None
    file = (layer.realPath or layer.identifier) if layer else None
    if layer and layer.anonymous:
        # The pseudo-root's strongest spec is usually the session layer.
        # Keep its diagnostic tag, not the per-open address in the IR.
        file = re.sub(r"^anon:0x[0-9a-fA-F]+(?=:|$)", "anon", file)
    return Location(str(prim.GetPath()) if prim else "/", line, file)


def subset_visual_name(mesh, subset):
    """Canonical name of a material-bound face subset of a USD mesh."""
    return f"{mesh}__{subset}"


def _name(prim):
    return prim.GetDisplayName() or prim.GetName()


def _gfquat(q):
    return (float(q.GetReal()), *vec(q.GetImaginary()))


def _unit(q):
    return vec(q / np.linalg.norm(q)) if np.linalg.norm(q) else (1., 0., 0., 0.)


def _orthogonal(m):
    a, _, b = np.linalg.svd(m)
    if np.linalg.det(a @ b) < 0:
        a[:, -1] *= -1
    return a @ b


def _rigid_owner(physics, target):
    while target and not target.IsPseudoRoot():
        if target.HasAPI(physics.RigidBodyAPI):
            return target.GetPath()
        target = target.GetParent()
    return None


def _joint_targets(physics, stage, prims):
    for prim in prims:
        if prim.IsA(physics.Joint):
            joint = physics.Joint(prim)
            if joint.GetJointEnabledAttr().Get():
                for rel in (joint.GetBody0Rel(), joint.GetBody1Rel()):
                    for path in rel.GetForwardedTargets():
                        target = stage.GetPrimAtPath(path)
                        yield target, _rigid_owner(physics, target)


def _reflected_rotation(Gf, matrix):
    # UsdPhysics factors an improper transform into three negative scales
    # and a proper rotation. SVD's single-axis sign correction differs by
    # half a turn, which is not part of the authored joint's localRot.
    return Gf.Transform(matrix).GetRotation() if matrix.GetDeterminant3() < 0 else None


class _Reader:
    def __init__(self, f, stage, Gf, Usd, g, p, s, subtree, articulation, joint_collision):
        self.f, self.stage, self.Gf, self.g, self.p, self.s = f, stage, Gf, g, p, s
        self.articulation = articulation
        self.joint_collision = joint_collision
        traverse = Usd.TraverseInstanceProxies()
        self.prims = list(stage.Traverse(traverse) if subtree is None else Usd.PrimRange(subtree, traverse))
        self.m = float(g.GetStageMetersPerUnit(stage))
        self.kg = float(p.GetStageKilogramsPerUnit(stage))
        if not (isfinite(self.m) and isfinite(self.kg) and self.m > 0 and self.kg > 0):
            raise ValueError("USD stage units must be finite and positive")
        self.to_si = np.eye(4)
        self.to_si[:3, :3] *= self.m
        if g.GetStageUpAxis(stage) == g.Tokens.y:
            self.to_si[:3, :3] = self.m * np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
        self.time = Usd.TimeCode.Default()
        if stage.HasAuthoredTimeCodeRange():
            self.time = Usd.TimeCode(stage.GetStartTimeCode())
            f.loss("UNSUPPORTED_ELEMENT", "usd_animation", "using a rigid snapshot at the stage start time", Location("/"),
                   "Bake the desired configuration as a static stage for portable import.", action="approximated")
        self.transforms = g.XformCache(self.time)
        self.link_names = {stage.GetPseudoRoot().GetPath(): "world"}
        self.world = next(iter(self.link_names))
        self.frames = {self.world: np.eye(4)}
        self.native = {}
        self.geom_owners = {}
        self.used_geo_names = defaultdict(set)  # keyed by (owner prim path, visual/collision role)
        self.geo_suffixes = defaultdict(dict)
        self.visuals, self.collisions = defaultdict(list), defaultdict(list)
        self.geom_contacts = {}
        self.articulations = set()

    def loss(self, prim, feature, message, *, action="dropped", collision_exact=None):
        self.f.loss("UNSUPPORTED_ELEMENT", feature, message, _loc(prim),
                    "Use a supported UsdPhysics/UsdPreviewSurface representation or the original USD stage.",
                    action=action, collision_exact=collision_exact)

    def affine(self, prim):
        return self.to_si @ np.asarray(self.transforms.GetLocalToWorldTransform(prim)).T

    def pose(self, affine):
        affine = np.asarray(affine, dtype=float)
        rigid = np.eye(4)
        rigid[:3, :3] = _orthogonal(affine[:3, :3])
        native = self.Gf.Matrix4d(*map(float, rigid.T.flatten())).ExtractRotationQuat()
        return Pose(vec(affine[:3, 3]), _gfquat(native))

    def add_link(self, prim, names):
        path = prim.GetPath()
        if path in self.link_names:
            return
        self.link_names[path] = name_for(_name(prim), names)
        affine = self.affine(prim)
        self.native[path] = affine
        frame = np.eye(4)
        frame[:3, :3] = _orthogonal(affine[:3, :3])
        frame[:3, 3] = affine[:3, 3]
        self.frames[path] = frame

    def owner(self, path):
        while path and path not in self.link_names:
            path = path.GetParentPath()
        return path if path else self.world

    def keyframes(self, root, joints):
        scope = "unienvSimKeyframes"
        candidates = []
        if root is not None:
            # The outer assembly declaration supersedes referenced part keys.
            while root and not root.IsPseudoRoot():
                if root.GetCustomDataByKey(scope) is not None:
                    candidates.append(root)
                root = root.GetParent()
            prim = candidates[-1] if candidates else None
        else:
            # A standalone asset is normally wrapped in /World/Asset. Do not
            # pick one asset's keys if the stage has several authored scopes.
            for node in self.prims:
                if node.GetCustomDataByKey(scope) is not None and not any(
                        node.GetPath().HasPrefix(outer.GetPath()) for outer in candidates):
                    candidates.append(node)
            prim = candidates[0] if len(candidates) == 1 else None
        if prim is None:
            return {}, None
        declaration = json.loads(prim.GetCustomDataByKey(scope))
        poses, default = declaration["poses"], declaration["default"]
        names = {joint.name for joint in joints if joint.type in SCALAR_JOINT_TYPES}
        if (not isinstance(poses, dict) or (default is not None and
                (not isinstance(default, str) or default not in poses)) or any(
                not isinstance(values, dict) or any(
                    name not in names or type(value) not in (float, int) or not isfinite(value)
                    for name, value in values.items()) for values in poses.values())):
            raise ValueError(f"invalid portable keyframe declaration on {prim.GetPath()}")
        return poses, default

    def load(self, file_backed, root):
        self.portable = file_backed
        self.mdl_materials = {}
        self.glass_textures = {}
        self.has_face_materials = False
        self.has_subset_only_bindings = False
        self.has_collapsed_quads = False
        self.has_zero_packed_scalar = False
        self.has_zero_area_render_quads = False
        self.has_zero_area_subset_face = False
        self.has_extended_textures = False
        self.has_mesh_texture_edits = False
        self.has_repeated_fan_corner = False
        self.has_warped_fan_quad = False
        self.has_nonsimple_fan_quad = False
        self.has_armature = False
        p, g = self.p, self.g
        named_world = [p for p in self.prims if p.GetCustomDataByKey("unienvSimLink") is True and _name(p) == "world"]
        scene_roots = [prim for prim in self.prims if prim.GetCustomDataByKey('unienvSimSceneRoot') is True]
        if root is None and len(scene_roots) == 1 and not scene_roots[0].HasAPI(p.RigidBodyAPI):
            root = scene_roots[0]
        if root is None and len(named_world) == 1:
            root = named_world[0]  # Our exporter authors the canonical world as a link.
        pseudo_world = "world" if root is None else "__usd_stage__"
        self.link_names[self.world] = pseudo_world
        names = {pseudo_world}
        for prim in self.prims:
            path = prim.GetPath()
            if prim.HasAPI(p.ArticulationRootAPI):
                self.articulations.add(path)
            if prim.HasAPI(p.RigidBodyAPI) or prim.HasAPI(p.MassAPI) or prim.GetCustomDataByKey("unienvSimLink") is True:
                if prim.IsA(g.Xformable) and not prim.IsA(p.Joint):
                    if not prim.IsA(g.Gprim) or prim.HasAPI(p.RigidBodyAPI):
                        self.add_link(prim, names)
        if self.articulations:
            self.f.add("info", "USD_ARTICULATION_ROOTS", f"resolved {len(self.articulations)} USD articulation root declaration(s)",
                       Location(str(sorted(self.articulations)[0])), "IR groups the stage's rigid links under a single world root.")
        reflected_endpoints = set()
        for target, owner in _joint_targets(p, self.stage, self.prims):
            if owner is None:
                # A fixed link can be a joint endpoint without a rigid-body schema.
                if target and target.IsA(g.Xformable) and target.GetPath() not in self.link_names:
                    self.add_link(target, names)
            elif owner in self.frames and owner not in reflected_endpoints:
                body = self.stage.GetPrimAtPath(owner)
                rot = _reflected_rotation(self.Gf, self.transforms.GetLocalToWorldTransform(body))
                if rot is not None:
                    # Leave native affine intact: geom() and local_linear()
                    # bake residual reflection/scale into vertices and COM.
                    basis = np.asarray(self.Gf.Matrix3d(rot)).T
                    self.frames[owner][:3, :3] = self.to_si[:3, :3] @ basis / self.m
                    reflected_endpoints.add(owner)
        for prim in self.prims:
            if prim.IsA(g.Gprim):
                self.geom(prim)
        joints, drives, loops, excludes, scene_base = self.joints()
        inferred_closed_base = False
        filt, geom_groups = self.filter(excludes)
        by_parent = defaultdict(list)
        for joint in joints:
            by_parent[joint.parent].append(joint)
        by_name = {name: path for path, name in self.link_names.items()}
        links, ordered, stack = [], [], [(pseudo_world, None)]
        seen = set()
        while stack:
            name, j = stack.pop()
            if name in seen:
                continue
            seen.add(name)
            path = by_name[name]
            if j is not None:
                ordered.append(j)
            collisions = tuple(replace(geom, groups=tuple(geom_groups.get(prim_path, ())))
                               for prim_path, geom in self.collisions[path])
            inertial = self.inertial(path, collisions) if path != self.world else None
            prim = self.stage.GetPrimAtPath(path)
            compensation = prim.GetAttribute("mjc:gravcomp").Get() if prim else None
            if compensation is None:
                compensation = 1. if prim and prim.GetAttribute("physxRigidBody:disableGravity").Get() else 0.
            links.append(Link(name, inertial, tuple(self.visuals[path]), collisions, self.f.source(_loc(prim)),
                              gravity_compensation=float(compensation)))
            stack.extend((c.child, c) for c in reversed(by_parent[name]))
        self.f.check()
        if len(links) != len(self.link_names):
            self.f.add("error", "TREE_DISCONNECTED", f"unreachable links: {sorted(by_name.keys() - seen)}", Location("/"),
                       "Provide a directed tree joining articulations to a root.")
        self.f.check()
        frames = self.site_frames()
        model = self.stage.GetDefaultPrim()
        model_name = _name(model) if model else self.f.path.stem
        if root is not None:
            root_name = self.link_names[root.GetPath()]
            # Ignore only the stage-global placement anchor. Other links,
            # frames and joints outside the requested tree still reach the check.
            boundary = [j for j in ordered if j.parent == pseudo_world]
            if (len(boundary) == 1 and boundary[0].child == root_name
                    and (boundary[0].type == "fixed" or boundary[0].name.startswith("__usd_"))
                    and not (links[0].visuals or links[0].collisions)
                    and not any(pseudo_world in (loop.link_a, loop.link_b) for loop in loops)):
                pseudo_world = root_name
                links = links[1:]
                ordered.remove(boundary[0])
                if scene_base == boundary[0].name:
                    scene_base = None
                filt = replace(filt, exclude_pairs=tuple(pair for pair in filt.exclude_pairs if "__usd_stage__" not in pair))
        elif file_backed:
            free = self._isolated_free_body(links, ordered, frames, loops, filt, model, by_name)
            if free is not None:
                body, frames = free
                pseudo_world, links, ordered = body.name, [body], []
            elif scene_base is None and self.articulations and self.implicit_free:
                # No authored joint connects this standalone articulation to
                # the world. The synthetic edge preserves its starting pose,
                # but represents the articulation's free actor, not a D6 joint.
                base = find_scene_base(pseudo_world, links, ordered)
                if (base and base[0] in self.implicit_free and len(base[1]) == len(links) - 1
                        and not (links[0].visuals or links[0].collisions)
                        # Only internal closures may sit outside this rooted tree.
                        # A dropped multi-parent hinge is not a closure.
                        and all(c.link_a in base[1] and c.link_b in base[1] for c in loops)
                        and not any(loss.feature == "usd_joint_loop" for loss in self.f.losses)
                        and any(j.type in SCALAR_JOINT_TYPES for j in ordered)):
                    scene_base = base[0].name
                    inferred_closed_base = bool(loops)
        keyframes, default_keyframe = self.keyframes(root, ordered)
        # Keep earlier provenance IDs unless an OmniGlass surface won.
        if any(m and m.transmission for m, _ in self.mdl_materials.values()):
            version = USDImporter.version
        elif any(m for m, _ in self.mdl_materials.values()):
            version = USDImporter._with_omnipbr
        elif inferred_closed_base:
            version = USDImporter._with_closed_scene_base
        elif self.has_nonsimple_fan_quad:
            version = USDImporter._with_nonsimple_fan_quad
        elif reflected_endpoints:
            version = USDImporter._with_reflected_endpoints
        else:
            version = (USDImporter._with_mesh_texture_edits if self.has_mesh_texture_edits else
                       USDImporter._with_friction_hold if any(j.friction_hold for j in ordered) else
                       USDImporter._with_subset_only_bindings if self.has_subset_only_bindings else
                       USDImporter._with_extended_textures if self.has_extended_textures else
                       USDImporter._with_zero_area_subset_face if self.has_zero_area_subset_face else
                       USDImporter._with_armature if self.has_armature else
                       USDImporter._with_warped_fan_quad if self.has_warped_fan_quad else
                       USDImporter._with_repeated_fan_corner if self.has_repeated_fan_corner else
                       USDImporter._with_zero_area_render_quads if self.has_zero_area_render_quads else
                       USDImporter._with_zero_packed_scalar if self.has_zero_packed_scalar else
                       USDImporter._without_zero_packed_scalar if self.has_collapsed_quads else
                       USDImporter._without_collapsed_quads if self.has_face_materials else
                       USDImporter._without_material_subsets)
        ir = AssetIR(model_name, pseudo_world, tuple(links), tuple(ordered), frames, tuple(drives),
                     loop_closures=tuple(loops), collision_filter=filt,
                     provenance=(self.f.provenance("usd", "usd", version) if file_backed else
                                 Provenance(str(self.f.path), "usd", "", "usd", version)), scene_base=scene_base,
                     keyframes=keyframes, default_keyframe=default_keyframe)
        # Derivation is a portable import policy. An effective stage readback
        # must expose what is actually authored, not repair the realization.
        # The synthetic world and an explicit scene placement's anchor are
        # not rigid bodies, even when they hold finite-volume colliders.
        skip = {self.link_names[self.world]}
        if scene_base is not None:
            skip.add(ir.root)
        return self.f.result(derive_missing_inertia(ir, self.f, skip=skip) if file_backed else ir)

    def _isolated_free_body(self, links, joints, frames, loops, filt, model, paths):
        # An unjointed single rigid USD body has an entity pose/twist, not an
        # internal floating coordinate. Only collapse the synthetic world; never
        # discard authored topology, geometry, frames or collision relationships.
        if len(links) != 2 or len(joints) != 1 or loops or self.articulations or not model:
            return None
        world, body = links
        joint, = joints
        if (joint not in self.implicit_free or world.visuals or world.collisions
                or any(frame.link == world.name for frame in frames)
                or any(world.name in pair for pair in filt.exclude_pairs)
                or any(world.name in members for members in filt.groups.values())
                or not paths[body.name].HasPrefix(model.GetPath())):
            return None
        offset = joint.origin
        self.f.add("info", "USD_FREE_BASE", "isolated USD body mobility is represented by the scene root pose and twist",
                   Location(joint.source.element_path), "Set initial placement with SceneSpec.")
        if offset != Pose():
            self.f.add("info", "USD_FREE_BASE_REBASED", "authored body-local quantities expressed about the original stage origin",
                       Location(joint.source.element_path), "Use a portable export when the native body frame is needed.")
        def transform(item):
            return replace(item, origin=compose_pose(offset, item.origin))

        inertia = body.inertial
        if inertia is not None and offset != Pose():
            from .._kinematics import tensor

            R = rotation(offset.quat)
            inertia = replace(inertia, com=vec(R @ inertia.com + offset.position),
                              inertia=tensor_components(R @ tensor(inertia.inertia) @ R.T))
        return (replace(body, inertial=inertia, visuals=tuple(map(transform, body.visuals)),
                        collisions=tuple(map(transform, body.collisions))), tuple(map(transform, frames)))

    def site_frames(self):
        names = set()
        frames = []
        for prim in self.prims:
            path = prim.GetPath()
            # Non-body named Xforms inside a rigid link are useful authored mount frames.
            if prim.IsA(self.g.Xform) and path not in self.link_names and self.owner(path) != self.world:
                owner = self.owner(path)
                local = np.linalg.solve(self.frames[owner], self.affine(prim))
                frames.append(Frame(name_for(_name(prim), names), self.link_names[owner], self.pose(local), self.f.source(_loc(prim))))
        return tuple(frames)

    def inertial(self, path, collisions):
        p = self.p
        prim = self.stage.GetPrimAtPath(path)
        if not prim.HasAPI(p.MassAPI):
            return None
        api = p.MassAPI(prim)
        mass = float(api.GetMassAttr().Get() or 0.) * self.kg
        raw = api.GetDiagonalInertiaAttr().Get()
        if mass <= 0 and not api.GetMassAttr().HasAuthoredValueOpinion() and not api.GetDensityAttr().HasAuthoredValueOpinion():
            return None
        if api.GetDiagonalInertiaAttr().HasAuthoredValueOpinion() and raw is not None:
            center = api.GetCenterOfMassAttr().Get()
            com = vec(self.local_linear(path) @ center) if center is not None and np.isfinite(center).all() else (0.,)*3
            R = rotation(_unit(_gfquat(api.GetPrincipalAxesAttr().Get())))
            I = (R * (np.asarray(raw) * self.kg * self.m**2)) @ R.T
            if mass == 0 and not np.any(I):
                return None
            return Inertial(mass, com, tensor_components(I))
        density = float(api.GetDensityAttr().Get() or 0.) * self.kg / self.m**3
        notes = []
        try:
            inertial, hull = inertia_from_collisions(collisions, self.f.path.parent, mass=mass,
                                                     density=density if density > 0 else 1000., notes=notes)
        except ValueError as exc:
            self.loss(prim, "usd_inertia", f"no explicit inertia and {exc}; link left massless")
            return None
        assumption = f'{mass:g} kg authored mass' if mass > 0 else f'{density if density > 0 else 1000.:g} kg/m³'
        self.f.loss("USD_INERTIA_COMPUTED", "derived_inertia", f"computed inertia from collision volumes using {assumption}"
                    + (" (convex hull for non-volume meshes)" if hull else "")
                    + ("; " + "; ".join(notes) if notes else ""), _loc(prim),
                    "Author UsdPhysics mass and diagonal inertia explicitly for reproducible dynamics.", action="approximated")
        return inertial

    def local_linear(self, path):
        if path == self.world:
            return self.to_si[:3, :3]
        return self.frames[path][:3, :3].T @ self.native[path][:3, :3]

    def geom(self, prim):
        p, g = self.p, self.g
        path = prim.GetPath()
        image = g.Imageable(prim)
        visible = image.ComputeVisibility() != g.Tokens.invisible and image.ComputePurpose() != g.Tokens.guide
        collision = prim.HasAPI(p.CollisionAPI) and p.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
        if not (visible or collision):
            return  # A hidden, non-colliding guide is not part of the rigid asset.
        owner = self.owner(path)
        local = np.linalg.solve(self.frames[owner], self.affine(prim))
        basis = _orthogonal(local[:3, :3])
        residual = basis.T @ local[:3, :3]
        pose = self.pose(local)
        mesh = prim.IsA(g.Mesh)
        binding = self.s.MaterialBindingAPI(prim) if mesh and visible else None
        # A mesh can have only face bindings. Each subset applies the API,
        # while the mesh itself has no MaterialBindingAPI (bool(binding) is false).
        subsets = binding.GetMaterialBindSubsets() if binding is not None else ()
        face_materials = bool(subsets and self.portable)
        if face_materials and not binding:
            self.has_subset_only_bindings = True
        if mesh:
            if face_materials:
                visual_shape, visual_ids = self.triangle_mesh(prim, residual, collision_exact=None, face_materials=True)
                if visual_shape is None:
                    self.subset_error(prim, "the mesh has no usable triangulation")
            # Preserve legacy collision geometry, even on a combined
            # render/collision prim with indexed visual normal overrides.
            if collision or not face_materials:
                arrays, _ = self.triangle_mesh(prim, residual, collision_exact=False if collision else None)
                shape = arrays.to_mesh() if arrays is not None else None
            else:
                shape = visual_shape
        else:
            shape = self.primitive_geometry(prim, residual, collision_exact=False if collision else None)
        if shape is None:
            return
        if visible:
            if face_materials:
                visuals = self.material_parts(prim, binding, subsets, visual_shape, visual_ids)
                self.has_face_materials = True
            elif mesh and self.portable:
                visual, material = self.mesh_material(prim, binding, shape)
                visuals = [(_name(prim), visual, material, prim)]
            else:
                if subsets:
                    self.loss(prim, "usd_material_subsets", "effective stage readback uses the prim material")
                visuals = [(_name(prim), shape, self.material(prim), prim)]
            for preferred, visual, material, source in visuals:
                name = name_for(preferred, self.used_geo_names[owner, "visual"], self.geo_suffixes[owner, "visual"])
                self.visuals[owner].append(VisualGeom(name, visual, pose, material, self.f.source(_loc(source))))
        if collision:
            name = name_for(_name(prim), self.used_geo_names[owner, "collision"], self.geo_suffixes[owner, "collision"])
            approx = None
            if prim.IsA(g.Mesh):
                # Some exporters author the standard token directly on the
                # collider without applying MeshCollisionAPI (e.g. SimReady).
                attr = prim.GetAttribute("physics:approximation")
                if attr and attr.HasAuthoredValueOpinion():
                    token = str(attr.Get())
                    approx = {"none": "mesh", "convexHull": "convex_hull",
                              "convexDecomposition": "convex_decomposition"}.get(token)
                    if approx is None:
                        self.loss(prim, "usd_collision_approximation", f"using triangle mesh instead of {token!r}",
                                  action="approximated", collision_exact=False)
            bound, _ = self.s.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
            contact = ContactParams()
            if bound and bound.GetPrim().HasAPI(p.MaterialAPI):
                api = p.MaterialAPI(bound.GetPrim())
                static = float(api.GetStaticFrictionAttr().Get())
                dynamic = float(api.GetDynamicFrictionAttr().Get())
                contact = ContactParams(dynamic, float(api.GetRestitutionAttr().Get()), {"usd": {"static_friction": static}})
            self.geom_owners[path] = owner
            self.collisions[owner].append((path, CollisionGeom(name, shape, pose, contact, mesh_approximation=approx,
                                                             source=self.f.source(_loc(prim)))))

    def primitive_geometry(self, prim, linear, *, collision_exact):
        g = self.g
        if not np.allclose(linear, np.diag(np.diag(linear)), atol=1e-10):
            self.loss(prim, "usd_primitive_transform", "sheared primitive cannot be represented in the rigid IR",
                      collision_exact=collision_exact)
            return None
        x, y, z = np.abs(np.diag(linear))
        if min(x, y, z) <= 0:
            self.loss(prim, "usd_primitive_transform", "zero-scale primitive was omitted", collision_exact=collision_exact)
            return None
        if prim.IsA(g.Plane):
            plane = g.Plane(prim)
            if plane.GetAxisAttr().Get() == 'Z':
                return Plane((float(plane.GetWidthAttr().Get()) * x, float(plane.GetLengthAttr().Get()) * y))
        if prim.IsA(g.Cube):
            extent = float(g.Cube(prim).GetSizeAttr().Get())
            return Box(vec(np.array([x, y, z]) * extent))
        if prim.IsA(g.Sphere):
            r = float(g.Sphere(prim).GetRadiusAttr().Get())
            return Sphere(r*x) if np.allclose((x, y, z), x) else Ellipsoid((r*x, r*y, r*z))
        if prim.IsA(g.Capsule) or prim.IsA(g.Cylinder):
            schema = g.Capsule if prim.IsA(g.Capsule) else g.Cylinder
            api = schema(prim)
            axis = str(api.GetAxisAttr().Get())
            r, h = float(api.GetRadiusAttr().Get()), float(api.GetHeightAttr().Get())
            if axis == "Z" and np.isclose(x, y) and (schema is g.Cylinder or np.isclose(x, z)):
                return (Capsule if schema is g.Capsule else Cylinder)(r*x, h*z)
            # Non-Z or nonuniform transforms: keep the surface by tessellating.
            try:
                import trimesh

                mesh = (trimesh.creation.capsule(radius=r, height=h) if schema is g.Capsule
                        else trimesh.creation.cylinder(radius=r, height=h))
                center = (mesh.bounds[0] + mesh.bounds[1]) / 2
                rotation_ = {"X": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
                             "Y": ((1, 0, 0), (0, 0, 1), (0, -1, 0)), "Z": np.eye(3)}[axis]
                vertices = (mesh.vertices - center) @ np.asarray(rotation_).T @ linear.T
                faces = mesh.faces[:, ::-1] if np.linalg.det(linear) < 0 else mesh.faces
                self.loss(prim, "usd_primitive_transform", "analytic primitive tessellated to preserve its transform",
                          action="approximated", collision_exact=collision_exact)
                return TriangleMesh(tuple(map(vec, vertices)), tuple(tuple(map(int, f)) for f in faces))
            except ImportError:
                self.loss(prim, "usd_primitive_transform", "transformed primitive needs the mesh extra to tessellate",
                          collision_exact=collision_exact)
                return None
        self.loss(prim, "usd_geometry", f"unsupported USD geometry type {prim.GetTypeName()!s}",
                  collision_exact=collision_exact)
        return None

    def triangle_mesh(self, prim, linear, *, collision_exact, face_materials=False):
        g = self.g
        mesh = g.Mesh(prim)
        points = mesh.GetPointsAttr().Get(self.time)
        counts = mesh.GetFaceVertexCountsAttr().Get(self.time)
        indices = mesh.GetFaceVertexIndicesAttr().Get(self.time)
        if points is None or counts is None or indices is None or len(points) == 0:
            self.loss(prim, "usd_mesh", "missing mesh points or face topology", collision_exact=collision_exact)
            return None, ()
        counts, indices = np.asarray(counts), np.asarray(indices)
        if (np.any(counts < 0) or counts.sum(dtype=np.int64) != len(indices)
                or (len(indices) and (indices.min() < 0 or indices.max() >= len(points)))):
            self.f.add("error", "USD_MESH_TOPOLOGY_INVALID", "face counts or indices do not match mesh points", _loc(prim),
                       "Correct faceVertexCounts and faceVertexIndices on the USD mesh.")
            return None, ()
        polygonal = mesh.GetSubdivisionSchemeAttr().Get() == g.Tokens.none
        if not polygonal:
            if face_materials:
                self.subset_error(prim, "only polygonal (subdivisionScheme=none) meshes are supported")
            self.loss(prim, "usd_subdivision", "using the coarse mesh cage without subdivision", action="approximated")
        verts = np.asarray(points) @ linear.T
        holes = set(mesh.GetHoleIndicesAttr().Get() or [])
        flip = (mesh.GetOrientationAttr().Get() == g.Tokens.leftHanded) != (np.linalg.det(linear) < 0)
        if len(counts) and np.all(counts == 3):
            # Exported USD and most robot meshes are already triangulated.
            # Keep their face/corner indexing in NumPy through interpolation.
            corners = np.arange(len(indices)).reshape(-1, 3)
            face_ids = np.arange(len(counts))
            if holes:
                keep = ~np.isin(face_ids, list(holes))
                corners, face_ids = corners[keep], face_ids[keep]
        else:
            corners, face_ids = self._polygon_corners(
                prim, verts, counts, indices, holes, polygonal=polygonal,
                collision_exact=collision_exact, face_materials=face_materials)
        if flip:
            corners = corners[:, ::-1]
        faces = indices[corners]
        if not len(faces):
            self.loss(prim, "usd_mesh", "no usable mesh triangles", collision_exact=collision_exact)
            return None, ()

        def interpolate(values, mode):
            if values is None or len(values) == 0:
                return None
            mode = str(mode)
            seq = {"constant": slice(1), "uniform": face_ids, "faceVarying": corners,
                   "vertex": faces, "varying": faces}.get(mode)
            if seq is None or (mode != "constant" and seq.max() >= len(values)):
                if face_materials:
                    self.subset_error(prim, f"invalid or unsupported {mode} mesh attribute")
                self.loss(prim, "usd_mesh_attributes", f"invalid {mode} mesh attribute; using geometry without it")
                return None
            data = np.asarray(values)[seq]
            if mode in ("uniform", "constant"):
                return np.broadcast_to(data[:, None], (len(faces), 3, *data.shape[1:]))
            return data

        primvars = g.PrimvarsAPI(prim)
        st = primvars.FindPrimvarWithInheritance("st")
        flattened = st.ComputeFlattened(self.time) if st else None
        if face_materials and st and (flattened is None or not len(flattened) or not np.isfinite(flattened).all()):
            self.subset_error(prim, "invalid or unresolved st primvar")
        texcoords = interpolate(flattened, st.GetInterpolation()) if st else None
        normals = mesh.GetNormalsAttr().Get(self.time)
        normals_mode = mesh.GetNormalsInterpolation()
        if face_materials:
            # A normals primvar, including indexed face-varying normals,
            # takes precedence over Builtin normals on polygonal USD meshes.
            primvar = primvars.FindPrimvarWithInheritance("normals")
            if primvar:
                normals, normals_mode = primvar.ComputeFlattened(self.time), primvar.GetInterpolation()
                if normals is None or not len(normals):
                    self.subset_error(prim, "invalid or unresolved normals primvar")
            if normals is not None and len(normals) and (not np.isfinite(normals).all() or abs(np.linalg.det(linear)) <= 1e-15):
                self.subset_error(prim, "invalid normals or singular mesh transform")
        if normals is not None and len(normals) and abs(np.linalg.det(linear)) > 1e-15:
            normals = np.asarray(normals) @ np.linalg.inv(linear)
            lens = np.linalg.norm(normals, axis=1, keepdims=True)
            normals = interpolate(normals / np.where(lens > 0, lens, 1), normals_mode)
        else:
            normals = None

        return _MeshArrays(verts, faces, normals, texcoords), face_ids

    def _polygon_corners(self, prim, verts, counts, indices, holes, *, polygonal, collision_exact, face_materials):
        offsets = np.r_[0, counts.cumsum(dtype=np.intp)]
        sizes = np.maximum(counts - 2, 0)
        keep = ~np.isin(np.arange(len(counts)), list(holes)) if holes else np.ones(len(counts), dtype=bool)
        sizes[~keep] = 0
        # Reserve n-2 output rows per polygon in source order. Compact only
        # after triangulation, in case an invalid polygon emitted nothing.
        starts = np.r_[0, sizes.cumsum(dtype=np.intp)]
        corners = np.empty((starts[-1], 3), dtype=np.intp)
        valid = np.ones(len(corners), dtype=bool)
        triangles = np.flatnonzero(keep & (counts == 3))
        corners[starts[triangles]] = offsets[triangles, None] + np.arange(3)

        pending = keep & (counts != 3)
        quads = np.flatnonzero(keep & (counts == 4))
        for i in range(0, len(quads), 8192):
            ids = quads[i:i + 8192]
            points = verts[indices[offsets[ids, None] + np.arange(4)]]
            first = ids[_first_quad_ear(points)]
            corners[starts[first, None] + np.arange(2)] = offsets[first, None, None] + [[3, 0, 1], [1, 2, 3]]
            pending[first] = False

        for face in np.flatnonzero(pending):
            start, stop = offsets[face:face + 2]
            if stop - start < 3:
                if face_materials:
                    self.subset_error(prim, f"face {face} has fewer than three corners")
                continue
            out = slice(starts[face], starts[face + 1])
            points = verts[indices[start:stop]]
            triangles = _triangles(points)
            if triangles is None and polygonal and len(points) == 4:
                triangle = _collapsed_quad(points)
                if triangle == () and collision_exact is None:
                    # Every OpenUSD fan triangle has zero area. There is no
                    # visible surface to approximate, and a separate pass
                    # still audits collision topology if this prim has it.
                    valid[out] = False
                    self.has_zero_area_render_quads = True
                    continue
                if triangle:
                    corners[out.start] = start + np.asarray(triangle)
                    valid[out.start + 1] = False
                    self.has_collapsed_quads = True
                    continue
            if (triangles is None and polygonal and collision_exact is None and len(points) == 4
                    and _strictly_convex_fan_quad(points)):
                triangles = [(0, 1, 2), (0, 2, 3)]
                self.has_warped_fan_quad = True
            if triangles is None and polygonal and collision_exact is None and len(points) > 4:
                fan = _fan_with_repeated_corner(points)
                if fan is not None:
                    split = out.start + len(fan)
                    corners[out.start:split] = start + fan
                    valid[split:out.stop] = False
                    self.has_repeated_fan_corner = True
                    continue
            if (triangles is None and polygonal and collision_exact is None and len(points) == 4
                    and np.isfinite(points).all() and not _collinear(points)):
                # A crossed or folded ring may have zero projected area even
                # when Hydra draws both halves. Preserve its fan corner UVs.
                edges = points[1:] - points[0]
                areas = .5 * np.linalg.norm(np.cross(edges[:-1], edges[1:]), axis=1)
                eps_area = np.ptp(points, axis=0).max() ** 2 * 1e-14
                fan = np.array(((0, 1, 2), (0, 2, 3)))[areas > eps_area]
                if not len(fan):
                    valid[out] = False
                    self.has_zero_area_render_quads = True
                    continue
                split = out.start + len(fan)
                corners[out.start:split] = start + fan
                valid[split:out.stop] = False
                self.has_nonsimple_fan_quad = True
                self.f.loss("USD_NONSIMPLE_VISUAL_QUAD", "usd_nonsimple_visual_quad",
                            f"face {face} is a non-simple quad (folded, crossed or near-degenerate) "
                            "and was drawn with the OpenUSD fan triangulation", _loc(prim),
                            "Triangulate the visual quad at the source.", action="approximated")
                continue
            if triangles is None:
                if face_materials and collision_exact is None and _collinear(points):
                    self.has_zero_area_subset_face = True
                    self.f.loss("USD_ZERO_AREA_VISUAL_FACE", "usd_zero_area_visual_face",
                                f"face {face} has zero area and was omitted from the material stream", _loc(prim),
                                "Remove the degenerate visual face at the source.", action="approximated")
                    valid[out] = False
                    continue
                if face_materials:
                    self.subset_error(prim, f"face {face} cannot be triangulated")
                self.loss(prim, "usd_mesh_face", f"face {face} could not be triangulated and was omitted",
                          collision_exact=collision_exact)
                valid[out] = False
            else:
                corners[out] = start + np.asarray(triangles)
        face_ids = np.repeat(np.arange(len(counts)), sizes)
        return (corners, face_ids) if valid.all() else (corners[valid], face_ids[valid])

    def subset_error(self, prim, message):
        self.f.add("error", "USD_FACE_MATERIAL_UNSUPPORTED", message, _loc(prim),
                   "Use disjoint face material subsets with a supported UsdPreviewSurface, or use native USD.")
        self.f.check()

    def has_uv_transform(self, shader):
        """Check the entire graph even if an unrelated input was rejected first."""
        for attr in shader.GetInputs():
            source = attr.GetConnectedSource()
            texture = self.s.Shader(source[0].GetPrim()) if source else None
            if not texture or texture.GetIdAttr().Get() != "UsdUVTexture":
                continue
            st = texture.GetInput("st")
            edge = st.GetConnectedSource() if st else None
            uv = self.s.Shader(edge[0].GetPrim()) if edge else None
            if not uv or uv.GetIdAttr().Get() != "UsdTransform2d":
                continue
            # Ignore exporter-inserted identity mappings. A driven control is
            # never assumed constant even if its default value is identity.
            for name, identity in (("scale", (1., 1.)), ("rotation", 0.), ("translation", (0., 0.))):
                control = uv.GetInput(name)
                if not control:
                    continue
                if control.HasConnectedSource() or control.GetAttr().GetNumTimeSamples():
                    return True
                value = control.Get(self.time)
                if value is not None and not np.array_equal(value, identity):
                    return True
        return False

    def mesh_material(self, prim, binding, shape):
        """Read an ordinary mesh binding, keeping the legacy fallback for unsupported graphs."""
        effective, rel = binding.ComputeBoundMaterial(self.s.Tokens.preview)
        # The preview lookup normally returns the all-purpose binding. Avoid a
        # second lookup (and duplicate native warnings for legacy bindings).
        preview_only = rel and rel.GetName().startswith(("material:binding:preview", "material:binding:collection:preview:"))
        default = binding.ComputeBoundMaterial()[0] if preview_only else effective
        shader = effective.ComputeSurfaceSource()[0] if effective else None
        transformed = shader and shader.GetIdAttr().Get() == "UsdPreviewSurface" and self.has_uv_transform(shader)
        # A selected MDL binding owns its UVs, not the stale Preview graph. Only
        # replace the visual; combined render/collision meshes share shape.
        mat = effective if transformed else default
        if mat:
            material, coords = self.preferred_mdl(mat, shape.texcoords)
            if material is not None:
                if coords is not shape.texcoords:
                    shape = replace(shape, texcoords=_tuple_corners(coords))
                return shape, material
        if not transformed:
            return shape, self.material(prim, bound=default)

        def unsupported(message):
            self.loss(prim, "usd_texture_transform", message, action="approximated")

        # TriangleMesh uses () for missing UVs; _MeshArrays uses None.
        has_texcoords = shape.texcoords is not None and len(shape.texcoords) > 0
        try:
            usage = self.texture_usage(shader, has_texcoords, unsupported)
        except (TypeError, ValueError) as exc:
            # A mistyped shader input can fail before the graph checks run.
            unsupported(f"invalid texture graph input: {exc}")
            usage = None
        if usage is None:
            return shape, self.material(prim, bound=default)
        uv_scale, zero_packed, extended = usage
        material = self.material(prim, bound=effective, zero_packed_scalar=zero_packed,
                                 extended_textures=bool(extended))
        if zero_packed or effective.GetPrim() != default.GetPrim():
            self.has_mesh_texture_edits = True
        if not extended and uv_scale == 1.:
            return shape, material
        # A combined render/collision mesh shares shape. Only change the visual.
        self.has_mesh_texture_edits = True
        if extended:
            material, coords = self.extended_texture_material(shader, material, extended, shape.texcoords)
        else:
            coords = np.multiply(shape.texcoords, uv_scale, dtype=np.float64)
        return replace(shape, texcoords=_tuple_corners(coords)), material

    def material_parts(self, prim, binding, subsets, shape, face_ids):
        """Partition the existing oriented triangle stream; never split a collider."""
        family = binding.GetMaterialBindSubsetsFamilyType()
        if family not in (self.g.Tokens.partition, self.g.Tokens.nonOverlapping):
            self.subset_error(prim, f"unsupported materialBind family type {family!r}")
        face_count = len(self.g.Mesh(prim).GetFaceVertexCountsAttr().Get(self.time))
        face_slots = np.full(face_count, -1, dtype=np.intp)
        ordered = sorted(subsets, key=lambda sub: sub.GetPath())
        for slot, subset in enumerate(ordered):
            sub = subset.GetPrim()
            if subset.GetElementTypeAttr().Get() != self.g.Tokens.face:
                self.subset_error(sub, "only face material subsets are supported")
            attr = subset.GetIndicesAttr()
            if attr.ValueMightBeTimeVarying():
                self.subset_error(sub, "time-varying face material membership is unsupported")
            indices = np.asarray(attr.Get(self.time) or (), dtype=np.intp)
            if indices.size and (indices.min() < 0 or indices.max() >= face_count):
                self.subset_error(sub, "material subset index is outside the mesh face range")
            if np.unique(indices).size != indices.size or np.any(face_slots[indices] != -1):
                self.subset_error(sub, "overlapping material subset face indices")
            face_slots[indices] = slot
        if family == self.g.Tokens.partition and np.any(face_slots == -1):
            self.subset_error(prim, "materialBind partition does not cover all mesh faces")

        # Group by material in slot order, preserving oriented triangle order
        # within each part. Subset indices name source polygons, not triangles.
        tri_slots = face_slots[face_ids]
        order = np.argsort(tri_slots, kind="stable")
        grouped = tri_slots[order]
        boundaries = np.r_[0, np.flatnonzero(grouped[1:] != grouped[:-1]) + 1, len(order)]
        parts = []
        for start, stop in zip(boundaries[:-1], boundaries[1:]):
            slot, selected = grouped[start], order[start:stop]
            source = prim if slot == -1 else ordered[slot].GetPrim()
            effective, _ = self.s.MaterialBindingAPI(source).ComputeBoundMaterial(self.s.Tokens.preview)
            uv_scale, extended = 1., None
            texcoords = shape.texcoords[selected] if shape.texcoords is not None else None
            if not effective:
                if slot != -1:
                    self.subset_error(source, "no effective preview material resolved for this subset")
                before = len(self.f.losses)
                material = self.material(prim)  # unbound residual faces use the usual display color
                if len(self.f.losses) != before:
                    self.subset_error(source, "unbound residual faces have unsupported varying display color")
            else:
                material, texcoords = self.preferred_mdl(effective, texcoords)
                if material is None:
                    shader = effective.ComputeSurfaceSource()[0]
                    if not shader or shader.GetIdAttr().Get() != "UsdPreviewSurface":
                        self.subset_error(source, "effective material has no universal UsdPreviewSurface")
                    uv_scale, zero_packed_scalar, extended = self.texture_usage(
                        shader, shape.texcoords is not None, lambda message: self.subset_error(source, message))
                    material = self.material(prim, bound=effective, zero_packed_scalar=zero_packed_scalar,
                                             extended_textures=bool(extended))
            # Compact by first use, not by position or original vertex index.
            # Identical positions with different source indices stay distinct.
            faces = shape.faces[selected]
            used, first, inverse = np.unique(faces.ravel(), return_index=True, return_inverse=True)
            first_order = np.argsort(first)
            remap = np.empty(len(used), dtype=np.intp)
            remap[first_order] = np.arange(len(used))
            normals = shape.normals[selected] if shape.normals is not None else None
            if extended:
                material, texcoords = self.extended_texture_material(shader, material, extended, texcoords)
            elif uv_scale != 1.:
                texcoords = np.multiply(texcoords, uv_scale, dtype=np.float64)
            label = _name(prim) if slot == -1 else subset_visual_name(_name(prim), source.GetName())
            mesh = _MeshArrays(shape.vertices[used[first_order]], remap[inverse].reshape(faces.shape),
                               normals, texcoords).to_mesh()
            parts.append((label, mesh, material, source))
        return parts

    def reads_st(self, reader):
        attr = reader.GetInput("varname")
        if not attr or attr.GetAttr().ValueMightBeTimeVarying():
            return False
        # USD exporters often forward a constant material input such as
        # inputs:frame:stPrimvarName. Do not follow computed or chained inputs.
        if attr.HasConnectedSource():
            edge = attr.GetConnectedSource()
            if (not edge or edge[2] != self.s.AttributeType.Input
                    or not edge[0].GetPrim().IsA(self.s.Material)):
                return False
            attr = edge[0].GetInput(edge[1])
            if not attr or attr.HasConnectedSource() or attr.GetAttr().ValueMightBeTimeVarying():
                return False
        return attr.Get(self.time) == "st"

    def texture_usage(self, shader, has_texcoords, error, *, emission_only=False):
        """Preserve the historical fast path; carry exact sampling for other static graphs."""
        channels = {"diffuseColor": {"rgb"}, "normal": {"rgb"}, "emissiveColor": {"rgb"},
                    **dict.fromkeys(("metallic", "roughness", "occlusion", "opacity"), {"r", "g", "b", "a"})}
        outputs = {"diffuseColor": "base_color_texture", "normal": "normal_texture",
                   "emissiveColor": "emissive_texture", "metallic": "metallic_texture",
                   "roughness": "roughness_texture", "occlusion": "occlusion_texture", "opacity": "opacity_texture"}

        def value(node, name, default):
            attr = node.GetInput(name)
            val = attr.Get(self.time) if attr else None
            return default if val is None else val

        def connection(node, name):
            attr = node.GetInput(name)
            return attr.GetConnectedSource() if attr else None

        def node_for(edge):
            return self.s.Shader(edge[0].GetPrim()) if edge else self.s.Shader()

        if not emission_only and value(shader, "useSpecularWorkflow", 0) != 0:
            return error("UsdPreviewSurface specular workflow is unsupported")
        samples, packed, scales = {}, {}, set()
        legacy = True
        for attr in shader.GetInputs():
            name = attr.GetBaseName()
            if emission_only and name != "emissiveColor":
                continue
            if attr.GetAttr().ValueMightBeTimeVarying():
                return error(f"time-varying material input {name} is unsupported")
            if not attr.HasConnectedSource():
                continue
            edge = attr.GetConnectedSource()
            node = node_for(edge)
            channel = str(edge[1]) if edge else None
            if not node or node.GetIdAttr().Get() != "UsdUVTexture" or channel not in channels.get(name, ()):
                return error(f"unsupported UsdPreviewSurface connection for {name}")
            if any(a.GetAttr().ValueMightBeTimeVarying() for a in node.GetInputs()):
                return error(f"time-varying texture controls for {name}")
            fp = value(node, "file", None)
            if fp is not None and not hasattr(fp, "resolvedPath"):
                return error(f"invalid texture asset for {name}")
            path = fp.resolvedPath if fp else None
            if fp and fp.path and (not path or not Path(path).is_file()):
                return error(f"missing resolved texture for {name}")
            fallback = None if path else tuple(value(node, "fallback", (0., 0., 0., 1.)))
            default_space = "sRGB" if name in ("diffuseColor", "emissiveColor") else "raw"
            space = value(node, "sourceColorSpace", default_space)
            if space not in ("auto", "raw", "sRGB"):
                return error(f"unsupported texture color space for {name}")
            if any(value(node, wrap, None) != "repeat" for wrap in ("wrapS", "wrapT")):
                return error(f"{name} requires explicit repeat wrapping")
            scale, bias = tuple(value(node, "scale", (1.,)*4)), tuple(value(node, "bias", (0.,)*4))
            if (not np.isfinite([scale, bias]).all() or (fallback is not None and not np.isfinite(fallback).all())
                    or any(connection(node, k) for k in ("file", "scale", "bias", "fallback", "wrapS", "wrapT", "sourceColorSpace"))):
                return error(f"unsupported texture controls for {name}")
            uv_edge = connection(node, "st")
            uv = node_for(uv_edge)
            affine = np.eye(2, 3)
            if uv and uv.GetIdAttr().Get() == "UsdTransform2d" and str(uv_edge[1]) == "result":
                sx, sy = value(uv, "scale", (1., 1.))
                dx, dy = value(uv, "translation", (0., 0.))
                degrees = value(uv, "rotation", 0.)
                if (not np.isfinite((sx, sy, dx, dy, degrees)).all() or sx == 0 or sy == 0
                        or any(uv.GetInput(k) and uv.GetInput(k).HasConnectedSource()
                               for k in ("scale", "translation", "rotation"))
                        or any(a.GetAttr().ValueMightBeTimeVarying() for a in uv.GetInputs())):
                    return error(f"unsupported UV transform for {name}")
                affine = _uv_affine(sx, sy, dx, dy, degrees)
                legacy &= degrees == 0 and sx == sy and sx > 0 and dx == dy == 0
                uv_edge = connection(uv, "in")
                uv = node_for(uv_edge)
            if (not has_texcoords or not uv or uv.GetIdAttr().Get() != "UsdPrimvarReader_float2"
                    or str(uv_edge[1]) != "result" or not self.reads_st(uv)):
                return error(f"{name} must use the mesh st primvar")
            expected = ((2.,)*4, (-1.,)*4) if name == "normal" else ((1.,)*4, (0.,)*4)
            old_channels = {"metallic": {"b", "r"}, "roughness": {"g", "r"}, "occlusion": {"r"}}
            legacy &= (fallback is None and name != "opacity" and (scale, bias) == expected
                       and space in ("auto", default_space) and channel in old_channels.get(name, {"rgb"}))
            sample = TextureSample(outputs[name], channel, tuple(affine.ravel()), scale, bias,
                                   space == "sRGB" or space == "auto" and default_space == "sRGB", fallback)
            samples[name] = (os.path.relpath(path, self.f.path.parent) if path else None, sample)
            scales.add(affine[0, 0])
            if name in ("metallic", "roughness") and channel != "r":
                packed[name] = path
        zero_packed = False
        if len(packed) == 1:
            unused = "roughness" if "metallic" in packed else "metallic"
            zero_packed = (not connection(shader, unused)
                           and value(shader, unused, .5 if unused == "roughness" else 0.) == 0.)
        legacy &= (len(scales) <= 1 and (not packed or zero_packed
                                        or len(packed) == 2 and len(set(packed.values())) == 1))
        if legacy:
            self.has_zero_packed_scalar |= zero_packed
            return next(iter(scales), 1.), zero_packed, None
        self.has_extended_textures = True
        return 1., False, samples

    def extended_texture_material(self, shader, material, samples, texcoords):
        from .._texture_sampling import common_uv_chart

        coords, mappings = common_uv_chart(texcoords, [sample.uv for _, sample in samples.values()])
        textures = {sample.field: path for path, sample in samples.values()}
        stored = tuple(replace(sample, uv=uv) for (_, sample), uv in zip(samples.values(), mappings, strict=True))

        def scalar(name, default):
            attr = shader.GetInput(name)
            raw = attr.Get(self.time) if attr else None
            return float(raw) if raw is not None else default

        rgba = material.base_color
        if "diffuseColor" in samples:
            rgba = (1., 1., 1., rgba[3])  # color controls are in the sample
        if "opacity" in samples:
            rgba = (*rgba[:3], 1.)
        material = replace(material, **textures, texture_samples=stored, metallic_roughness_texture=None,
                           base_color=rgba,
                           metallic=1. if "metallic" in samples else scalar("metallic", 0.),
                           roughness=1. if "roughness" in samples else scalar("roughness", .5),
                           emissive=(1.,)*3 if "emissiveColor" in samples else material.emissive,
                           alpha_mode=("mask" if material.alpha_mode == "mask" else "blend")
                           if "opacity" in samples else material.alpha_mode)
        return material, coords

    def material(self, prim, *, bound=None, zero_packed_scalar=False, extended_textures=False):
        g, s = self.g, self.s
        colors = g.PrimvarsAPI(prim).FindPrimvarWithInheritance("displayColor")
        display = colors.ComputeFlattened() if colors else None
        fallback = vec(display[0]) if display is not None and len(display) else None
        opacity = g.PrimvarsAPI(prim).FindPrimvarWithInheritance("displayOpacity")
        alphas = opacity.ComputeFlattened() if opacity else None
        alpha = float(alphas[0]) if alphas is not None and len(alphas) else 1.
        if display is not None and len(display) > 1 and not np.allclose(display, display[0]):
            self.loss(prim, "usd_display_color", "varying displayColor reduced to first value", action="approximated")
        mat = bound if bound is not None else s.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        shader = mat.ComputeSurfaceSource()[0] if mat else None
        # Mesh callers passing an explicit binding already selected a source.
        if bound is None and mat:
            preferred, _ = self.preferred_mdl(mat, None)
            if preferred is not None:
                return preferred
        if not shader or shader.GetIdAttr().Get() != "UsdPreviewSurface":
            if mat and (mat.GetSurfaceOutput("mdl") or (shader and shader.GetImplementationSource() == "sourceAsset")):
                self.f.loss("USD_MDL_UNSUPPORTED", "mdl_material", "MDL surface is not portable; using displayColor when available",
                            _loc(mat.GetPrim()), "Bake MDL to UsdPreviewSurface textures or author displayColor.")
            elif mat:
                self.loss(mat.GetPrim(), "usd_shader", "unsupported surface shader; using displayColor when available")
            return PBRMaterial(base_color=(*fallback, alpha), alpha_mode="blend" if alpha < 1 else "opaque",
                               source=self.f.source(_loc(prim))) if fallback else None

        def value(attr, default):
            i = shader.GetInput(attr)
            if i:
                v = i.Get()
                if v is not None:
                    return v
            return default

        def texture(attr):
            return self.preview_texture(shader, attr, extended_textures)

        base, _, rgb_scale = texture("diffuseColor")
        rough, rough_out, rough_scale = texture("roughness")
        metal, metal_out, metal_scale = texture("metallic")
        normal, _, _ = texture("normal")
        occlusion, _, _ = texture("occlusion")
        radiance, emission = self.preview_emission(shader, extended_textures)
        opacity_path, _, opacity_scale = texture("opacity")
        threshold = float(value("opacityThreshold", 0.))
        alpha = float(opacity_scale[3]) if opacity_path and opacity_scale is not None else float(value("opacity", 1.))
        rgba = (*vec(rgb_scale[:3] if rgb_scale is not None else value("diffuseColor", (1.,)*3)), alpha)
        packed = metal if metal and metal == rough and (rough_out, metal_out) == ("g", "b") else None
        if zero_packed_scalar:
            packed = metal or rough
        return PBRMaterial(name=_name(mat.GetPrim()), base_color=rgba, base_color_texture=base,
                           metallic=float(metal_scale[2] if metal_scale is not None and metal_out == "b" else value("metallic", 1. if metal else 0.)),
                           roughness=float(rough_scale[1] if rough_scale is not None and rough_out == "g" else value("roughness", 1.)),
                           metallic_roughness_texture=packed, normal_texture=normal, occlusion_texture=occlusion,
                           emissive=radiance,
                           emissive_texture=emission, alpha_mode="mask" if threshold else ("blend" if alpha < 1 or opacity_path else "opaque"),
                           alpha_cutoff=threshold or .5, metallic_texture=metal if not packed else None,
                           roughness_texture=rough if not packed else None, opacity_texture=opacity_path,
                           source=self.f.source(_loc(mat.GetPrim())))

    def preferred_mdl(self, mat, texcoords):
        """Choose a surface per binding; bake each visual's own corner stream."""
        shader = mat.ComputeSurfaceSource()[0]
        if not mat.GetSurfaceOutput("mdl") and not (shader and shader.GetImplementationSource() == "sourceAsset"):
            return None, texcoords
        has_uv = texcoords is not None and len(texcoords) > 0
        key = mat.GetPath(), has_uv
        if key not in self.mdl_materials:
            mdl = mat.ComputeSurfaceSource("mdl")[0] or shader
            asset = mdl.GetSourceAsset("mdl") if mdl else None
            module = Path(asset.path).name if asset else ""
            if module not in ("OmniPBR.mdl", "OmniGlass.mdl"):
                return None, texcoords
            kind = module.removesuffix(".mdl")
            if mdl.GetSourceAssetSubIdentifier("mdl") not in (kind, "", None):
                return None, texcoords
            preview = shader if shader and shader.GetIdAttr().Get() == "UsdPreviewSurface" else None
            read = self.omniglass if kind == "OmniGlass" else self.omnipbr
            material, transform = read(mat, mdl, preview, has_uv)
            self.mdl_materials[key] = material, transform
            if preview:
                sync = mat.GetPrim().GetAttribute("pbr_needs_sync").Get()
                source = kind if material else "UsdPreviewSurface"
                self.f.add("info", f"USD_{kind.upper()}_SOURCE", f"selected {source}; pbr_needs_sync={sync}",
                           _loc(mat.GetPrim()), "The sync flag is informational only.")
        material, transform = self.mdl_materials[key]
        if transform is None:
            return material, texcoords
        sx, sy, dx, dy, degrees = transform
        if sx == sy and sx > 0 and dx == dy == degrees == 0:
            return material, np.multiply(texcoords, sx, dtype=np.float64)
        # Just like Preview, rotate the samplers, not the tangent basis.
        from .._texture_sampling import common_uv_chart

        coords, (uv,) = common_uv_chart(texcoords, [_uv_affine(*transform, omnipbr=True)])
        samples = tuple(replace(sample, uv=uv) for sample in material.texture_samples)
        return replace(material, texture_samples=samples), coords

    def preview_fallback(self, preview, missing):
        for attr in preview.GetInputs():
            name = attr.GetBaseName()
            edge = attr.GetConnectedSource()
            if name in missing and (edge or attr.Get(self.time) is not None):
                return missing[name]
            if not edge:
                continue
            texture = self.s.Shader(edge[0].GetPrim())
            if not texture or texture.GetIdAttr().Get() != "UsdUVTexture":
                continue
            st = texture.GetInput("st")
            uv = st.GetConnectedSource() if st else None
            if uv and uv[0].GetPrim().GetAttribute("info:id").Get() == "UsdTransform2d":
                source = uv[0].GetInput("in")
                uv = source.GetConnectedSource() if source else None
            if uv and not self.reads_st(uv[0]):
                return f"Preview {name} does not use the mesh st primvar"
        return None

    def preview_texture(self, shader, attr, extended_textures=False):
        i = shader.GetInput(attr)
        source = i.GetConnectedSource() if i else None
        if not source:
            return None, None, None
        connectable, output, _ = source
        node = self.s.Shader(connectable.GetPrim())
        if not node or node.GetIdAttr().Get() != "UsdUVTexture":
            self.loss(shader.GetPrim(), "usd_texture", f"{attr} is not connected to a UsdUVTexture")
            return None, None, None
        file_input = node.GetInput("file")
        asset = file_input.Get() if file_input else None
        if not asset or not asset.resolvedPath or not Path(asset.resolvedPath).is_file():
            if extended_textures and (not asset or not asset.path):
                return None, None, None  # the extended sample carries the authored fallback
            self.f.loss("TEXTURE_NOT_FOUND", "texture", f"{attr} texture has no accessible local file; using scalar/color input",
                        _loc(node.GetPrim()), "Resolve external paths and unpack packaged textures when importing USDZ.")
            return None, None, None
        scale_input = node.GetInput("scale")
        scale = scale_input.Get() if scale_input else None
        return os.path.relpath(asset.resolvedPath, self.f.path.parent), str(output), scale

    def preview_emission(self, shader, extended_textures=False):
        texture, _, scale = self.preview_texture(shader, "emissiveColor", extended_textures)
        channel = shader.GetInput("emissiveColor")
        color = channel.Get() if channel else None
        if scale is not None:
            color = scale[:3]
        if color is None:
            color = (1.,)*3 if texture else (0.,)*3
        return vec(color), texture

    @staticmethod
    def mdl_transform(shader, value, mapped, has_uv):
        # Both shaders use scale*rotate about the origin, then translation:
        # SimReady OmniGlass_Opacity.mdl:133-152,373-379 and OmniPBR_ClearCoat.mdl:51-79.
        if not mapped:
            return None, False
        sx, sy = value("texture_scale", (1., 1.))
        dx, dy = value("texture_translate", (0., 0.))
        transform = sx, sy, dx, dy, value("texture_rotate", 0.)
        identity = transform == (1., 1., 0., 0., 0.)
        controls = (shader.GetInput(k) for k in ("texture_scale", "texture_translate", "texture_rotate"))
        if (not np.isfinite(transform).all() or sx == 0. or sy == 0. or not has_uv and not identity
                or any(a and (a.HasConnectedSource() or a.GetAttr().ValueMightBeTimeVarying()) for a in controls)):
            return None, True
        return None if identity else transform, False

    @staticmethod
    def extended_transform(transform):
        if transform is None:
            return False
        sx, sy, dx, dy, degrees = transform
        return not (sx == sy and sx > 0 and dx == dy == degrees == 0)

    def omniglass(self, mat, shader, preview, has_uv):
        """Read the authored OmniGlass interface, without executing MDL."""
        def value(key, default=None):
            attr = shader.GetInput(key)
            raw = attr.Get() if attr else None
            return default if raw is None else raw

        missing = []

        def texture(key):
            asset = value(key)
            if not asset or not asset.path:
                return None
            path = asset.resolvedPath
            if path not in self.glass_textures:
                from PIL import Image
                try:
                    with Image.open(path) as image:
                        image.load()
                    self.glass_textures[path] = os.path.relpath(path, self.f.path.parent)
                except (OSError, ValueError):
                    self.glass_textures[path] = None
            if not self.glass_textures[path]:
                missing.append(f"unreadable OmniGlass {key}")
            return self.glass_textures[path]

        color = value("glass_color", (1.,)*3)
        base = texture("glass_color_texture")
        normal = texture("normal_map_texture")
        strength = float(value("normal_map_strength", 1.))
        orm = value("enable_ORM_texture", False)
        influence = value("reflection_roughness_texture_influence" if orm else "roughness_texture_influence", 1.)
        rough = texture("ORM_texture" if orm else "roughness_texture") if influence >= .5 else None
        roughness = 1. if rough else float(value("frosting_roughness", 0.))
        # OmniGlass_Opacity.mdl:384-397: zero threshold is fractional
        # coverage, not a binary mask. A texture replaces the scalar.
        threshold = float(value("opacity_threshold", 0.))
        cutout = value("enable_opacity", False) and threshold >= 0.
        opacity = texture("cutout_opacity_texture") if cutout else None
        alpha = float(value("cutout_opacity", 1.)) if cutout and not opacity else 1.
        mask = cutout and threshold > 0.
        transform, invalid = self.mdl_transform(shader, value, any((base, normal, rough, opacity)), has_uv)
        reason = self.preview_fallback(preview, {}) if preview else None
        if missing or invalid or reason:
            reason = reason or (missing[0] if missing else "unsupported OmniGlass UV transform or missing mesh st primvar")
            if preview:
                self.loss(mat.GetPrim(), "omniglass_preview_fallback", reason + "; using UsdPreviewSurface", action="approximated")
            return None, None

        prim = shader.GetPrim()
        self.loss(prim, "omniglass_transmission", "mapped MDL transmission to portable dielectric glass", action="approximated")
        if value("depth") is not None:
            self.loss(prim, "omniglass_absorption", "volume absorption depth is not geometric thickness", action="approximated")
        if value("thin_walled", False):
            self.loss(prim, "omniglass_thin_walled", "thin-walled transport not represented", action="approximated")
        if normal and (value("flip_tangent_u", False) or value("flip_tangent_v", False)):
            self.loss(prim, "omniglass_inputs", "unmapped tangent flips", action="approximated")
        if 0. < influence < 1.:
            self.loss(prim, "omniglass_inputs", "thresholded roughness texture influence", action="approximated")
        samples = ()
        if self.extended_transform(transform) or orm and rough or opacity or normal and strength != 1.:
            samples = tuple(sample for path, sample in (
                (base, TextureSample("base_color_texture", "rgb", srgb=True)),
                (normal, TextureSample("normal_texture", "rgb", scale=(2*strength, 2*strength, 2., 2.),
                                       bias=(-strength, -strength, -1., -1.))),
                (rough, TextureSample("roughness_texture", "g" if orm else "r")),
                (opacity, TextureSample("opacity_texture", "a")),
            ) if path)
        return PBRMaterial(name=_name(mat.GetPrim()), base_color=(*vec(color), alpha), base_color_texture=base,
                           transmission=1., ior=float(value("glass_ior", 1.491)), roughness=roughness,
                           normal_texture=normal, roughness_texture=rough, opacity_texture=opacity,
                           alpha_mode="mask" if mask else "blend", alpha_cutoff=threshold if mask else .5,
                           texture_samples=samples, source=self.f.source(_loc(prim))), transform

    def omnipbr(self, mat, shader, preview, has_uv):
        """Read OmniPBR's data interface, never load or execute the MDL module."""
        loc = _loc(shader.GetPrim())
        missing = {}
        inaccessible = []
        approximated = []

        def value(key, default=None):
            attr = shader.GetInput(key)
            raw = attr.Get() if attr else None
            return default if raw is None else raw

        def texture(key, *channels):
            asset = value(key)
            if not asset or not asset.path:
                return None
            if not asset.resolvedPath or not Path(asset.resolvedPath).is_file():
                message = f"OmniPBR {key} has no accessible local file"
                missing.update(dict.fromkeys(channels, message))
                inaccessible.append(message)
                return None
            return os.path.relpath(asset.resolvedPath, self.f.path.parent)

        base = texture("diffuse_texture", "diffuseColor")
        if not base and value("diffuse_color_constant") is None:
            missing.setdefault("diffuseColor", "OmniPBR lacks diffuse_texture and diffuse_color_constant")
        tint = value("diffuse_tint", (1., 1., 1.))
        color = np.asarray((1., 1., 1.) if base else value("diffuse_color_constant", (.2, .2, .2))) * tint
        color *= float(value("albedo_brightness", 1.))
        for name in ("albedo_add", "albedo_desaturation"):
            if value(name, 0.) != 0.:
                approximated.append(name)
        normal = texture("normalmap_texture", "normal")
        if not normal:
            missing.setdefault("normal", "OmniPBR lacks a normal map")

        def use_texture(key):
            influence = value(key + "_texture_influence")
            if influence is not None and 0. < influence < 1.:
                approximated.append(key + "_texture_influence")
            return influence is None or influence >= .5

        use_metal = use_texture("metallic")
        use_rough = use_texture("reflection_roughness")
        use_ao = value("ao_to_diffuse", 0.) > 0.
        channels = [name for name, use in (("metallic", use_metal), ("roughness", use_rough),
                                          ("occlusion", use_ao)) if use]
        orm = texture("ORM_texture", *channels) if channels and value("enable_ORM_texture", False) else None
        # SimReady also authors a shared RGB map on the two legacy slots.
        # Recognize it before disabling either channel by influence.
        if not orm and channels:
            asset = value("metallic_texture")
            if (asset and asset == value("reflectionroughness_texture")
                    and Path(asset.path).stem.lower().endswith(("_orm", "_orm_1"))):
                orm = texture("metallic_texture", *channels)

        def scalar(channel, key, path, default):
            constant = value(key + "_constant")
            influence = value(key + "_texture_influence")
            if not path and constant is None and channel in channels:
                missing.setdefault(channel, f"OmniPBR lacks a {channel} texture or constant")
            # An absent influence keeps the legacy texture factor convention.
            if path and influence is not None:
                return 1.
            return float(constant if constant is not None else 1. if path else default)

        metal = (orm or texture("metallic_texture", "metallic")) if use_metal else None
        rough = (orm or texture("reflectionroughness_texture", "roughness")) if use_rough else None
        metallic = scalar("metallic", "metallic", metal, 0.)
        roughness = scalar("roughness", "reflection_roughness", rough, .5)
        occlusion = (orm or texture("ao_texture", "occlusion")) if use_ao else None
        if use_ao and not occlusion:
            missing.setdefault("occlusion", "OmniPBR lacks an enabled AO map")

        # Preview carries calibrated HDR emission, even on SimReady lights
        # with no MDL switch. Keep it intact for renderer-side tone mapping.
        emission = value("enable_emission")
        radiance, emissive, emission_sample = (0.,)*3, None, None
        if preview and emission is not False:
            # A fileless UsdUVTexture can carry a Preview fallback sample.
            # Keep that graph rather than losing its scale, bias or fallback.
            radiance, emissive = self.preview_emission(preview, extended_textures=True)
            channel = preview.GetInput("emissiveColor")
            if channel and channel.HasConnectedSource() and not emissive:
                usage = self.texture_usage(preview, has_uv, approximated.append, emission_only=True)
                if usage and usage[2]:
                    _, emission_sample = usage[2]["emissiveColor"]
                    radiance = (1.,)*3
        mdl_emission = emission and not (emissive or any(radiance))
        if mdl_emission:
            strength = float(value("emissive_intensity", 1.))
            radiance = vec(np.asarray(value("emissive_color", (1., 1., 1.))) * strength)
            key = "emissive_color_texture" if value("emissive_color_texture") else "emissive_texture"
            emissive = texture(key, "emissiveColor")
        opacity = bool(value("enable_opacity", False))
        alpha = float(value("opacity_constant", 1.)) if opacity else 1.
        transparent = texture("opacity_texture", "opacity") if opacity else None
        if not opacity and value("opacity_texture"):
            missing["opacity"] = "OmniPBR opacity texture is not enabled"

        reason = self.preview_fallback(preview, missing) if preview else None
        mapped = any((base, normal, metal, rough, occlusion, transparent, emissive))
        transform, invalid = self.mdl_transform(shader, value, mapped, has_uv)
        if invalid:
            reason = reason or "unsupported OmniPBR UV transform or missing mesh st primvar"
            approximated.append("UV transform")
        if preview and reason:
            self.loss(mat.GetPrim(), "omnipbr_preview_fallback", reason + "; using UsdPreviewSurface", action="approximated")
            return None, None
        for message in dict.fromkeys(inaccessible):
            self.f.loss("TEXTURE_NOT_FOUND", "texture", message, loc,
                        "Supply the referenced texture beside the composed USD layers.")
        if mdl_emission:
            self.loss(shader.GetPrim(), "omnipbr_emission_strength", "MDL emission intensity used as an HDR factor",
                      action="approximated")
        if normal and (value("bump_factor", 1.) != 1. or value("flip_tangent_u", False) or value("flip_tangent_v", False)):
            approximated.append("normal strength or tangent flips")
        if approximated:
            self.loss(shader.GetPrim(), "omnipbr_inputs", "unmapped OmniPBR " + ", ".join(approximated), action="approximated")
        extended = self.extended_transform(transform)
        packed = orm if metal and rough and not extended and not emission_sample else None
        if packed:
            metal = rough = None
        samples = ()
        if extended or emission_sample or orm and (metal or rough):
            # A single selected ORM channel is not a red-channel scalar map.
            # The existing sample baker consumes all active maps as one set.
            samples = tuple(sample for path, sample in (
                (base, TextureSample("base_color_texture", "rgb", srgb=True)),
                (normal, TextureSample("normal_texture", "rgb", scale=(2.,)*4, bias=(-1.,)*4)),
                (metal, TextureSample("metallic_texture", "b" if orm else "r")),
                (rough, TextureSample("roughness_texture", "g" if orm else "r")),
                (occlusion, TextureSample("occlusion_texture", "r")),
                (emissive or emission_sample, emission_sample or TextureSample("emissive_texture", "rgb", srgb=True)),
                (transparent, TextureSample("opacity_texture", "r")),
            ) if path)
        return PBRMaterial(name=_name(mat.GetPrim()), base_color=(*vec(np.clip(color, 0., 1.)), alpha),
                           base_color_texture=base, metallic=metallic, roughness=roughness,
                           metallic_roughness_texture=packed, occlusion_texture=occlusion, normal_texture=normal,
                           metallic_texture=metal, roughness_texture=rough, texture_samples=samples,
                           emissive=radiance,
                           emissive_texture=emissive,
                           alpha_mode="blend" if alpha < 1. or transparent else "opaque", opacity_texture=transparent,
                           source=self.f.source(loc)), transform

    def endpoint(self, prim, rel):
        paths = rel.GetForwardedTargets()
        if not paths and not rel.GetTargets():
            return self.world, self.world
        if len(paths) == 1:
            target, = paths
            owner = _rigid_owner(self.p, self.stage.GetPrimAtPath(target)) or target
            if owner in self.link_names:
                return owner, target
        self.f.add("error", "UNKNOWN_REFERENCE", f"invalid body target(s) {list(map(str, paths))}", _loc(prim),
                   "Point the joint relationship to one existing rigid-link prim or one of its descendants.")
        return None, None

    def anchor(self, api, endpoint, target, index):
        pos = (api.GetLocalPos0Attr() if index == 0 else api.GetLocalPos1Attr()).Get()
        quat = (api.GetLocalRot0Attr() if index == 0 else api.GetLocalRot1Attr()).Get()
        q = _unit(_gfquat(quat))
        if endpoint != target:
            # The input anchor is expressed in the relationship target's
            # frame, not the ancestor body. Convert translation/scale and
            # orientation into the portable rigid (metre) frame of the owner.
            affine = np.linalg.solve(self.frames[endpoint], self.affine(self.stage.GetPrimAtPath(target)))
            return self.pose(affine @ _matrix(Pose(vec(pos), q)))
        if endpoint == self.world:
            q = self.pose(self.to_si @ _matrix(Pose(quat=q))).quat
        return Pose(vec(self.local_linear(endpoint) @ pos), q)

    def joints(self):
        p = self.p
        joints, drives, loops = [], [], []
        excludes, incoming = set(), set()
        names, existing = set(), {}
        self.implicit_free = set()
        for prim in self.prims:
            if not prim.IsA(p.Joint):
                continue
            api = p.Joint(prim)
            if not api.GetJointEnabledAttr().Get():
                self.loss(prim, "usd_disabled_joint", "disabled joint omitted")
                continue
            a, target_a = self.endpoint(prim, api.GetBody0Rel())
            b, target_b = self.endpoint(prim, api.GetBody1Rel())
            if a is None or b is None:
                continue
            if a == b:
                self.f.add("error", "TREE_ROOT_INVALID", "joint has the same body on both ends", _loc(prim),
                           "Use distinct body relationships or remove the redundant joint.")
                continue
            pa, pb = self.anchor(api, a, target_a, 0), self.anchor(api, b, target_b, 1)
            reversed_ = b == self.world and not api.GetExcludeFromArticulationAttr().Get()
            if reversed_:
                a, b, pa, pb = b, a, pb, pa
            parent, child = self.link_names[a], self.link_names[b]
            name = name_for(_name(prim), names)
            if self.joint_collision and not api.GetCollisionEnabledAttr().Get():
                excludes.add(tuple(sorted((parent, child))))
            cls, kind = next(((cls, kind) for cls, kind in ((p.FixedJoint, "fixed"), (p.RevoluteJoint, "revolute"),
                              (p.PrismaticJoint, "prismatic"), (p.SphericalJoint, "spherical"))
                              if prim.IsA(cls)), (None, "floating"))
            excluded = bool(api.GetExcludeFromArticulationAttr().Get())
            if excluded and kind in ("fixed", "spherical"):
                loops.append(LoopClosure(name, parent, child, pa, pb, "weld" if kind == "fixed" else "point",
                                             self.f.source(_loc(prim))))
                continue
            if cls is None and (str(prim.GetTypeName()) != "PhysicsJoint" or any(str(label).startswith(("PhysicsLimitAPI:", "PhysicsDriveAPI:")) for label in prim.GetAppliedSchemas())):
                self.loss(prim, "usd_joint", f"unsupported joint {prim.GetTypeName()!s}; approximated as unconstrained motion", action="approximated")
            if child in incoming or _cycle(existing, parent, child):
                if kind in ("fixed", "spherical"):
                    loops.append(LoopClosure(name, parent, child, pa, pb, "weld" if kind == "fixed" else "point",
                                             self.f.source(_loc(prim))))
                else:
                    self.loss(prim, "usd_joint_loop", "non-tree joint cannot be expressed as a rigid IR loop")
                continue
            origin = self.pose(np.linalg.solve(self.frames[a], self.frames[b]))
            axis, limits, ref, damping = (0., 0., 1.), None, 0., 0.
            k = prim.GetAttribute("mjc:stiffness").Get()
            stiffness, springref = float(k or 0.), read_springref(prim, self.stage.GetPrimAtPath(b))
            if reversed_:
                springref = -springref
            if (stiffness or springref) and kind not in SCALAR_JOINT_TYPES:
                self.loss(prim, "joint_spring", "multi-DoF joint spring is native-only")
                stiffness = springref = 0.
            if kind in ("prismatic", "revolute", "spherical"):
                typed = cls(prim)
                coordinate = np.eye(3)["XYZ".index(str(typed.GetAxisAttr().Get()))]
                axis = vec(rotation(pb.quat) @ coordinate)
                deviation = compose_pose(inverse(pa), compose_pose(origin, pb))
                if kind == "prismatic":
                    ref = float(np.dot(deviation.position, coordinate))
                elif kind == "revolute":
                    ref = 2 * atan2(float(np.dot(deviation.quat[1:], coordinate)), deviation.quat[0])
                    ref = (ref + pi) % (2*pi) - pi
                units = self.m if kind == "prismatic" else pi / 180
                if kind in ("prismatic", "revolute"):
                    lo, hi = float(typed.GetLowerLimitAttr().Get()), float(typed.GetUpperLimitAttr().Get())
                    if reversed_:
                        lo, hi = -hi, -lo
                    if lo > hi:
                        # Unlike a generic LimitAPI axis, a typed scalar USD
                        # joint does not use an inverted pair to opt out.
                        self.f.add("error", "USD_SCALAR_LIMITS_INVERTED",
                                   f"inverted {kind} limits: lower {lo} exceeds upper {hi}", _loc(prim),
                                   "Correct the limits or author -inf and inf for an unlimited joint.")
                        self.f.check()
                    elif lo != -float("inf") or hi != float("inf"):
                        limits = JointLimits(lo*units, hi*units)
                    if kind == "revolute" and limits is None:
                        kind = "continuous"
                    drive = self.drive(prim, name, kind == "prismatic", units, reversed_)
                    if drive and prim.GetCustomDataByKey("unienvSimPassiveSpring") is True:
                        # A standard force drive is passive only when marked as
                        # such; don't reinterpret a user-commanded position servo.
                        if drive.effort_limit is not None or (not drive.kp and drive.effort_bias):
                            self.loss(prim, "joint_spring", "a capped or biased zero-stiffness force drive is not an uncapped passive spring")
                        else:
                            damping = drive.kd
                            if k is None and prim.GetAttribute("mjc:springref").Get() is None and drive.kp:
                                stiffness, springref = drive.kp, drive.effort_bias / drive.kp
                    elif drive and prim.GetCustomDataByKey("unienvSimPassiveDamping") is True:
                        damping = drive.kd
                    elif drive:
                        drives.append(drive)
                elif any(attr.HasAuthoredValueOpinion() and attr.Get() >= 0 for attr in
                         (typed.GetConeAngle0LimitAttr(), typed.GetConeAngle1LimitAttr())):
                    self.loss(prim, "usd_spherical_limits", "spherical cone angles are not representable as a scalar joint range")
            if self.articulation and parent != self.link_names[self.world]:
                # The solver uses the two anchors. Link Xforms describe only
                # the current coordinates, not the constraint's zero pose.
                from ...state.kinematics import joint_motion_pose

                if kind in {"fixed", "prismatic", "revolute", "continuous", "spherical"}:
                    zero = compose_pose(pa, inverse(pb))
                    joint = Joint(name, kind, parent, child, zero, axis, pivot=pb.position)
                    origin = compose_pose(zero, joint_motion_pose(joint, ref)) if kind != "spherical" else zero
            routed = bool(prim.GetAttribute("mjc:actuatorgravcomp").Get())
            force = prim.GetCustomDataByKey("unienvSimActuatorForceRange") if routed else None
            if force is not None:
                lo, hi = vec(force)
                if reversed_:
                    lo, hi = -hi, -lo
                signed = (lo, hi) if lo != -hi else None
                limits = replace(limits or JointLimits(-float("inf"), float("inf")), effort=max(abs(lo), abs(hi)), effort_range=signed)
            friction = self.friction(prim, kind)
            armature = 0.
            if kind in SCALAR_JOINT_TYPES and (raw := physx_armature(prim, kind)):
                self.has_armature = True
                if not isfinite(raw) or raw < 0.:
                    self.loss(prim, 'joint_armature', 'PhysX armature must be finite and nonnegative')
                else:
                    armature = raw * self.kg * (1. if kind == 'prismatic' else self.m**2)
            joints.append(Joint(name, kind, parent, child, origin, axis, limits, damping=damping, friction=friction,
                                armature=armature, default_position=ref, pivot=pb.position,
                                source=self.f.source(_loc(prim)), actuator_gravity_compensation=routed,
                                stiffness=stiffness, springref=springref,
                                friction_hold=prim.GetCustomDataByKey("unienvSimFrictionHold") is True))
            incoming.add(child)
            existing[child] = parent
        scene_base = None
        by_name = {name: path for path, name in self.link_names.items()}
        for path, name in self.link_names.items():
            if path == self.world or name in incoming:
                continue
            prim = self.stage.GetPrimAtPath(path)
            parent_hint = prim.GetCustomDataByKey('unienvSimSceneParent')
            owner = by_name.get(parent_hint) if isinstance(parent_hint, str) else None
            if owner is None:
                owner = self.owner(path.GetParentPath())
            parent = self.link_names[owner]
            api = p.RigidBodyAPI(prim)
            floating = prim.HasAPI(p.RigidBodyAPI) and api.GetRigidBodyEnabledAttr().Get() and not api.GetKinematicEnabledAttr().Get()
            marked = floating and prim.GetCustomDataByKey('unienvSimSceneBase') is True
            joint_name = name_for(prim.GetCustomDataByKey('unienvSimSceneJoint') or f"__usd_{name}", names)
            joint = Joint(joint_name, "floating" if floating else "fixed", parent, name,
                          self.pose(np.linalg.solve(self.frames[owner], self.frames[path])), source=self.f.source(_loc(prim)))
            if marked:
                scene_base = joint_name
            elif floating and owner == self.world:
                self.implicit_free.add(joint)
            joints.append(joint)
        return joints, drives, loops, excludes, scene_base

    def friction(self, prim, kind):
        # This legacy PhysX coefficient depends on the joint's load; it is
        # not the constant generalized force/torque represented by the IR.
        legacy = prim.GetAttribute('physxJoint:jointFriction')
        if legacy and legacy.HasAuthoredValueOpinion() and legacy.Get():
            self.loss(prim, 'joint_friction', 'dimensionless PhysX jointFriction is not an absolute friction effort',
                      collision_exact=True)
        if kind not in SCALAR_JOINT_TYPES:
            return 0.
        angular = kind != 'prismatic'
        axis = 'angular' if angular else 'linear'
        efforts = [prim.GetAttribute(f'physxJointAxis:{axis}:{mode}FrictionEffort') for mode in ('static', 'dynamic')]
        if not any(attr and attr.HasAuthoredValueOpinion() for attr in efforts):
            return 0.
        values = [float(attr.Get() or 0.) if attr else 0. for attr in efforts]
        if values[0] != values[1] or not isfinite(values[0]) or values[0] < 0.:
            self.loss(prim, 'joint_friction', 'portable Coulomb friction requires equal, finite, nonnegative static and dynamic efforts',
                      collision_exact=True)
            return 0.
        return values[0] * self.kg * (self.m**2 if angular else self.m)

    def drive(self, prim, name, linear, units, reversed_):
        p = self.p
        drive = p.DriveAPI.Get(prim, "linear" if linear else "angular")
        if not drive:
            return None
        if drive.GetTypeAttr().Get() == "acceleration":
            self.loss(prim, "usd_drive", "acceleration drive needs effective dynamics and cannot be a physical force gain")
            return None
        effort_scale = self.kg * (self.m if linear else self.m**2)
        raw_kp, raw_kd = float(drive.GetStiffnessAttr().Get()), float(drive.GetDampingAttr().Get())
        force = float(drive.GetMaxForceAttr().Get()) * effort_scale
        bias = effort_scale * (raw_kp*float(drive.GetTargetPositionAttr().Get()) + raw_kd*float(drive.GetTargetVelocityAttr().Get()))
        actuator_name = prim.GetCustomDataByKey("unienvSimActuatorName") or name
        return Actuator(actuator_name, name, "position" if raw_kp else ("velocity" if raw_kd else "effort"),
                        raw_kp*effort_scale/units, raw_kd*effort_scale/units, force if isfinite(force) else None,
                        effort_bias=-bias if reversed_ else bias, source=self.f.source(_loc(prim)))

    def filter(self, excludes):
        p = self.p
        groups = {}
        members = defaultdict(list)
        exclusions = set()
        paths = {prim.GetPath(): prim for prim in self.prims if prim.IsA(p.CollisionGroup)}
        used_names = set()
        names = {path: name_for(_name(prim), used_names) for path, prim in paths.items()}
        for path, prim in paths.items():
            api = p.CollisionGroup(prim)
            name = names[path]
            groups[name] = ()  # Membership is per geom, not implicitly inherited by siblings.
            query = api.GetCollidersCollectionAPI().ComputeMembershipQuery()
            for geom in self.geom_owners:
                if query.IsPathIncluded(geom):
                    members[geom].append(name)
            if api.GetInvertFilteredGroupsAttr().Get() or api.GetMergeGroupNameAttr().Get():
                self.loss(prim, "usd_collision_group", "inverted or merged collision-group semantics were not applied",
                          collision_exact=False)
            else:
                for target in api.GetFilteredGroupsRel().GetTargets():
                    if target in names:
                        exclusions.add(tuple(sorted((name, names[target]))))
        singleton = {}

        def group(path):
            if path in singleton:
                return singleton[path]
            if path in self.link_names:
                name = name_for(f"usd:{self.link_names[path]}", used_names)
                groups[name] = (self.link_names[path],)
            else:
                geoms = [g for g in self.geom_owners if g.HasPrefix(path)]
                if not geoms:
                    return None
                name = name_for(f"usd:{path}", used_names)
                groups[name] = ()
                for geom in geoms:
                    members[geom].append(name)
            singleton[path] = name
            return name

        for prim in self.prims:
            if prim.HasAPI(p.FilteredPairsAPI):
                path = prim.GetPath()
                for target in p.FilteredPairsAPI(prim).GetFilteredPairsRel().GetTargets():
                    if path in self.link_names and target in self.link_names:
                        excludes.add(tuple(sorted((self.link_names[path], self.link_names[target]))))
                    else:
                        a, b = group(path), group(target)
                        if a and b:
                            exclusions.add(tuple(sorted((a, b))))
                        else:
                            self.loss(prim, "usd_filtered_pair", f"filtered pair targets no imported collider: {target}",
                                      collision_exact=False)
        return CollisionFilter(groups, tuple(sorted(exclusions)), tuple(sorted(excludes)), True), members


def _matrix(pose):
    matrix = np.eye(4)
    matrix[:3, :3] = rotation(pose.quat)
    matrix[:3, 3] = pose.position
    return matrix


def _cycle(existing, parent, child):
    while parent in existing:
        if parent == child:
            return True
        parent = existing[parent]
    return parent == child


def _first_quad_ear(points):
    """Batch the scalar ear clipper's first candidate (3, 0, 1).

    Other quads go through the original clipper, as do larger polygons.
    Use the same dominant plane and cross-product operations as that clipper.
    """
    normal = np.cross(points, np.roll(points, -1, axis=1)).sum(axis=1)
    drop = np.argmax(np.abs(normal), axis=1)
    dominant = normal[np.arange(len(points)), drop]
    axes = np.array([[1, 2], [0, 2], [0, 1]])[drop]
    poly = np.take_along_axis(points, axes[:, None, :], axis=2)
    sign = np.sign(dominant) * np.where(drop == 1, -1, 1)
    # Require extra clearance for the fast path; the scalar clipper decides
    # near its tolerance boundary, without batch arithmetic rounding effects.
    clearance = np.ptp(poly, axis=1).max(axis=1) ** 2 * 2e-14

    def cross(a, b, c):
        x, y = (poly[:, b] - poly[:, a]).T
        u, v = (poly[:, c] - poly[:, a]).T
        return sign * (x*v-y*u)

    corner = cross(3, 0, 1)
    sides = np.stack([cross(3, 0, 2), cross(0, 1, 2), cross(1, 3, 2)])
    # Non-finite arithmetic falls back too: Python min() and NumPy reductions
    # need not agree in the presence of NaNs.
    return ((dominant != 0) & np.isfinite(dominant) & np.isfinite(corner) & np.isfinite(sides).all(axis=0)
            & (corner > clearance) & (sides.min(axis=0) < -clearance))



def _collinear(points):
    """Prove a finite face has no surface; a signed-area cancellation is not proof."""
    if not np.isfinite(points).all():
        return False
    edges = points[1:] - points[0]
    direction = edges[np.argmax(np.abs(edges).max(axis=1))]
    return not np.any(np.cross(direction, edges))

def _collapsed_quad(points):
    """Keep the nonzero-area triangle of an OpenUSD fan with one zero-length edge.

    Use the original fan corner indices: coincident corners can carry distinct
    face-varying normals or UVs. Do not repair near-coincidences or bow ties.
    """
    same = np.all(points == np.roll(points, -1, axis=0), axis=1)
    if not np.isfinite(points).all():
        return None
    if same.sum() >= 2:
        return ()  # two or fewer distinct positions; both fan triangles vanish
    if same.sum() != 1:
        return None
    triangle = (0, 2, 3) if same[0] or same[1] else (0, 1, 2)
    a, b, c = points[list(triangle)]
    return triangle if np.any(np.cross(b - a, c - a) != 0.) else None


def _strictly_convex_fan_quad(points):
    """Check corner winding in the plane normal to the area vector, without flattening the mesh."""
    edges = np.roll(points, -1, axis=0) - points
    corners = np.cross(edges, np.roll(edges, -1, axis=0))
    normal = corners.sum(axis=0)
    eps = np.max(np.einsum("ij,ij->i", edges, edges)) * 1e-14 * np.linalg.norm(normal)
    # This proves a convex projection of the native fan even when the
    # largest-axis coordinate projection collapses one of its edges.
    return np.isfinite(points).all() and np.all(corners @ normal > eps)


def _fan_with_repeated_corner(points):
    """Keep the native fan only when exact duplicates are its sole degeneracy."""
    same = np.all(points == np.roll(points, -1, axis=0), axis=1)
    if same.sum() != 1 or not np.isfinite(points).all():
        return None
    corners = np.column_stack((np.zeros(len(points)-2, dtype=np.intp),
                                np.arange(1, len(points)-1), np.arange(2, len(points))))
    triangles = points[corners]
    normal = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    area = np.any(normal != 0., axis=1)
    if area.sum() != len(points)-3:
        return None
    collapsed = np.delete(points, (np.flatnonzero(same)[0] + 1) % len(points), axis=0)
    if len(np.unique(collapsed, axis=0)) != len(collapsed):
        return None
    # Accept only a strictly convex polygon in the fan's dominant plane.
    # All other vertices must lie strictly on the same side of each edge;
    # this excludes self-crossings and fans over a concave notch.
    total = normal.sum(axis=0)
    drop = int(np.argmax(np.abs(total)))
    if total[drop] == 0.:
        return None
    poly = np.delete(collapsed, drop, axis=1)
    sign = np.sign(total[drop]) * (-1 if drop == 1 else 1)
    extent = np.ptp(poly, axis=0).max()
    for i, a in enumerate(poly):
        b = poly[(i+1) % len(poly)]
        other = np.delete(poly, (i, (i+1) % len(poly)), axis=0) - a
        if np.any(sign * ((b[0]-a[0])*other[:, 1] - (b[1]-a[1])*other[:, 0]) <= extent**2 * 1e-14):
            return None
    return corners[area]


def _triangles(points):
    """Ear-clip a simple polygon in its dominant plane, retaining corner indices."""
    n = len(points)
    if n == 3:
        return [(0, 1, 2)]
    normal = np.cross(points, np.roll(points, -1, axis=0)).sum(axis=0)
    drop = int(np.argmax(np.abs(normal)))
    if normal[drop] == 0:
        return None
    poly = np.delete(points, drop, axis=1)
    sign = np.sign(normal[drop]) * (-1 if drop == 1 else 1)
    eps = (np.ptp(poly, axis=0).max() ** 2) * 1e-14

    def cross(a, b, c):
        x, y = poly[b] - poly[a]
        u, v = poly[c] - poly[a]
        return sign * (x*v-y*u)

    pending = list(range(n))
    faces = []
    while len(pending) > 3:
        for i, b in enumerate(pending):
            a, c = pending[i-1], pending[(i+1) % len(pending)]
            if cross(a, b, c) <= eps:
                continue
            if any(min(cross(a, b, x), cross(b, c, x), cross(c, a, x)) >= -eps
                   for x in pending if x not in (a, b, c)):
                continue
            faces.append((a, b, c))
            del pending[i]
            break
        else:
            return None
    faces.append(tuple(pending))
    return faces
