"""Independent, native MJCF reference for the one-step equality probe."""

import json
from dataclasses import MISSING, fields
from hashlib import sha256
from itertools import product
from math import isfinite
from numbers import Real
from os.path import relpath

import numpy as np
from unienv_interface.remote import RemoteError

from ._probe_configurations import ProbeUnavailable, active_limits, active_pairs
from ._resources import native_source_hashes, resource_files
from .importers.primitives import name_for
from .ir import file_hash
from .overrides import AssetOverrides
from ..state.fields import ROOT_POSE

MODE = 'canonical_mjcf_soft_equality'
REFERENCED_EQ = 'asset_parity.referenced_equality_oracle'
REFERENCED_SIGNATURE = 'equality_parameters.native_signature'
REFERENCED_GAP_DETAIL = 'Checked part references do not pin the loaded USD closure for the transient oracle'
_FIELDS = ('eq_type', 'eq_obj1id', 'eq_obj2id', 'eq_objtype', 'eq_active0', 'eq_data', 'eq_solref', 'eq_solimp')


def _declares_tuning(asset):
    if asset.composition is not None:
        return any(_declares_tuning(part) for part in asset.composition.parts.values())
    imported = asset._alternative_imports.get(asset._canonical_path)
    return imported is not None and imported.authored_equality_tuning


class DifferentSource(ProbeUnavailable):
    """A variant is measured against hard tangent, not another file's native solve."""


class _UnsupportedControl(ProbeUnavailable):
    """The pinned actuator cannot be converted to an independent SI drive."""


class SourceChanged(ProbeUnavailable):
    """The reference is no longer the source bound to the imported asset."""


def _digest(path):
    try:
        return file_hash(path)
    except FileNotFoundError:
        return None


def _verify_leaf(asset, path):
    imported = asset._alternative_imports.get(path)
    files = imported.native_files if imported is not None else None
    if not files or files.get(path.name) != asset.ir.provenance.source_hash:
        raise ProbeUnavailable('no complete import-time pin for canonical MJCF dependencies')
    # Hash all pinned files, including native compiler paths the XML walker may
    # not see. Also compare the walk to detect a new higher-priority include.
    deps = resource_files(path, _missing_precedence=True)
    new = {relpath(p, path.parent) for p in deps} - files.keys()
    changed = sorted(new | {name for name, digest in files.items() if _digest(path.parent / name) != digest})
    if changed:
        raise SourceChanged('canonical MJCF dependency changed after import: ' + ', '.join(changed))
    manifest = asset.manifest
    if manifest is not None and (manifest.hashes or manifest.resolved_digest):
        for name, digest in files.items():
            if digest is None:  # E.g. a missing include search candidate or ignored OBJ mtllib.
                continue
            try:
                relative = (path.parent / name).resolve().relative_to(manifest.path.parent).as_posix()
            except ValueError:
                raise SourceChanged(f'canonical MJCF dependency is outside the pinned package: {name}') from None
            if manifest.hashes.get(relative, '').lower() != digest:
                raise SourceChanged(f'canonical MJCF dependency does not match the release manifest: {relative}')
    return files


def _gain_patches(asset):
    """Only exact, static gain edits of existing native position drives are modeled."""
    overrides = asset.overrides
    if overrides == AssetOverrides():
        return {}
    if asset.composition is None or overrides != AssetOverrides(actuators=overrides.actuators):
        raise ProbeUnavailable('soft equality reference only supports composed native position gain overrides')
    patches = {}
    for joint, override in overrides.actuators.items():
        values = {f.name: value for f in fields(override) if (value := getattr(override, f.name)) is not None}
        if (not isinstance(joint, str) or values.pop('kind', 'position') != 'position'
                or values.keys() - {'kp', 'kd'}
                or any(isinstance(v, bool) or not isinstance(v, Real) or not isfinite(v)
                       or (v <= 0. if k == 'kp' else v < 0.) for k, v in values.items())):
            raise ProbeUnavailable(f'unsupported native position gain override on {joint!r}')
        patches[joint] = {k: float(v) for k, v in values.items()}
    return patches


def _apply_gain_patches(mj, spec, patches, *, newton_overrides=None):
    """Apply authored SI gains directly to the independent native graft.

    Preserve native transmission, control/force limits and equality parameters.
    Do not use the loaded adapter's actuator patcher as the oracle.
    """
    for joint, gains in patches.items():
        drives = [a for a in spec.actuators if a.target == joint and a.trntype == mj.mjtTrn.mjTRN_JOINT]
        if len(drives) != 1:
            raise ProbeUnavailable(f'native position gain override needs one existing joint drive on {joint!r}')
        drive = drives[0]
        gear, kp = float(drive.gear[0]), float(drive.gainprm[0])
        # A packaged Newton graft may explicitly convert a plain unit motor
        # to a position drive. Use the same MjSpec conversion as MuJoCo's
        # apply_composition_overrides (gear and control scale both one).
        if (newton_overrides and newton_overrides[joint].kind == 'position' and gains.keys() == {'kp', 'kd'}
                and drive.dyntype == mj.mjtDyn.mjDYN_NONE and drive.gaintype == mj.mjtGain.mjGAIN_FIXED
                and drive.biastype == mj.mjtBias.mjBIAS_NONE and drive.delay == 0. and gear == kp == 1.
                and drive.ctrllimited != mj.mjtLimited.mjLIMITED_TRUE and not np.any(drive.ctrlrange)):
            drive.set_to_position(kp=gains['kp'], kv=gains['kd'])
            continue
        if (drive.dyntype != mj.mjtDyn.mjDYN_NONE or drive.gaintype != mj.mjtGain.mjGAIN_FIXED
                or drive.biastype != mj.mjtBias.mjBIAS_AFFINE or drive.delay != 0.
                or not isfinite(gear) or gear == 0. or not isfinite(kp) or kp <= 0.
                or drive.biasprm[0] != 0. or drive.biasprm[1] != -kp
                or ('kp' in gains and 'kd' not in gains and drive.biasprm[2] > 0.)):
            raise ProbeUnavailable(f'unsupported stateless joint position drive for gain override on {joint!r}')
        if 'kp' in gains:
            drive.gainprm[0] = gains['kp'] / gear**2
            drive.biasprm[1] = -drive.gainprm[0]
        if 'kd' in gains:
            drive.biasprm[2] = -gains['kd'] / gear**2


def _in_memory_recipe(asset):
    return asset.composition is not None and (asset.manifest is None or asset.manifest.composition is None)


def needs_graft_proof(asset):
    """Newton needs the loaded USD closure for every composed equality solve."""
    return asset.composition is not None and bool(asset.ir.couplings or asset.ir.loop_closures)


