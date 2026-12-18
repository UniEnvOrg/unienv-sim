"""Prepare the R1-A7-D MJCF from the pinned unitree_ros checkout (offline).

    python scripts/prepare_r1d.py --upstream /path/to/unitree_ros --intake intake
    unienv-sim-assets stage robots/parts/arms/unitree_r1_a7_d --intake intake --out staging --repo public

Stage supplies the pinned, unaltered STL files and licence.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from unienv_sim_assets.spec import read_lock, read_spec

from _arm_finishes import apply_finishes


PART = 'robots/parts/arms/unitree_r1_a7_d'
MODEL = 'unitree_r1_a7_d'
LIMITS = {'waist_yaw': '-0.6109 0.6109', 'wrist_pitch': '-0.5236 0.5236',
          'lift_stage1': '0 0.42', 'lift_stage2': '0 0.42'}
# Simulation gains, not hardware parameters. N/m for the two slides, Nm/rad otherwise.
GAINS = {
    'Wheel': (100, .4), 'lift_stage1': (1200000, 12000), 'lift_stage2': (1200000, 12000),
    'waist_yaw': (500, 20), 'head_pitch': (100, 2), 'head_yaw': (20, .4),
    'shoulder_pitch': (600, 15), 'shoulder_roll': (600, 15), 'shoulder_yaw': (300, 5),
    'elbow': (400, 6), 'wrist_roll': (100, .4), 'wrist_pitch': (75, .3), 'wrist_yaw': (50, .08),
}


def convert(data):
    robot = ET.fromstring(data)
    root = ET.Element('mujoco', model=MODEL)
    ET.SubElement(root, 'compiler', angle='radian', eulerseq='XYZ', inertiafromgeom='false')
    assets = ET.SubElement(root, 'asset')
    floor = ET.SubElement(ET.SubElement(root, 'worldbody'), 'body', name='base_footprint')
    drives = ET.SubElement(root, 'actuator')
    positions = []

    def visit(parent, name, origin, joint=None):
        link = robot.find(f"link[@name='{name}']")
        body = ET.SubElement(parent, 'body', name=name, pos=origin['xyz'], euler=origin.get('rpy', '0 0 0'))
        inertial = link.find('inertial')
        tensor = inertial.find('inertia')
        ET.SubElement(body, 'inertial', pos=inertial.find('origin').get('xyz'), mass=inertial.find('mass').get('value'),
                      fullinertia=' '.join(tensor.get(k) for k in ('ixx', 'iyy', 'izz', 'ixy', 'ixz', 'iyz')))
        if joint is not None and joint.get('type') != 'fixed':
            label = joint.get('name')
            role = label.removesuffix('_joint')
            if role.startswith(('left_', 'right_', 'Left_', 'Right_')):
                role = role.split('_', 1)[1]
            kind = 'slide' if joint.get('type') == 'prismatic' else 'hinge'
            axis = joint.find('axis').get('xyz')
            row = ET.SubElement(body, 'joint', name=label, type=kind, axis=axis)
            home = '-0.80' if role == 'elbow' else '0'
            positions.append(home)
            if '_caster_' in label:
                row.set('damping', '0.05')
            else:
                limit = joint.find('limit')
                bounds = LIMITS.get(role, f"{limit.get('lower')} {limit.get('upper')}")
                effort = limit.get('effort')
                if joint.get('type') != 'continuous':
                    row.set('range', bounds)
                kp, kv = GAINS[role]
                drive = ET.SubElement(drives, 'position', name=label, joint=label, kp=str(kp), kv=str(kv),
                                      forcerange=f'-{effort} {effort}')
                if joint.get('type') != 'continuous':
                    drive.set('ctrlrange', bounds)
        mesh = link.find('visual/geometry/mesh').get('filename')
        ET.SubElement(assets, 'mesh', name=name, file=mesh)
        ET.SubElement(body, 'geom', type='mesh', mesh=name, group='2', contype='0', conaffinity='0')
        ET.SubElement(body, 'geom', type='mesh', mesh=name, group='3')
        for child in robot.findall('joint'):
            if child.find('parent').get('link') == name and '_dex1_' not in child.get('name'):
                visit(body, child.find('child').get('link'), child.find('origin').attrib, child)

    # The convex hulls fill the wheel wells, lift socket and both wrist forks.
    contact = ET.SubElement(root, 'contact')
    for link in robot.findall('link'):
        name = link.get('name')
        if '_caster_' in name or name.endswith('_Wheel_link'):
            ET.SubElement(contact, 'exclude', body1='base_link', body2=name)
    ET.SubElement(contact, 'exclude', body1='lift_mount_link', body2='lift_stage1_link')
    for side in ('left', 'right'):
        ET.SubElement(contact, 'exclude', body1=f'{side}_wrist_roll_link', body2=f'{side}_wrist_yaw_link')

    visit(floor, 'base_link', {'xyz': '0 0 0.155'})
    ET.SubElement(ET.SubElement(root, 'equality'), 'joint', joint1='lift_stage2_joint', joint2='lift_stage1_joint',
                  polycoef='0 1 0 0 0')
    ET.SubElement(ET.SubElement(root, 'keyframe'), 'key', name='home', qpos=' '.join(positions))
    return root


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', required=True, type=Path)
    parser.add_argument('--intake', required=True, type=Path)
    args = parser.parse_args()
    spec = read_spec(Path(__file__).resolve().parents[1] / 'library' / PART / 'package.toml')
    data = (args.upstream / 'robots/r1d_description/r1d.urdf').read_bytes()
    if sha256(data).hexdigest() != spec.attribution['source_sha256']:
        raise ValueError('Wrong R1-D URDF: use the unitree_ros revision pinned in package.toml')
    dest = args.intake / PART
    dest.mkdir(parents=True, exist_ok=True)
    lock = read_lock(Path(__file__).resolve().parents[1] / 'library' / PART / 'package.lock.json')
    inputs = {}
    for name, digest in lock.external['unitree_ros'].files.items():
        source = (args.upstream / 'robots/r1d_description' / name).read_bytes()
        if sha256(source).hexdigest() != digest:
            raise ValueError(f'Wrong R1-D mesh: {name}')
        inputs[name] = source
    doc = convert(data)
    for name, row in spec.attribution['materials'].items():
        mat = ET.SubElement(doc.find('asset'), 'material', name=name)
        for key in ('rgba', 'metallic', 'roughness', 'specular', 'shininess'):
            mat.set(key, str(row[key]))
    outputs = {}
    apply_finishes(doc, inputs, outputs, r1=True)
    ET.indent(doc)
    outputs['r1d.xml'] = ET.tostring(doc, encoding='utf-8') + b'\n'
    if set(outputs) != set(spec.files) or set(outputs) != set(spec.attribution['modified']):
        raise ValueError('Derived output inventory differs from package declaration')
    for name, source in outputs.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(source)


if __name__ == '__main__':
    main()
