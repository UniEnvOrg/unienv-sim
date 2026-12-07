"""Narrow, evidenced classifications; unknown differences remain unexplained."""


def classify_build(backend, detail, *, imported=True):
    text = detail.lower()
    if backend == 'mjx' and ('collisions not implemented' in text or 'scan across model with zero dofs unsupported' in text):
        return 'upstream'
    if backend == 'isaaclab' and (
        ('get_joint_acc_from_joint_vel' in text and 'proxyarray' in text)
        or ("backend 'isaaclab': unsupported internal joint coordinates" in text
            and any(coordinate in text for coordinate in ("'floating'", "'planar'")))
    ):
        return 'upstream'
    if backend == 'genesis' and ('only an exact fixed length can become an equality' in text
                                 or 'spatial tendon is not represented in the rigid asset ir' in text
                                 or '<spatial> is not represented in the rigid asset ir' in text
                                 or ('does not reduce to one scalar coordinate' in text and 'tendon' in text)):
        return 'upstream'
    if (backend == 'genesis' and 'an analytic plane requires a standalone fixed link' in text
            or backend in ('isaaclab', 'isaaclab-newton') and 'isaac lab: fixed tendon dynamics are not supported' in text):
        # The adapter refuses explicitly. That alone does not establish an
        # upstream engine limitation (e.g. the standalone-plane restriction).
        return 'adapter_refusal'
    if not imported and any(code in text for code in ('[mesh_not_found]', '[texture_not_found]')):
        return 'asset_defect'
    if not imported and '[mjcf_compile_error]' in text and 'include fragment' in text and any(
        token in text for token in ('unrecognized element', 'unknown default class', 'unknown element',
                                    'not found in actuator', 'not found in bodypair', 'not found in wrap',
                                    'invalid qpos size, expected 0')
    ):
        return 'non_standalone_candidate'
    if 'cuda_error_out_of_memory' in text or 'cuda error: out of memory' in text:
        return 'infrastructure'
    return 'unexplained'