def allows_signature_fallback(asset):
    """Only published, unpatched direct references have a signature-only route."""
    return (asset.composition is not None and not _in_memory_recipe(asset) and not asset.overrides.actuators
            and all(part.composition is None for part in asset.composition.parts.values()))


def _pin_memory_recipe(asset, inputs, checks):
    """Pin only the runtime graft root. The recursive pins still verify all part files."""
    from .composition import _document

    parts = dict(asset.composition.parts)
    digests = {}
    for slot, part in parts.items():
        if part.manifest is None or not part.manifest.resolved_digest:
            raise ProbeUnavailable(f'Newton graft needs a digest-pinned recipe part: {slot}')
        digests[slot] = part.manifest.resolved_digest

    def fingerprint():
        # Bind slots by package digest rather than serialized local paths.
        form = _document(asset.composition)
        form['parts'] = digests
        doc = {'composition': form, 'overrides': asset.overrides.to_dict()}
        return sha256(json.dumps(doc, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    digest = fingerprint()

    def verify():
        # Recursive checks refer to the original assets even if a slot is replaced.
        if (asset.composition is None or asset.composition.parts != parts or fingerprint() != digest):
            raise SourceChanged('in-memory composition changed after pinning')
        for slot, part in parts.items():
            if part.manifest is None or part.manifest.resolved_digest != digests[slot]:
                raise SourceChanged(f'Newton graft recipe part digest differs: {slot}')

    inputs.append({'part': [], 'recipe': {'<in-memory>': digest}, 'recipe_source': 'in_memory',
                   'part_digests': digests})
    checks.append(verify)


def _check_graft_recipe(asset, raw):
    """Bind the in-memory mounts, gain edits and part identities to the checked document."""
    from ..scene._codec import decode
    from .composition import Mount

    doc = json.loads(raw)
    form, recipe = doc.get('composition', doc), asset.composition
    if (recipe.root != form['root'] or recipe.parts.keys() != form['parts'].keys()
            or recipe.mounts != decode(form['mounts'], tuple[Mount, ...])
            or asset.overrides != AssetOverrides.from_dict(doc.get('overrides', {}))):
        raise ProbeUnavailable('Newton graft needs the original recipe mounts and position gains')
    for slot, part in recipe.parts.items():
        ref, manifest = form['parts'][slot], part.manifest
        # Catalog.recipe_tree rewrites verified refs to absolute manifest paths
        # and re-pins each scratch composition. _pin verifies those hashes too.
        if manifest is not None and ref == str(manifest.path):
            continue
        if not isinstance(ref, str) or '#sha256:' not in ref or manifest is None or not manifest.resolved_digest:
            raise ProbeUnavailable(f'Newton graft needs a digest-pinned recipe part: {slot}')
        if ref.rsplit('#', 1)[1] != manifest.resolved_digest:
            raise SourceChanged(f'Newton graft recipe part digest differs: {slot}')


def _pin_newton_graft(handle, observed, inputs, checks):
    """Recheck the actual self-contained USD exports used by the strict realization."""
    proof, recipe = observed.get('graft_usd'), handle.composition
    if (not proof or recipe is None or observed.get('realization') !=
            {'status': 'passed', 'differences': [], 'native_differences': []}):
        raise ProbeUnavailable('Newton graft needs strict realization and loaded USD closure evidence')
    referenced = recipe.realization == 'verbatim'
    exports = recipe.parts if referenced else {'': handle}
    if (referenced != handle.native or not isinstance(proof.get('files'), dict)
            or proof['files'].keys() != exports.keys() or referenced != bool(proof.get('anonymous_root_sha256'))):
        raise ProbeUnavailable('Newton graft USD realization does not match the loaded layers')
    for slot, part in exports.items():
        selection = part.provenance
        if part.native or not selection or selection.target != 'usd' or selection.resolved_path is None:
            raise ProbeUnavailable('Newton graft needs generated physics USDs from the canonical parts')

        def verify(path=selection.resolved_path, digest=proof['files'][slot]):
            try:
                files = native_source_hashes(path)
            except FileNotFoundError as exc:
                raise SourceChanged('loaded Newton graft USD is missing') from exc
            if files.get(path.name) != digest:
                raise SourceChanged('loaded Newton graft USD changed after realization')
            if len(files) != 1:
                raise ProbeUnavailable('Newton graft needs self-contained USD exports')

        verify()
        checks.append(verify)
    inputs.append({'part': [], 'graft_usd': proof})


def _pin(asset, realized, prefix, inputs, checks, *, newton=False, supplied=None, signature_only=False, graft=False):
    """Bind the original recipe and all native leaf files, not a selected derivative."""
    gains = _gain_patches(asset)
    if gains:
        if (newton and not graft) or signature_only:
            raise ProbeUnavailable('referenced USD equality probe does not apply actuator overrides')
        inputs.append({'part': list(prefix), 'actuator_gain_overrides': gains})
    manifest = asset.manifest
    memory_recipe = graft and not prefix and _in_memory_recipe(asset)
    if graft:
        if ((not memory_recipe and (manifest is None or not manifest.hashes))
                or asset.has_alternatives or asset._alias_manifest
                or realized._asset is not asset or realized.body_map or realized.joint_map or realized.ir != asset.ir):
            raise ProbeUnavailable('Newton graft needs unaliased canonical manifest-pinned parts')
        if asset.composition is not None:
            route = realized.composition
            if ((not memory_recipe and not manifest.composition) or not route or not route.strict or route.replaying
                    or route.realization not in ('generated', 'verbatim') or realized.supplied
                    or route.parts.keys() != asset.composition.parts.keys()):
                raise ProbeUnavailable('Newton graft needs strict unreplayed recipes without supplied variants')
    if signature_only and (realized is not None or manifest is None or not manifest.hashes or
                           (asset.composition is not None and manifest.composition is None)):
        raise ProbeUnavailable('signature-only comparison needs a manifest-pinned recipe and MJCF leaves')
    if (recipe := asset.composition) is not None:
        if newton:
            if not prefix and not graft:
                realized = _pin_newton_usd(asset, realized, supplied, inputs, checks)
        elif not signature_only and (realized.composition is None or realized.composition.realization != 'verbatim'):
            raise DifferentSource('loaded composition does not use the canonical native part tree')
        if memory_recipe:
            _pin_memory_recipe(asset, inputs, checks)
        elif manifest is not None and manifest.composition is not None and manifest.hashes:
            path = manifest.composition
            name = path.relative_to(manifest.path.parent).as_posix()
            def verify_recipe(name=name):
                try:
                    raw = path.read_bytes()
                except FileNotFoundError as exc:
                    raise SourceChanged(f'canonical recipe is missing: {name}') from exc
                want = manifest.hashes.get(name, '').lower()
                if sha256(raw).hexdigest() != want:
                    raise SourceChanged(f'canonical recipe does not match the release manifest: {name}')
                if graft:
                    _check_graft_recipe(asset, raw)
                if not signature_only:
                    return {name: want}
                # Catalog materializes the same pinned recipe under different
                # temporary paths on verification/reuse. Bind the recipe structure
                # here and each part's file hashes under its own slot below.
                doc = json.loads(raw)
                form = doc.get('composition', doc)
                form['parts'] = dict.fromkeys(form['parts'])
                return {name: sha256(json.dumps(doc, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}
            inputs.append({'part': list(prefix), 'recipe': verify_recipe()})
            checks.append(verify_recipe)
        for name, part in recipe.parts.items():
            _pin(part, realized.composition.parts[name] if realized is not None else None, (*prefix, name),
                 inputs, checks, newton=newton, signature_only=signature_only, graft=graft)
        return
    path = asset._canonical_path
    if path is None or asset.ir.provenance is None or asset.ir.provenance.source_format != 'mjcf':
        raise ProbeUnavailable('canonical component has no native MJCF file')
    if realized is not None and (realized.input_path != path or realized.body_map or realized.joint_map
                                 or (realized.native if newton else not realized.native)):
        raise DifferentSource('loaded source or aliases differ from the pinned canonical MJCF source')
    def verify_source():
        return _verify_leaf(asset, path)
    inputs.append({'part': list(prefix), 'files': verify_source()})
    checks.append(verify_source)


def _pin_newton_usd(asset, realized, report, inputs, checks):
    # Only a strict supplied realization (not a variant or a replay fallback)
    # can stand in for the recipe here. The oracle itself still compiles MJCF.
    recipe = realized.composition
    row = (report or {}).get('supplied')
    path, manifest = realized.input_path, asset.manifest
    if (recipe is None or recipe.realization != 'supplied' or not recipe.strict or not realized.native
            or recipe.replaying or not row or report['status'] != 'passed' or report['native_differences']
            or path is None or manifest is None or not manifest.hashes
            or realized.provenance is None or realized.provenance.target != 'usd'
            or row['source_key'] != realized.source_key or realized.body_map or realized.joint_map):
        raise ProbeUnavailable('Newton reference needs a strict pinned supplied USD realization of the canonical recipe')

    def verify_usd():
        files = native_source_hashes(path)
        if not files or files != row['files']:
            raise SourceChanged('loaded Newton USD dependency changed after the realization check')
        for name, digest in files.items():
            source = (path.parent / name).resolve()
            if (not source.is_relative_to(manifest.path.parent) or
                    manifest.hashes.get(source.relative_to(manifest.path.parent).as_posix(), '').lower() != digest):
                raise SourceChanged(f'loaded Newton USD dependency does not match the release manifest: {name}')
        return files

    inputs.append({'part': [], 'supplied_usd': verify_usd(), 'source_key': row['source_key']})
    checks.append(verify_usd)
    # Nothing in the supplied USD consumes a separately selected recipe leaf.
    return None


def _native_spec(mj, asset, *, newton=False):
    if (recipe := asset.composition) is None:
        spec = mj.MjSpec.from_file(str(asset._canonical_path))
        # The importer derives stable names from the native index for anonymous
        # DoFs and drives. Assign these in each leaf before adding recipe prefixes.
        for kind, elements in (('joint', spec.joints), ('actuator', spec.actuators), ('body', spec.bodies)):
            used = {element.name for element in elements if element.name}
            for i, element in enumerate(elements):
                if not element.name:
                    element.name = name_for(f'__mj_{kind}_{i}', used)
        return spec

    # Compile the original leaf files, grafting only the recipe's fixed SE(3)
    # transforms and supported native gain edits. No adapters, selected IR
    # export, runtime merge, or controller binding participates. Limit this path to world-rooted fixed parts; a
    # free or rebased native root needs a separate reference construction.
    spec = mj.MjSpec()
    spec.copy_during_attach = True
    attached = set()
    mounts = {m.child: m for m in recipe.mounts}
    joints = {j.name: j for j in asset.ir.joints}
    while len(attached) < len(recipe.parts):
        ready = [name for name in recipe.parts if name not in attached and
                 (name == recipe.root or mounts[name].parent in attached)]
        if not ready:
            raise ProbeUnavailable('canonical native recipe has an unresolved mount')
        for name in ready:
            part = recipe.parts[name]
            if part.ir.root != 'world':
                raise ProbeUnavailable('native reference requires world-rooted composition parts')
            child = _native_spec(mj, part, newton=newton)
            for key in tuple(child.keys):
                child.delete(key)  # The probe supplies its own qpos and controls.
            prefix, body = '', spec.worldbody
            if name != recipe.root:
                prefix = mounts[name].prefix
                edge = joints[prefix + 'mount']
                body = spec.body(edge.parent).add_body(name=edge.child, pos=edge.origin.position,
                                                      quat=edge.origin.quat)
            # A reference to an attached part's world means its mount body.
            # MjSpec retains the literal "world" for these special endpoints.
            for row in child.equalities:
                if row.objtype == mj.mjtObj.mjOBJ_BODY and (
                        'world' in (row.name1, row.name2) or not row.name2) and body != spec.worldbody:
                    raise ProbeUnavailable('native reference cannot move a world-anchored equality into a mount')
            if body != spec.worldbody and any('world' in (e.bodyname1, e.bodyname2) for e in child.excludes):
                raise ProbeUnavailable('native reference cannot move a world-body exclusion into a mount')
            spec.attach(child, prefix=prefix, frame=body.add_frame())
            attached.add(name)
    _apply_gain_patches(mj, spec, _gain_patches(asset),
                        newton_overrides=asset.overrides.actuators if newton else None)
    return spec


def _pin_source_root(mj, spec, root):
    """Reproduce an isolated entity placement with only native MjSpec edits."""
    if len(spec.worldbody.bodies) != 1 or spec.worldbody.geoms or spec.worldbody.sites or any(b.mocap for b in spec.bodies):
        raise ProbeUnavailable('reference pin needs one isolated, non-mocap source body')
    body = spec.worldbody.bodies[0]
    free = [joint for joint in spec.joints if joint.type == mj.mjtJoint.mjJNT_FREE]
    if body.name != root or len(free) != 1 or len(body.joints) != 1 or free[0].parent != body:
        raise ProbeUnavailable('reference pin does not match the unique source root free joint')

    source = spec.compile()
    if source.nflex or source.nplugin:
        raise ProbeUnavailable('reference pin requires a rigid source without flexes or native plugins')
    excludes = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
    if not source.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT):
        # Preserve the source's implicit exclusions before the free root's
        # weld island becomes static. The isolated G7 scene disables native
        # automatic parent filtering so these must become explicit pairs.
        groups = {}
        for body_id, (offset, count, island) in enumerate(
                zip(source.body_geomadr, source.body_geomnum, source.body_weldid)):
            if island and count:
                geoms = slice(offset, offset + count)
                if np.any(source.geom_contype[geoms] | source.geom_conaffinity[geoms]):
                    groups.setdefault(int(island), []).append(source.body(body_id).name)
        for island, names in groups.items():
            parent = source.body_weldid[source.body_parentid[island]]
            for pair in product(names, groups.get(int(parent), ())):
                if frozenset(pair) not in excludes:
                    spec.add_exclude(bodyname1=pair[0], bodyname2=pair[1])
    # Keyframes are not replayed; G7 supplies the full qpos and control vector.
    removed = free[0].name
    spec.delete(free[0])
    for key in tuple(spec.keys):
        spec.delete(key)
    # Runtime places this body at the entity origin, not at its XML spawn pose.
    # Normalize only the root; its descendants and scalar joint frames stay put.
    body.pos, body.quat = (0., 0., 0.), (1., 0., 0., 0.)
    body.alt.type = mj.mjtOrientation.mjORIENTATION_QUAT
    return removed


def _loaded_root_pin(mj, part, host, model, equalities):
    """Observe the rebuilt model, not just the requested fixed-base flag."""
    impl = getattr(model, '_impl', None)
    if not part.fixed or host.nflex or model.nflex or host.nplugin or getattr(impl if impl is not None else model, 'nplugin', 0):
        return None  # Native plugins can affect the solver without a checked endpoint.
    root = part.body_id(host, part.ir.root)
    wrapper = part.root
    if root == wrapper or wrapper <= 0 or root <= 0:
        return None  # The explicitly supported pin is the isolated MJCF entity.

    def get(field, compiled=model):
        raw = getattr(compiled, field)
        return raw.numpy() if hasattr(raw, 'numpy') else np.asarray(raw)

    def pose(i):
        xyz, quat = get('body_pos'), get('body_quat')
        if xyz.ndim == 3:
            xyz, quat = xyz[0], quat[0]
        return np.r_[xyz[i], quat[i]]

    parent, joints, mocap = (get(field) for field in ('body_parentid', 'body_jntnum', 'body_mocapid'))
    identity = np.asarray([0., 0., 0., 1., 0., 0., 0.])
    if (parent[root] != wrapper or parent[wrapper] != 0 or joints[root] or joints[wrapper]
            or mocap[wrapper] < 0 or mocap[root] >= 0
            or not np.allclose(pose(root), identity, rtol=0, atol=1e-7)
            or not np.allclose(pose(wrapper), identity, rtol=0, atol=1e-7)):
        return None
    # In the isolated probe every other native body belongs to the source
    # subtree. An unrelated static body need not change nq/nv, but can still
    # participate in contacts. Read the solver topology, not the scene spec.
    subtree = {root}
    for body_id in range(1, len(parent)):
        if body_id in (root, wrapper):
            continue
        if parent[body_id] not in subtree or mocap[body_id] >= 0:
            return None
        subtree.add(body_id)
    # A body ID may be a parent, owner, or target. Derive the list from
    # compiled model fields so newly introduced body references are checked
    # too. The two scaffold parent edges were accounted for above; no
    # outside reference is allowed from an actual solver element. Also
    # inspect host-only arrays (e.g. skins that aren't in the GPU model).
    runtime_fields = set()
    blocks = (host,) if model is host else (host, model)
    if impl is not None:
        blocks += (impl,)
    for compiled in blocks:
        names = {field for field in dir(compiled) if field.endswith('bodyid')}
        if compiled is not host or model is host:
            runtime_fields.update(names)
        for field in names:
            ids = get(field, compiled)
            if field == 'mocap_bodyid':
                # Warp materializes MuJoCo's inverse body_mocapid map. Its
                # sole entry belongs to the approved placement scaffold.
                if not np.array_equal(ids, [wrapper]):
                    return None
            elif not set(ids.flat).issubset(subtree | {-1}):
                return None
    required = {'geom_bodyid', 'jnt_bodyid', 'dof_bodyid', 'site_bodyid', 'cam_bodyid', 'cam_targetbodyid'}
    # Warp also executes these bindings; JAX's lowering has no light table
    # or inverse mocap map, so check host lights above but do not require
    # JAX to expose fields it does not use.
    if type(model).__module__.startswith('mujoco_warp.') or model is not host and (
            getattr(getattr(model, 'impl', None), 'value', None) == 'warp'):
        required.update({'mocap_bodyid', 'light_bodyid', 'light_targetbodyid'})
    if not required <= runtime_fields:
        return None
    for signature in get('exclude_signature'):
        a, b = (int(signature) >> 16) & 0xffff, int(signature) & 0xffff
        if a not in subtree or b not in subtree:
            return None
    # Pair and tendon geom/site/joint references are already contained by the
    # ownership checks above. Sensors with a direct body endpoint need their
    # own check (refid -1 is the implicit global coordinate frame).
    body_types = {int(mj.mjtObj.mjOBJ_BODY), int(mj.mjtObj.mjOBJ_XBODY)}
    for kind_field, id_field in (('sensor_objtype', 'sensor_objid'), ('sensor_reftype', 'sensor_refid')):
        if any(kind in body_types and obj >= 0 and obj not in subtree
               for kind, obj in zip(get(kind_field), get(id_field))):
            return None

    # A constraint or a transmission can involve the wrapper/world without
    # owning a body. Read the runtime targets as well. Fixed tendon wraps have
    # already been covered by the joint/geom/site ownership checks.
    for kind, objtype, first, second in zip(*(equalities[k] for k in
            ('eq_type', 'eq_objtype', 'eq_obj1id', 'eq_obj2id'))):
        if kind in (int(mj.mjtEq.mjEQ_JOINT), int(mj.mjtEq.mjEQ_TENDON)):
            continue
        if objtype == mj.mjtObj.mjOBJ_BODY:
            if first not in subtree or second not in subtree:
                return None
        elif objtype != mj.mjtObj.mjOBJ_SITE:
            return None
    if not set(get('actuator_trntype')).issubset({int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT),
                                                   int(mj.mjtTrn.mjTRN_TENDON)}):
        return None
    return {'body': host.body(root).name.removeprefix(part.prefix), 'nq': int(model.nq), 'nv': int(model.nv)}


_OPTIONS = ('timestep', 'integrator', 'gravity', 'solver', 'iterations', 'ls_iterations', 'cone',
            'jacobian', 'impratio', 'disableflags', 'enableflags', 'noslip_iterations',
            'tolerance', 'ls_tolerance', 'noslip_tolerance', 'wind', 'viscosity', 'density')


def _options(opt, keys=_OPTIONS):
    return {key: np.asarray(getattr(opt, key)).tolist() for key in keys}


def _mjx_options(runtime, host):
    """Identify and check effective options, including the implementation's fields."""
    options = {}
    for block in (runtime, runtime._impl):
        for field in fields(block):
            key = field.name
            if key == '_impl':
                continue
            value = np.asarray(getattr(block, key))
            if hasattr(host, key):
                want = np.asarray(getattr(host, key))
                options[key] = want.tolist()
            elif key == 'has_fluid_params':
                want = host.density > 0 or host.viscosity > 0 or np.any(host.wind)
            elif key == 'impratio_invsqrt':
                want = host.impratio ** -.5
            elif field.default is not MISSING:
                want = field.default
            else:
                raise ProbeUnavailable(f'no canonical equivalent or default for MJX scene option: {key}')
            same = (np.allclose(value, want, rtol=1e-6, atol=0.) if value.dtype.kind == 'f'
                    else np.array_equal(value, want))
            if value.shape != np.shape(want) or not same:
                raise ProbeUnavailable(f'MJX loaded scene option differs from the native reference: {key}')
    return options


def _signature(model, fields, mj, *, prefix='', wrapper='', root='world'):
    def name(kind, index):
        if index < 0:
            return None
        value = mj.mj_id2name(model, kind, int(index))
        if value is None:
            return f'#{index}'
        return root if wrapper and value == wrapper else value.removeprefix(prefix)

    result = {}
    for i in range(model.neq):
        row = {field: values[i].tolist() for field, values in fields.items()}
        kind = {int(mj.mjtEq.mjEQ_JOINT): mj.mjtObj.mjOBJ_JOINT,
                int(mj.mjtEq.mjEQ_TENDON): mj.mjtObj.mjOBJ_TENDON}.get(row['eq_type'], row['eq_objtype'])
        row['objects'] = [name(kind, row.pop(field)) for field in ('eq_obj1id', 'eq_obj2id')]
        label = name(mj.mjtObj.mjOBJ_EQUALITY, i)
        if label in result:
            raise ProbeUnavailable(f'ambiguous native equality label: {label}')
        result[label] = row
    return result


def loaded_equalities(adapter, entity):
    """Read-only observation of the tested model, also available over hosting."""
    if adapter.backend_name == 'isaaclab-newton':
        from unienv_sim_isaaclab._newton_upstream import loaded_soft_equalities

        return loaded_soft_equalities(adapter, entity)
    import mujoco as mj

    got = adapter.native_binding(entity).model
    part = adapter._parts[entity]
    native = {field: getattr(got, field) for field in _FIELDS}
    backend = adapter.backend_name
    options = _options(got.opt)
    runtime = got
    if backend in {'mjwarp', 'mjx'}:
        runtime, state = adapter.native
        for field in _FIELDS:
            source = getattr(runtime, field)
            value = source.numpy() if backend == 'mjwarp' else np.asarray(state.parameters.get(field, source))
            native[field] = value[0] if value.ndim > native[field].ndim else value
        if backend == 'mjx':
            native['eq_active'] = np.asarray(state.data.eq_active)[0]
            options = _mjx_options(runtime.opt, got.opt)
        else:
            native['eq_active'] = state.eq_active.numpy()[0]
    else:
        native['eq_active'] = adapter.native_snapshot(0)[1].eq_active
    return {'scene_options': options, 'fixed': part.fixed, 'scale': part.scale,
            'root_pin': _loaded_root_pin(mj, part, got, runtime, native),
            'equalities': _signature(got, native, mj, prefix=part.prefix, wrapper=part.wrapper, root=part.ir.root)}


def _check_equalities(expected, actual, *, point_atol=None):
    def same(a, b):
        if a.keys() != b.keys():
            return False
        for k in a:
            if k == 'eq_data' and point_atol is not None:
                # Across MJCF/USD, compare meaningful columns rather than
                # backend padding and the unused torque scale. Point anchors
                # pass via USD float vectors, so use the existing SI bound.
                if a['eq_type'] == 0:
                    delta = np.asarray(a[k][:6]) - np.asarray(b[k][:6])
                    if not np.all(np.linalg.norm(delta.reshape(2, 3), axis=1) <= point_atol):
                        return False
                elif a['eq_type'] != 2 or not np.allclose(a[k][:5], b[k][:5], rtol=1e-6, atol=1e-14):
                    return False
            elif k in ('eq_data', 'eq_solref', 'eq_solimp'):
                if not np.allclose(a[k], b[k], rtol=1e-6, atol=1e-14):
                    return False
            elif a[k] != b[k]:
                return False
        return True
    return sorted(name for name in expected.keys() | actual.keys()
                  if name not in expected or name not in actual or not same(expected[name], actual[name]))


def referenced_signature_matches(expected, actual, *, point_atol):
    """Require complete native rows; tolerate MuJoCo version-specific unused padding."""
    if not isinstance(expected, dict) or not isinstance(actual, dict) or not expected:
        return False
    keys = set(_FIELDS) - {'eq_obj1id', 'eq_obj2id'} | {'eq_active', 'objects'}
    for row in (*expected.values(), *actual.values()):
        if not isinstance(row, dict) or row.keys() != keys or np.shape(row['objects']) != (2,):
            return False
        for field, widths in (('eq_data', ((11,), (12,))), ('eq_solref', ((2,),)), ('eq_solimp', ((5,),))):
            try:
                values = np.asarray(row[field])
                if values.shape not in widths or not np.isfinite(values).all():
                    return False
            except (TypeError, ValueError):
                return False
    return not _check_equalities(expected, actual, point_atol=point_atol)


def _newton_scene_options(opt, observed):
    # Neither options nor equalities for the solve come from runtime.
    # MJWarp 4.1 put_model: all 13 overflow bits, no deterministic reductions,
    # and no post-constraint RNE without acceleration/wrench observables.
    # SolverMuJoCo overrides run_qacc_smooth to False by default (Newton 1.9).
    couplings = {'deterministic': 0, 'run_rne_postconstraint': False, 'run_qacc_smooth': False,
                 'impratio_invsqrt': opt.impratio ** -.5, 'run_collision_detection': True,
                 'graph_conditional': True, 'broadphase': 0, 'broadphase_filter': 11,
                 'contact_sensor_maxmatch': 64, 'warn_overflow': (1 << 13) - 1}
    canon = {}
    for key, value in observed.items():
        if key in couplings:
            want = couplings[key]
        elif hasattr(opt, key):
            want = np.asarray(getattr(opt, key)).tolist()
        else:
            raise ProbeUnavailable(f'no declared counterpart for Newton solver option: {key}')
        if np.shape(value) != np.shape(want) or not np.allclose(value, want, rtol=1e-6, atol=0.):
            raise ProbeUnavailable(f'Newton loaded scene option differs from the native reference: {key}')
        canon[key] = want
    if not {'timestep', 'integrator', 'disableflags', 'run_collision_detection'} <= canon.keys():
        raise ProbeUnavailable('Newton solver did not expose its step, integrator and equality/contact flags')
    return canon


def _newton_equalities(expected, actual):
    # Newton's generated USD names are not equality names. The directed pair
    # and kind must be unique; never silently deduplicate native rows.
    def key(row):
        return row['eq_type'], tuple(row['objects'])

    aligned = {}
    for label, row in expected.items():
        matches = [name for name, got in actual.items() if key(got) == key(row)]
        if len(matches) == 1 and matches[0] not in aligned.values():
            aligned[label] = matches[0]
    actual = {label: actual[name] for label, name in aligned.items()} | {
        f'native/{name}': row for name, row in actual.items() if name not in aligned.values()}
    return actual


def _control(mj, model, drive, aid, jid):
    """Translate one SI command using only the pinned model's native actuator."""
    def unavailable():
        return _UnsupportedControl(f'unsupported stateless scalar transmission in canonical MJCF: {drive.name}')

    if (model.actuator_gaintype[aid] != int(mj.mjtGain.mjGAIN_FIXED) or
            model.actuator_dyntype[aid] != int(mj.mjtDyn.mjDYN_NONE) or
            model.actuator_biastype[aid] not in (int(mj.mjtBias.mjBIAS_NONE), int(mj.mjtBias.mjBIAS_AFFINE))):
        raise unavailable()
    target = model.actuator_trnid[aid, 0]
    trn = model.actuator_trntype[aid]
    gear, gain = model.actuator_gear[aid, 0], model.actuator_gainprm[aid, 0]
    if trn == int(mj.mjtTrn.mjTRN_TENDON):
        # Fixed tendons can include an affine follower (as on the 2F-85).
        start = model.tendon_adr[target]
        ratios = {jid: 1.}
        for i in range(model.neq):
            if (model.eq_active0[i] and model.eq_type[i] == int(mj.mjtEq.mjEQ_JOINT) and
                    model.eq_obj2id[i] == jid and not np.any(model.eq_data[i, 2:5])):
                ratios[model.eq_obj1id[i]] = model.eq_data[i, 1]
        slope = 0.
        for i in range(start, start + model.tendon_num[target]):
            if model.wrap_type[i] != int(mj.mjtWrap.mjWRAP_JOINT) or model.wrap_objid[i] not in ratios:
                raise unavailable()
            slope += model.wrap_prm[i] * ratios[model.wrap_objid[i]]
        gear *= slope
    elif trn not in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT)) or target != jid:
        raise unavailable()
    if gear == 0. or gain == 0.:
        raise unavailable()
    if drive.kind == 'effort':
        return 1. / (gear * gain)
    bias = -model.actuator_biasprm[aid, 1 if drive.kind == 'position' else 2]
    if not bias or model.actuator_biastype[aid] != int(mj.mjtBias.mjBIAS_AFFINE):
        raise unavailable()
    return gear * bias / gain


