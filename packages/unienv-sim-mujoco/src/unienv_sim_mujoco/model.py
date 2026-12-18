"""MJCF composition and compiled entity address maps."""

from dataclasses import dataclass, field

from .family_spec import default_gl

default_gl()
import mujoco as mj
from unienv_sim.assets._mujoco_friction import HOLD_SOLIMP, holds_friction
from unienv_sim.assets.importers.mjcf import is_virtual_link, read_spec
from unienv_sim.assets.exporters.mjcf import add_position_keyframes
from .contacts import _write_portable_solref
from .segmentation import canonical_geom_name
import numpy as np
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.state.kinematics import compose_pose, relative_pose
from unienv_sim.state.layout import joint_slices
from unienv_sim.world import EntityIndex


def native_id(model, kind, name):
    code = getattr(mj.mjtObj, f"mjOBJ_{kind.upper()}")
    idx = mj.mj_name2id(model, code, name)
    if idx < 0:
        raise ValueError(f"mujoco: missing canonical {kind} {name!r} in composed MJCF")
    return idx


def _name_unnamed(elements, kind):
    # Match the MJCF importer's fallback names, in authored traversal order.
    names = {item.name for item in elements if item.name}
    for i, item in enumerate(elements):
        if not item.name:
            stem = name = f"__mj_{kind}_{i}"
            suffix = 2
            while name in names:
                name = f"{stem}_{suffix}"
                suffix += 1
            item.name = name
            names.add(name)


def _color_textures(spec):
    # Native files bypass the IR exporter. MuJoCo AUTO treats ordinary
    # PNGs as linear in classic GL; use the portable material convention
    # for color layers, respecting explicit native encodings and builtins.
    if not spec.textures:
        return
    role = mj.mjtTextureRole
    color = (role.mjTEXROLE_RGB, role.mjTEXROLE_RGBA, role.mjTEXROLE_EMISSIVE)
    targets, data = {}, set()
    for mat in spec.materials:
        for index, name in enumerate(mat.textures):
            if not name:
                continue
            if index in color:
                targets.setdefault(name, []).append((mat, index))
            else:
                data.add(name)
    for tex in list(spec.textures):
        if (tex.name not in targets or not tex.file or tex.type != mj.mjtTexture.mjTEXTURE_2D
                or tex.colorspace == mj.mjtColorSpace.mjCOLORSPACE_LINEAR):
            continue
        if tex.name not in data:
            tex.colorspace = mj.mjtColorSpace.mjCOLORSPACE_SRGB
            continue
        # The same image can supply both color and e.g. a roughness map.
        tex.colorspace = mj.mjtColorSpace.mjCOLORSPACE_LINEAR
        name = tex.name + "__srgb"
        while spec.texture(name) is not None:
            name += "_"
        spec.add_texture(name=name, file=tex.file, content_type=tex.content_type, type=tex.type,
                         colorspace=mj.mjtColorSpace.mjCOLORSPACE_SRGB, nchannel=tex.nchannel,
                         hflip=tex.hflip, vflip=tex.vflip)
        for mat, index in targets[tex.name]:
            mat.textures[index] = name


def native_spec(path):
    spec = mj.MjSpec.from_file(str(path))
    _color_textures(spec)
    # Keep canonical bodies and align free-joint coordinates to authored link frames.
    spec.compiler.fusestatic = False
    spec.compiler.alignfree = False
    for kind, elements in (("body", spec.bodies), ("joint", spec.joints), ("actuator", spec.actuators), ("geom", spec.geoms)):
        _name_unnamed(elements, kind)
    return spec


