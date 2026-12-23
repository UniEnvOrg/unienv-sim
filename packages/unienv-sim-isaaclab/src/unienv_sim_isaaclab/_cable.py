"""Lower an open canonical centerline onto Newton's experimental CableObject."""
import numpy as np
import torch

from unienv_sim.state import fields as f

from ._deformables import material_parameters, refuse


def chain_order(world, spec):
    rest = world.rest_geometry(spec.name)
    graph = [[] for _ in rest.vertices]
    for a, b in rest.elements:
        graph[a].append(b)
        graph[b].append(a)
    tips = [i for i, neighbours in enumerate(graph) if len(neighbours) == 1]
    if len(tips) == 2 and all(1 <= len(neighbours) <= 2 for neighbours in graph):
        order = [tips[0]]
        while len(order) <= len(graph):
            choices = [i for i in graph[order[-1]] if len(order) == 1 or i != order[-2]]
            if not choices:
                if len(order) == len(graph) and len(order) >= 3 and not np.array_equal(
                        rest.vertices[order[0]], rest.vertices[order[-1]]):
                    return order
                break
            order.append(choices[0])
    refuse(world.backend_name, spec, "topology", "needs exactly one open, unbranched chain of at least three vertices")


def author_cable(world, spec, index):
    from isaaclab.assets import CableObjectCfg
    from isaaclab.sim import CableCfg, CableMaterialCfg, PreviewSurfaceCfg, UsdPhysicsCollisionCfg
    from isaaclab.utils.string import string_to_callable
    from pxr import Gf, Sdf, UsdGeom

    from ._upstream import cable_damping
    from ._visual_mirror import ENV0, REGEX

    suffix = f"/Deformable{index}"
    rest = world.rest_geometry(spec.name)
    order = chain_order(world, spec)
    pose = world._build_sample.values[spec.name]["pose"][0]
    spawn = CableCfg(positions=list(map(tuple, rest.vertices[order])),
                     physics_material=CableMaterialCfg(**material_parameters(world.backend_name, spec)),
                     visual_material=PreviewSurfaceCfg(diffuse_color=spec.color[:3], opacity=spec.color[3]),
                     collision_props=UsdPhysicsCollisionCfg(collision_enabled=True))
    spawn_fn = string_to_callable(spawn.func) if isinstance(spawn.func, str) else spawn.func
    spawn_fn(ENV0 + suffix, spawn, translation=tuple(pose[:3]), orientation=tuple(pose[[4, 5, 6, 3]]))
    # Newton's USD importer controls nonadjacent segments on the curve;
    # CableCfg.collision_props would also switch off collisions with rigid bodies.
    curve = world.native.stage.GetPrimAtPath(ENV0 + suffix + "/geometry/mesh")
    if not curve.CreateAttribute("newton:selfCollisionEnabled", Sdf.ValueTypeNames.Bool).Set(spec.self_collision):
        refuse(world.backend_name, spec, "self_collision", "could not set per-curve self-contact")
    if spec.material.damping and not cable_damping(world.native.stage, ENV0 + suffix + "/geometry/physics_material",
                                                    spec.material.damping):
        refuse(world.backend_name, spec, "material", "needs NewtonCurvesDeformableMaterialAPI cable damping")
    if world._cameras and world._cameras.configs:
        world._cameras.label_visual(spec.name, curve, "surface", "surface")
        # Newton's ray tracer returns genuine capsule shape IDs; Lab resolves
        # semantics from these shape-label paths on the USD stage.
        for i in range(len(order) - 1):
            capsule = UsdGeom.Xform.Define(world.native.stage, ENV0 + suffix + f"/geometry/mesh_edge_capsule_{i}")
            prim = capsule.GetPrim()
            # Lab's public USD import reads displayColor on the generated
            # shape-label prim (the tube's Preview Surface is on its sibling).
            pv = UsdGeom.PrimvarsAPI(prim).CreatePrimvar("displayColor", Sdf.ValueTypeNames.Color3fArray,
                                                       UsdGeom.Tokens.constant)
            pv.Set([Gf.Vec3f(*spec.color[:3])])
            world._cameras.label_visual(spec.name, prim, "surface", "surface")
    return CableObjectCfg(prim_path=REGEX + suffix, spawn=None)


def author_cable_attachments(world, spec, cfg):
    from pxr import Gf, UsdGeom

    from ._upstream import cable_attachment

    stage = world.native.stage
    path = world.numbered_path(cfg.prim_path, 0)
    curve = stage.GetPrimAtPath(path + "/geometry/mesh")
    rest = world.rest_geometry(spec.name)
    order = {vertex: native for native, vertex in enumerate(chain_order(world, spec))}
    cache = UsdGeom.XformCache()
    for i, attachment in enumerate(spec.attachments):
        link_path = world.numbered_path(world.sensor_paths(attachment.entity)[attachment.link], 0)
        link = stage.GetPrimAtPath(link_path)
        # Target a child Xform of the fixed link: the importer creates a
        # positional pin to world, not a cross-solver body attachment.
        target = UsdGeom.Xform.Define(stage, f"{link_path}/UniEnvCablePin{i}").GetPrim()
        curve_to_target = cache.GetLocalToWorldTransform(curve) * cache.GetLocalToWorldTransform(link).GetInverse()
        offsets = np.asarray([curve_to_target.Transform(Gf.Vec3d(*rest.vertices[j]))
                              for j in attachment.vertex_ids], dtype=np.float32)
        if not cable_attachment(stage, f"{path}/Attachment{i}", curve.GetPath(), target.GetPath(),
                                [order[j] for j in attachment.vertex_ids], offsets):
            refuse(world.backend_name, spec, "attachment", "could not author a native PhysicsAttachment cable pin")