def _apply_requested(mj, opt, backend, requested):
    """Translate only representable constructor settings to the independent CPU solve."""
    values = dict(requested)
    values.pop('timestep', None)  # Already scheduled by the probe clock.
    if backend == 'isaaclab-newton':
        solver = dict(values.pop('solver', {}))
        for field, enum, prefix in (('integrator', mj.mjtIntegrator, 'mjINT_'),
                                    ('solver', mj.mjtSolver, 'mjSOL_'), ('cone', mj.mjtCone, 'mjCONE_')):
            if field in solver:
                setattr(opt, field, getattr(enum, prefix + solver.pop(field).upper()))
        for field in ('iterations', 'ls_iterations', 'ccd_iterations', 'impratio'):
            if field in solver:
                setattr(opt, field, solver.pop(field))
        if values.pop('newton_nativeccd', False):
            opt.disableflags &= ~int(mj.mjtDisableBit.mjDSBL_NATIVECCD)
        if solver.pop('enable_multiccd', False):
            opt.disableflags &= ~int(mj.mjtDisableBit.mjDSBL_MULTICCD)
        if 'tolerance' in solver:
            # mujoco_warp/_src/io.py:put_model clamps the float32 solver tolerance.
            opt.tolerance = max(1e-6, solver.pop('tolerance'))
        values.update({f'solver.{key}': value for key, value in solver.items()})
    else:
        from unienv_sim_mujoco.options import apply

        if values.get('substeps') == 1:
            values.pop('substeps')
        native = values.pop('option', {})
        # Native groups override legacy top-level adapter fields at construction.
        adapter = {k: values.pop(k) for k in ('integrator', 'solver', 'cone', 'impratio',
                                               'iterations', 'ls_iterations') if k in values}
        try:
            apply(mj, opt, {**adapter, **native}, backend)
        except (TypeError, ValueError, AttributeError) as exc:
            raise ProbeUnavailable(f'cannot apply requested options to the CPU reference: {exc}') from exc
    if values:
        raise ProbeUnavailable(f'no CPU MuJoCo reference equivalent for {backend} options: {sorted(values)}')


