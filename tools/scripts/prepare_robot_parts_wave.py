"""Prepare the Panda and four Menagerie hands, plus the vendor LEAP v2 Advanced intake.

Supply the exact Menagerie checkout and (optionally) the official NC LEAP zip.
Only the named MJCF/STL members of the zip are read; archive USD is not used.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import mujoco as mj
import numpy as np

REPO = Path(__file__).resolve().parents[2]
MENAGERIE = '526cc497b73413ecd990200b926be9357c6e6b26'
LEAP_URL = 'https://v2-adv.leaphand.com/static/cad/leap_v2_adv_right.zip'
LEAP_HASH = '3f349c7c81cb7fa0c2cc27b10290a81d924cb2e15b9f29859a39b9712c0f3975'
NC = 'LicenseRef-LEAP-BY-NC-SA'
I = [1, 0, 0, 0]
S = 2**-.5


def hx(file):
    with open(file, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def vec(v):
    return ' '.join(f'{x:.12g}' for x in v)


def frame(link, position=(0, 0, 0), quat=I):
    return '{ link = ' + json.dumps(link) + ', pose = ' + json.dumps([*position, *quat]) + ' }'


def flat(rows):
    return '{ ' + ', '.join(json.dumps(k)+' = '+v for k,v in rows.items()) + ' }'


def setup(doc, ident):
    doc.set('model', ident)
    compiler = doc.find('compiler')
    for k in ('meshdir', 'texturedir', 'coordinate'):
        compiler.attrib.pop(k, None)
    compiler.set('autolimits', 'true')
    return doc.find('worldbody')


def mesh_dependencies(root, files, doc, dest):
    """Keep external source bytes and close any unshipped OBJ fallback MTLs."""
    fallback = {}
    for path in tuple(files):
        if not path.lower().endswith('.obj'):
            continue
        m = root / path
        lines = m.read_text(errors='replace').splitlines()
        material_names = sorted({ln.split(maxsplit=1)[1] for ln in lines if ln.startswith('usemtl ')})
        for ref in (ln.split(maxsplit=1)[1] for ln in lines if ln.startswith('mtllib ')):
            resource = (Path(path).parent / ref).as_posix()
            if (root/resource).is_file():
                files.add(resource)
            else:
                fallback.setdefault(resource, set()).update(material_names)
    for path,names in fallback.items():
        p = dest/path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('# UniEnv fallback; authored MJCF materials control appearance.\n' +
                     '\n\n'.join(f'newmtl {n}\nKd 0.5 0.5 0.5' for n in sorted(names)) + '\n')
    return fallback


def home(doc, folder, override=None):
    if doc.find('keyframe') is not None:
        return
    with tempfile.NamedTemporaryFile(dir=folder,suffix='.xml', mode='w') as f:
        f.write(ET.tostring(doc, encoding='unicode')); f.flush()
        model = mj.MjModel.from_xml_path(f.name)
    vals = np.array(model.qpos0 if override is None else override[0])
    for j in range(model.njnt):
        if model.jnt_limited[j]:
            idx = model.jnt_qposadr[j]
            vals[idx] = np.clip(vals[idx], *model.jnt_range[j])
    fields = {'name':'home', 'qpos':vec(vals)}
    if override is not None:
        fields['ctrl'] = vec(override[1])
    ET.SubElement(ET.SubElement(doc,'keyframe'),'key',**fields)


def hands(doc, ident, wb):
    root = wb.find('body')
    sheet = {}
    def add(name, body, tip, pad):
        sheet['tip_'+name] = frame(body, tip)
        sheet['pad_'+name] = frame(body, pad)
    def site(name, body, tip_site, pad_site=None, pad=None):
        link = doc.find(f'.//body[@name="{body}"]')
        def pos(n):
            return [float(x) for x in link.find(f'site[@name="{n}"]').attrib['pos'].split()]
        add(name, body, pos(tip_site), pos(pad_site) if pad_site else pad)
    env = {}
    if ident == 'shadow_hand':
        # Native pickup is the machined forearm rear face, not the movable wrist.
        root.attrib.pop('quat', None)
        mount = frame('rh_forearm', (0,0,.0001406))
        for name, prefix in zip(['index','middle','ring','pinky','thumb'],['ff','mf','rf','lf','th']):
            add(name, f'rh_{prefix}distal', (0,0,.029 if name=='thumb' else .027),
                (0,-.006,.018) if name!='thumb' else (0,-.006,.019))
        sheet['palm_center'] = frame('rh_palm',(0,0,.062))
        sheet['tcp'] = frame('rh_palm',(0,-.035,.09),(S,0,0,S))
        env = dict(approach='+z', open='+y', thumb='tip_thumb', pads=['pad_index','pad_middle','pad_ring'])
    elif ident == 'shadow_dexee':
        for node in list(wb):
            if node is not root:
                wb.remove(node); root.append(node)
        mount = frame('hand_base')
        for i,n in enumerate(['opposing','left','right']):
            site(n,f'F{i}/finger_distal',f'F{i}/fingertip_site',f'F{i}/distal_site')
        # Parallel three-finger geometry uses F0 as the opposing digit, not
        # an anatomical thumb. The palm reference is at the knuckle row.
        sheet['palm_center'] = frame('hand_base',(0,0,.19602))
        sheet['opposing_knuckle'] = frame('F0/finger_knuckle')
        sheet['tcp'] = frame('hand_base',(0,0,.3))
        env = dict(approach='+z', open='+y', thumb='opposing_knuckle', pads=['pad_opposing','pad_left','pad_right'])
    elif ident == 'sharpa_wave':
        mount = frame('right_hand_C_MC')
        for name in ['index','middle','ring','pinky','thumb']:
            b = f'right_{name}_DP'
            elem = doc.find(f'.//body[@name="{b}"]/geom[@name="right_{name}_fingertip_collision"]')
            site(name, b, f'right_{name}_fingertip', pad=[float(x) for x in elem.attrib['pos'].split()])
        sheet['palm_center'] = frame('right_hand_C_MC',(0,0,.065))
        sheet['tcp'] = frame('right_hand_C_MC',(0,0,.19))
        env = dict(approach='+z', open='+y', thumb='tip_thumb', pads=['pad_index','pad_middle','pad_ring'])
    elif ident == 'tetheria_aero_hand_open':
        root.attrib.pop('pos',None)
        mount = frame('tetheria_mount')
        for name,p in zip(['index','middle','ring','pinky','thumb'],['if','mf','rf','pf','th']):
            b=f'right_{name}_distal_link'
            elem=doc.find(f'.//body[@name="{b}"]/geom[@name="{p}_tip"]')
            site(name,b,f'{p}_tip',pad=[float(x) for x in elem.attrib['pos'].split()])
        sheet['palm_center'] = frame('palm',(0,-.005,.065))
        sheet['tcp'] = frame('tetheria_mount',(.11,0,.03))
        env = dict(approach='+x',open='-y',thumb='tip_thumb',pads=['pad_index','pad_middle','pad_ring'])
    elif ident == 'leap_v2_adv':
        # The vendor's CAD axes are oblique to the neutral primary fingertips.
        # Rotate the approach datum, not the vendor hand or its joints.
        mount = frame('4_finger_frame', quat=(.31, (1-.31**2)**.5, 0, 0))
        for name,suffix in [('index',''),('middle','_2'),('ring','_3'),('pinky','_4')]:
            add(name, 'dip_tip_soft_upward_cut'+suffix,(-.0103,-.03155,.00935),(-.009,-.025,.009))
        add('thumb','thumb_tip_hard',(.03349,-.00146,.01424),(.026,-.005,.014))
        sheet['palm_center'] = frame('4_finger_frame', (0,0,-.105))
        sheet['tcp'] = frame('4_finger_frame',(0,0,-.213),(0,1,0,0))
        env = dict(approach='+z',open='-y',thumb='tip_thumb',pads=['pad_index','pad_middle','pad_ring'])
    else:
        raise ValueError(ident)
    # The vendor's LEAP CAD origin is not an identified mechanical bolt face.
    # Do not present the oblique approach frame as one.
    if ident=='leap_v2_adv':
        return {'mount': mount, **sheet}, dict(palm='palm_center', **env)
    face = frame('tetheria_mount', quat=(S,0,S,0)) if ident=='tetheria_aero_hand_open' else mount
    return {'mount': mount, 'mount_face': face, **sheet}, dict(mount_face='mount_face', palm='palm_center', **env)


def prepare(ident, upstream, path, intake, vendor=None):
    kind = 'arm' if ident=='panda' else 'eef'
    family = 'arms' if kind=='arm' else 'eefs'
    package = f'robots/parts/{family}/{ident}'
    dest = REPO/'library'/package
    dest.mkdir(parents=True,exist_ok=True)
    source = path / upstream
    doc = ET.parse(source).getroot()
    wb = setup(doc,ident)
    model_file = f'{ident}.xml'
    if ident=='panda':
        # panda.xml's Franka Hand clock is -45°; nohand.xml's example
        # attachment points the opposite way. Keep the physical datum.
        b=doc.find('.//body[@name="attachment"]')
        b.set('quat','0.9238795325112867 0 0 -0.3826834323650898')
        mounts = {'flange': frame('link7',(0,0,.107),[.9238795325112867,0,0,-.3826834323650898])}
        declarations = {'up':'+z','front':'+x','origin':'base'}
    else:
        mounts,declarations = hands(doc,ident,wb)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        meshes = []
        for e in doc.findall('./asset/*[@file]'):
            rel = Path(e.get('file'))
            if vendor is None:
                # Sharpa assets are supplied under assets/right, others assets/.
                rel = Path('assets/right' if ident=='sharpa_wave' else 'assets')/rel
            else:
                rel=Path('assets')/rel
            e.set('file', rel.as_posix()); meshes.append(rel.as_posix())
            p=work/rel;p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():
                p.symlink_to((path / (rel.name if vendor else rel)).resolve())
        override=None
        if ident=='tetheria_aero_hand_open':
            key=ET.parse(path/'scene_right.xml').find('./keyframe/key')
            override=tuple([float(x) for x in key.get(k).split()] for k in ('qpos','ctrl'))
        if ident=='leap_v2_adv':
            doc.find('option').attrib.pop('apirate',None)
            doc.find('size').attrib.pop('nstack',None)
        home(doc,work,override)
    doc.insert(0,ET.Comment(f' UniEnv packaging of {upstream}: frame landmarks and portable relative mesh paths. '))
    ET.indent(doc,space='  ')
    payload=ET.tostring(doc,encoding='unicode')+'\n'
    if vendor:
        model_dir=intake/package
        model_dir.mkdir(parents=True,exist_ok=True)
        (model_dir/model_file).write_text(payload)
        for rel in meshes:
            p=model_dir/rel;p.parent.mkdir(parents=True,exist_ok=True)
            copyfile(path/Path(rel).name,p)
        (dest/'NOTICE').write_text('LEAP Hand v2 Advanced, right: LEAP Hand authors / v2-adv.leaphand.com.\n'
                                   'The CAD download page specifies CC BY-NC-SA Attribution-NonCommercial-ShareAlike without a numbered version.\n'
                                   'https://v2-adv.leaphand.com/leap_cad\n'
                                   'Official low-resolution MJCF and STL contents; UniEnv normalizes XML paths and adds home/frame metadata.\n')
        files={name:'intake:'+package+'/'+name for name in [model_file,*meshes]}
        files['NOTICE']='repo:NOTICE'
        external=''
        notices=['NOTICE']
        lic=NC
        provenance=f'url = {json.dumps(LEAP_URL)}\nsource_sha256 = {json.dumps(LEAP_HASH)}\nsource_member = {json.dumps(upstream)}\n'
    else:
        (dest/model_file).write_text(payload)
        deps=set(meshes)
        materials=mesh_dependencies(path,deps,doc,dest)
        files={model_file:'repo:'+model_file, **{x:'repo:'+x for x in materials}}
        external=f'''[[external]]
name = "menagerie"
url = "github:google-deepmind/mujoco_menagerie"
rev = "{MENAGERIE}"
path = "{path.name}"
mount = "."
include = {json.dumps(['LICENSE',*sorted(deps)])}
'''
        notices=['LICENSE']
        lic='Apache-2.0'
        provenance=f'url = "https://github.com/google-deepmind/mujoco_menagerie"\nrev = "{MENAGERIE}"\nsource = "{path.name}/{upstream}"\nsource_sha256 = "{hx(source)}"\n'
    entries='\n'.join(f'{json.dumps(k)} = {json.dumps(v)}' for k,v in files.items())
    fields='\n'.join(f'{k} = {json.dumps(v)}' for k,v in declarations.items() if v is not None)
    wording = ('LEAP Hand v2 Advanced official vendor right-hand MJCF (non-commercial ShareAlike as announced by the CAD page). '
               if vendor else f'MuJoCo Menagerie {path.name}, unbundled immutable upstream model resources.')
    if ident=='shadow_dexee':
        wording+=' F0 is labelled the opposing digit, not an anatomical thumb.'
    if ident=='shadow_hand':
        wording+=' MuJoCo native retains the four underactuated summed-joint tendon drives.'
    if ident=='tetheria_aero_hand_open':
        wording+=' The vendor spatial tendons and springs require verbatim MuJoCo MJCF physics; the portable projection is not a drive-equivalent replacement.'
    (dest/'package.toml').write_text(f'''id = "{package}"
version = "0.1.0"
kind = "{kind}"

[frame]
{fields}

[sources]
"*" = "{model_file}"

[interface]
role = "{kind}"
frames = {flat(mounts)}

{external}
[files]
{entries}

[licenses]
"**" = "{lic}"

[attribution]
text = {json.dumps(wording)}
{provenance}modified = {json.dumps([model_file])}
notices = {json.dumps(notices)}
''')
    if kind=='arm':
        joints=[e.get('name') for e in doc.findall('.//worldbody//joint')]
        with (dest/'package.toml').open('a') as f:
            f.write(f'\n[controllers.arm]\nlinks = "flange"\njoints = {json.dumps(joints)}\nmax_joint_speed = 0.4\n')
    print(ident,source,flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('menagerie',type=Path)
    ap.add_argument('--leap-zip',type=Path)
    ap.add_argument('--intake',type=Path,required=True)
    args=ap.parse_args()
    if subprocess.check_output(['git','-C',str(args.menagerie),'rev-parse','HEAD'],text=True).strip()!=MENAGERIE:
        raise ValueError('The supplied Menagerie checkout is not the declared pin')
    for ident, folder, model in [('panda','franka_emika_panda','panda_nohand.xml'),
        ('shadow_hand','shadow_hand','right_hand.xml'),('shadow_dexee','shadow_dexee','shadow_dexee.xml'),
        ('sharpa_wave','sharpa_wave','right_hand.xml'),('tetheria_aero_hand_open','tetheria_aero_hand_open','right_hand.xml')]:
        prepare(ident,model,args.menagerie/folder,args.intake)
    if args.leap_zip:
        if hx(args.leap_zip)!=LEAP_HASH:
            raise ValueError('LEAP download does not match the checked archive bytes')
        model='leapv2_right_low_res.xml'
        with tempfile.TemporaryDirectory() as work, ZipFile(args.leap_zip) as z:
            work=Path(work)
            def read(member):
                if Path(member).name!=member:
                    raise ValueError(member)
                p=work/member;p.write_bytes(z.read('leap_final_right/'+member));return p
            for e in ET.parse(read(model)).findall('./asset/mesh'):
                read(e.attrib['file'])
            prepare('leap_v2_adv',model,work,args.intake,vendor=True)


if __name__=='__main__':
    main()
