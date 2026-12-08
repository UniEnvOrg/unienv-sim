"""Narrow, evidenced classifications; unknown differences remain unexplained."""


def empty_mjcf_fragment(ir):
    """Identify include sections that MuJoCo accepts but compiles into empty worlds."""
    from pathlib import Path
    from xml.parsers.expat import ExpatError

    from .importers.primitives import read_xml

    provenance = ir.provenance
    if (provenance is None or provenance.source_format != 'mjcf' or not provenance.source_path
            or len(ir.links) != 1 or ir.joints or ir.frames or ir.actuators or ir.tendons or ir.loop_closures):
        return False
    link = ir.links[0]
    if link.visuals or link.collisions or link.inertial is not None:
        return False
    try:
        root, _ = read_xml(Path(provenance.source_path))
    except (OSError, ValueError, ExpatError):
        return False
    include_sections = {'asset', 'body', 'default', 'tendon', 'actuator', 'sensor', 'equality', 'contact'}
    return (root.tag == 'mujocoinclude' or
            (root.tag == 'mujoco' and len(root) > 0 and all(child.tag in include_sections for child in root)))


def mjcf_include_sites(paths):
    """Index literal XML includes, independently of importer error wording."""
    from collections import defaultdict, deque
    from pathlib import Path
    from xml.etree import ElementTree as ET

    pending = deque((p, p.parent) for value in paths if (p := Path(value).resolve()).suffix.lower() in {'.xml', '.mjcf'})
    sites, seen, documents = defaultdict(set), set(), {}
    while pending:
        including, root = pending.popleft()
        if (including, root) in seen:
            continue
        seen.add((including, root))
        if including not in documents:
            try:
                doc = ET.parse(including).getroot()
                documents[including] = [node.get('file') for node in doc.iter('include') if node.get('file')]
            except (OSError, ET.ParseError):
                documents[including] = []
        for name in documents[including]:
            # Mirror the loader's local include and main-file fallback;
            # neither match depends on the compiled error text.
            local, main = (including.parent / name).resolve(), (root / name).resolve()
            target = local if local.is_file() else main
            if target != including and target.is_file():
                sites[str(target)].add(str(including))
                pending.append((target, root))
    return {path: sorted(parents) for path, parents in sites.items()}


def import_exclusion(path, error, include_sites):
    """Return a corpus-relative exclusion with structural evidence, never from a hint.

    An included document rejected in isolation is a non-standalone *candidate*:
    this does not certify the document or rule out a defect in the importer.
    """
    from ast import literal_eval
    from pathlib import Path
    from urllib.parse import unquote
    from xml.etree import ElementTree as ET

    path = Path(path).resolve()
    try:
        document = ET.parse(path).getroot()
        tag = document.tag
    except (OSError, ET.ParseError):
        return None, None
    if tag == 'mujocoinclude':
        return 'non_standalone_candidate', {'root_tag': tag}
    if tag == 'mujoco' and include_sites:
        return 'non_standalone_candidate', {'included_by': include_sites}
    if tag == 'mujoco' and not document.findall('.//body') and not document.findall('.//geom'):
        sections = {child.tag for child in document}
        # Keyframe overlays have state for another model, but contain no
        # corresponding state coordinates of their own.
        if sections == {'keyframe'} and any(k.get('qpos', '').split() for k in document.findall('./keyframe/key')):
            return 'non_standalone_candidate', {'external_state_overlay': 'keyframe qpos without a body tree'}
        # A body-free actuator overlay can have world sites, but not the
        # referenced robot joints/sites. Don't apply this to a standalone
        # physical model with a mistyped actuator target.
        if sections <= {'option', 'default', 'worldbody', 'actuator'} and 'actuator' in sections:
            joints = {el.get('name') for el in document.findall('.//worldbody//joint')}
            sites = {el.get('name') for el in document.findall('.//worldbody//site')}
            external = {f'{kind}:{target}' for actuator in document.findall('./actuator/*')
                        for kind, owned in (('joint', joints), ('site', sites), ('refsite', sites))
                        if (target := actuator.get(kind)) and target not in owned}
            if external:
                return 'non_standalone_candidate', {'unbound_transmission_references': sorted(external)}
    # The URDF importer reports this diagnostic only for missing resources;
    # corroborate the source token and resolved path. Do not guess a package
    # URI's resolution, and do not exclude unrelated parse/import errors.
    if tag == 'robot':
        diagnostics = [d for d in getattr(error, 'diagnostics', ()) if d.severity == 'error']
        if diagnostics and all(d.code == 'MESH_NOT_FOUND' and d.message.startswith('could not resolve ')
                               for d in diagnostics):
            missing = []
            for diagnostic in diagnostics:
                try:
                    raw = literal_eval(diagnostic.message.removeprefix('could not resolve '))
                    if raw.startswith('file://'):
                        raw = unquote(raw[len('file://'):])
                    elif '://' in raw:
                        return None, None
                    candidate = (path.parent / raw).resolve()
                    if candidate.exists():
                        return None, None
                    missing.append(str(candidate))
                except (ValueError, SyntaxError, TypeError, OSError, AttributeError):
                    return None, None
            return 'asset_defect', {'missing_local_files': sorted(set(missing))}
    return None, None


