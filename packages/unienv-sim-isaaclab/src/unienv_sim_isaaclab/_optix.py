"""Bound Newton's OptiX cells without including offstage slot choices."""

import warnings

import newton
import numpy as np
import torch
import warp as wp


@wp.struct
class _Choices:
    rows: wp.array[int]


@wp.kernel
def _check_cells(instances: wp.array[int], transforms: wp.array[wp.transform], radii: wp.array[float],
                 extent: float, worlds: wp.array[int], slots: wp.array[wp.vec2i],
                 choices: wp.array[_Choices], escaped: wp.array[int]):
    shape = instances[wp.tid()]
    group = slots[shape]
    if group[0] >= 0 and choices[group[0]].rows[worlds[shape]] != group[1]:
        return
    # Newton's compute_optix_shape_instances masks the entire bounding sphere.
    center = wp.transform_get_translation(transforms[shape])
    if wp.max(wp.abs(center)) + radii[shape] > extent:
        wp.atomic_max(escaped, 0, 1)


def _membership(world, model, slots):
    """Map all shapes of each choice (including child links) to slot, choice and root body."""
    # Last entry in each lookup handles -1 (no articulation / static shape).
    link_offsets = np.zeros(model.articulation_count + 1, np.float32)
    by_art = np.full((model.articulation_count + 1, 3), -1, np.int32)
    child = model.joint_child.numpy()
    start = model.articulation_start.numpy()
    for key, (slot, index) in world._slot_sources.items():
        if slot not in slots:
            continue
        if "physics" in world.roles:
            assets = [world._native_assets[key]]
        else:
            # A render-only world mirrors each link as a kinematic body.
            ir = world._mirror.irs[key]
            assets = [world._mirror.visuals[key, j] for j in range(len(ir.links))]
        ids = np.stack([obj.root_view.articulation_ids.numpy().reshape(world.batch_size) for obj in assets])
        by_art[ids, :2] = slots.index(slot), index
        root = 0
        if len(assets) > 1:
            # Hidden mirror links are all at the same point, so use the
            # authored link offsets as a lower bound for inactive choices.
            from unienv_sim.state.kinematics import link_pose_map

            offsets = link_pose_map(ir)
            root = next(j for j, link in enumerate(ir.links) if link.name == ir.root)
            for link, art in zip(ir.links, ids, strict=True):
                link_offsets[art] = np.linalg.norm(offsets[link.name].position)
        by_art[ids, 2] = child[start[ids[root]]]
    by_body = np.full(model.body_count + 1, -1, np.int32)
    by_body[child] = model.joint_articulation.numpy()
    owner = by_body[model.shape_body.numpy()]
    return by_art[owner], link_offsets[owner]


def _reach(world, model, state, origins, slots, membership, link_offsets, choices):
    """Largest local visible bound, including the biggest alternative at each slot."""
    visible = (model.shape_flags.numpy() & int(newton.ShapeFlags.VISIBLE)) != 0
    visible &= model.shape_type.numpy() != int(newton.GeoType.PLANE)
    if model.shape_opacity is not None:
        visible &= model.shape_opacity.numpy() > 0
    # Use local AABBs: measuring a small parked shape after translating it by
    # 1e6 m loses centimetres. A sphere covers arbitrary root rotations.
    lo, hi = model.shape_collision_aabb_lower.numpy(), model.shape_collision_aabb_upper.numpy()
    radius = np.linalg.norm(np.maximum(abs(lo), abs(hi)), axis=1)
    offset = model.shape_transform.numpy()[:, :3]
    rows, bodies = model.shape_world.numpy(), model.shape_body.numpy()
    origin = np.vstack((origins, np.zeros(3)))[rows]
    body = np.vstack((state.body_q.numpy()[:, :3], np.zeros(3)))
    position = np.where((bodies >= 0)[:, None], body[bodies], offset)
    radius += np.where(bodies >= 0, np.linalg.norm(offset, axis=1), 0.)
    group, index, root = membership.T
    normal = visible & (group < 0)
    bound = abs(position - origin).max(axis=1) + radius
    reach = bound[normal].max(initial=0.)
    size = np.maximum(link_offsets, np.linalg.norm(position - body[root], axis=1)) + radius
    for i, slot in enumerate(slots):
        owned = group == i
        if not (visible & owned).any():
            continue
        active = owned & (choices[i, rows] == index)
        location = abs(body[root[active]] - origin[active]).max(initial=0.)
        # Include initially empty or not yet mirrored environments as well.
        values = world._build_sample.values[slot]
        authored = abs(values["pose"][:, :3]).max() + max(
            np.linalg.norm(v["pose"][:, :3], axis=1).max() for v in values["choices"].values())
        reach = max(reach, max(location, authored) + size[visible & owned].max())
    return float(reach)