def _reference_options(mj, asset, backend, step, requested=None):
    # Independently declare the G7 scene. Never use runtime settings as the oracle.
    opt = mj.MjSpec().option
    opt.timestep, opt.gravity = step, (0., 0., 0.)
    opt.integrator, opt.solver = mj.mjtIntegrator.mjINT_IMPLICITFAST, mj.mjtSolver.mjSOL_NEWTON
    opt.cone = mj.mjtCone.mjCONE_PYRAMIDAL
    if backend == 'isaaclab-newton':
        # SolverMuJoCo 1.9 exports exclusions, disabling the implicit parent
        # filter. Lab disables multiCCD; the adapter prefers primitive box-box.
        opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT | mj.mjtDisableBit.mjDSBL_MULTICCD
                                | mj.mjtDisableBit.mjDSBL_NATIVECCD)
        opt.tolerance = 1e-6  # SolverMuJoCo convergence default, independent of readback
    else:
        opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
        if backend != 'mjx' and any(j.friction > 0. for j in asset.ir.movable_joints):
            opt.noslip_iterations = 3
    if requested:
        _apply_requested(mj, opt, backend, requested)
    return opt


def _isolated_options(mj, asset, initial, observed, backend, step, requested=None):
    if not np.allclose(initial[ROOT_POSE][0], [0., 0., 0., 1., 0., 0., 0.], rtol=0., atol=1e-12):
        raise ProbeUnavailable('soft equality reference needs an isolated, unplaced asset')
    opt = _reference_options(mj, asset, backend, step, requested)
    if backend == 'isaaclab-newton':
        runtime = observed['scene_options']
        if requested and 'initial_solver_dt' in observed:
            runtime = {**runtime, 'timestep': observed['initial_solver_dt']}
        want_options = _newton_scene_options(opt, runtime)
    else:
        want_options = _options(opt, observed['scene_options'])
        if observed['scene_options'] != want_options:
            raise ProbeUnavailable('loaded scene options differ from the native G7 scene')
    if not observed['fixed'] or observed['scale'] != 1.:
        raise ProbeUnavailable('soft equality reference requires a fixed, unscaled probe')
    return opt, want_options


