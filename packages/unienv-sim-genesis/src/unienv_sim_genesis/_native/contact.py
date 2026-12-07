"""Authored contact parameters and analytic plane geometry."""

import genesis as gs
import numpy as np

from genesis.utils import geom as gu
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.state.restitution import damping_ratio

from .._asset_parity import PHYSICS_ADAPTER_RULES


def apply_contact(info, contact, subject, substep_dt):
    if contact.backends.get("genesis"):
        message = f"Genesis {subject}: unsupported Genesis-specific contact settings: {sorted(contact.backends['genesis'])}"
        item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.contact.unsupported", f"geom/{subject}",
                                          detail=message, consumer="genesis:physics", role="physics")
        raise SelectionError(message, items=(item,))
    if contact.friction is not None:
        if not np.isfinite(contact.friction) or contact.friction < 0.:
            raise ValueError(f"Genesis {subject}: friction must be finite and nonnegative")
        info["friction"] = max(gs.EPS, contact.friction)
    if contact.restitution is not None:
        e = contact.restitution
        if not 0. <= e < 1.:
            raise ValueError(f"Genesis {subject}: mapped restitution must be in [0, 1)")
        params = np.array(info.get("sol_params", gu.default_solver_params()), copy=True)
        params[1] = restitution_to_ratio(e)
        # Native defaults normally floor the time constant at 2*dt. A much
        # smaller ratio stiffens the spring and can inject energy discretely
        # even with that floor. Bound the effective spring timescale instead.
        if e:
            params[0] = max(params[0], 2. * substep_dt / params[1])
        info["sol_params"] = params


def plane_info(geom, scale):
    from genesis.utils.mesh import create_plane

    _, mesh = create_plane(plane_size=tuple(x * scale if x else 1000. for x in geom.geometry.size))
    return dict(type=gs.GEOM_TYPE.PLANE, data=np.array([0., 0., 1.]),
                mesh=gs.Mesh.from_trimesh(mesh, surface=gs.surfaces.Collision()), contype=1, conaffinity=1,
                pos=np.asarray(geom.origin.position) * scale, quat=np.asarray(geom.origin.quat))



def restitution_to_ratio(e):
    if not e:
        return 1.
    log = -np.log(e)
    return damping_ratio(log, hypot=np.hypot)
