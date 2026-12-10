"""Read the exactly represented MuJoCo 4.1 bundled PID configuration."""

from functools import lru_cache

import numpy as np

from .ir import PIDDrive

PLUGIN = 'mujoco.pid'


@lru_cache(maxsize=1)
def _pid_slot():
    import mujoco as mj

    # The Python bindings expose the compiled slot index but no registry
    # lookup. Identify the canonical bundled plugin without a fixed slot ID.
    reference = mj.MjModel.from_xml_string('''<mujoco>
      <extension><plugin plugin="mujoco.pid"/></extension>
      <worldbody><body><joint name="j"/><geom size=".02"/></body></worldbody>
      <actuator><plugin joint="j" plugin="mujoco.pid"><config key="kp" value="1"/></plugin></actuator>
    </mujoco>''')
    return int(reference.plugin[0])


def compiled_ranges(m, i):
    adr = int(m.actuator_ctrladr[i])
    ctrl = tuple(map(float, m.actuator_ctrlrange[adr])) if m.actuator_ctrllimited[adr] else None
    force = tuple(map(float, m.actuator_forcerange[i])) if m.actuator_forcelimited[i] else None
    return ctrl, force


def read_pid(m, i, *, allow_packed_control=False):
    """Return transmission gear, control range, and PID law; refuse any other semantics."""
    import mujoco as mj

    from ._actuator_input_mjcf import scalar_control_address

    adr = scalar_control_address(m, i, 'position')
    k = int(m.actuator_plugin[i])
    if k < 0 or int(m.plugin[k]) != _pid_slot():
        raise ValueError(f'not the bundled {PLUGIN} plugin')
    jid = int(m.actuator_trnid[i, 0])
    gear = float(m.actuator_gear[i, 0])
    if (int(m.actuator_trntype[i]) not in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT))
            or jid < 0 or int(m.jnt_type[jid]) not in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))
            or not np.isfinite(gear) or not gear or (not allow_packed_control and adr != i)
            or m.actuator_dyntype[i] != int(mj.mjtDyn.mjDYN_NONE)
            or m.actuator_actlimited[i] or m.actuator_delay[i] or m.actuator_armature[i]
            or m.actuator_damping[i] or np.any(m.actuator_dampingpoly[i])
            or m.opt.disableactuator & (1 << int(m.actuator_group[i]))
            or m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_ACTUATION | mj.mjtDisableBit.mjDSBL_CLAMPCTRL)):
        raise ValueError('PID requires a scalar, enabled direct joint transmission and no extra activation/passive dynamics')
    start = int(m.plugin_attradr[k])
    end = int(m.plugin_attradr[k+1]) if k+1 < m.nplugin else m.npluginattr
    # This is the registered attribute order of the MuJoCo 4.1 bundled plugin
    # (plugin/actuator/pid.cc); the final NUL is not a sixth attribute.
    kp, ki, kd, imax, slewmax, terminator = m.plugin_attr[start:end].tobytes().split(b'\0')
    if terminator:
        raise ValueError('unrecognized PID configuration')
    ctrl_range, force_range = compiled_ranges(m, i)
    pid = PIDDrive(float(kp or 0), float(ki or 0), float(kd or 0),
                   float(imax) if imax else None, float(slewmax) if slewmax else None, force_range)
    if m.actuator_actnum[i] != pid.state_size or m.plugin_statenum[k]:
        raise ValueError('compiled PID state layout differs from the represented law')
    return gear, ctrl_range, pid