def classify_build(backend, detail, *, imported=True, scene_wrapper=False):
    text = detail.lower()
    if not imported:
        return 'unexplained'  # Import exclusions require source evidence, not exception text.
    if backend == 'mjx':
        if ('collisions not implemented' in text or 'scan across model with zero dofs unsupported' in text
                or (("cannot lower composed scene to impl='jax'" in text
                      or 'cannot lower composed scene to the jax implementation' in text)
                    and ('non-finite normals in the upstream mjx mesh cooker:' in text
                         or ('mjtrn_body:' in text and 'not supported' in text)
                         or ('margin/gap not implemented' in text
                             and any(shape in text for shape in ('mjgeom_mesh', 'mjgeom_hfield')))))):
            return 'upstream'
    if backend == 'mjwarp' and 'notimplementederror: actuator plugins not supported.' in text:
        return 'upstream'
    if (scene_wrapper and backend in ('isaaclab', 'isaaclab-newton')
            and "unsupported internal joint coordinates ['floating']" in text):
        # There is no free joint between two moving links here. The adapter
        # is refusing the importer’s representation of a scene placement.
        return 'scene_wrapper_lowering'
    if backend == 'isaaclab' and (
        ('get_joint_acc_from_joint_vel' in text and 'proxyarray' in text)
        or ("backend 'isaaclab': unsupported internal joint coordinates" in text
            and any(coordinate in text for coordinate in ("'floating'", "'planar'")))
    ):
        return 'upstream'
    if backend == 'genesis' and ('only an exact fixed length can become an equality' in text
                                 or 'passive tendon springs and damping are not joint equalities' in text):
        return 'upstream'
    if backend == 'genesis' and ('spatial tendon is not represented in the rigid asset ir' in text
                                 or '<spatial> is not represented in the rigid asset ir' in text
                                 or ('does not reduce to one scalar coordinate' in text and 'tendon' in text)):
        return 'adapter_refusal'
    if (backend == 'genesis' and 'an analytic plane requires an immovable link' in text
            or backend in ('isaaclab', 'isaaclab-newton') and 'isaac lab: fixed tendon dynamics are not supported' in text):
        # The adapter refuses explicitly. That alone does not establish an
        # upstream engine limitation.
        return 'adapter_refusal'
    if backend == 'isaaclab-newton':
        if any(token in text for token in ('planes can only be attached to static bodies',
                                           'mujoco warp does not enforce a physical joint.velocity_limit')):
            return 'upstream'
        if "backend 'isaaclab-newton': unsupported internal joint coordinates ['floating']" in text:
            return 'adapter_refusal'
        if ('mass and inertia of moving bodies must be larger than mjminval' in text
                and 'solver_mujoco.py' in text and '__mj_intermediate_' in text):
            # The canonical importer serializes compound MJCF coordinates as
            # a chain with massless intermediate bodies. Newton's bridge back
            # to MuJoCo cannot compile that chain as separate moving bodies.
            return 'adapter_refusal'
    if backend in ('isaaclab', 'isaaclab-newton') and any(token in text for token in (
        'affine mimic needs axes with the same coordinate units',
        'joint dynamics mapping requires a scalar joint',
        'fixed tendon limits are not supported',
        'constant joint coupling is not supported',
    )):
        return 'adapter_refusal'
    if any(token in text for token in ('cuda_error_out_of_memory', 'cuda error: out of memory',
                                       'cuda failure: out of memory', 'cudaerrormemoryallocation',
                                       'resource_exhausted: out of memory', 'cuda out of memory')):
        return 'resource_budget'
    return 'unexplained'
