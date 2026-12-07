"""Narrow, evidenced classifications; unknown differences remain unexplained."""


def empty_mjcf_fragment(ir):
    """Identify include sections that MuJoCo accepts but compiles into empty worlds."""
    from pathlib import Path
    from xml.parsers.expat import ExpatError

    from .importers._common import read_xml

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


def classify_build(backend, detail, *, imported=True):
    text = detail.lower()
    if not imported and any(code in text for code in ('[mesh_not_found]', '[texture_not_found]')):
        return 'asset_defect'
    if not imported and '[mjcf_compile_error]' in text and 'include fragment' in text and any(
        token in text for token in ('unrecognized element', 'unknown default class', 'unknown element',
                                    'not found in actuator', 'not found in bodypair', 'not found in wrap',
                                    'invalid qpos size, expected 0')
    ):
        return 'non_standalone_candidate'
    if backend == 'mjx':
        if ('collisions not implemented' in text or 'scan across model with zero dofs unsupported' in text
                or ('cannot lower composed scene to the jax implementation' in text
                    and ('non-finite normals in the upstream mjx mesh cooker:' in text
                         or ('mjtrn_body:' in text and 'not supported' in text)
                         or ('margin/gap not implemented' in text
                             and any(shape in text for shape in ('mjgeom_mesh', 'mjgeom_hfield')))))):
            return 'upstream'
    if backend == 'mjwarp' and 'notimplementederror: actuator plugins not supported.' in text:
        return 'upstream'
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
    if (backend == 'genesis' and 'an analytic plane requires a standalone fixed link' in text
            or backend in ('isaaclab', 'isaaclab-newton') and 'isaac lab: fixed tendon dynamics are not supported' in text):
        # The adapter refuses explicitly. That alone does not establish an
        # upstream engine limitation (e.g. the standalone-plane restriction).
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
