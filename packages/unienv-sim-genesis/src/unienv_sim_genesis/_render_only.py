"""Build render assets and sync kinematic visual links for split rendering."""
import genesis as gs
import torch

from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints
from unienv_sim.state.layout import slot_asset_key, slot_entity
from unienv_sim.world.backdrop import BACKDROP

from ._assets import visual_files
from ._nyx_visuals import visual_files as nyx_visual_files
from ._glb import restore_glb_materials
from ._native.plane import add_plane
from ._segmentation import source_visuals


class RenderScene:
    """Build shared backdrop visuals and handle split renderer sync.

    The host supplies the native scene, camera router, chosen visual assets
    and backdrop, soft bindings, array/device and slot layout helpers, and
    ``_build_native_scene``. The visual bindings and sync snapshot live on
    the host so its close/rebuild path can clear them alongside physics.
    """

    def _add_backdrop(self, folder):
        handle = self.visual_assets.get(BACKDROP)
        if handle is None:
            return
        pose = self.render_plan.backdrop_geometry["mesh_pose"]
        ir = handle.ir
        coords = torch.tensor([[*pose.position, *pose.quat]], dtype=gs.tc_float, device=self.device)
        q = body_poses_from_joints(ir, coords, None, backend=self.backend, device=self.device)
        links = {link.name: (i, link) for i, link in enumerate(ir.links)}
        export = nyx_visual_files if "nyx" in self._cameras.variants else visual_files
        for name, path in export(handle, folder, BACKDROP):
            i, link = links[name]
            position = q[0, i].tolist()
            entity = self._scene.add_entity(gs.morphs.URDF(file=str(path), fixed=True, collision=False,
                pos=tuple(position[:3]), quat=tuple(position[3:]), merge_fixed_links=False,
                batch_fixed_verts=self.batch_size > 1), name=f"{BACKDROP}:{name}")
            restore_glb_materials(entity.desc)
            source = source_visuals(path)[name] if "visual" in self._cameras.segmentation.ids else None
            self._cameras.segmentation.bind(entity, BACKDROP, link, source)

    def _build_visual_only(self, sample, folder):
        # Each visible link is an independent kinematic root; sync consumes canonical link
        # poses instead of trying to run the other simulator's articulation in Genesis.
        deformables = {spec.name for spec in self.scene.deformables}
        nyx = "nyx" in self._cameras.variants
        export = nyx_visual_files if nyx else visual_files
        for i, (key, handle) in enumerate(self.visual_assets.items()):
            if key in deformables or key == BACKDROP:
                continue
            owner = next((slot.name for slot in self.scene.slots if any(slot_asset_key(slot.name, obj.name) == key
                         for obj in slot.choices)), None)
            values = sample.values[key] if owner is None else sample.values[owner]["choices"][key.split("/", 1)[1]]
            scale = self._scale(key, values)
            plane = add_plane(self._scene, key, None, handle.ir, (0., 0., 0., 1., 0., 0., 0.),
                              scale, True, self.batch_size > 1)
            if plane is not None:
                sources = [(handle.ir.root, plane)]
                self._cameras.segmentation.bind(plane, key, handle.ir.links[0], None)
            else:
                sources = []
                for link, path in export(handle, folder, key if nyx else i):
                    native = self._scene.add_entity(gs.morphs.URDF(file=str(path), fixed=True, collision=False, scale=scale,
                        merge_fixed_links=False, batch_fixed_verts=self.batch_size > 1), name=f"{key}:{link}")
                    restore_glb_materials(native.desc)
                    sources.append((link, native))
                    canonical = next(item for item in handle.ir.links if item.name == link)
                    source = source_visuals(path)[link] if "visual" in self._cameras.segmentation.ids else None
                    self._cameras.segmentation.bind(native, key, canonical, source)
            self._visuals[key] = (owner, sources, [link.name for link in handle.ir.links])

    def sync(self, state, mask=None):
        if "physics" in self.roles:
            return
        rows = self._rows(mask)
        if not len(rows):
            return
        self._sync_state = {entity: {key: self._array(value, torch.int32 if key == f.SLOT_CHOICE else None)
                                     for key, value in data.items() if key in {f.BODY_POSE, f.ROOT_POSE, f.SLOT_CHOICE}}
                            for entity, data in state.items() if f.ROOT_POSE in data}
        self._sync_rows = rows
        for key, bind in self._soft.items():
            if key in state:
                data = {k: self._array(v, torch.bool if k == f.PARTICLE_ACTIVE else None)
                        for k, v in state[key].items()}
                # Split rendering does not advance the copy's solver, so the
                # rendering extent need not lie in its integration domain.
                bind.write(rows, data)
        for key, (owner, parts, names) in self._visuals.items():
            entity = key
            visible = None
            if owner is not None:
                slot = self.slot_specs[owner]
                i = next(i for i, obj in enumerate(slot.choices) if slot_asset_key(owner, obj.name) == key)
                visible = self._array(state[owner][f.SLOT_CHOICE], torch.int32) == i
                entity = slot_entity(owner, slot.choices[i].name) if owner in self.split_slots else owner
            elif mask is not None:
                visible = torch.ones(len(rows), dtype=torch.bool, device=self.device)
            data = self._sync_state[entity]
            poses = data.get(f.BODY_POSE, data[f.ROOT_POSE][:, None, :])
            for name, link in parts:
                pose = poses[:, names.index(name)]
                if visible is None:
                    link.set_pos(pose[:, :3])
                    link.set_quat(pose[:, 3:])
                    continue
                pos = torch.where(visible[:, None], pose[:, :3], pose.new_tensor((1.e6, 1.e6, -1.e6)))
                link.set_pos(pos, rows)
                link.set_quat(pose[:, 3:], rows)
        if self._cameras:
            self._cameras.geometry_changed()

    def _synced_mount_state(self, entity, rows):
        src = self._sync_state[entity]
        pos = self.backend.searchsorted(self._sync_rows, rows)
        state = {entity: {key: value[pos] for key, value in src.items()}}

        def bodies(name, snapshot):
            data = snapshot[name]
            return data.get(f.BODY_POSE, data[f.ROOT_POSE][:, None, :])

        return state, bodies

    def _finish_render_only(self, sample):
        self._build_native_scene()
        self._place_beams(sample, self._rows(None))
        self._cameras.finalize(self._scene)
        self._sync_state = {}