def _compile_isolated(mj, asset, opt, observed, checks, *, newton, isolated_root_pin=False):
    pin = None
    try:
        spec = _native_spec(mj, asset, newton=newton)
        if isolated_root_pin:
            expected = {'body': asset.ir.root, 'nq': len(asset.ir.movable_joints), 'nv': len(asset.ir.movable_joints)}
            if newton or asset.composition is not None or observed.get('root_pin') != expected:
                raise ProbeUnavailable('loaded model does not expose the matching isolated native root pin and DoF counts')
            pin = {**expected, 'source_free_joint': _pin_source_root(mj, spec, asset.ir.root)}
        existing = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
        for a, b in asset.ir.collision_filter.exclude_pairs:
            if frozenset((a, b)) not in existing:
                spec.add_exclude(bodyname1=a, bodyname2=b)
        spec.option = opt
        spec.compiler.fusestatic = False
        spec.compiler.alignfree = False
        model = spec.compile()
    except (ValueError, OSError, KeyError, AttributeError) as exc:
        raise ProbeUnavailable(f'plain MuJoCo could not compile the pinned recipe: {exc}') from exc
    for verify in checks:  # Also reject a source which changed during the independent native compile.
        verify()
    return model, pin


def checked_referenced_usd(handle, report):
    """Inspect the actual built handle, not a client's proposed realization."""
    if (recipe := handle.composition) is None:
        return False  # A standalone hosted FileHandle has no AssetHandle provenance.
    selection = handle.provenance
    return bool(recipe.realization == 'verbatim' and recipe.strict and not recipe.replaying
                and handle.native and not handle.body_map and not handle.joint_map
                and handle.overrides == AssetOverrides() and selection and selection.target == 'usd' and selection.resolved_path is None
                and report == {'status': 'passed', 'differences': [], 'native_differences': []}
                and all(p.composition is None and p.provenance and p.provenance.target == 'usd'
                        and not p.native and p.input_path is not None and p.input_path == p._asset._canonical_path
                        and not p.body_map and not p.joint_map and p.overrides == AssetOverrides()
                        for p in recipe.parts.values()))


