"""Split rendering: mirror canonical link poses and OVRTX cloth vertices."""
from functools import partial

import torch

from unienv_sim.state import fields as f
from unienv_sim.state.layout import slot_asset_key, slot_entity
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose
from unienv_sim.world.segmentation import BACKDROP

from ._binding import xyzw

ENV = "/World/envs/env_{}"
ENV0 = ENV.format(0)
REGEX = ENV.format("[^/]+")


class VisualMirror:
    def __init__(self, world):
        self.world = world
        self.writer = None
        self.reset()

    def reset(self):
        self.configs, self.visuals, self.paths, self.irs, self.fixed_paths = {}, {}, {}, {}, {}
        self.fixture_paths = {}
        self.cloths = {}
        self.stains = {}
        self.state = self.rows = None
        self.choices = {}

    def close_writer(self):
        for mirror in (*self.cloths.values(), *self.stains.values()):
            mirror.close()
        if self.writer is not None:
            self.writer.close()
            self.writer = None

    def instantiate(self, instantiate):
        if not self.world.uses_kit:
            self.visuals = {key: instantiate(cfg) for key, cfg in self.configs.items()}
        self.configs.clear()

    def write_xforms(self, rows, updates):
        if not updates or not len(rows):
            return
        from ._usd import VisualPoseWriter

        if self.writer is None:
            self.writer = VisualPoseWriter(self.world._sim.stage)
        self.writer.write_rows(ENV, rows, updates)

    def sync_fixtures(self):
        if not self.fixture_paths:
            return
        # A Kit draw publishes all clones, even for a masked observation.
        state = self.world.state()
        updates = []
        for name, paths in self.fixture_paths.items():
            poses = self.world.body_poses(name, state)
            updates.extend((suffix, poses[:, j]) for j, suffix in paths)
        self.write_xforms(self.world._rows(None), updates)

    def backdrop(self, assets):
        """A static visual subtree: cloned with the env, never a rigid body."""
        from isaaclab.assets import AssetBaseCfg
        from pxr import Sdf, UsdGeom
        from unienv_sim.state.kinematics import link_pose_map
        from ._usd import attach_visuals, set_pose

        handle = assets.get(BACKDROP)
        if handle is None:
            return None
        world = self.world
        root = world.render_plan.backdrop_geometry["mesh_pose"]
        stage = world._sim.stage
        suffix = "/backdrop"
        UsdGeom.Xform.Define(stage, ENV0 + suffix)
        destinations = {}
        for j, (name, pose) in enumerate(link_pose_map(handle.ir, root=root).items()):
            prim = UsdGeom.Xform.Define(stage, ENV0 + suffix + f"/link_{j}").GetPrim()
            set_pose(prim, (*pose.position, *pose.quat))
            destinations[name] = prim

        # PreviewSurface's alpha proxy is visible through the camera but
        # opaque to OVRTX shadow rays. Clear backdrop glazing must transmit
        # daylight; mark just these Gprims before detached-stage cloning.
        clear = {(link.name, v.name) for link in handle.ir.links for v in link.visuals
                 if v.material and v.material.transmission >= .95}

        def label(prim, link, visual):
            if (link, visual) in clear:
                UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
                    "doNotCastShadows", Sdf.ValueTypeNames.Bool, UsdGeom.Tokens.constant).Set(True)
            world._cameras.label_visual(BACKDROP, prim, link, visual)

        attach_visuals(stage, handle, destinations, label=label)
        return AssetBaseCfg(prim_path=REGEX + suffix, spawn=None)

    def spawn(self, scene, assets):
        from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
        from pxr import UsdGeom, UsdPhysics
        from ._usd import attach_visuals, set_pose

        world = self.world
        world.configure_slot_layouts(frozenset())
        if scene.deformables and world._cameras and "ovrtx" in world._cameras.passes:
            from unienv_sim.assets import rest_geometry
            from ._ovrtx_cloth import ClothMirror

            for spec in scene.deformables:
                if spec.representation != "cloth":
                    continue
                rest = rest_geometry(assets[spec.name].ir, spec.representation)
                self.cloths[spec.name] = ClothMirror(world, spec, rest)
        for i, (name, asset) in enumerate(assets.items()):
            if name == BACKDROP or name in world._soft_visuals or name in self.cloths:
                continue
            handle = world._scale_asset(asset, world._scales.get(name, 1.), name)
            self.irs[name] = handle.ir
            label = partial(world._cameras.label_visual, name)
            for j, link in enumerate(handle.ir.links):
                suffix = f"/VisualEntity{i}_{j}"
                prim = UsdGeom.Xform.Define(world._sim.stage, ENV0 + suffix).GetPrim()
                set_pose(prim, (0., 0., 0., 1., 0., 0., 0.))
                if not world.uses_kit:
                    UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
                    UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(1.)
                attach_visuals(world._sim.stage, handle, {link.name: prim}, label=label)
                self.paths[name, j] = suffix
                self.configs[name, j] = (AssetBaseCfg if world.uses_kit else RigidObjectCfg)(prim_path=REGEX + suffix, spawn=None)

    def sync(self, state, rows):
        world = self.world
        if not len(rows):
            return
        if self.cloths:
            for cloth in self.cloths.values():
                cloth.write(world, state, rows)
            world._cameras.invalidate()
        previous_rows = self.rows
        previous_state = self.state
        previous_choices = self.choices
        self.rows = rows
        self.state, rendered = {}, {}
        self.choices = {slot: world._array(state[slot][f.SLOT_CHOICE], torch.int32) for slot in world.slot_specs}
        for key, ir in self.irs.items():
            variant = world._slot_sources.get(key)
            if variant is None:
                self.state[key] = rendered[key] = world._array(state[key][f.BODY_POSE]).clone()
                continue
            slot, i = variant
            obj = world.slot_specs[slot].choices[i]
            # Physics determines whether the slot has split state, not the
            # renderer's visual assets (these may use another source mapping).
            field = state.get(slot_entity(slot, obj.name), state[slot])
            body = field.get(f.BODY_POSE)
            if body is None:
                body = body_poses_from_joints(ir, world._array(field[f.ROOT_POSE]),
                    world._array(field[f.JOINT_POS]) if f.JOINT_POS in field else None, backend=world.backend, device=world.device)
            body = self.state[key] = world._array(body).clone()
            hidden = body.new_tensor((1.e6, 1.e6, -1.e6, 1., 0., 0., 0.))
            rendered[key] = torch.where((self.choices[slot] == i)[:, None, None], body, hidden)
        if (previous_state is not None and torch.equal(previous_rows, rows)
                and all(torch.equal(previous_choices[name], choices) for name, choices in self.choices.items())
                and all(torch.equal(previous_state[name], poses) for name, poses in self.state.items())):
            return  # Keep the exact same sampled sensor frame for equivalent snapshots.
        world._cameras.invalidate()
        if world.uses_kit:
            self.write_xforms(rows, [(suffix, rendered[name][:, i])
                                             for (name, i), suffix in self.paths.items()])
        else:
            for (name, i), obj in self.visuals.items():
                pose = rendered[name][:, i]
                physical = torch.cat((pose[:, :3] + world._origins[rows], xyzw(pose[:, 3:])), dim=1)
                obj.write_root_link_pose_to_sim_index(root_pose=physical.contiguous(), env_ids=rows)
        world._sim.forward()

    def mount_pose(self, entity, link, rows):
        world = self.world
        fused = "physics" in world.roles
        packed = rows if fused else world.backend.searchsorted(self.rows, rows)

        def resolve(ir, poses, name):
            frame = next((frame for frame in ir.frames if frame.name == name), None)
            body = frame.link if frame else name
            idx = next(i for i, item in enumerate(ir.links) if item.name == body)
            pose = poses[:, idx]
            if frame is not None:
                local = world._array((*frame.origin.position, *frame.origin.quat)).expand_as(pose)
                pose = compose_pose(pose, local, world.backend)
            return pose

        if entity in world.slot_specs:
            choices = world._choices if fused else self.choices
            chosen = choices[entity][packed]
            out = world._zeros(len(rows), 7)
            for i, obj in enumerate(world.slot_specs[entity].choices):
                active = chosen == i
                selected = packed[active]
                if len(selected):
                    key = slot_asset_key(entity, obj.name)
                    ir = world.asset_ir(key) if fused else self.irs[key]
                    poses = world.body_poses(entity) if fused else self.state[key]
                    out[active] = resolve(ir, poses[selected], link)
            return out
        key = world._variant_names.get(entity, entity)
        ir = world.asset_ir(entity) if fused else self.irs[key]
        poses = world.body_poses(entity) if fused else self.state[key]
        return resolve(ir, poses[packed], link)
