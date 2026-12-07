"""Newton's intrinsic-XYZ D6 rotation and MuJoCo-style local angular velocity."""
import torch


def from_angles(angles):
    cx, cy, cz = torch.cos(angles / 2).unbind(-1)
    sx, sy, sz = torch.sin(angles / 2).unbind(-1)
    return torch.stack((cx*cy*cz - sx*sy*sz, sx*cy*cz + cx*sy*sz,
                        cx*sy*cz - sx*cy*sz, cx*cy*sz + sx*sy*cz), dim=-1)


def to_angles(quat):
    w, x, y, z = quat.unbind(-1)
    r00 = 1 - 2*(y*y + z*z)
    r01 = 2*(x*y - w*z)
    r02 = 2*(x*z + w*y)
    r10 = 2*(x*y + w*z)
    r11 = 1 - 2*(x*x + z*z)
    r12 = 2*(y*z - w*x)
    r22 = 1 - 2*(x*x + y*y)
    cy = torch.hypot(r00, r01)
    singular = cy < 1e-6
    roll = torch.where(singular, torch.sign(r02)*torch.atan2(r10, r11), torch.atan2(-r12, r22))
    yaw = torch.where(singular, 0., torch.atan2(-r01, r00))
    return torch.stack((roll, torch.atan2(r02, cy), yaw), dim=-1)


def _terms(angles):
    pitch, yaw = angles[:, 1:].unbind(-1)
    return pitch.cos(), pitch.sin(), yaw.cos(), yaw.sin()


def local_velocity(angles, rates):
    # Body-frame Jacobian columns are Rz.T Ry.T X, Rz.T Y, Z.
    cb, sb, cc, sc = _terms(angles)
    dx, dy, dz = rates.unbind(-1)
    return torch.stack((cc*cb*dx + sc*dy, -sc*cb*dx + cc*dy, sb*dx + dz), dim=-1)


def rates(angles, omega):
    cb, sb, cc, sc = _terms(angles)
    vx, vy, vz = omega.unbind(-1)
    first = cc*vx - sc*vy
    singular = cb.abs() < 1e-6
    if (singular & (first.abs() > 1e-6)).any():
        raise ValueError("isaaclab-newton: internal floating joint D6 cannot represent this angular velocity at XYZ gimbal lock")
    # At exact lock split the representable Z component between the two
    # coincident axes (minimum-norm rates, including the all-zero reset).
    dx = torch.where(singular, .5*sb*vz, first / torch.where(singular, 1., cb))
    return torch.stack((dx, sc*vx + cc*vy, vz - sb*dx), dim=-1)