@dataclass
class Part:
    key: str
    entity: str
    ir: object
    prefix: str
    wrapper: str
    slot: str = ""
    choice: int = 0
    fixed: bool = False
    has_separate_visuals: bool = False
    present: bool = True
    scale: float = 1.
    root: int = -1
    qroot: int = -1
    vroot: int = -1
    mocap: int = -1
    index: EntityIndex | None = None
    q: np.ndarray = field(default_factory=lambda: np.empty(0, np.intp))
    v: np.ndarray = field(default_factory=lambda: np.empty(0, np.intp))
    gids: np.ndarray | None = None
    root_name: str = ""
    control: tuple = ()
    control_addresses: tuple[int, ...] = ()
    allow_packed_control = False
    floating: dict = field(default_factory=dict)
    pinned_scene_base: bool = False
    body_map: dict = field(default_factory=dict)
    joint_map: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    generated_geom_names: bool = False
    canonical_spatial_source: bool = False
    mapped_pid: set[str] = field(default_factory=set)

    def body_name(self, link: str) -> str:
        return self.wrapper if link == self.root_name else self.prefix + self.body_map.get(link, link)

    def body_id(self, model, link):
        return native_id(model, "body", self.body_name(link))

    def coupling_ids(self, model):
        """Match active linear joint equalities, independent of native names/order."""
        ids = dict(zip(self.index.joint_names, self.index.native_joint_ids))
        available = [i for i in range(model.neq) if model.eq_type[i] == mj.mjtEq.mjEQ_JOINT
                     and model.eq_active0[i] and (model.eq_obj2id[i] < 0 or not np.any(model.eq_data[i, 2:5]))]
        result = []
        for c in self.ir.couplings:
            pair = ids[c.follower], ids[c.leader] if c.leader is not None else -1
            match = next((i for i in available if (model.eq_obj1id[i], model.eq_obj2id[i]) == pair), None)
            if match is None:
                raise ValueError(f"Missing joint equality for {self.key}/{c.follower}")
            result.append(match)
            available.remove(match)
        return np.array(result, dtype=np.intp)

    def bind(self, model):
        joints = tuple(j.name for j in self.ir.movable_joints)
        links = tuple(link.name for link in self.ir.links)
        if not self.present:
            self.index = EntityIndex(joints, links, (-1,) * len(joints), (-1,) * len(links))
            return
        self.root = native_id(model, "body", self.wrapper)
        self.mocap = model.body_mocapid[self.root]
        if not self.fixed:
            j = native_id(model, "joint", self.wrapper + ":free")
            self.qroot, self.vroot = model.jnt_qposadr[j], model.jnt_dofadr[j]
        jids = tuple(native_id(model, "joint", self.prefix + self.joint_map.get(j, j)) for j in joints)
        bids = []
        for link in links:
            try:
                bids.append(self.body_id(model, link))
            except ValueError:
                if not is_virtual_link(link):
                    raise
                bids.append(-1)  # virtual frame in a supplied multi-joint body
        bids = tuple(bids)
        self.index = EntityIndex(joints, links, jids, bids)
        q, v = [], []
        types = {j.name: j.type for j in self.ir.movable_joints}
        for (name, (_, nq, _, nv)), jid in zip(joint_slices(self.ir).items(), jids):
            native_width = {int(mj.mjtJoint.mjJNT_FREE): (7, 6), int(mj.mjtJoint.mjJNT_BALL): (4, 3)}.get(
                model.jnt_type[jid], (1, 1))
            if name in self.floating:
                # The one canonical index names the ball; three slide coordinates
                # precede its quaternion and child-frame angular velocity.
                sliders = [native_id(model, "joint", self.prefix + n) for n in self.floating[name]]
                q.extend(model.jnt_qposadr[j] for j in sliders)
                v.extend(model.jnt_dofadr[j] for j in sliders)
                nq, nv = 4, 3
            if types[name] == "planar":
                label = self.prefix + self.joint_map.get(name, name)
                sliders = [native_id(model, "joint", label + suffix) for suffix in ("__u", "__v")]
                if (any(model.jnt_type[j] != int(mj.mjtJoint.mjJNT_SLIDE) for j in sliders)
                        or model.jnt_type[jid] != int(mj.mjtJoint.mjJNT_HINGE)):
                    raise ValueError(f"mujoco: invalid planar transmission {self.key}/{name}")
                q.extend(model.jnt_qposadr[j] for j in sliders)
                v.extend(model.jnt_dofadr[j] for j in sliders)
                nq, nv = 1, 1
            if native_width != (nq, nv):
                raise ValueError(f"mujoco: joint widths disagree with IR for {self.key}/{name}")
            q.extend(range(model.jnt_qposadr[jid], model.jnt_qposadr[jid] + nq))
            v.extend(range(model.jnt_dofadr[jid], model.jnt_dofadr[jid] + nv))
        self.q, self.v = np.array(q, np.intp), np.array(v, np.intp)
        self.gids = np.flatnonzero(np.isin(model.geom_bodyid, bids))
        self.control = tuple(self._control(model, a) for a in self.ir.actuators)
        if self.allow_packed_control:
            from unienv_sim.assets._actuator_input_mjcf import scalar_control_address

            self.control_addresses = tuple(scalar_control_address(model, aid, a.command_kind)
                                           for (aid, _), a in zip(self.control, self.ir.actuators))

    def _control(self, m, actuator):
        name = actuator.name
        aid = native_id(m, "actuator", self.prefix + name)
        jid = self.index.native_joint_ids[self.index.joint_names.index(actuator.joint)]
        trn, target = m.actuator_trntype[aid], m.actuator_trnid[aid, 0]
        scalar = m.jnt_type[jid] in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))
        if actuator.kind == 'pid':
            if actuator.name in self.mapped_pid:
                from unienv_sim_mjwarp._pid import bind

                return bind(m, aid, actuator, jid)
            from unienv_sim.assets._mujoco_pid import read_pid

            motor = read_pid(m, aid, allow_packed_control=self.allow_packed_control)
            if target != jid or motor != (actuator.gear, actuator.ctrl_range, actuator.pid):
                raise ValueError(f"mujoco: {self.key}/{name}: native PID semantics differ from the IR")
            return aid, actuator.gear
        if (not scalar or m.actuator_plugin[aid] >= 0 or m.actuator_gaintype[aid] != int(mj.mjtGain.mjGAIN_FIXED)
                or m.actuator_dyntype[aid] != int(mj.mjtDyn.mjDYN_NONE)
                or m.actuator_biastype[aid] not in (int(mj.mjtBias.mjBIAS_NONE), int(mj.mjtBias.mjBIAS_AFFINE))):
            raise ValueError(f"mujoco: unsupported transmission for {self.key}/{name}; expected a stateless scalar drive")
        if trn == int(mj.mjtTrn.mjTRN_TENDON):
            slope = _fixed_tendon_slope(m, target, jid)
            if slope is None:
                raise ValueError(f"mujoco: {self.key}/{name} needs a fixed tendon reducible to its canonical joint "
                                 "directly or through an active linear joint equality")
        elif trn in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT)) and target == jid:
            slope = 1.
        else:
            raise ValueError(f"mujoco: unsupported transmission for {self.key}/{name}; expected a stateless scalar drive")
        gear, gain = m.actuator_gear[aid, 0] * slope, m.actuator_gainprm[aid, 0]
        _, kp, kd = (-m.actuator_biasprm[aid, :3] if m.actuator_biastype[aid] == int(mj.mjtBias.mjBIAS_AFFINE)
                     else (0., 0., 0.))
        if gear == 0 or gain == 0:
            raise ValueError(f"mujoco: zero control gain/gear for {self.key}/{name}")
        if actuator.kind == "effort":
            # Effort commands are generalized effort; authored bias remains an additive drive term.
            scale = 1 / (gear * gain)
        else:
            # tau = gear * (gain * ctrl - kp * gear * q - kd * gear * qdot + bias).
            scale = gear * (kp if actuator.kind == "position" else kd) / gain
        if scale == 0:
            raise ValueError(f"mujoco: actuator kind differs from the MJCF drive for {self.key}/{name}")
        return aid, scale


