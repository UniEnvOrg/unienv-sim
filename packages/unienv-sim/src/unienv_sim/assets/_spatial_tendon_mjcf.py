"""Read the exact named routing topology of supported native spatial drives."""
from ._fixed_sum_mjcf import read_tendon_position_servo
from .ir import SpatialTendonWrap


def read_spatial_route(model, tid, *, prefix=''):
    import mujoco as mj

    def local(kind, idx):
        name = mj.mj_id2name(model, kind, idx)
        if not name or not name.startswith(prefix) or name == prefix:
            raise ValueError('spatial tendon requires named route elements belonging to the same asset')
        return name.removeprefix(prefix)

    start = int(model.tendon_adr[tid])
    path = []
    for i in range(start, start + int(model.tendon_num[tid])):
        tag, idx = int(model.wrap_type[i]), int(model.wrap_objid[i])
        if tag == int(mj.mjtWrap.mjWRAP_SITE):
            path.append(SpatialTendonWrap('site', local(mj.mjtObj.mjOBJ_SITE, idx)))
        elif tag in (int(mj.mjtWrap.mjWRAP_SPHERE), int(mj.mjtWrap.mjWRAP_CYLINDER)):
            side = int(model.wrap_prm[i])
            path.append(SpatialTendonWrap('sphere' if tag == int(mj.mjtWrap.mjWRAP_SPHERE) else 'cylinder',
                                          local(mj.mjtObj.mjOBJ_GEOM, idx),
                                          local(mj.mjtObj.mjOBJ_SITE, side) if side >= 0 else None))
        else:
            raise ValueError(f'unsupported spatial routing element {mj.mjtWrap(tag).name} (only sites, spheres, cylinders)')
    if len(path) < 2 or path[0].kind != 'site' or path[-1].kind != 'site':
        raise ValueError('a spatial route must start and end at named sites')
    return tuple(path)


def read_spatial_servo(model, aid, *, prefix=''):
    gear, kp, kd, ctrl, force = read_tendon_position_servo(model, aid)
    tid = int(model.actuator_trnid[aid, 0])
    return read_spatial_route(model, tid, prefix=prefix), gear, kp, kd, ctrl, force
