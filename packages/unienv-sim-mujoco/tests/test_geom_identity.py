from types import SimpleNamespace

import mujoco as mj

from unienv_sim_mujoco._identity import geom_identity


def test_generated_pieces_and_native_name():
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
      <body><geom name="__entity0:collision_0_pad" size=".1"/>
        <geom name="__entity0:collision_1_pad" size=".1"/>
        <geom name="__entity0:visual_0_pad" size=".1" contype="0" conaffinity="0"/></body>
      <body><geom name="__entity1:collision_0_pad" size=".1"/></body>
    </worldbody></mujoco>''')
    parts = {}
    for i, name in enumerate(('pad', 'collision_0_pad')):
        link = SimpleNamespace(name='base', collisions=[SimpleNamespace(name=name)])
        parts[i] = SimpleNamespace(present=True, ir=SimpleNamespace(links=[link]), entity=f'obj{i}',
                                   index=SimpleNamespace(native_body_ids=[i + 1]), generated_geom_names=i == 0,
                                   prefix=f'__entity{i}:')
    assert geom_identity(model, parts) == (('obj0', 'base', 'pad'), ('obj0', 'base', 'pad'), None,
                                            ('obj1', 'base', 'collision_0_pad'))
