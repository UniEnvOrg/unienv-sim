"""Optional G7 support-hold diagnostic: measured on request, recorded, never binding.

Resting depth, drift and tilt do not gate releases. A few millimetres of
sinking in one simulator (for example OvPhysX's GPU hull simplification) is a
documented backend limitation, not a package defect.
"""
from . import parity


RECORDED = 'recorded'


def required(spec):
    return spec.kind == 'object' and spec.metadata.get('fixed') is not True


def run(receipt, tree, work, *, host_env, supervisor):
    """Measure the hold on both release backends and record the values; never fail the gate."""
    try:
        receipt['backends'] = {backend: parity.run_hold(tree, work / f'hold-{backend}.json', backend,
                                                        host_env=host_env, supervisor=supervisor)
                               for backend in parity.RELEASE_BACKENDS}
        receipt['status'] = RECORDED
    except Exception as exc:  # A diagnostic failure is recorded, not raised.
        receipt.update(status='error', detail=parity.scrub(str(exc)))
