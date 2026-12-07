"""Build a portable planner bundle and fresh robot-base collision poses."""
from dataclasses import replace
from itertools import combinations, product
from types import SimpleNamespace

import numpy as np

from ..assets.scaling import scale_ir
from ..assets.asset import Asset
from ..assets.exporters._mesh import collision_mesh
from ..assets.ir import Box, Capsule, Cylinder, Ellipsoid, Mesh, Plane, Sphere
from ..scene import Pose
from ..state import fields as f
from ..state.kinematics import compose_pose, relative_pose


def _mesh(ir, shape):
    ctx = SimpleNamespace(ir=ir, memo={}, fail=lambda code, text, **kw: ValueError(f"{code}: {text}: {kw}"))
    return collision_mesh(ctx, shape)


def _sphere_cover(ir, geom, spacing):
    shape = geom.geometry
    if isinstance(shape, Sphere):
        centers, radius = [(0., 0., 0.)], shape.radius
    elif isinstance(shape, Capsule):
        n = min(128, max(2, int(np.ceil(shape.length / spacing)) + 1))
        centers = [(0., 0., z) for z in np.linspace(-shape.length / 2, shape.length / 2, n)]
        radius = np.hypot(shape.radius, shape.length / (2 * (n - 1)))
    else:
        if isinstance(shape, Plane):
            raise ValueError("A planning robot cannot have a plane collider")
        if isinstance(shape, Box):
            bounds = np.asarray([-.5, .5])[:, None] * shape.size
        elif isinstance(shape, Cylinder):
            bounds = np.asarray([-.5, .5])[:, None] * [2*shape.radius, 2*shape.radius, shape.length]
        elif isinstance(shape, Ellipsoid):
            bounds = np.asarray([-1., 1.])[:, None] * shape.radii
        else:
            bounds = _mesh(ir, shape).bounds
        extents = bounds[1] - bounds[0]
        cells = np.clip(np.ceil(extents / spacing), 1, 20).astype(int)
        if np.prod(cells) > 4096:
            raise ValueError(f"Robot collider {geom.name!r} needs over 4096 planning spheres; increase sphere_spacing")
        step = extents / cells
        if np.any(extents <= 0) or not np.all(np.isfinite(extents)):
            raise ValueError(f"Non-solid robot collider {geom.name!r}")
        centers = list(product(*(lo + dx * (np.arange(n) + .5) for lo, dx, n in zip(bounds[0], step, cells))))
        radius = np.linalg.norm(step) * .5
    transform = np.asarray((*geom.origin.position, *geom.origin.quat))
    points = compose_pose(transform, np.asarray([(*xyz, 1., 0., 0., 0.) for xyz in centers]))[..., :3]
    return [{"center": p.tolist(), "radius": float(radius)} for p in points]


def _obstacle(ir, geom, name):
    shape, offset = geom.geometry, geom.origin
    if geom.mesh_approximation == "convex_decomposition":
        raise ValueError(f"Planner does not reproduce simulator-specific convex decomposition: {name}")
    if isinstance(shape, Box):
        kind, data = "cuboid", {"dims": list(shape.size)}
    elif isinstance(shape, Sphere):
        kind, data = "capsule", {"radius": shape.radius, "base": [0., 0., 0.], "tip": [0., 0., 0.]}
    elif isinstance(shape, Capsule):
        kind, data = "capsule", {"radius": shape.radius, "base": [0, 0, -shape.length / 2], "tip": [0, 0, shape.length / 2]}
    elif isinstance(shape, Cylinder):
        kind, data = "cylinder", {"radius": shape.radius, "height": shape.length}
    elif isinstance(shape, Plane):
        # Infinite axes are bounded to the documented planning workspace.
        kind, data = "cuboid", {"dims": [*(v if v > 0 else 1000. for v in shape.size), 1.]}
        offset = compose_pose(np.asarray((*offset.position, *offset.quat)), np.asarray((0, 0, -.5, 1, 0, 0, 0)))
        offset = Pose(tuple(offset[:3]), tuple(offset[3:]))
    else:
        mesh = _mesh(ir, shape)
        if geom.mesh_approximation == "convex_hull" or isinstance(shape, Mesh):
            mesh = mesh.convex_hull
        kind, data = "mesh", {"vertices": mesh.vertices.tolist(), "faces": mesh.faces.tolist()}
    return kind, {"name": name, **data}, (*offset.position, *offset.quat)


