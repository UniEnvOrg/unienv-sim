"""Import the Warp runtime after selecting MuJoCo's default GL loader."""

from unienv_sim_mujoco.family_spec import default_gl, require_matching_minor

require_matching_minor("mujoco-warp")
default_gl()  # mujoco_warp itself imports mujoco

import mujoco_warp as mjw  # noqa: E402

# Warp 4.1 exports no composable force decoder (the upstream launcher is host-only).
from mujoco_warp._src.support import contact_force_fn  # noqa: E402
from mujoco_warp._src.types import vec5  # noqa: E402

__all__ = ("mjw", "contact_force_fn", "vec5")



def audit_constraint_rows(world, model, source, dofs, diagnostic):
    """Observe the live Warp model at the audit pose using bounded scratch data."""
    import warp as wp
    from unienv_sim_mujoco._parity import warp_constraint_rows

    try:
        live, previous = world.native
        if not live.opt.run_collision_detection or previous.nworld != 1:
            return None
        with wp.ScopedDevice(previous.qpos.device):
            data = mjw.put_data(model, source, nworld=1, naconmax=min(previous.naconmax, 4096),
                                njmax=min(previous.njmax, 4096))
            wp.copy(data.eq_active, previous.eq_active)
            mjw.fwd_position(live, data, factorize=False)
            if data.nacon.numpy()[0] <= data.naconmax:
                import mujoco as mj

                return warp_constraint_rows(mj, live, data, dofs, diagnostic)
    except (AttributeError, ImportError, IndexError, TypeError, ValueError) as exc:
        diagnostic['impedance_unavailable'] = f'Warp scratch row readback failed: {exc}'
    return None
