"""Narrow, evidenced classifications; unknown differences remain unexplained."""


def classify_build(backend, detail, *, imported=True):
    text = detail.lower()
    if backend == 'mjx' and ('collisions not implemented' in text or 'scan across model with zero dofs unsupported' in text):
        return 'upstream'
    if backend == 'isaaclab' and 'get_joint_acc_from_joint_vel' in text and 'proxyarray' in text:
        return 'upstream'
    if not imported and any(code in text for code in ('[mesh_not_found]', '[texture_not_found]')):
        return 'asset_defect'
    if not imported and '[mjcf_compile_error]' in text and 'include fragment' in text and any(
        token in text for token in ('unrecognized element', 'unknown default class', 'unknown element',
                                    'not found in actuator', 'not found in bodypair', 'invalid qpos size, expected 0')
    ):
        return 'non_standalone_candidate'
    if 'cuda_error_out_of_memory' in text or 'cuda error: out of memory' in text:
        return 'infrastructure'
    return 'unexplained'
