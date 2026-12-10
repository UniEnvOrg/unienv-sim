"""Read MuJoCo's public single-input control layout without guessing units."""

def scalar_control_address(model, aid, kind):
    """A checked address; caller must also establish the compiled drive law.

    An unlabelled input can be the legacy affine motor/servo convention or a
    plugin. Its target kind is only meaningful after separately validating that law.
    """
    import mujoco as mj

    if model.actuator_ctrlnum[aid] != 1 or model.actuator_outnum[aid] != 1:
        raise ValueError('expected exactly one native control input and one output')
    address = int(model.actuator_ctrladr[aid])
    if not 0 <= address < model.nu:
        raise ValueError('native actuator has no usable control address')
    label = mj.mj_actuatorInputName(model, aid, 0)
    expected = {'position': 'pos', 'velocity': 'vel', 'effort': None}[kind]
    if label is not None and label != expected:
        raise ValueError(f'authored native input {label!r} does not represent a {kind} command')
    if label is None and model.actuator_ctrlspec[aid] != 0:
        raise ValueError('native actuator has an unknown explicit control signature')
    return address