def pinned_referenced_signature(asset, *, step, requested=None):
    """Independently compile pinned MJCF equality data, without constructing a transient oracle."""
    import mujoco as mj

    if not needs_graft_proof(asset):
        raise ProbeUnavailable('signature-only comparison requires an assembled recipe with equalities')
    opt = _reference_options(mj, asset, 'isaaclab-newton', step, requested)
    sources, checks = [], []
    _pin(asset, None, (), sources, checks, signature_only=True)
    model, _ = _compile_isolated(mj, asset, opt, {}, checks, newton=True)
    fields = {key: getattr(model, key) for key in _FIELDS}
    expected = _signature(model, {**fields, 'eq_active': mj.MjData(model).eq_active}, mj)
    if not expected:
        raise ProbeUnavailable('signature-only comparison requires a canonical equality')
    return expected, sorted(sources, key=lambda source: source['part'])


def _referenced_signature(a, asset, entity, initial, observed, step, *, reason):
    import mujoco as mj

    requested = a.evidence.get('physics_options')
    _isolated_options(mj, asset, initial, observed, 'isaaclab-newton', step, requested)
    expected, sources = pinned_referenced_signature(asset, step=step, requested=requested)
    actual = _newton_equalities(expected, observed['equalities'])
    a.evidence[REFERENCED_SIGNATURE] = {'canonical_sources': sources, 'expected': expected, 'actual': actual}
    match = referenced_signature_matches(expected, actual, point_atol=a.tol.position_m)
    a.item(REFERENCED_SIGNATURE, entity, 'passed' if match else 'failed', expected=expected, actual=actual,
           cause=None if match else 'asset_defect', detail='native equality topology and tuning match canonical' if match else
           'native equality topology or tuning differs from canonical')
    a.evidence['transient_oracle']['reason'] = reason
    if match:
        # Only finish_referenced_equality may certify the gap after drive measurement.
        a.item('equality_parameters', entity, 'unavailable', detail=REFERENCED_GAP_DETAIL)