def _fixed_tendon_slope(m, tendon, joint):
    # For a native fixed tendon, L(q) is a weighted sum of scalar coordinates.
    # Verify the equality in the compiled native model, not just the IR, so an
    # explicit source variant cannot accidentally bind a different actuator.
    if tendon < 0:
        return None
    terms = {}
    start = m.tendon_adr[tendon]
    for i in range(start, start + m.tendon_num[tendon]):
        jid = m.wrap_objid[i]
        if (m.wrap_type[i] != int(mj.mjtWrap.mjWRAP_JOINT)
                or m.jnt_type[jid] not in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))):
            return None
        terms[jid] = terms.get(jid, 0.) + m.wrap_prm[i]
    terms = {jid: coef for jid, coef in terms.items() if coef}
    if joint not in terms:
        return None
    if len(terms) == 1:
        return terms[joint]
    if len(terms) != 2 or m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_EQUALITY):
        return None
    follower = next(jid for jid in terms if jid != joint)
    for i in range(m.neq):
        if (m.eq_type[i] == int(mj.mjtEq.mjEQ_JOINT) and m.eq_active0[i]
                and (m.eq_obj1id[i], m.eq_obj2id[i]) == (follower, joint)):
            _, multiplier, *higher = m.eq_data[i, :5]
            # The offset contributes to the authored constant force, not the
            # command scale. Keep native gains and biases untouched.
            if not any(higher):
                return (terms[joint] + terms[follower] * multiplier) or None
    return None