class CableBinding:
    def __init__(self, world, spec, native):
        from isaaclab.utils.math import quat_apply_inverse
        from unienv_sim.assets import initial_deformable_state

        self.world, self.native = world, native
        order = chain_order(world, spec)
        self.order = world._ids_tensor(tuple(order))
        self.inverse = world._ids_tensor(tuple(np.argsort(order)))
        pinned = {i for pin in spec.attachments for i in pin.vertex_ids}
        self.inner_pins = world._ids_tensor(tuple(i for i, j in enumerate(order[1:-1], start=1) if j in pinned))
        rest = world.rest_geometry(spec.name)
        if native.num_segments != len(order) - 1 or native.num_instances != world.batch_size:
            refuse(world.backend_name, spec, "topology", "native cable count differs from canonical chain")
        expected = initial_deformable_state(spec, rest, world._build_sample.values[spec.name]["pose"][:1])
        p = world._array(expected[f.VERTEX_POS])[:, self.order] + world._origins[:1, None]
        actor = native.data.default_segment_pose_w.torch[:1]
        q = actor[..., 3:]
        center_offset = (p[:, :-1] + p[:, 1:]) * .5 - actor[..., :3]
        self.anchor = quat_apply_inverse(q, center_offset)
        self.half = quat_apply_inverse(q, (p[:, 1:] - p[:, :-1]) * .5)
        rest_axis = torch.nn.functional.normalize(self.half, dim=-1)
        if (not torch.isfinite(actor).all() or not rest_axis[..., :2].abs().le(1.e-5).all()
                or not torch.all(rest_axis[..., 2] > .9999)):
            refuse(world.backend_name, spec, "topology", "native segment frames do not follow the authored chain")
        self.rest_q = q.clone()

    def read(self, rows):
        from isaaclab.utils.math import quat_apply

        pose = self.native.data.segment_pose_w.torch[rows]
        velocity = self.native.data.segment_velocity_w.torch[rows]
        q = pose[..., 3:]
        center = pose[..., :3] + quat_apply(q, self.anchor.expand_as(pose[..., :3]))
        half = quat_apply(q, self.half.expand_as(center))
        tangent = torch.linalg.cross(velocity[..., 3:], half)

        def join(left, right):
            line = torch.cat((left[:, :1], (right[:, :-1] + left[:, 1:]) * .5, right[:, -1:]), dim=1)
            # The 1.9.0 curve attachment pins the incoming endpoint at an
            # interior vertex. The adjoining segment can still deflect.
            line[:, self.inner_pins] = right[:, self.inner_pins - 1]
            return line[:, self.inverse]

        linear = velocity[..., :3]
        return {f.VERTEX_POS: join(center - half, center + half) - self.world._origins[rows, None],
                f.VERTEX_VEL: join(linear - tangent, linear + tangent)}

    def _encode(self, p, v, first=0):
        from isaaclab.utils.math import quat_apply, quat_mul

        delta = p[:, 1:] - p[:, :-1]
        length = torch.linalg.vector_norm(delta, dim=-1, keepdim=True)
        center = (p[:, 1:] + p[:, :-1]) * .5
        last = first + delta.shape[1]
        q0 = self.rest_q[:, first:last].expand(*delta.shape[:-1], 4)
        half = self.half[:, first:last].expand_as(delta)
        rest_axis = torch.nn.functional.normalize(quat_apply(q0, half), dim=-1)
        axis = torch.where(length > 1.e-8, delta / length.clamp_min(1.e-8), rest_axis)
        dot = (rest_axis * axis).sum(-1, keepdim=True)
        cross = torch.linalg.cross(rest_axis, axis)
        # Shortest rotation from the reference direction; use a deterministic
        # perpendicular axis at 180 degrees where the shortest arc is ambiguous.
        fallback = torch.nn.functional.one_hot(rest_axis.abs().argmin(-1), 3).to(p.dtype)
        anti = (dot < 0.) & (cross.norm(dim=-1, keepdim=True) < 1.e-6)
        swing = torch.cat((torch.where(anti, torch.linalg.cross(rest_axis, fallback), cross),
                           torch.where(anti, 0., 1. + dot)), dim=-1)
        q = quat_mul(torch.nn.functional.normalize(swing, dim=-1), q0)
        pos = center - quat_apply(q, self.anchor[:, first:last].expand_as(delta))
        diff = v[:, 1:] - v[:, :-1]
        omega = torch.linalg.cross(axis, diff) / (2. * half.norm(dim=-1, keepdim=True))
        return torch.cat((pos, q), dim=-1), torch.cat(((v[:, 1:] + v[:, :-1]) * .5, omega), dim=-1)

    def _write(self, rows, pose, vel):
        self.native.write_segment_pose_to_sim_index(segment_pose=pose.contiguous(), env_ids=rows)
        self.native.write_segment_velocity_to_sim_index(segment_velocity=vel.contiguous(), env_ids=rows)

    def write(self, rows, patch):
        current = self.read(rows)
        p = patch.get(f.VERTEX_POS, current[f.VERTEX_POS])[:, self.order] + self.world._origins[rows, None]
        v = patch.get(f.VERTEX_VEL, current[f.VERTEX_VEL])[:, self.order]
        pose, vel = self._encode(p, v)
        if f.VERTEX_POS not in patch:
            pose = self.native.data.segment_pose_w.torch[rows]
        self._write(rows, pose, vel)
