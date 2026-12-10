"""Single sparse launch for the Newton passive velocity fallback."""
import warp as wp


@wp.kernel
def clamp_velocities(qd: wp.array[wp.float32], indices: wp.array[wp.int32], limits: wp.array[wp.float32]):
    i = wp.tid()
    joint = indices[i]
    velocity = qd[joint]
    limit = limits[i]
    if velocity > limit:
        qd[joint] = limit
    elif velocity < -limit:
        qd[joint] = -limit