def _materialize_parent_excludes(spec):
    """Make source weld-parent pruning invariant under adding a scene wrapper."""
    from collections import defaultdict
    from itertools import product

    if spec.option.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT):
        return
    # World weld islands are exempt from MuJoCo's implicit parent rule.
    # Before attaching, compute the remaining native weld-parent pairs.
    static = spec.worldbody.name
    welded, parent_island, colliders = {static: static}, {}, defaultdict(list)
    for body in spec.bodies:
        if body.name == static:
            continue
        parent = welded[body.parent.name]
        island = body.name if body.joints else parent
        welded[body.name] = island
        if body.joints:
            parent_island[island] = parent
        if any(geom.contype or geom.conaffinity for geom in body.geoms):
            colliders[island].append(body.name)
    excludes = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
    for island, parent in parent_island.items():
        if parent == static:
            continue
        for first, second in product(colliders[island], colliders[parent]):
            if frozenset((first, second)) not in excludes:
                spec.add_exclude(bodyname1=first, bodyname2=second)


def _materialize_mesh_fits(child, parent):
    """Preserve source-local primitive fits when the parent uses another fit rule."""
    if bool(child.compiler.fitaabb) == bool(parent.compiler.fitaabb):
        return
    fitted = [geom for geom in child.geoms if geom.meshname and geom.type in (
        mj.mjtGeom.mjGEOM_SPHERE, mj.mjtGeom.mjGEOM_CAPSULE, mj.mjtGeom.mjGEOM_ELLIPSOID,
        mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_BOX)]
    if not fitted:
        return
    # MuJoCo uses the parent compiler's fitaabb when recompiling an attached
    # spec. Compile the rare affected child once and preserve its native fit.
    compiled = child.compile()
    for geom in fitted:
        native = compiled.geom(geom.name)
        pos, quat = native.pos.copy(), native.quat.copy()
        # Compiled poses are in the parent body frame, whereas an authored
        # geom can be nested in a frame. Undo the accumulated frame transform
        # instead of moving the geom, so attached frame identity stays intact.
        frame = geom.frame
        if frame is not None:
            frames = []
            while frame is not None:
                frames.append(np.r_[frame.pos, child.resolve_orientation(frame.compiler.degree,
                                                                         frame.compiler.eulerseq, frame.alt)
                                    if frame.alt.type != mj.mjtOrientation.mjORIENTATION_QUAT else frame.quat])
                frame = frame.frame
            for pose in reversed(frames):
                local = relative_pose(pose, np.r_[pos, quat])
                pos, quat = local[:3], local[3:]
        geom.meshname = ""
        geom.alt.type = mj.mjtOrientation.mjORIENTATION_QUAT
        geom.pos, geom.quat, geom.size = pos, quat, native.size.copy()


def _merge_part(spec, child, frame, prefix, world_name):
    first_exclude, first_eq = len(spec.excludes), len(spec.equalities)
    spec.attach(child, prefix=prefix, frame=frame)
    for exclude in spec.excludes[first_exclude:]:
        for field in ("bodyname1", "bodyname2"):
            if getattr(exclude, field) == "world":
                setattr(exclude, field, world_name)
    for eq in spec.equalities[first_eq:]:
        if eq.objtype == mj.mjtObj.mjOBJ_BODY:
            if eq.name1 == "world":
                eq.name1 = world_name
            if eq.name2 in ("world", ""):
                eq.name2 = world_name