def finish_referenced_equality(a):
    """Certify the *gap*, not the transient, only after all drive observations."""
    drives = len(a.ir.actuators)
    if (a.backend != 'isaaclab-newton' or not drives or a.counts[REFERENCED_SIGNATURE, 'passed'] != 1
            or a.counts['actuator_response', 'passed'] != drives
            or any(item['check'] == 'actuator_response' for item in a.items)):
        return
    for item in a.items:
        if (item['check'] == 'equality_parameters' and item['status'] == 'unavailable'
                and item['detail'] == REFERENCED_GAP_DETAIL):
            item.update(cause='coverage', ledger_key=REFERENCED_EQ)


class SoftEqualityReference:
    def __init__(self, asset, world, entity, initial, observed, *, backend, step, tolerance, isolated_root_pin=False,
                 requested=None):
        import mujoco as mj

        self.mj = mj
        opt, want_options = _isolated_options(mj, asset, initial, observed, backend, step, requested)
        newton = backend == 'isaaclab-newton'
        inputs, checks = [], []
        handle = world.physics_assets[entity]
        graft = newton and needs_graft_proof(asset) and not handle.supplied
        if graft:
            _pin_newton_graft(handle, observed, inputs, checks)
        _pin(asset, handle, (), inputs, checks, newton=newton, supplied=observed.get('realization'), graft=graft)
        model, pin = _compile_isolated(mj, asset, opt, observed, checks, newton=newton, isolated_root_pin=isolated_root_pin)
        self.model, self.data = model, mj.MjData(model)
        joint_order = [j.name for j in asset.ir.movable_joints]
        jids = [mj.mj_name2id(model, mj.mjtObj.mjOBJ_JOINT, name) for name in joint_order]
        if (-1 in jids or model.nq != len(jids) or model.nv != len(jids) or
                any(model.jnt_type[j] not in (int(mj.mjtJoint.mjJNT_SLIDE), int(mj.mjtJoint.mjJNT_HINGE)) for j in jids)):
            raise ProbeUnavailable('canonical MJCF does not match the named scalar probe coordinates')
        self.q, self.v = model.jnt_qposadr[jids], model.jnt_dofadr[jids]
        drives = asset.ir.actuators
        self.aids = [mj.mj_name2id(model, mj.mjtObj.mjOBJ_ACTUATOR, d.name) for d in drives]
        if -1 in self.aids or model.nu != len(self.aids):
            raise ProbeUnavailable('canonical MJCF does not match the named probe actuators')
        self.scales = [_control(mj, model, drive, aid, jids[joint_order.index(drive.joint)])
                       for drive, aid in zip(drives, self.aids)]
        if graft:
            for drive, aid in zip(drives, self.aids):
                if drive.kind == 'position':
                    gains = -model.actuator_biasprm[aid, 1:3] * model.actuator_gear[aid, 0] ** 2
                    if drive.kp is None or drive.kd is None or not np.allclose(
                            gains, [drive.kp, drive.kd], rtol=1e-12, atol=0.):
                        raise ProbeUnavailable(f'canonical graft position gains differ for {drive.name}')
        expected = {field: getattr(model, field) for field in _FIELDS}
        expected['eq_active'] = self.data.eq_active
        self.expected_constraints = _signature(model, expected, mj)
        self.native_constraints = (_newton_equalities(self.expected_constraints, observed['equalities'])
                                   if newton else observed['equalities'])
        self.changed = _check_equalities(self.expected_constraints, self.native_constraints,
                                         point_atol=tolerance.position_m if newton else None)
        self.evidence = {'mode': MODE, 'construction': 'plain_mujoco_pinned_files', 'mujoco_version': mj.__version__,
                         'timestep_s': opt.timestep, 'integrator': mj.mjtIntegrator(int(opt.integrator)).name,
                         'scene_options': want_options, 'canonical_sources': inputs, 'joint_order': joint_order,
                         'canonical_equalities': self.expected_constraints}
        if requested is not None:
            from ._probe_clock import solver_settings

            self.evidence['reference_solver'] = solver_settings(model.opt, model.opt.timestep)
        if pin is not None:
            self.evidence['root_pin'] = pin
        if newton:
            self.evidence.update(solver=observed['solver'], runtime_mujoco_version=observed['mujoco_version'])

    def step(self, q, targets):
        return next(self.hold(q, targets, 1))

    def hold(self, q, targets, steps):
        mj, model, data = self.mj, self.model, self.data
        mj.mj_resetData(model, data)
        data.qpos[self.q] = np.asarray(q, dtype=np.float32)[0]
        data.ctrl[self.aids] = np.asarray(targets, dtype=np.float32) * np.asarray(self.scales)
        mj.mj_fwdPosition(model, data)
        if active_pairs(data):
            raise ProbeUnavailable('canonical soft equality reference has contact at the probe pose')
        for _ in range(steps):
            mj.mj_step(model, data)
            if active_pairs(data):
                raise ProbeUnavailable('canonical soft equality reference makes contact on the probe step')
            if steps > 1 and active_limits(mj, model, data):
                raise ProbeUnavailable('canonical soft equality reference reaches a limit during the hold')
            yield data.qvel[self.v].copy()


