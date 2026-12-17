"""Material intake rewrites shading fields, not physical MJCF properties."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
import sys
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

pytest.importorskip('unienv_sim_assets')

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_a6_intake import (
    HEAD_MOUNT, LIBRARY, PEDESTAL, STAND, intake_files, prepare, shade, split_wrist_stl, split_wrist_visuals,
)


def test_mesh_scoped_materials_override_inline_rgba_without_touching_physics():
    xml = b'''<mujoco><asset><material name="arm_white" rgba="1 1 1 1"/>
      <mesh name="Base_L" file="shoulder.stl"/><mesh name="Link1_L" file="link.stl"/></asset>
      <worldbody><body name="mount"><geom mesh="Base_L" type="mesh" pos="1 2 3" mass="2" rgba="1 1 1 1"/>
      <body name="link"><joint name="hinge" range="-1 1"/><geom mesh="Link1_L" type="mesh" material="arm_white"/>
      </body></body></worldbody><contact><exclude body1="mount" body2="link"/></contact></mujoco>'''
    rows = {"shoulder_chrome": {"meshes": ["Base_L"], "metallic": 1., "roughness": .22, "rgba": [.8,.8,.82,1.]},
            "arm_white": {"meshes": ["Link1_L"], "metallic": 0, "roughness": .2, "rgba": [.86,.86,.85,1.]}}
    source, result = ET.fromstring(xml), ET.fromstring(shade(xml, rows))
    assert result.find(".//geom[@mesh='Base_L']").get("material") == "shoulder_chrome"
    assert result.find(".//geom[@mesh='Base_L']").get("rgba") is None
    assert result.find(".//geom[@mesh='Link1_L']").get("material") == "arm_white"
    for doc in (source, result):
        for material in doc.findall("./asset/material"):
            doc.find("asset").remove(material)
        for geom in doc.findall("./worldbody//geom"):
            for key in ("rgba", "material"):
                geom.attrib.pop(key, None)
        for element in doc.iter():
            element.text = element.tail = None
    assert ET.tostring(source) == ET.tostring(result)
    with pytest.raises(ValueError, match="Missing MJCF meshes"):
        shade(xml, {"arm_white": {**rows["arm_white"], "meshes": ["misspelt"]}})


def test_wrist_stl_split_reuses_original_facets_at_closed_edge_loop():
    def ring(y):
        return [(x, y, z) for x, z in ((1, 0), (0, 1), (-1, 0), (0, -1))]

    def facet(a, b, c):
        return pack("<12fH", 0, 0, 0, *a, *b, *c, 0)

    seam = ring(-2.)
    sides = []
    for y in (-3., -1.):
        close = ring(y)
        faces = []
        for i in range(4):
            j = (i + 1) % 4
            faces.extend((facet(seam[i], seam[j], close[j]), facet(seam[i], close[j], close[i])))
        sides.append(faces)
    tip, shell = sides
    hardware = facet((0., -2.5, 0.), (.1, -2.5, 0.), (0., -2.5, .1))
    original = bytes(80) + pack("<I", len(tip) + len(shell) + 1) + b"".join(tip + shell + [hardware])
    body, flange = split_wrist_stl(original, -2., (.99, 1.01))
    assert unpack_from("<I", body, 80) == (len(shell),)
    assert unpack_from("<I", flange, 80) == (len(tip) + 1,)
    assert body[84:] == b"".join(shell)
    assert flange[84:] == b"".join(tip + [hardware])
    faces = lambda data: Counter(data[i:i+50] for i in range(84, len(data), 50))
    assert faces(original) == faces(body) + faces(flange)
    with pytest.raises(ValueError, match="seam"):
        split_wrist_stl(original, -2., (.98, .99))


def test_wrist_mjcf_split_preserves_inertia_and_collider():
    xml = b'''<mujoco><asset><mesh name="Link7_L" file="meshes/Link7_L.STL"/></asset>
      <worldbody><body name="Link7_L"><inertial pos="0 0 0" mass="2" diaginertia="1 1 1"/>
      <geom type="mesh" mesh="Link7_L" contype="3" conaffinity="1" friction="1 .01 .001" material="arm_white"/>
      </body></worldbody></mujoco>'''
    result = ET.fromstring(split_wrist_visuals(xml, "Link7_L"))
    before = ET.fromstring(xml)
    assert result.find(".//inertial").attrib == before.find(".//inertial").attrib
    assert result.find(".//mesh[@name='Link7_L']").attrib == before.find(".//mesh[@name='Link7_L']").attrib
    collider = result.find(".//geom[@mesh='Link7_L']")
    assert collider.get("group") == "3"
    source = before.find(".//geom")
    assert all(collider.get(key) == value for key, value in source.attrib.items() if key != "material")
    for part in ("body", "flange"):
        name = f"Link7_L_{part}"
        visual = result.find(f".//geom[@mesh='{name}']")
        assert [visual.get(k) for k in ("group", "mass", "contype", "conaffinity")] == ["2", "0", "0", "0"]
        assert result.find(f".//mesh[@name='{name}']").get("file") == f"visual/{name}.STL"


@pytest.mark.parametrize("package,kind", [(STAND, "stand"), (PEDESTAL, "pedestal")])
def test_mount_uses_locked_generator_output_and_legacy_notice(tmp_path, package, kind):
    legacy = tmp_path / "legacy"
    (legacy / STAND).mkdir(parents=True)
    (legacy / STAND / "LICENSE-Tianji-Marvin").write_bytes(b"notice")
    generated = tmp_path / kind
    flags = {f"{kind}_dir": generated}
    generated.mkdir()
    (generated / f"tianji_{kind}.xml").write_bytes(b"<mujoco/>")
    (generated / "SOURCE.txt").write_bytes(b"measurement")
    files = {"LICENSE": b"notice", "model.xml": b"<mujoco/>", "SOURCE.txt": b"measurement"}
    paths = {name: f"intake:{package}/{name}" for name in files}
    paths["LICENSE"] = f"intake:{STAND}/LICENSE-Tianji-Marvin"
    spec = SimpleNamespace(id=package, files=paths, attribution={})
    locked = SimpleNamespace(files={k: sha256(v).hexdigest() for k, v in files.items()})
    with pytest.raises(ValueError, match=f"--{kind.replace('_', '-')}-dir"):
        list(intake_files(legacy, spec, locked))
    assert {k: v for k, _, v in intake_files(legacy, spec, locked, **flags)} == files
    (generated / "SOURCE.txt").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Unexpected input bytes"):
        list(intake_files(legacy, spec, locked, **flags))


@pytest.mark.parametrize("options", [{"tier": "public"}, {"stand_dir": Path("stand")}])
def test_pedestal_is_a_separate_nc_intake(tmp_path, options):
    with pytest.raises(ValueError, match="only the NC pedestal"):
        prepare(tmp_path / "intake", pedestal_dir=tmp_path / "pedestal", **options)


@pytest.mark.parametrize("options", [{"tier": "nc"}, {"stand_dir": Path("stand")}, {"pedestal_dir": Path("pedestal")},
                                     {"marvin_ccs_696": Path("legacy")}])
def test_head_mount_is_a_separate_public_intake(tmp_path, options):
    with pytest.raises(ValueError, match="--head-mount-dir"):
        prepare(tmp_path / "intake", head_mount_dir=tmp_path / "bracket", **options)


def test_public_head_mount_needs_no_gated_files(tmp_path):
    from unienv_sim_assets.spec import read_spec

    spec = read_spec(LIBRARY / HEAD_MOUNT / "package.toml")
    assert spec.licenses == {"**": "Apache-2.0"}
    assert spec.files["LICENSE"] == "repo:LICENSE"
    assert spec.files["SOURCE.txt"] == "repo:SOURCE.txt"
    files = {"bracket.obj": b"mesh", "model.xml": b"<mujoco><asset><material name='black_pla'/></asset></mujoco>"}
    (tmp_path / "bracket.obj").write_bytes(files["bracket.obj"])
    (tmp_path / "tianji_head_mount.xml").write_bytes(files["model.xml"])
    locked = SimpleNamespace(files={k: sha256(v).hexdigest() for k, v in files.items()})
    spec.attribution["material_input_sha256"] = {"model.xml": locked.files["model.xml"]}
    inputs = {k: data for k, _, data in intake_files(tmp_path, spec, locked)}
    assert inputs == {"bracket.obj": b"mesh", "model.xml": shade(files["model.xml"], spec.attribution["materials"])}


def test_head_mount_rear_and_tripod_datums_give_same_left_eye():
    import numpy as np
    from unienv_sim_assets.spec import read_spec

    rotation = pytest.importorskip("scipy.spatial.transform").Rotation

    def frame(package, name):
        pose = read_spec(LIBRARY / package / "package.toml").interface["frames"][name]["pose"]
        matrix = np.eye(4)
        matrix[:3, :3] = rotation.from_quat(np.roll(pose[3:], -1)).as_matrix()
        matrix[:3, 3] = pose[:3]
        return matrix

    camera = "robots/parts/cameras/zed_2i"
    rear = frame(HEAD_MOUNT, "seat") @ np.linalg.inv(frame(camera, "rear_mount"))
    tripod = frame(HEAD_MOUNT, "camera_mount") @ np.linalg.inv(frame(camera, "mount"))
    np.testing.assert_allclose(rear, tripod, atol=1e-9, rtol=0)
    eye = rear @ frame(camera, "left_optical")
    np.testing.assert_allclose(eye[:3, 3], [0.070486, 0.060, 0.335987], atol=1e-6)
    np.testing.assert_allclose(eye[:3, 2], [0.76604444, 0, -0.64278761], atol=1e-8)
