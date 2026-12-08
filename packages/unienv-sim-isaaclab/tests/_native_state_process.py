"""Two-process public tensor checkpoint probe, including a settled contact."""
import sys
from dataclasses import replace
from os import environ

import numpy as np
from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene, contact_scene, host
from unienv_sim.nodes import IMUNode
from unienv_sim.plugins import resolve_component

mode, backend, fname = sys.argv[1:]
scene = replace(contact_scene(), robots=arm_scene().robots)
world = make_world(scene, physics=backend, num_envs=1)
touch = resolve_component(backend, 'Contact')(world, 'touch', 'box')
imu = IMUNode(world, 'imu', mount=('box', 'box')) if backend == 'isaaclab-newton' else None
env = make_env(world, [touch, imu] if imu is not None else [touch])

def flatten(tree):
    return {f'{entity}/{key}':host(v).copy() for entity,fields in tree.items() for key,v in fields.items()}

try:
    env.reset()
    if mode == 'capture':
        world.set_actuator_targets('arm','position',[[.85]],actuator_ids=[1])
        for _ in range(37):
            world.step()
        if backend == 'isaaclab-newton':
            from unienv_sim.conformance._native_state_process import _flatten

            save = {f'native/{k}': v.copy() for k, v in _flatten(world.native_state())}
            assert world.native_state_space.metadata['rung'] == 'approximated'
        else:
            save = {}
        save.update({f'portable/{k}':v for k,v in flatten(world.state()).items()})
        save['sensor'] = host(touch.get_observation()['net_force']).copy()
        if imu is not None:
            save.update({f'imu/{k}': host(v).copy() for k, v in imu.get_observation().items()})
        assert save['sensor'][0,0,2] > 0
        world.step()
        save.update({f'next/{k}':v for k,v in flatten(world.state()).items()})
        save['next_sensor'] = host(touch.get_observation()['net_force']).copy()
        np.savez(fname, **save)
        print('CAPTURE', backend, 'candidate physics bytes',sum(v.nbytes for k,v in save.items() if k.startswith('native/')), 'contact N',save['sensor'].tolist(),flush=True)
    else:
        with np.load(fname, allow_pickle=False) as file:
            portable = {}
            for key in file.files:
                if key.startswith('portable/'):
                    _, e, k = key.split('/')
                    portable.setdefault(e,{})[k] = file[key]
            if backend == 'isaaclab-newton':
                from unienv_sim.conformance._native_state_process import (
                    _unflatten,
                    fill_from_space,
                )

                native = _unflatten((k.removeprefix('native/'), file[k]) for k in file.files if k.startswith('native/'))
                fill_from_space(native, world.native_state_space)
                warm = native['_native'][backend]['solver']['qacc_warmstart']
                assert (warm != 0).any()
                if environ.get('UNIENV_NEWTON_ABLATE_WARMSTART'):
                    native['_native'][backend]['solver']['qacc_warmstart'] = np.zeros_like(warm)
                # Make the destination sensor history deliberately different.
                for _ in range(3):
                    world.step()
                world.write_native_state(native)
                for key, value in imu.get_observation().items():
                    assert host(value).tobytes() == file['imu/' + key].tobytes(), key
            else:
                from unienv_sim.errors import UnsupportedError

                try:
                    world.native_state()
                except UnsupportedError as error:
                    assert error.items[0].rule_id == 'world.native.state'
                else:
                    raise AssertionError('PhysX must not advertise a partial restore as a checkpoint')
                world.write_state(portable)
            live = flatten(world.state())
            live_force = host(touch.get_observation()['net_force'])
            world.step()
            after = flatten(world.state())
            force = host(touch.get_observation()['net_force'])
            for label, delta in [('pose',[(k,live[k],file['portable/'+k]) for k in live]),('step', [(k,after[k],file['next/'+k]) for k in after])]:
                differences = {k:float(np.max(np.abs(a-b))) for k,a,b in delta if a.tobytes()!=b.tobytes()}
                print('PROBE', label, differences, flush=True)
            if backend == 'isaaclab-newton':
                for key, value in live.items():
                    assert value.tobytes() == file['portable/'+key].tobytes(), key
                assert live_force.tobytes() == file['sensor'].tobytes()
                if environ.get('UNIENV_NEWTON_ABLATE_WARMSTART'):
                    # Different GPU architectures can concentrate the warm-start difference in
                    # the settled contact body rather than the non-contacting arm.
                    residual = max(float(np.max(np.abs(value - file['next/'+key]), initial=0.))
                                   for key, value in after.items())
                    assert residual > 0., residual
                else:
                    for key, value in after.items():
                        assert value.tobytes() == file['next/'+key].tobytes(), key
                    assert force.tobytes() == file['next_sensor'].tobytes()
            else:
                assert np.isnan(live_force).all() and not np.isnan(force).any()
                for key, value in live.items():
                    np.testing.assert_allclose(value, file['portable/'+key], atol=2e-7, rtol=0)
            print('PROBE', 'contact restored',live_force.tolist(),'expected',file['sensor'].tolist(),'next-frame expected/actual',file['next_sensor'].tolist(),force.tolist(),flush=True)
finally:
    env.close()