def reference(a, asset, world, adapter, entity, initial, *, host, isolated_root_pin=False):
    """Decide the oracle before stepping; never use native reference for a variant."""
    record = a.evidence['transient_oracle'] = {'mode': 'hard_tangent'}
    if not (asset.ir.loop_closures or asset.ir.couplings):
        return None
    backend = adapter.backend_name
    requested = a.evidence.get('physics_options')
    if (requested and requested.get('substeps', 1) != 1 and backend in {'mujoco', 'mjwarp', 'mjx'}
            and _declares_tuning(asset)):
        reason = 'the single-step CPU equality reference cannot represent multiple native substeps'
        record['reason'] = reason
        a.item('equality_parameters', entity, 'unavailable', cause='coverage', detail=reason)
        raise ProbeUnavailable(reason)
    step = a.evidence.get('timestep', {}).get('timestep_s', .002)
    if backend not in {'mujoco', 'mjwarp', 'mjx', 'isaaclab-newton'} or step is None or not np.isclose(
            world.world_timestep, step, rtol=1e-7, atol=0.):
        record['reason'] = 'no matched canonical native reference for this backend/step'
        return None
    # MuJoCo's default equality parameters are soft, too.
    newton_recipe = backend == 'isaaclab-newton' and needs_graft_proof(asset)
    if not newton_recipe and not _declares_tuning(asset):
        return None
    direct = newton_recipe and not isolated_root_pin and allows_signature_fallback(asset)
    require_soft = isolated_root_pin or newton_recipe
    try:
        observed = (adapter._loaded_parity(entity, 'equalities') if host is not None
                    else loaded_equalities(adapter, entity))
        if direct and observed.get('graft_usd') is None:
            require_soft = False  # Preserve the old direct-reference checks on missing evidence.
        if backend == 'isaaclab-newton':
            record['solver'] = observed['solver']
            if observed['solver'] != 'SolverMuJoCo':
                record['reason'] = 'native canonical reference requires Newton SolverMuJoCo'
                if require_soft:
                    raise ProbeUnavailable(record['reason'])
                return None
        # Missing evidence is distinct from a supplied proof which fails its
        # checks. Only the original checked direct route may use a signature.
        fallback = direct and observed.get('checked_referenced_usd') is True
        if fallback and not require_soft:
            return _referenced_signature(a, asset, entity, initial, observed, step, reason=REFERENCED_GAP_DETAIL)
        try:
            oracle = SoftEqualityReference(asset, world, entity, initial, observed, backend=backend,
                                           step=step, tolerance=a.tol, isolated_root_pin=isolated_root_pin,
                                           requested=requested)
        except _UnsupportedControl as exc:
            if not fallback:
                raise
            return _referenced_signature(a, asset, entity, initial, observed, step, reason=str(exc))
    except DifferentSource as exc:
        record['reason'] = str(exc)
        if require_soft:
            a.item('equality_parameters', entity, 'unavailable', cause='coverage', detail=str(exc))
            raise ProbeUnavailable(str(exc)) from exc
        return None
    except (ProbeUnavailable, OSError, RemoteError) as exc:
        record['reason'] = str(exc)
        a.item('equality_parameters', entity, 'failed' if isinstance(exc, SourceChanged) else 'unavailable',
               detail=str(exc))
        if require_soft or requested:
            # Never substitute a hard equality for an unproven source pin
            # or a custom solver setting the reference cannot reproduce.
            raise ProbeUnavailable(str(exc)) from exc
        return None
    a.evidence['transient_oracle'] = oracle.evidence
    a.item('equality_parameters', entity, 'failed' if oracle.changed else 'passed',
           expected=oracle.expected_constraints, actual=oracle.native_constraints,
           detail='native equality topology or tuning differs from canonical: ' + ', '.join(oracle.changed)
           if oracle.changed else 'native equality topology and tuning match canonical')
    return oracle