class PlanningScene:
    def __init__(self, world, robot, tool, folder, sphere_spacing):
        if world.scene.slots or world.scene.deformables:
            raise ValueError("cuRobo planning currently requires ordinary rigid entities (no slots or deformables)")
        target = next((r for r in world.scene.robots if r.name == robot), None)
        if target is None or not target.fixed_base:
            raise ValueError(f"cuRobo needs a fixed-base RobotSpec, got {robot!r}")
        ir = world.asset_ir(robot)
        if ir.loop_closures or ir.couplings:
            raise ValueError("cuRobo needs a tree without coupled joints or loop closures")
        tools = {link.name for link in ir.links}
        if tool not in tools:
            tcp = next((frame for frame in ir.frames if frame.name == tool), None)
            if tcp is None:
                raise ValueError(f"No tool link or frame {tool!r} on {robot!r}")
            from ..assets.ir import Joint, Link

            anchor = "__unienv_planner_tool"
            while anchor in {j.name for j in ir.joints}:
                anchor += "_"
            ir = replace(ir, links=(*ir.links, Link(tool)), joints=(*ir.joints, Joint(anchor, "fixed", tcp.link, tool, tcp.origin)))
        joints = ir.movable_joints
        if not joints or any(j.type not in {"revolute", "prismatic"} or j.limits is None
                             or not np.isfinite((j.limits.lower, j.limits.upper)).all()
                             or not j.limits.lower < j.limits.upper for j in joints):
            raise ValueError("cuRobo needs bounded scalar hinge/slide joints with finite increasing limits")
        self.lower = np.asarray([j.limits.lower for j in joints], dtype=np.float32)
        self.upper = np.asarray([j.limits.upper for j in joints], dtype=np.float32)
        velocity = []
        for joint in joints:
            stated = [v for v in (joint.limits.planning_velocity, joint.limits.velocity) if v is not None]
            if not stated or any(not np.isfinite(v) or v <= 0 for v in stated):
                raise ValueError("cuRobo requires finite positive planning_velocity or physical velocity limits in the IR")
            velocity.append(min(stated))
        self.names = tuple(j.name for j in joints)
        self.units = tuple("m" if j.type == "prismatic" else "rad" for j in joints)
        spheres = {link.name: sum((_sphere_cover(ir, g, sphere_spacing) for g in link.collisions), [])
                   for link in ir.links if link.collisions}
        if not spheres:
            raise ValueError("cuRobo robot has no collision geometry")
        if sum(map(len, spheres.values())) > 4096:
            raise ValueError("Robot needs over 4096 collision spheres; increase sphere_spacing")
        self.robot, self.tool, self.world = robot, tool, world
        self._groups, self.obstacles = [], []
        scales = world.sampled_scene().values
        for spec in (*world.scene.robots, *world.scene.objects):
            if spec.name == self.robot:
                continue
            obstacle = world.asset_ir(spec.name)
            if not world.has_built_asset_override(spec.name) and "scale" in scales[spec.name]:
                values = scales[spec.name]["scale"]
                if not np.all(values == values[0]):
                    raise ValueError(f"Per-row collision scale is unsupported: {spec.name!r}")
                obstacle = scale_ir(obstacle, values[0])
            group = []
            for li, link in enumerate(obstacle.links):
                for geom in link.collisions:
                    kind, data, pose = _obstacle(obstacle, geom, f"obstacle_{len(self.obstacles)}")
                    self.obstacles.append((kind, data))
                    group.append((li, pose))
            if group:
                self._groups.append((spec.name, tuple(i for i, _ in group), np.asarray([p for _, p in group])))
        # A kinematics-only URDF needs no per-host visual resources. Collision
        # geometry is represented by the explicit sphere cover instead.
        speed = dict(zip((joint.name for joint in joints), velocity, strict=True))
        planner_model = replace(ir, links=tuple(replace(link, visuals=(), collisions=()) for link in ir.links),
                                joints=tuple(replace(j, limits=replace(j.limits, velocity=speed[j.name]))
                                             if j.name in speed else j for j in ir.joints))
        urdf = Asset(planner_model).export("urdf+glb", folder, role="physics").path
        collision = ir.collision_filter
        links = {link.name: link for link in ir.links}
        blocked = {frozenset(pair) for pair in collision.group_exclusions}
        representatives = {link.name: link.name for link in ir.links}
        for j in ir.joints:
            if j.type == "fixed":
                parent, child = representatives[j.parent], representatives[j.child]
                representatives = {name: parent if group == child else group for name, group in representatives.items()}
        excluded = {frozenset(pair) for pair in collision.exclude_pairs}
        if not collision.parent_child_collisions:
            excluded.update(frozenset((j.parent, j.child)) for j in ir.joints)
        for a, b in combinations(spheres, 2):
            if representatives[a] == representatives[b]:
                excluded.add(frozenset((a, b)))
                continue
            # Only ignore a grouped link pair when all geom pairs are excluded.
            la, lb = links[a], links[b]
            ga, gb = ({g for g, links in collision.groups.items() if link.name in links} for link in (la, lb))
            if all(any(frozenset((x, y)) in blocked for x in ga.union(ag.groups) for y in gb.union(bg.groups))
                   for ag in la.collisions for bg in lb.collisions):
                excluded.add(frozenset((a, b)))
        ignore = {name: sorted(other for other in spheres if other != name and frozenset((name, other)) in excluded)
                  for name in spheres}
        if not any(other not in ignore[name] for name, other in combinations(spheres, 2)):
            raise ValueError("cuRobo 0.9.0 requires at least one non-excluded link pair with collision geometry")
        self.document = dict(urdf=urdf.read_text(), root=ir.root, tool=tool, names=list(self.names),
                             spheres=spheres, ignore=ignore, default=np.clip([j.default_position for j in joints],
                                                                            self.lower, self.upper).tolist(),
                             obstacles=self.obstacles, velocity=velocity, batch=world.batch_size, control_dt=world.scene.control_dt)

    def snapshot(self):
        w, xp = self.world, self.world.backend
        state = w.state()
        robot = state[self.robot]
        root = np.asarray(xp.to_numpy(robot[f.ROOT_POSE]), dtype=np.float32)
        poses = []
        for entity, links, offsets in self._groups:
            body = np.asarray(xp.to_numpy(w.body_poses(entity, state)))[:, links]
            poses.append(relative_pose(root[:, None], compose_pose(body, offsets)))
        return (np.array(xp.to_numpy(robot[f.JOINT_POS]), dtype=np.float32),
                np.array(xp.to_numpy(robot[f.JOINT_VEL]), dtype=np.float32), root,
                np.ascontiguousarray(np.concatenate(poses, axis=1), dtype=np.float32) if poses
                else np.empty((w.batch_size, 0, 7), dtype=np.float32))