class OptixCells:
    """Build once before first draw; Lab then refits this same Newton BVH."""

    def __init__(self, extent):
        self.extent = extent
        self.slots = ()
        self.escaped = None
        self.last_sync = None
        self.check = None

    def _update_mirror(self, mirror):
        # A split sync replaces the choices dict and may cover only some rows.
        if self.last_sync is not mirror.choices:
            for slot, rows in self.choices.items():
                rows[mirror.rows] = mirror.choices[slot]
            self.last_sync = mirror.choices

    def prepare(self, world):
        if self.escaped is not None:
            return
        self.slots = tuple(s for s in world.slot_specs if "physics" not in world.roles or world.slot_modes[s] == "park")
        if not self.slots and self.extent is None:
            return  # Keep native sizing and native overflow bit for ordinary scenes.
        manager = world.native.backend_manager
        manager.forward()
        model, state = manager.backend.model, manager.backend.state_0
        origins = world._origins.cpu().numpy()
        local = self.extent
        if self.slots:
            membership, offsets = _membership(world, model, self.slots)
            self.groups = wp.array(membership[:, :2].copy(), dtype=wp.vec2i, device=model.device)
            self.escaped = wp.zeros(1, dtype=wp.int32, device=model.device)
            # Physics choices and the BVH refit buffers are updated in place
            # until world rebuild. Bind once instead of repacking every frame.
            if "physics" in world.roles:
                self.choices = {s: world._choices[s] for s in self.slots}
            else:
                self.choices = {s: torch.full((world.batch_size,), -1, dtype=torch.int32, device=world.device)
                                for s in self.slots}
                self._update_mirror(world._mirror)
            if local is None:
                choices = torch.stack(list(self.choices.values())).cpu().numpy()
                reach = _reach(world, model, state, origins, self.slots, membership, offsets, choices)
                local = max(world._spacing, 2 * reach)
        model.bvh_build_shapes(state, backend="optix", optix_extent=float(abs(origins).max()) + local)

        tree = model.optix_shapes
        if not self.slots:
            self.escaped = tree.out_of_cell
        elif tree.instance_shapes.shape[0]:
            # The native sticky bit is always set by parked shapes. Repeat its
            # exact test on active instances only; never synchronize per frame.
            refs = []
            for rows in self.choices.values():
                entry = _Choices()
                entry.rows = wp.from_torch(rows)
                refs.append(entry)
            self.refs = wp.array(refs, dtype=_Choices, device=model.device)
            self.check = wp.launch(_check_cells, dim=tree.instance_shapes.shape[0], device=model.device,
                                   record_cmd=True, inputs=[
                tree.instance_shapes, tree.shape_world_transforms, tree.shape_radii, tree.extent,
                model.shape_world, self.groups, self.refs, self.escaped])

    def observe(self, world):
        if self.escaped is None:
            self.escaped = world.native.backend_manager.backend.model.optix_shapes.out_of_cell
        elif self.check is not None:
            if self.last_sync is not None:
                self._update_mirror(world._mirror)
            self.check.launch()
        if world.debug:
            self.flush()

    def flush(self):
        if self.escaped is not None and self.escaped.numpy()[0]:
            self.escaped.zero_()
            warnings.warn("Newton OptiX hid active geometry outside its cell since the last report; "
                          "increase the optix renderer option 'extent' (metres from the environment origin).",
                          RuntimeWarning, stacklevel=3)