def _strip_part_keys(spec):
    for key in tuple(spec.keys):
        spec.delete(key)
    for name in ("unienv_sim_default_keyframe", "unienv_sim_no_default_keyframe", "unienv_sim_explicit_world_tree"):
        if (text := spec.text(name)) is not None:
            spec.delete(text)


def _body_pose(spec, body):
    quat = (body.quat if body.alt.type == mj.mjtOrientation.mjORIENTATION_QUAT else
            spec.resolve_orientation(body.compiler.degree, body.compiler.eulerseq, body.alt))
    return np.r_[body.pos, quat]


def _top_level_pose(spec, body):
    pose = _body_pose(spec, body)
    frame = body.frame
    while frame is not None:
        pose = compose_pose(_body_pose(spec, frame), pose)
        frame = frame.frame
    return pose


def _prefix(composition, name, part):
    local = part.ir.root
    root_name = next(link.name for link in composition.ir.links if composition.names[link.name] == (name, local))
    return root_name, root_name.removesuffix(local)


def _native_contact_pairs(spec, prefix="", *, scale=1.):
    if not spec.pairs:
        return ()
    model = spec.compile()
    fields = ("dim", "friction", "gap", "margin", "solimp", "solref", "solreffriction", "adhesion")
    columns = [getattr(model, f"pair_{name}") for name in fields]
    records = []
    for i, pair in enumerate(zip(model.pair_geom1, model.pair_geom2)):
        dim, friction, gap, margin, imp, ref, ref_friction, adhesion = (column[i] for column in columns)
        names = tuple(sorted(prefix + model.geom(int(g)).name for g in pair))
        # Same length-valued terms as scale_spec. For nested compositions the
        # argument includes their outer assembly scales, not the scene scale.
        records.append((names, (dim, *friction[:2], *(friction[2:] * scale), gap * scale, margin * scale,
                                *imp[:2], imp[2] * scale, *imp[3:], *ref, *ref_friction, adhesion)))
    return tuple(sorted(records))


def _declared_contact_pairs(composition, backend, prefix="", *, scale=1.):
    for name, part in composition.parts.items():
        _, local_prefix = _prefix(composition, name, part)
        full_prefix = prefix + local_prefix
        if part.composition is not None:
            from unienv_sim.assets.overrides import disables_colliders

            if disables_colliders(part.overrides):
                yield from _native_contact_pairs(_verbatim_composite(part, backend), full_prefix, scale=scale)
            else:
                yield from _declared_contact_pairs(part.composition, backend, full_prefix,
                                                   scale=scale * (part.overrides.scale or 1.))
        elif part.native and any(loss.feature == "explicit_contact_pair" for loss in part.input_loss.entries):
            child = native_spec(part.file("mjcf"))
            if part.overrides != type(part.overrides)():
                from .composition_overrides import apply_composition_overrides

                apply_composition_overrides(child, part.unpatched_part_ir(), part.selected_part_ir(), part.overrides)
            yield from _native_contact_pairs(child, full_prefix, scale=scale)


def _verbatim_composite(handle, backend, *, visit_source=lambda path, child, part: None, prefix=""):
    """Attach each selected native part once, keeping one collision namespace."""
    from unienv_sim.assets.composition import CompositionMismatch
    from .composition_overrides import apply_composition_overrides
    from .options import new_spec

    composition = handle.composition
    ir = composition.unpatched_ir
    spec = new_spec()
    spec.modelname = ir.name
    part_roots = {name: part.ir.root for name, part in composition.parts.items()}
    mount_edges = {j.child: j for j in ir.joints if j.type == "fixed" and
                   composition.names[j.parent][0] != composition.names[j.child][0]}
    # The recipe's mapping may be serialized in any key order. Attach in
    # graft order so every named mount parent exists before its children.
    order = dict.fromkeys(composition.names[link.name][0] for link in ir.links)
    for name in order:
        part = composition.parts[name]
        source = None if part.composition is not None and part.composition.realization == "verbatim" else part.file("mjcf")
        key = f"{prefix}{name}"
        child = (_verbatim_composite(part, backend, visit_source=visit_source, prefix=f"{key}/")
                 if source is None else native_spec(source))
        if source is not None and part.native:
            visit_source(source, child, key)
        if source is not None and part.overrides != type(part.overrides)():
            apply_composition_overrides(child, part.unpatched_part_ir(), part.selected_part_ir(), part.overrides)
        _materialize_parent_excludes(child)
        _strip_part_keys(child)
        # Map the composed root back to the selected part's native coordinate.
        local = part_roots[name]
        root_name, prefix = _prefix(composition, name, part)
        root = child.body(local)
        if root is None:
            raise CompositionMismatch(f"{backend}: composition part {name!r} has no native root {local!r}")
        # Attach children to the body of the graft's fixed mount joint. Keep
        # a world-root child as an actual named fixed body, not a fused frame.
        mount = mount_edges.get(root_name)
        parent = spec.worldbody if mount is None else spec.body(mount.parent)
        pose = np.array((0., 0., 0., 1., 0., 0., 0.) if mount is None else (*mount.origin.position, *mount.origin.quat))
        if root == child.worldbody:
            if mount is not None:
                parent = parent.add_body(name=root_name, pos=pose[:3], quat=pose[3:])
            frame = parent.add_frame()
            world_name = parent.name
        else:
            # The source top-level body defines the part's origin, not a
            # second transform on top of the mount pose.
            inv = relative_pose(_top_level_pose(child, root), np.array([0., 0., 0., 1., 0., 0., 0.]))
            transform = compose_pose(pose, inv)
            frame = parent.add_frame(pos=transform[:3], quat=transform[3:])
            world_name = parent.name
            for joint in tuple(root.joints):
                if joint.type == int(mj.mjtJoint.mjJNT_FREE) and not any(j.name == joint.name for j in part.ir.joints):
                    child.delete(joint)
        _merge_part(spec, child, frame, prefix, world_name)

    if handle.overrides != type(handle.overrides)():
        apply_composition_overrides(spec, ir, composition.ir, handle.overrides)
    ir = composition.ir
    # Parts can expose frames entirely in their manifests. Preserve native
    # sites if present; a disagreeing site must be caught by the check.
    for frame in ir.frames:
        if spec.site(frame.name) is None:
            spec.body(frame.link).add_site(name=frame.name, pos=frame.origin.position, quat=frame.origin.quat)
    excludes = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
    for a, b in ir.collision_filter.exclude_pairs:
        if frozenset((a, b)) not in excludes:
            spec.add_exclude(bodyname1=a, bodyname2=b)
    if ir.keyframes:
        add_position_keyframes(spec, spec.compile(), ir.keyframes, ir.default_keyframe)
    return spec


def _check_composite(spec, handle, backend, *, path=None, transport_losses=()):
    from unienv_sim.assets.composition import at_default_keyframe, certify_realization
    from unienv_sim.assets._resources import source_fingerprint

    from .composition_overrides import masked_geom_names

    composition = handle.composition
    actual = at_default_keyframe(read_spec(spec))
    masked = masked_geom_names(spec, handle.overrides)
    declared = tuple(sorted(row for row in _declared_contact_pairs(composition, backend, scale=handle.overrides.scale or 1.)
                            if masked.isdisjoint(row[0])))
    realized = _native_contact_pairs(spec)
    matching = (len(declared) == len(realized) and all(a == b and np.allclose(x, y, rtol=1e-8, atol=1e-10)
                                                      for (a, x), (b, y) in zip(declared, realized)))
    diffs = () if matching else (
        f"native explicit contact pairs differ: expected {declared!r}, got {realized!r}",)
    inputs = (composition.input_fingerprints(), source_fingerprint(path, actual) if path is not None else None)
    # Native MJCF packs joints depth-first, but Part.bind gathers qpos/qvel
    # and body IDs in canonical name order. Compare that portable layout.
    handle.record_composition_check(certify_realization(composition, actual, backend, toolchain=(backend, mj.__version__),
                                                        inputs=inputs, native_differences=diffs, transport_losses=transport_losses,
                                                        state_by_name=True))

def attach_physics(parent, path, part, pose, handle, *, backend, disable_gravity=False, record_option=lambda item: None):
    from .scaling import scale_spec

    from .options import scene_option_differences

    def visit_source(path, source, subject):
        for item in scene_option_differences(path, source.option, parent.option, backend, subject):
            record_option(item)

    composition = handle.composition
    if composition is not None and composition.realization == "verbatim":
        child = _verbatim_composite(handle, backend, visit_source=visit_source)
        _check_composite(child, handle, backend)
        handle.prepare()
    else:
        child = native_spec(path)
        if handle.native:
            visit_source(path, child, handle.ir.name)
        if composition is not None:
            if composition.realization == "supplied" and handle.native and handle.overrides != type(handle.overrides)():
                from unienv_sim.assets.overrides import apply_overrides
                from .composition_overrides import apply_composition_overrides

                before = handle.unpatched_part_ir()
                after = apply_overrides(before, handle.overrides)[0]
                apply_composition_overrides(child, before, after, handle.overrides)
            _check_composite(child, handle, backend, path=path, transport_losses=handle.loss("mjcf").entries)
        elif handle.native:
            from .composition_overrides import mask_colliders

            mask_colliders(child, handle.overrides, handle.body_map)
    if backend == 'mjwarp' and any(a.kind == 'pid' for a in part.ir.actuators):
        from unienv_sim_mjwarp._pid import lower

        lower(child, part, handle)
    part.generated_geom_names = path is not None and path != handle.source_path
    if part.ir.spatial_tendon_drives and backend == 'mujoco' and composition is None and handle.native and path is not None:
        canonical = handle.canonical_source_path
        part.canonical_spatial_source = canonical is not None and path.resolve() == canonical.resolve()
    if child.flexes or child.skins:
        raise ValueError(f"mujoco: flex/skin in {part.key!r} is not supported by this backend")
    mocaps = [body.name for body in child.bodies if body.mocap]
    if mocaps:
        # Native MJCF requires mocap bodies immediately below the world.
        # Composition would reparent them under the movable entity wrapper.
        # Refuse rather than baking a potentially driven body as a fixed link.
        from unienv_sim.assets.loss_policy import ASSET_RULES

        consumer = f"{backend}:physics"
        detail = f"{consumer}: embedded mocap bodies must remain direct children of the native world: {mocaps}"
        raise SelectionError(detail, items=tuple(ASSET_RULES.decide(
            "asset.mocap.unsupported", f"entity/{part.key}/{body}", subject=body, detail=detail,
            role="physics", consumer=consumer) for body in mocaps))
    if parent.option.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT):
        _materialize_parent_excludes(child)
    scale_spec(child, part.scale, part.key)
    _materialize_mesh_fits(child, parent)
    part.body_map = {canonical: source for source, canonical in handle.body_map.items()
                     if child.body(source) is not None and child.body(canonical) is None}
    part.joint_map = {canonical: source for source, canonical in handle.joint_map.items()
                      if child.joint(source) is not None and child.joint(canonical) is None}
    # Native and verbatim MJCF variants can bypass the canonical MJCF exporter.
    if handle.native or composition is not None:
        for joint in part.ir.joints:
            if holds_friction(joint):
                native = child.joint(part.joint_map.get(joint.name, joint.name))
                if native is None:
                    raise ValueError(f"mujoco: missing native friction_hold joint for {part.key}/{joint.name}")
                native.solimp_friction = HOLD_SOLIMP
    if part.generated_geom_names:
        # An asset derivative is cached independently of the enclosing world.
        # Retime only exported portable values, never native authored solref.
        for link in part.ir.links:
            coefficients = {geom.name: geom.contact for geom in link.collisions if geom.contact.restitution is not None
                            and "solref" not in geom.contact.backends.get("mujoco", {})}
            if not coefficients:
                continue
            body = child.body(part.body_map.get(link.name, link.name))
            if body is not None:
                for geom in body.geoms:
                    name = canonical_geom_name(geom.name, generated=True, collision=True)
                    if name in coefficients:
                        _write_portable_solref(geom.solref, coefficients[name].restitution, parent.option.timestep)
    native_root = part.body_map.get(part.ir.root, part.ir.root)
    root = child.body(native_root)
    part.root_name = part.ir.root if native_root == child.worldbody.name else ""
    if composition is not None:
        _strip_part_keys(child)
        child.nkey = 0
    else:
        for key in list(child.keys):
            child.delete(key)  # canonical initial state, not asset-global keyframes
    if part.fixed and (base := part.ir.standalone_scene_base) is not None:
        # A standalone USD actor can reach MJCF through a transient free
        # joint below a massless scene origin. Weld that placement edge,
        # but leave any true internal joints and multi-actor scenes alone.
        joint = child.joint(part.joint_map.get(base.name, base.name))
        if joint is None or joint.type != int(mj.mjtJoint.mjJNT_FREE):
            raise ValueError(f"mujoco: missing native free placement joint for {part.key}/{base.name}")
        child.delete(joint)
        part.ir = part.ir.with_pinned_scene_base()
        part.pinned_scene_base = True
    _rewrite_free_joints(child, part, root)
    _restore_virtual_inertials(child, part)
    wrapper = parent.worldbody.add_body(name=part.wrapper, mocap=part.fixed, pos=pose[:3], quat=pose[3:])
    if disable_gravity:
        wrapper.gravcomp = 1.
        for body in child.bodies:
            if body != child.worldbody:
                body.gravcomp = 1.
        for joint in child.joints:
            # An explicit scene override cancels gravity regardless of actuator force limits.
            joint.actgravcomp = False
    if not part.fixed:
        wrapper.add_freejoint(name=part.wrapper + ":free", align=False)
    frame = wrapper.add_frame()
    if root is not None and not part.root_name:
        if root.parent != child.worldbody or root.joints or (root.frame is not None and composition is None):
            raise ValueError(f"mujoco: canonical root of {part.key!r} must be a top-level fixed body or world")
        # The verbatim root may already have a frame that normalizes its
        # authored placement. Remove only its residual in asset coordinates.
        offset = relative_pose(_top_level_pose(child, root), np.array([0., 0., 0., 1., 0., 0., 0.]))
        frame.pos, frame.quat = offset[:3], offset[3:]
    # World-level excludes/actuators/assets must come with the tree, not just its bodies.
    _merge_part(parent, child, frame, part.prefix, part.wrapper if part.root_name else "world")


def _rewrite_free_joints(child, part, root):
    movable = {part.joint_map.get(j.name, j.name): j for j in part.ir.movable_joints}
    for j in list(child.joints):
        if j.type == int(mj.mjtJoint.mjJNT_FREE):
            canonical = movable.get(j.name)
            if root is not None and j.parent == root and canonical is None:
                child.delete(j)  # native free base is represented by the scene wrapper
            elif canonical is not None and canonical.type == "floating":
                body, name = j.parent, j.name
                # Re-express a native top-level free joint as relative translation
                # and a ball so MjSpec can attach it under the entity placement.
                labels = tuple(f"{name}__local_{i}" for i in range(3))
                if any(child.joint(label) is not None for label in labels):
                    raise ValueError(f"mujoco: reserved floating-joint name collision on {part.key}/{name}")
                child.delete(j)
                # Unlike <freejoint/>, these replacement joints would inherit
                # the asset's defaults (e.g. limited=true with no range).
                params = dict(limited=False, damping=canonical.damping,
                              armature=canonical.armature, frictionloss=canonical.friction)
                for label, axis in zip(labels, np.eye(3)):
                    body.add_joint(name=label, type=mj.mjtJoint.mjJNT_SLIDE, axis=axis, **params)
                body.add_joint(name=name, type=mj.mjtJoint.mjJNT_BALL, **params)
                part.floating[canonical.name] = labels
            else:
                raise ValueError(f"mujoco: unmapped free joint {j.name!r} in {part.key!r}")


def _restore_virtual_inertials(child, part):
    # MuJoCo's XML writer may omit the tiny inertial authored by the exporter
    # for an intermediate link; restore it when the link is a real native body.
    for link in part.ir.links:
        body = child.body(part.body_map.get(link.name, link.name))
        if (is_virtual_link(link.name) and link.inertial is None
                and body is not None and body.joints and not body.geoms and not body.explicitinertial):
            body.mass = 1e-8 * part.scale**3
            body.inertia, body.ipos = (1e-10 * part.scale**5,) * 3, (0.,) * 3
            body.explicitinertial = True
