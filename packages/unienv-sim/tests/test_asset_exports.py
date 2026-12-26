"""Small, programmatically authored fixtures; no downloaded models required."""
import json
from dataclasses import replace
from multiprocessing import get_context
import shutil
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from unienv_sim.assets import (
    Actuator, Asset, AssetError, AssetIR, AssetOverrides, Box, CollisionFilter, CollisionGeom,
    ContactParams, Frame, Inertial, Joint, JointCoupling, JointLimits, Link, LinkOverride,
    LoopClosure, Mesh, PBRMaterial, Provenance, Tendon, VisualGeom, get_exporter, export_scene,
)
from unienv_sim.assets.export_cache import export_cached
from unienv_sim.assets._kinematics import rotation
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim.assets._rename import rename_ir
from unienv_sim.assets.convert import ExportResult, available_exporters
from unienv_sim.assets.corpus import CorpusSource, run_corpus
from unienv_sim.scene.dist import Fixed, Uniform
from unienv_sim.scene.spec import (
    CameraSpec, Intrinsics, Lighting, DistantLight, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec,
)


@pytest.fixture
def arm():
    box = Box((.1, .15, .2))
    inertia = Inertial(1.2, (.02, 0, 0), (.02, .03, .04, .001, 0., 0.))
    return AssetIR(
        "arm", "base", (Link("base"), Link("link", inertia, (VisualGeom("shell", box),), (
            CollisionGeom("solid", box, contact=ContactParams(.7, .2), groups=("a",)),)),
            Link("tip", inertia, (), (CollisionGeom("tip_shape", box, groups=("b",)),))),
        (Joint("swivel", "revolute", "base", "link", Pose((0, 0, .8)), axis=(0, 1, 0),
               limits=JointLimits(-.7, .7, 20.), default_position=.1, pivot=(.04, 0, 0)),
         Joint("finger", "revolute", "link", "tip", Pose((.2, 0, 0)), limits=JointLimits(-.5, .5))),
        (Frame("tcp", "tip", Pose((0, 0, .2))),),
        (Actuator("servo", "swivel", "position", 20., 2., 6., ctrl_range=(-1, 1),
                  gear=2., control_scale=.8, effort_bias=.5),),
        (JointCoupling("finger", "swivel", .5, .05),),
        (LoopClosure("closure", "link", "tip", Pose((.2, 0, 0))),),
        (Tendon("spring", (("swivel", 1.), ("finger", -.25)), 5., .2, (-1., 1.), (.1, .2)),),
        CollisionFilter(group_exclusions=(("a", "b"),), parent_child_collisions=True),
    )


@pytest.fixture
def textured_box(tmp_path):
    t = pytest.importorskip("trimesh")
    from PIL import Image

    # A small textured mesh in native glTF coordinates with UVs.
    mesh = t.creation.box(extents=(.1, .3, .2))
    uv = np.array([[k & 1, (k >> 1) & 1] for k in range(len(mesh.vertices))], dtype=float)
    mesh.visual = t.visual.TextureVisuals(uv=uv)
    (tmp_path / "box.glb").write_bytes(mesh.export(file_type="glb"))
    for name, color in {"rgb": (64, 100, 92), "orm": (255, 127, 64), "ao": (90, 90, 90),
                        "norm": (128, 128, 255), "emissive": (255, 30, 0)}.items():
        Image.new("RGB", (2, 2), color).save(tmp_path / f"{name}.png")
    pbr = PBRMaterial("paint", base_color_texture="rgb.png", metallic=.8, roughness=.6,
                      metallic_roughness_texture="orm.png", normal_texture="norm.png", occlusion_texture="ao.png",
                      emissive_texture="emissive.png", emissive=(1., .5, .2))
    return AssetIR("box", "box", (Link("box", Inertial(1., inertia=(.02, .02, .02, 0, 0, 0)),
                                       (VisualGeom("painted", Mesh("box.glb"), material=pbr),),
                                       (CollisionGeom("shape", Box((.1, .2, .3))),)),),
                   provenance=Provenance(str(tmp_path / "original.urdf"), "urdf", "hash", "fixture", "1"))


def test_mjcf_roundtrip(arm, tmp_path):
    mj = pytest.importorskip("mujoco")
    asset = Asset(arm)
    result = asset.export("mjcf", tmp_path / "both")
    model = mj.MjModel.from_xml_path(str(result.path))
    assert (model.njnt, model.nbody, model.nu, model.neq, model.ntendon) == (2, 4, 1, 2, 1)
    assert model.body("link").mass[0] == pytest.approx(1.2)
    assert model.joint("swivel").range == pytest.approx((-.7, .7))
    assert model.actuator("servo").gainprm[0] == pytest.approx(4.)
    assert model.actuator("servo").biasprm[:3] == pytest.approx((.25, -5., -.5))
    np.testing.assert_allclose(model.tendon_lengthspring[0], (.1, .2))
    attrs = ET.parse(result.path)
    assert attrs.find('.//equality/connect').get('site1') is not None
    geoms = [g for g in range(model.ngeom) if model.geom_contype[g]]
    a, b = geoms
    assert not ((model.geom_contype[a] & model.geom_conaffinity[b]) or
                (model.geom_contype[b] & model.geom_conaffinity[a]))
    rng = np.random.default_rng(42)
    data = mj.MjData(model)
    for _ in range(5):
        q = {j.name: rng.uniform(j.limits.lower, j.limits.upper) for j in arm.joints}
        for name, val in q.items():
            data.qpos[model.joint(name).qposadr[0]] = val
        mj.mj_kinematics(model, data)
        for name, pose in link_pose_map(arm, q).items():
            np.testing.assert_allclose(data.body(name).xpos, pose.position, atol=1e-10)
            np.testing.assert_allclose(data.body(name).xmat.reshape(3, 3), rotation(pose.quat), atol=1e-10)
    restitution, = (e for e in result.loss.entries if e.feature == "restitution")
    assert (restitution.action, restitution.category) == ("approximated", "mapped")


def test_direct_restitution_allows_canonical_contact_screen(arm):
    pytest.importorskip("mujoco")
    from unienv_sim.assets._probe_configurations import CanonicalContacts

    # A mapped solref changes the response, not which geoms can make contact.
    assert CanonicalContacts(Asset(arm), arm).source == "canonical_ir_to_mjcf"


def test_mjcf_metallic_material_classic_fallback(tmp_path):
    mj = pytest.importorskip("mujoco")
    from unienv_sim.assets._mujoco_material import classic_metal

    base_color = (.35, .45, .55, .8)
    metal = PBRMaterial(base_color=base_color, metallic=.8, roughness=.28, alpha_mode="blend")
    override = (.12, .24, .05)
    materials = (metal, replace(metal, roughness=.7), replace(metal, classic=override), replace(metal, metallic=0.))
    visuals = tuple(VisualGeom(f"panel{i}", Box((.1, .1, .1)), material=mat) for i, mat in enumerate(materials))
    ir = AssetIR("panel", "panel", (Link("panel", visuals=visuals),))
    result = Asset(ir).export("mjcf", tmp_path)
    xml = ET.parse(result.path).findall("./asset/material")
    model = mj.MjModel.from_xml_path(str(result.path))
    for el, mat in zip(xml, materials, strict=True):
        i = model.material(el.get("name")).id
        assert model.mat_rgba[i] == pytest.approx(base_color)
        assert model.mat_metallic[i] == pytest.approx(mat.metallic)
        assert model.mat_roughness[i] == pytest.approx(mat.roughness)
        if mat.metallic > 0.:
            expected = mat.classic or classic_metal(mat.metallic, mat.roughness)[1:]
            assert (model.mat_specular[i], model.mat_shininess[i], model.mat_reflectance[i]) == pytest.approx(expected, abs=1e-6)
        else:
            assert not el.attrib.keys() & {"specular", "shininess", "reflectance"}


def test_mjcf_shell_mesh_and_massless_intermediate_native_load(tmp_path):
    mj = pytest.importorskip("mujoco")
    from unienv_sim.assets._corpus_load import run_load
    from unienv_sim.assets.convert import get_importer

    mesh = tmp_path / "plate.obj"
    mesh.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3\nf 1 3 4\n")
    path = tmp_path / "robot.xml"
    path.write_text('''<mujoco>
        <asset><mesh name="plate" file="plate.obj" inertia="shell"/></asset>
        <worldbody><body name="wrist">
          <joint name="yaw" axis="0 0 1"/><joint name="pitch" axis="0 1 0"/>
          <geom type="sphere" size=".1"/>
          <geom type="mesh" mesh="plate" mass="0" contype="0" conaffinity="0"/>
        </body></worldbody>
    </mujoco>''')
    original = mj.MjModel.from_xml_path(str(path))
    ir = get_importer("mjcf").load(path).ir
    assert ir.links[-1].visuals[-1].geometry.inertia_mode == "shell"
    assert ir.links[1].inertial is None
    result = Asset(ir).export("mjcf", tmp_path / "generated")
    model = mj.MjModel.from_xml_path(str(result.path))
    assert (model.nq, model.nv) == (original.nq, original.nv)
    assert model.body_mass[model.body(ir.links[1].name).id] > 0
    assert ET.parse(result.path).find('./asset/mesh').get('inertia') == 'shell'
    assert "inertia" in result.loss.features()

    _, findings = run_load(path, (ir, {("mjcf", None): result}), backends=("mujoco",))
    assert [d.code for d in findings] == ["CORPUS_NATIVE_LOAD_PASSED"]
    result.path.write_text('<mujoco><invalid_element/></mujoco>')
    _, findings = run_load(path, (ir, {("mjcf", None): result}), backends=("mujoco",))
    assert [(d.severity, d.code) for d in findings] == [("error", "CORPUS_NATIVE_LOAD_FAILED")]
    assert "invalid_element" in findings[0].message


def test_mjcf_converts_ascii_stl_collision_to_obj(tmp_path):
    mj = pytest.importorskip("mujoco")
    pytest.importorskip("trimesh")
    from unienv_sim.assets.convert import get_importer

    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    facets = []
    for face in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)):
        facets += ["facet normal 0 0 0", "outer loop",
                   *("vertex %d %d %d" % vertices[i] for i in face), "endloop", "endfacet"]
    (tmp_path / "tetra.stl").write_text("\n".join(["solid tetra", *facets, "endsolid tetra"]))
    urdf = tmp_path / "tetra.urdf"
    urdf.write_text('''<robot name="tetra"><link name="base">
      <collision><geometry><mesh filename="tetra.stl"/></geometry></collision>
    </link></robot>''')
    ir = get_importer("urdf").load(urdf).ir
    exported = get_exporter("mjcf").export(ir, tmp_path / "out")
    assert all(path.suffix != ".stl" for path in exported.files)
    assert mj.MjModel.from_xml_path(str(exported.path)).nmesh == 1


@pytest.mark.parametrize("file_backed", [False, True])
def test_mjcf_thickens_planar_collision_but_does_not_change_visual_faces(tmp_path, file_backed):
    mj = pytest.importorskip("mujoco")
    pytest.importorskip("trimesh")
    from unienv_sim.assets.ir import TriangleMesh, SourceLocation

    source = SourceLocation(str(tmp_path / "source.urdf"), 3, 6, "robot/link/collision")
    triangle = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),))
    if file_backed:
        (tmp_path / "triangle.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    shape = Mesh("triangle.obj") if file_backed else triangle
    ir = AssetIR("plate", "plate", (Link("plate", visuals=(VisualGeom("tri", shape),),
                                        collisions=(CollisionGeom("collider", shape, source=source),)),),
                 provenance=Provenance(source.file, "urdf", "hash", "fixture", "1"))
    result = get_exporter("mjcf").export(ir, tmp_path / "out")
    model = mj.MjModel.from_xml_path(str(result.path))
    visual = model.geom("visual_1_tri").dataid[0]
    assert model.mesh_facenum[visual] == 1
    assert any(entry.item == "collider" and "thickened" in entry.detail for entry in result.loss.entries)
    if file_backed:
        d, = result.diagnostics
        assert d.code == "MJCF_COLLISION_MESH_REPAIRED"
        assert (d.file, d.line, d.column, d.element) == (source.file, 3, 6, source.element_path)
        assert "at least 4 vertices required" in d.native[0].text
        # Position keys also need a model compile. It must still use the same
        # native repair path rather than rejecting the planar collider.
        keyed = replace(ir, keyframes={"home": {}}, default_keyframe=None)
        result = get_exporter("mjcf").export(keyed, tmp_path / "with-keys", role="physics")
        assert [d.code for d in result.diagnostics] == ["MJCF_COLLISION_MESH_REPAIRED"]
        loaded = Asset.load(result.path).ir
        assert loaded.keyframes == {"home": {}} and loaded.default_keyframe is None


def test_mjcf_preserves_tensor_precision_and_clamps_only_roundoff_at_triangle_boundary(tmp_path):
    mj = pytest.importorskip("mujoco")
    from unienv_sim.assets._kinematics import tensor

    rotated = Inertial(1., inertia=(.010256788548111484, .0021109968780327125, .010243220732287303,
                                   -.000560578975088342, -.00013043215541005222, -.0006426336552609748))
    boundary = Inertial(1., inertia=(.1, .1, .200000000000005, 0., 0., 0.))
    almost_singular = Inertial(1., inertia=(5e-17, .215, .215, 0., 0., 0.))
    ir = AssetIR("bolt", "root", (Link("root"), Link("rotated", rotated), Link("boundary", boundary),
                                  Link("almost_singular", almost_singular)),
                 (Joint("first", "continuous", "root", "rotated"), Joint("second", "continuous", "root", "boundary"),
                  Joint("third", "continuous", "root", "almost_singular")))
    result = get_exporter("mjcf").export(ir, tmp_path / "out")
    model = mj.MjModel.from_xml_path(str(result.path))
    body = model.body("rotated")
    axes = rotation(body.iquat)
    np.testing.assert_allclose((axes * body.inertia) @ axes.T, tensor(rotated.inertia), rtol=0, atol=1e-15)
    assert any(entry.item == "boundary" and "triangle boundary" in entry.detail for entry in result.loss.entries)
    assert min(model.body("almost_singular").inertia) > mj.mjMINVAL
    assert any(entry.item == "almost_singular" and "minimum" in entry.detail for entry in result.loss.entries)


def test_mjcf_planar_decomposition_matches_core_fk(tmp_path):
    mj = pytest.importorskip("mujoco")
    platform = Link("platform", Inertial(1., inertia=(.02, .02, .02, 0, 0, 0)))
    ir = AssetIR("planar", "base", (Link("base"), platform), (
        Joint("plane", "planar", "base", "platform", origin=Pose((.1, .2, .3)),
              axis=(1., 2., 3.), pivot=(.1, 0., -.1)),
    ))
    result = Asset(ir).export("mjcf", tmp_path / "planar")
    model = mj.MjModel.from_xml_path(str(result.path))
    data = mj.MjData(model)
    for q in ((0., 0., 0.), (.15, -.4, .8), (-.2, .3, -.5)):
        for name, value in zip(("plane__u", "plane__v", "plane"), q):
            data.qpos[model.joint(name).qposadr[0]] = value
        mj.mj_kinematics(model, data)
        pose = link_pose_map(ir, {"plane": q})["platform"]
        # The oblique axes are rounded when MjSpec writes them as XML.
        np.testing.assert_allclose(data.body("platform").xpos, pose.position, atol=1e-6)
        np.testing.assert_allclose(data.body("platform").xmat.reshape(3, 3), rotation(pose.quat), atol=1e-6)


def test_roles_and_proxy(arm, tmp_path, monkeypatch):
    pytest.importorskip("mujoco")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    handle = Asset(arm).handle("mjwarp", "physics")
    path = handle.file("mjcf")
    assert "physics" in path.parent.name and not handle.supplied
    assert "inertia" not in handle.loss("mjcf").features()
    assert not any(e.get("name", "").startswith("visual_") for e in ET.parse(path).iter("geom"))
    proxy = handle.proxy("mjcf")
    assert proxy.parent.name.endswith("-proxy") and proxy != path
    assert any(e.get("name", "").startswith("visual_") for e in ET.parse(proxy).iter("geom"))
    render = get_exporter("mjcf").export(arm, tmp_path / "render", role="render")
    tree = ET.parse(render.path)
    assert len(tree.findall(".//body")) == len(arm.links)
    assert tree.find(".//inertial") is None and tree.find("actuator") is None
    assert all(e.get("contype") == "0" for e in tree.iter("geom"))


def test_usd_joints_and_collision(arm, tmp_path):
    pytest.importorskip("pxr")
    from pxr import Usd, UsdPhysics

    result = Asset(arm).export("usd", tmp_path)
    stage = Usd.Stage.Open(str(result.path))
    joints = {p.GetDisplayName(): p for p in stage.Traverse() if p.IsA(UsdPhysics.Joint)}
    assert UsdPhysics.RevoluteJoint(joints["swivel"]).GetUpperLimitAttr().Get() == pytest.approx(np.rad2deg(.7))
    assert UsdPhysics.DriveAPI(joints["swivel"], "angular").GetStiffnessAttr().Get() == pytest.approx(np.deg2rad(20.))
    assert UsdPhysics.Joint(joints["closure"]).GetExcludeFromArticulationAttr().Get()
    assert sum(p.HasAPI(UsdPhysics.ArticulationRootAPI) for p in stage.Traverse()) == 1
    assert sum(p.HasAPI(UsdPhysics.MassAPI) for p in stage.Traverse()) == 2
    assert sum(p.IsA(UsdPhysics.CollisionGroup) for p in stage.Traverse()) == 2
    assert {"joint_coupling", "actuator_transmission", "tendon"} <= set(result.loss.features())
    render = Asset(arm).export("usd", tmp_path / "render", role="render")
    stage = Usd.Stage.Open(str(render.path))
    assert not any(p.HasAPI(UsdPhysics.CollisionAPI) or p.HasAPI(UsdPhysics.MassAPI) for p in stage.Traverse())


@pytest.mark.parametrize("key,value,usd_type", [
    ("solref", (.004, 1.), "double[]"), ("solimp", [.7, .88, .003, .4, 1.5], "double[]"),
    ("priority", 1, "int"), ("condim", 6, "int"),
    ("gap", .002, "double"), ("margin", .001, "double"), ("solmix", 0., "double"),
])
def test_usd_native_collider_contact(arm, tmp_path, key, value, usd_type):
    pytest.importorskip("pxr")
    from pxr import Usd, UsdPhysics

    link = arm.links[1]
    geom = replace(link.collisions[0], contact=ContactParams(backends={"mujoco": {key: value}}))
    ir = replace(arm, links=(arm.links[0], replace(link, collisions=(geom,)), arm.links[2]))
    exporter = get_exporter("usd")
    assert exporter.cache_tags(ir, "physics") and not exporter.cache_tags(ir, "render")
    assert not exporter.cache_tags(arm, "physics")
    result = export_cached(ir, exporter, "physics", False, tmp_path)
    assert "contact_parameter" not in result.loss.features()
    stage = Usd.Stage.Open(str(result.path))
    solid, untouched = [p for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI)]
    assert not untouched.GetAuthoredPropertiesInNamespace("mjc")
    attr, = solid.GetAuthoredPropertiesInNamespace("mjc")
    assert attr.GetName() == f"mjc:{key}" and str(attr.GetTypeName()) == usd_type
    assert (list(attr.Get()) if usd_type == "double[]" else attr.Get()) == pytest.approx(value)


def test_usd_native_mjcf_defaults_keep_portable_bytes_and_cache_key(tmp_path):
    pytest.importorskip("pxr")
    pytest.importorskip("mujoco")
    source = tmp_path / "default.xml"
    source.write_text('<mujoco><worldbody><body name="body"><geom type="sphere" size=".02"/></body></worldbody></mujoco>')
    ir = Asset.load(source).ir
    link = ir.links[-1]
    geom, = link.collisions
    assert geom.contact.backends["mujoco"]["gap"] == 0.
    portable = replace(geom, contact=ContactParams(friction=geom.contact.friction))
    stripped = replace(ir, links=(*ir.links[:-1], replace(link, collisions=(portable,))))
    exporter = get_exporter("usd")
    assert not exporter.cache_tags(ir, "physics") and not exporter.cache_tags(ir, None)
    actual = export_cached(ir, exporter, "physics", False, tmp_path)
    baseline = export_cached(stripped, exporter, "physics", False, tmp_path)
    assert actual.path.parent.name == baseline.path.parent.name
    assert actual.path.read_bytes() == baseline.path.read_bytes()


@pytest.mark.parametrize("friction,field", [
    ((.6, .005, .0001), None), ((.6, .005 + 1e-13, .0001), None),
    ((.6, 0., .0001), "torsionalfriction"), ((.6, .005, .00011), "rollingfriction"),
])
def test_usd_native_contact_only_tuned_fields(tmp_path, friction, field):
    pytest.importorskip("pxr")
    from pxr import Usd

    native = {"friction": friction, "gap": 0., "margin": 0., "priority": 0, "condim": 3, "solmix": 1.,
              "solref": [.02 + 1e-13, 1.], "solimp": [.9, .95, .001, .5, 2.]}
    contact = ContactParams(.6, backends={"mujoco": native})
    geom = CollisionGeom("solid", Box((.1, .2, .3)), contact=contact)
    ir = AssetIR("test", "base", (Link("base", collisions=(geom,)),))
    exporter = get_exporter("usd")
    assert bool(exporter.cache_tags(ir, "physics")) == bool(field)
    assert not exporter.cache_tags(ir, "render")
    result = Asset(ir).export("usd", tmp_path)
    stage = Usd.Stage.Open(str(result.path))
    attrs = [a.GetName() for p in stage.Traverse() for a in p.GetAuthoredPropertiesInNamespace("mjc")]
    assert attrs == ([f"mjc:{field}"] if field else [])


@pytest.mark.parametrize("portable", [None, 0., .32])
def test_usd_native_contact_material_and_losses(tmp_path, portable):
    pytest.importorskip("pxr")
    from pxr import Usd, UsdPhysics, UsdShade

    native = {"friction": (.6, .012, .003), "solref": [.004, 1.], "solreffriction": [.01, 1.]}
    contact = ContactParams(portable, .3, {"mujoco": native, "usd": {"static_friction": .9}, "other": {"x": 0}})
    geom = CollisionGeom("solid", Box((.1, .2, .3)), contact=contact)
    ir = AssetIR("test", "base", (Link("base", collisions=(geom,)),))
    result = Asset(ir).export("usd", tmp_path)
    losses = [e for e in result.loss.entries if e.feature == "contact_parameter"]
    assert {e.detail.split()[0] for e in losses} == {"mujoco.solreffriction", "other.x"}
    assert all(e.action == "dropped" for e in losses)
    stage = Usd.Stage.Open(str(result.path))
    prim, = [p for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI)]
    assert list(prim.GetAttribute("mjc:solref").Get()) == native["solref"]
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
    api = UsdPhysics.MaterialAPI(material.GetPrim())
    if portable is None:
        assert not api.GetDynamicFrictionAttr().HasAuthoredValueOpinion()
    else:
        assert api.GetDynamicFrictionAttr().Get() == pytest.approx(portable)
    assert api.GetStaticFrictionAttr().Get() == pytest.approx(.9)
    assert api.GetRestitutionAttr().Get() == pytest.approx(.3)
    assert material.GetPrim().GetAttribute("mjc:torsionalfriction").Get() == .012
    assert material.GetPrim().GetAttribute("mjc:rollingfriction").Get() == .003


def test_urdf_losses_and_mimic(arm, tmp_path):
    result = Asset(arm).export("urdf", tmp_path)
    root = ET.parse(result.path)
    mimic = root.find(".//joint[@name='finger']/mimic")
    assert mimic.attrib == {"joint": "swivel", "multiplier": "0.5", "offset": "0.05"}
    assert root.find(".//joint[@name='swivel']/origin") is not None
    assert {"loop_closure", "tendon", "actuator", "collision_filter", "joint_pivot"} <= set(result.loss.features())
    glb = root.find(".//visual/geometry/mesh").get("filename")
    assert (result.path.parent / glb).read_bytes()[:4] == b"glTF"


@pytest.mark.parametrize("role", (None, "physics", "render"))
def test_urdf_reports_offset_pivot_topology_but_still_checks_fk(tmp_path, role):
    from unienv_sim.assets import SourceLocation
    from unienv_sim.assets._corpus_exports import _one_reimport

    loc = SourceLocation(str(tmp_path / "source.xml"), 9, 5, "mujoco/worldbody/body/joint")
    joint = Joint("finger", "revolute", "base", "tip", Pose((.3, 0., .2)), axis=(0., 1., 0.),
                  limits=JointLimits(-1., 1.), pivot=(.04, 0., .1), default_position=.3, source=loc)
    ir = AssetIR("gripper", "base", (Link("base"), Link("tip")), (joint,))
    result = get_exporter("urdf+glb").export(ir, tmp_path / "out", role=role)
    label = f"urdf+glb/{role or 'both'}"

    def audit():
        return _one_reimport(tmp_path / "source.xml", ir, "urdf+glb", role, result, label, True)

    findings = audit()
    assert not any(d.severity == "error" for d in findings)
    extra = [d for d in findings if d.code == "CORPUS_PARITY_LOSS" and d.field == "name"]
    assert {d.actual for d in extra} == {"'tip__pivot'", "'finger__pivot_offset'"}
    assert all((d.file, d.line, d.column) == (loc.file, loc.line, loc.column) for d in extra)
    tree = ET.parse(result.path)
    tree.find(".//joint[@name='finger__pivot_offset']/origin").set("xyz", "0 0 0")
    tree.write(result.path)
    assert any(d.code == "CORPUS_PARITY_MISMATCH" and d.field == "forward kinematics position" for d in audit())


def test_mjcf_reads_shared_atlas_once_and_keeps_uvs(textured_box, tmp_path, monkeypatch):
    mj = pytest.importorskip("mujoco")
    from PIL import Image
    from unienv_sim.assets.ir import TriangleMesh

    link, = textured_box.links
    painted, = link.visuals
    triangle = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),))
    bare = replace(painted, name="no_uv", geometry=triangle)
    ir = replace(textured_box, links=(replace(link, visuals=(painted, bare)),))
    original, reads = Image.open, []

    def track(path, *args, **kwargs):
        if path == tmp_path / "rgb.png":
            reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Image, "open", track)
    result = Asset(ir).export("mjcf", tmp_path / "mjcf")
    assert len(reads) == 1  # MJCF material, not another copy per trimesh visual.
    model = mj.MjModel.from_xml_path(str(result.path))
    assert model.nmesh == 2 and np.all(model.mesh_texcoordnum > 0)
    assert [e.item for e in result.loss.entries if e.feature == "texture_coordinates"] == ["no_uv"]


@pytest.mark.parametrize("target", ("gltf", "urdf+glb", "usd", "mjcf"))
def test_textured_glb(target, textured_box, tmp_path):
    result = None
    if target == "mjcf":
        mj = pytest.importorskip("mujoco")
        from unienv_sim.assets._mujoco_material import classic_metal

        result = Asset(textured_box).export(target, tmp_path / target)
        data = mj.MjModel.from_xml_path(str(result.path))
        expected = classic_metal(.8 * 64 / 255, .6 * 127 / 255)[1:]
        assert (data.mat_specular[0], data.mat_shininess[0], data.mat_reflectance[0]) == pytest.approx(expected, abs=1e-6)
        roles = mj.mjtTextureRole
        for role in (roles.mjTEXROLE_RGB, roles.mjTEXROLE_ORM, roles.mjTEXROLE_NORMAL, roles.mjTEXROLE_EMISSIVE):
            idx = data.mat_texid[0, int(role)]
            assert idx >= 0
            space = mj.mjtColorSpace
            color = role in (roles.mjTEXROLE_RGB, roles.mjTEXROLE_EMISSIVE)
            assert data.tex_colorspace[idx] == int(space.mjCOLORSPACE_SRGB if color else space.mjCOLORSPACE_LINEAR)
        assert any(p.suffix == ".msh" for p in result.files)
        assert data.mesh_texcoordnum[0] > 0
    elif target == "usd":
        pytest.importorskip("pxr")
        from pxr import Usd, UsdShade

        result = Asset(textured_box).export(target, tmp_path / target)
        stage = Usd.Stage.Open(str(result.path))
        shaders = [UsdShade.Shader(p) for p in stage.Traverse() if p.IsA(UsdShade.Shader)]
        inputs = next(s for s in shaders if s.GetIdAttr().Get() == "UsdPreviewSurface")
        assert inputs.GetInput("occlusion").GetConnectedSource()
        textures = [s for s in shaders if s.GetIdAttr().Get() == "UsdUVTexture"]
        assert len(textures) == 5
        for texture in textures:
            assert [texture.GetInput(k).Get() for k in ("wrapS", "wrapT")] == ["repeat", "repeat"]
    else:
        g = pytest.importorskip("pygltflib")
        result = Asset(textured_box).export(target, tmp_path / target)
        glb = g.GLTF2().load(str(next(p for p in result.files if p.suffix == ".glb")))
        mat = glb.materials[0]
        assert mat.pbrMetallicRoughness.metallicRoughnessTexture is not None
        assert mat.normalTexture is not None and mat.occlusionTexture is not None
        assert mat.emissiveTexture is not None


def test_usd_keeps_gltf_texture_wrap_modes(textured_box, tmp_path):
    pytest.importorskip("pxr")
    g = pytest.importorskip("pygltflib")
    from pxr import Usd, UsdShade

    result = Asset(textured_box).export("gltf", tmp_path / "gltf")
    glb = g.GLTF2().load(str(next(p for p in result.files if p.suffix == ".glb")))
    glb.samplers = [g.Sampler(wrapS=33071, wrapT=33648)]
    glb.textures[glb.materials[0].pbrMetallicRoughness.baseColorTexture.index].sampler = 0
    source = tmp_path / "wrapped.glb"
    glb.save_binary(str(source))
    usd = Asset.load(source).export("usd", tmp_path / "usd", role="render")
    stage = Usd.Stage.Open(str(usd.path))
    shaders = [UsdShade.Shader(p) for p in stage.Traverse() if p.IsA(UsdShade.Shader)]
    wraps = {s.GetPrim().GetName(): tuple(s.GetInput(k).Get() for k in ("wrapS", "wrapT"))
             for s in shaders if s.GetIdAttr().Get() == "UsdUVTexture"}
    assert wraps["BaseColor"] == ("clamp", "mirror")
    assert wraps["Normal"] == ("repeat", "repeat")


def test_urdf_audit_compares_embedded_glb_texture_pixels(textured_box, tmp_path):
    pytest.importorskip("pygltflib")
    from PIL import Image

    from unienv_sim.assets._consistency import compare_features
    from unienv_sim.assets.convert import get_importer

    result = get_exporter("urdf+glb").export(textured_box, tmp_path / "urdf")
    reloaded = get_importer("urdf").load(result.path).ir
    issues = tuple(compare_features(textured_box, reloaded, {}, {}, physics=False, render=True))
    assert not issues
    Image.new("RGB", (2, 2), (0, 0, 0)).save(tmp_path / "rgb.png")
    issues = tuple(compare_features(textured_box, reloaded, {}, {}, physics=False, render=True))
    assert len(issues) == 1 and "base_color_texture" in issues[0][-1]


def test_bundle_is_equal_and_relocatable(textured_box, tmp_path):
    result = Asset(textured_box).export("ir-json", tmp_path / "out", role="physics")
    assert not result.loss
    assert any(d.code == "IR_JSON_LOSSLESS" for d in result.diagnostics)
    moved = tmp_path / "moved"
    shutil.move(result.path.parent, moved)
    for original in (*tmp_path.glob("*.png"), tmp_path / "box.glb"):
        original.unlink()
    asset = Asset.load(moved / result.path.name)
    assert asset.ir == textured_box
    result = asset.export("gltf", tmp_path / "converted")
    assert result.path.is_file()
    restored = Asset.from_dict(json.loads(json.dumps(asset.to_dict())))
    assert restored.ir == asset.ir


def test_sources_and_inconsistency(arm, tmp_path):
    from dataclasses import replace

    canonical = Asset(arm).export("ir-json", tmp_path / "canonical").path
    renamed = rename_ir(arm, {"swivel": "hinge"}, {"link": "part"})
    native = Asset(renamed).export("ir-json", tmp_path / "native").path
    mapping = {"*": canonical, "mujoco:physics": native, "*:render": canonical}
    kwargs = dict(joint_map={"mujoco:physics": {"hinge": "swivel"}},
                  body_map={"mujoco:physics": {"part": "link"}})
    asset = Asset.load(mapping, **kwargs)
    handle = asset.handle("mjx", "physics")
    assert handle.consistency.ok and handle.supplied and handle.source_path == native
    # A declared backend may not accept IR JSON as a native input. Explicit
    # export then converts the supplied asset back to canonical names.
    result = handle.file("ir-json")
    from unienv_sim.plugins import backends, families

    if "mjx" in backends() and "ir-json" not in backends()["mjx"].spec.physics.asset_targets:
        assert result != native
        converted = Asset.load(result).ir
        assert tuple(j.name for j in converted.joints) == tuple(j.name for j in arm.joints)
        assert tuple(link.name for link in converted.links) == tuple(link.name for link in arm.links)
    else:
        assert result == native
    assert asset.handle("genesis", "render").source_key == "*:render"
    assert not Asset.load(canonical).handle("mjx", "physics").supplied
    if "isaac" in families():
        assert Asset.load({"*": canonical, "isaac": canonical}).handle("ovphysx", "physics").source_key == "isaac"
    else:
        with pytest.raises(ValueError, match="Known backends:.*ovphysx"):
            Asset.load({"*": canonical, "isaac": native})
    with pytest.raises(ValueError, match="Canonical key"):
        Asset.load({"custom": canonical}, known_backends=("custom",))
    with pytest.raises(AssetError, match="name: expected .*got"):
        Asset.load(mapping)
    # Change the fixed-frame kinematics in a file that otherwise names things correctly.
    changed = replace(arm, joints=(replace(arm.joints[0], origin=Pose((0, 0, 1.))), arm.joints[1]))
    mismatch = Asset(changed).export("ir-json", tmp_path / "other").path
    with pytest.warns(UserWarning, match="forward kinematics position"):
        other = Asset.load({"*": canonical, "genesis": mismatch}, strict=False)
    assert not other.handle("genesis", "physics").consistency.ok
    overrides = AssetOverrides(links={"link": LinkOverride(mass=3.), "no-such-link": LinkOverride(mass=2.)})
    patched = asset.with_overrides(overrides)
    assert patched.ir.links[1].inertial.mass == 3.
    assert any(d.code == "OVERRIDE_NO_MATCH" for d in patched.diagnostics)
    assert asset.ir.links[1].inertial.mass == 1.2
    assert Asset.from_dict(patched.to_dict()).ir == patched.ir


class _Exporter:
    target = "cache-test"
    version = "test"

    def __init__(self, count):
        self.count = count

    def export(self, ir, out_dir, **_):
        with self.count.open("a") as writer:
            writer.write("called\n")
        path = out_dir / "asset.txt"
        path.write_text(ir.name)
        return ExportResult(path, (path,))


def _cache_worker(tmp_path):
    ir = AssetIR("test", "base", (Link("base"),))
    result = export_cached(ir, _Exporter(tmp_path / "count"), "physics", False, tmp_path / "cache")
    assert result.path.read_text() == "test"


def test_cache_atomic(tmp_path):
    ctx = get_context("spawn")
    procs = [ctx.Process(target=_cache_worker, args=(tmp_path,)) for _ in range(3)]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(20)
        if proc.is_alive():
            proc.kill()
            proc.join()
        assert proc.exitcode == 0
    assert (tmp_path / "count").read_text() == "called\n"


@pytest.mark.parametrize("target", ("mjcf", "usd", "urdf+glb", "ir-json"))
def test_export_scene(target, arm, textured_box, tmp_path):
    pose = Pose((1., 2., 3.))
    scene = SceneSpec(.02, robots=(RobotSpec("robot", Asset(arm), base_pose=Fixed(pose),
                                            initial_joint_positions={"swivel": Uniform(.2, .21)}),),
                      slots=(ObjectSlot("slot", (ObjectSpec("box", Asset(textured_box)),), pose=Pose((4., 0., 0.))),),
                      cameras=(CameraSpec("camera", (64, 48), Intrinsics(30, 30, 32, 24), mount=("robot", "tip")),),
                      lighting=Lighting(lights=(DistantLight("key"),)))
    if target == "mjcf":
        mj = pytest.importorskip("mujoco")
        result = export_scene(scene, target, tmp_path, env_id=2, seed=3)
        model = mj.MjModel.from_xml_path(str(result.path))
        assert model.ncam == model.nlight == model.nkey == 1
        np.testing.assert_allclose(model.body("e0_robot__base").pos, pose.position)
        np.testing.assert_allclose(model.body("e1_slot__box").pos, (4, 0, 0))
    elif target == "usd":
        pytest.importorskip("pxr")
        from pxr import Usd, UsdGeom

        result = export_scene(scene, target, tmp_path, env_id=2, seed=3)
        stage = Usd.Stage.Open(str(result.path))
        assert sum(p.IsA(UsdGeom.Camera) for p in stage.Traverse()) == 1
        assert stage.GetPrimAtPath("/World/E1_slot")
    else:
        result = export_scene(scene, target, tmp_path, env_id=2, seed=3)
        data = json.loads(result.path.read_text())
        assert len(data["entities"]) == 2 and data["entities"][1]["choice"] == 0
        assert all((result.path.parent / v["file"]).is_file() for v in data["entities"])
        if target == "ir-json":
            assert "scene" in data and not result.loss
        else:
            assert {"camera", "light"} <= set(result.loss.features())


@pytest.mark.parametrize("mass", [None, 3.5])
def test_export_mjcf_scene_scales_density_and_replaces_mass(textured_box, tmp_path, mass):
    mj = pytest.importorskip("mujoco")
    scene = SceneSpec(.02, objects=[ObjectSpec("box", Asset(textured_box), scale=2., mass=mass)])
    result = export_scene(scene, "mjcf", tmp_path / "scaled")
    model = mj.MjModel.from_xml_path(str(result.path))
    body = model.body("e0_box__box")
    expected = 8. if mass is None else mass
    assert body.mass[0] == pytest.approx(expected)
    np.testing.assert_allclose(body.inertia, [.02 * 4. * expected] * 3)


def test_corpus_stages(tmp_path):
    pytest.importorskip("mujoco")
    pytest.importorskip("pxr")
    pytest.importorskip("trimesh")
    assert set(available_exporters()) >= {"mjcf", "gltf", "usd", "urdf+glb", "ir-json"}
    path = tmp_path / "test.urdf"
    path.write_text('<robot name="test"><link name="base"><collision><geometry><box size="1 1 1"/>'
                    '</geometry></collision></link></robot>')
    results = run_corpus([CorpusSource("fixture", str(path))], workers=1, cache_dir=tmp_path / "cache",
                         stages=("import", "validate", "export", "reimport"))
    assert results.outcomes[0].passed == "reimport", results.outcomes[0]


def test_cache_tracks_resource_bytes(textured_box, tmp_path):
    from PIL import Image

    exporter = get_exporter("ir-json")
    first = export_cached(textured_box, exporter, None, False, tmp_path / "cache")
    import os

    image = tmp_path / "rgb.png"
    before = image.stat()
    Image.new("RGB", (2, 2), (200, 30, 30)).save(image)
    os.utime(image, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert image.stat().st_size == before.st_size
    second = export_cached(textured_box, exporter, None, False, tmp_path / "cache")
    assert first.path != second.path
    assert Asset.load(first.path).ir == Asset.load(second.path).ir == textured_box


def test_cache_recomputes_invalid_resource_manifest(textured_box, tmp_path):
    from unienv_sim.assets._resources import fingerprint

    cache = tmp_path / "digests"
    expected = fingerprint(textured_box)
    assert fingerprint(textured_box, resource_cache=cache) == expected
    manifest = next(cache.rglob("*.json"))
    original = json.loads(manifest.read_text())
    for digest in ("not-a-digest", "00", None):
        invalid = [[path, state, digest] for path, state, _ in original]
        manifest.write_text(json.dumps(invalid))
        assert fingerprint(textured_box, resource_cache=cache) == expected
        assert json.loads(manifest.read_text()) == original


def test_ir_json_preserves_native_contact_tuple(arm, tmp_path):
    from dataclasses import replace

    link = arm.links[1]
    geom = replace(link.collisions[0], contact=ContactParams(backends={"mujoco": {"solref": (.03, 1.)}}))
    ir = replace(arm, links=(arm.links[0], replace(link, collisions=(geom,)), arm.links[2]))
    result = Asset(ir).export("ir-json", tmp_path)
    assert Asset.load(result.path).ir == ir


def test_glb_stores_authored_float_base_color_without_8bit_rounding(tmp_path):
    g = pytest.importorskip("pygltflib")
    pytest.importorskip("trimesh")
    rgba = (.11, .22, .34, .81)
    ir = AssetIR("paint", "base", (Link("base", visuals=(VisualGeom(
        "panel", Box((1., 1., 1.)), material=PBRMaterial("green", base_color=rgba, alpha_mode="blend")),)),))
    for target in ("gltf", "urdf+glb"):
        result = get_exporter(target).export(ir, tmp_path / target)
        glb = next(p for p in result.files if p.suffix == ".glb")
        m, = g.GLTF2().load(str(glb)).materials
        assert m.name == "green" and tuple(m.pbrMetallicRoughness.baseColorFactor) == rgba


def test_usd_restores_passive_damping_not_an_extra_actuator_and_bias(tmp_path):
    pytest.importorskip("pxr")
    from unienv_sim.assets import get_importer
    from unienv_sim.assets._corpus_exports import _normalize_world

    inertia = Inertial(1.0, inertia=(1., 1., 1., 0., 0., 0.))
    ir = AssetIR("drive", "base", (Link("base"), Link("a", inertia), Link("b", inertia)), (
        Joint("passive", "continuous", "base", "a", damping=1.23),
        Joint("driven", "prismatic", "a", "b", default_position=.23),
    ), actuators=(Actuator("motor", "driven", "position", 20., 3., effort_bias=2.7),))
    result = get_exporter("usd").export(ir, tmp_path)
    reloaded, _ = _normalize_world(ir, get_importer("usd").load(result.path).ir, "usd")
    assert reloaded.joints[0].damping == pytest.approx(1.23)
    actuator, = reloaded.actuators
    assert actuator.name == "motor" and actuator.effort_bias == pytest.approx(2.7)


@pytest.mark.parametrize("target", ["usd", "mjcf", "urdf"])
@pytest.mark.parametrize("case", ["corner_attrs", "hole_with_attrs", "hole_without_attrs"])
def test_usd_corner_attributes_do_not_split_exported_collision_vertices(tmp_path, target, case):
    if target == "mjcf":
        mj = pytest.importorskip("mujoco")
    pytest.importorskip("trimesh")
    pytest.importorskip("pxr")
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    from unienv_sim.assets import get_importer

    points = [(0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    normals = [(0., 0., -1.), (0., -1., 0.), (-1., 0., 0.), (1., 1., 1.)]
    uv = [(0., 0.), (1., 0.), (0., 1.)] * len(faces)
    # Two corners at the same point intentionally carry different visual attributes.
    path = tmp_path / "source.usda"
    source = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(source, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(source, 1.)
    root = UsdGeom.Xform.Define(source, "/Asset").GetPrim()
    source.SetDefaultPrim(root)
    UsdPhysics.RigidBodyAPI.Apply(root)
    mesh = UsdGeom.Mesh.Define(source, "/Asset/Tetra")
    offset = (.25, -.5, .75)
    mesh.AddTranslateOp().Set(offset)
    mesh.CreateSubdivisionSchemeAttr("none")
    if case != "corner_attrs":
        # Keep the omitted face's IDs interleaved with the live IDs, so the
        # export must actually remap indices in source order, not just trim.
        live = np.array([0, 2, 3, 5])
        authored_points = np.empty((7, 3))
        authored_points[live] = points
        authored_points[[1, 4, 6]] = [(4., .25, .25), (4., .50, .25), (4., .25, .50)]
        authored_faces = [*live[np.asarray(faces)].tolist(), [1, 4, 6]]
        mesh.CreateHoleIndicesAttr([4])
    else:
        authored_points, authored_faces = points, faces
        live = np.arange(4)
    mesh.CreatePointsAttr(authored_points.tolist() if isinstance(authored_points, np.ndarray) else authored_points)
    mesh.CreateFaceVertexIndicesAttr(np.asarray(authored_faces).ravel().tolist())
    mesh.CreateFaceVertexCountsAttr([3] * len(authored_faces))
    if case != "hole_without_attrs":
        authored_normals = normals if case == "corner_attrs" else [*normals, (-1., 0., 0.)]
        mesh.CreateNormalsAttr([n for n in authored_normals for _ in range(3)])
        mesh.SetNormalsInterpolation("faceVarying")
        uv_attr = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying")
        uv_attr.Set(uv if case == "corner_attrs" else uv + uv[:3])
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr("convexHull")
    source.GetRootLayer().Save()
    ir = get_importer("usd").load(path).ir
    geom, = (g for link in ir.links for g in link.collisions)
    np.testing.assert_array_equal(geom.geometry.vertices, authored_points)
    np.testing.assert_array_equal(geom.geometry.faces, live[np.asarray(faces)])
    assert geom.origin.position == offset
    assert len(geom.geometry.normals) == len(geom.geometry.texcoords) == (0 if case == "hole_without_attrs" else len(faces))

    result = get_exporter(target).export(ir, tmp_path / target, role=None if target == "usd" else "physics")
    if target == "usd":
        stage = Usd.Stage.Open(str(result.path))
        collider, = (UsdGeom.Mesh(p) for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI))
        visual, = (UsdGeom.Mesh(p) for p in stage.Traverse() if p.IsA(UsdGeom.Mesh) and p != collider.GetPrim())
        np.testing.assert_array_equal(collider.GetPointsAttr().Get(), points)
        np.testing.assert_array_equal(collider.GetFaceVertexIndicesAttr().Get(), np.asarray(faces).ravel())
        assert not collider.GetNormalsAttr().HasAuthoredValueOpinion()
        assert not UsdGeom.PrimvarsAPI(collider).GetPrimvar("st")
        assert collider.GetPrim().GetAttribute("physics:approximation").Get() == "convexHull"
        assert tuple(collider.GetLocalTransformation().ExtractTranslation()) == offset
        # Render export still splits corners to preserve the seams and normals.
        vf = np.asarray(visual.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        np.testing.assert_array_equal(np.asarray(visual.GetPointsAttr().Get())[vf], np.asarray(points)[faces, :])
        if case != "hole_without_attrs":
            assert len(visual.GetPointsAttr().Get()) == 3 * len(faces)
            unit = np.asarray(normals) / np.linalg.norm(normals, axis=1)[:, None]
            np.testing.assert_allclose(np.asarray(visual.GetNormalsAttr().Get())[vf], np.repeat(unit[:, None], 3, axis=1))
            st = UsdGeom.PrimvarsAPI(visual).GetPrimvar("st")
            np.testing.assert_array_equal(np.asarray(st.Get())[vf].reshape(-1, 2), uv)
        else:
            np.testing.assert_array_equal(visual.GetPointsAttr().Get(), authored_points)
    elif target == "mjcf":
        model = mj.MjModel.from_xml_path(str(result.path))
        assert model.mesh_vertnum.tolist() == [len(points)]
        assert model.mesh_facenum.tolist() == [len(faces)]
        data = mj.MjData(model)
        mj.mj_step(model, data)
        assert data.time > 0
        if case != "corner_attrs":
            # Confirm the omission survives native convex cooking. A sphere
            # in the former tetrahedron-to-hole hull must not contact the tetrahedron.
            spec = mj.MjSpec.from_file(str(result.path))
            body = spec.worldbody.bodies[0]
            if not body.joints:
                body.add_freejoint()
            probe = spec.worldbody.add_body(name="probe_body", mocap=True)
            probe.add_geom(name="probe", type=mj.mjtGeom.mjGEOM_SPHERE, size=(.12, 0., 0.))
            model = spec.compile()
            data = mj.MjData(model)
            g = model.geom("probe").id
            target_geom = next(i for i in range(model.ngeom) if g != i)
            for xyz, expected in [((2.05, -.275, 1.05), False), ((.45, -.30, .95), True)]:
                data.mocap_pos[0] = xyz
                mj.mj_forward(model, data)
                dist = mj.mj_geomDistance(model, data, target_geom, g, 3., None)
                assert (dist < 0) == expected
                assert any(g in c.geom for c in data.contact) == expected
    else:
        obj, = (path for path in result.files if path.suffix == ".obj")
        lines = obj.read_text().splitlines()
        exported_points = [tuple(map(float, line.split()[1:])) for line in lines if line.startswith("v ")]
        np.testing.assert_array_equal(exported_points, points)
        assert [tuple(int(i) - 1 for i in line.split()[1:]) for line in lines if line.startswith("f ")] == faces


def test_inline_collision_export_keeps_distinct_indices_at_coincident_points(tmp_path):
    pytest.importorskip("trimesh")
    pytest.importorskip("pxr")
    from pxr import Usd, UsdGeom, UsdPhysics

    from unienv_sim.assets.ir import TriangleMesh

    # Do not weld point indices even if two disconnected pieces touch.
    points = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 0.), (-1., 0., 0.), (0., -1., 0.))
    faces = ((0, 1, 2), (3, 4, 5))
    uv = (((0., 0.), (1., 0.), (0., 1.)),) * len(faces)
    shape = TriangleMesh(((-90., 0., 0.), *points), tuple(tuple(i + 1 for i in f) for f in faces), texcoords=uv)
    ir = AssetIR("surface", "surface", (Link("surface", collisions=(CollisionGeom(
        "mesh", shape, mesh_approximation="mesh"),)),))
    result = get_exporter("usd").export(ir, tmp_path, role="physics")
    stage = Usd.Stage.Open(str(result.path))
    mesh, = (UsdGeom.Mesh(p) for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI))
    assert mesh.GetPrim().GetAttribute("physics:approximation").Get() == "none"
    np.testing.assert_array_equal(mesh.GetPointsAttr().Get(), points)
    np.testing.assert_array_equal(mesh.GetFaceVertexIndicesAttr().Get(), np.asarray(faces).ravel())


@pytest.mark.parametrize("target", ["usd", "mjcf", "urdf"])
@pytest.mark.parametrize("faces", [(), ((-1, 0, 1),), ((1, 0, 4),), ((0, 1),), ((0., 1., 2.5),), ((0, 1, 2**100),)])
def test_invalid_inline_collision_topology_is_refused(tmp_path, target, faces):
    pytest.importorskip("trimesh")
    if target == "usd":
        pytest.importorskip("pxr")
    elif target == "mjcf":
        pytest.importorskip("mujoco")
    from unienv_sim.assets.ir import TriangleMesh

    points = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
    ir = AssetIR("bad", "root", (Link("root", collisions=(CollisionGeom("bad", TriangleMesh(points, faces)),)),))
    with pytest.raises(AssetError) as exc:
        get_exporter(target).export(ir, tmp_path, role="physics")
    assert exc.value.diagnostics[-1].code == "COLLISION_MESH_TOPOLOGY"


def test_usd_uses_separate_collision_and_visual_name_namespaces(tmp_path):
    pytest.importorskip("pxr")
    from unienv_sim.assets import get_importer
    from unienv_sim.assets._corpus_exports import _normalize_world

    shape = Box((1., 1., 1.))
    ir = AssetIR("named", "base", (Link("base", visuals=(VisualGeom("cube", shape, material=PBRMaterial()),),
                                       collisions=(CollisionGeom("cube", shape),)),))
    result = get_exporter("usd").export(ir, tmp_path)
    reloaded, _ = _normalize_world(ir, get_importer("usd").load(result.path).ir, "usd")
    link, = reloaded.links
    assert link.visuals[0].name == link.collisions[0].name == "cube"


def test_mjcf_preserves_explicit_empty_world_and_free_base_edge(tmp_path):
    mj = pytest.importorskip("mujoco")
    from unienv_sim.assets import get_importer

    inertia = Inertial(1.0, inertia=(1., 1., 1., 0., 0., 0.))
    ir = AssetIR("free", "world", (Link("world"), Link("base", inertia)),
                 (Joint("root_dof", "floating", "world", "base"),))
    result = get_exporter("mjcf").export(ir, tmp_path)
    assert mj.MjModel.from_xml_path(str(result.path)).nq == 7
    converted = get_importer("mjcf").load(result.path)
    assert converted.ir.root == "world" and converted.ir.movable_joints[0].name == "root_dof"
    assert "MJCF_FREE_BASE" not in {d.code for d in converted.diagnostics}


def test_mjcf_reports_weld_island_collision_loss_for_exact_pair(tmp_path):
    pytest.importorskip("mujoco")
    from unienv_sim.assets._corpus_exports import _one_reimport

    shape = Box((1., 1., 1.))
    ir = AssetIR("welded", "base", (Link("base", collisions=(CollisionGeom("a", shape),)),
                                     Link("tool", collisions=(CollisionGeom("b", shape),))),
                 (Joint("fixed", "fixed", "base", "tool"),),
                 collision_filter=CollisionFilter(parent_child_collisions=True))
    result = get_exporter("mjcf").export(ir, tmp_path)
    assert any(e.feature == "collision_welded_island" and e.item == "base/tool" and e.category == "approximated" for e in result.loss.entries)
    ds = _one_reimport(tmp_path / "source.urdf", ir, "mjcf", None, result, "mjcf/both", True)
    assert any(d.code == "CORPUS_PARITY_LOSS" and d.field == "contact eligibility" for d in ds)
    assert not any(d.code == "CORPUS_PARITY_MISMATCH" for d in ds)


def test_usd_preserves_submilliradian_body_rotation(tmp_path):
    from math import cos, sin

    pytest.importorskip("pxr")
    from unienv_sim.assets import get_importer
    from unienv_sim.assets._corpus_exports import _normalize_world
    from unienv_sim.assets._consistency import compare_structure

    angle = .0002
    ir = AssetIR("small", "root", (Link("root"), Link("child"), Link("tip")), (
        Joint("small", "fixed", "root", "child", Pose(quat=(cos(angle / 2), sin(angle / 2), 0., 0.))),
        Joint("offset", "fixed", "child", "tip", Pose((0., 1., 0.))),
    ))
    output = get_exporter("usd").export(ir, tmp_path)
    exported, aliases = _normalize_world(ir, get_importer("usd").load(output.path).ir, "usd")
    assert not compare_structure(ir, exported, body_map=aliases)


def test_urdf_preserves_rotation_close_to_euler_gimbal_pole(tmp_path):
    from unienv_sim.assets import get_importer
    from unienv_sim.assets._consistency import compare_structure

    q = (.5000000000024483, .5, -.5, .4999999999975517)
    ir = AssetIR("pole", "base", (Link("base"), Link("child")), (
        Joint("offset", "fixed", "base", "child", Pose((.1, .2, .3), q)),
    ))
    result = get_exporter("urdf+glb").export(ir, tmp_path)
    assert not compare_structure(ir, get_importer("urdf").load(result.path).ir)


def test_mjcf_declares_equal_limit_and_zero_effort_approximation(tmp_path):
    mj = pytest.importorskip("mujoco")
    ir = AssetIR("clamped", "base", (Link("base"), Link("slider", Inertial(1., inertia=(1., 1., 1., 0., 0., 0.)))), (
        Joint("slide", "prismatic", "base", "slider", limits=JointLimits(.3, .3, 0.)),
    ), actuators=(Actuator("drive", "slide", "effort", effort_limit=0., ctrl_range=(0., 0.)),))
    result = get_exporter("mjcf").export(ir, tmp_path)
    model = mj.MjModel.from_xml_path(str(result.path))
    assert model.jnt_range[0, 0] < .3 < model.jnt_range[0, 1]
    assert model.jnt_actfrcrange[0, 1] == pytest.approx(1e-10)
    assert {"joint_effort_limit", "joint_limits", "actuator_limits"} <= set(result.loss.features())


@pytest.mark.parametrize("directive, eligible", [(b"", True), (b"v 1 1 1 .2 .2 .2", False),
                         (b"f 1/1/1 2/2/1 3/3/1 4/4/1", False), (b"f 1 2 3 # note", True),
                         (b"usemtl a\r\n   usemtl b", False), (b" usemtl a\r\nusemtl a", True)])
def test_native_obj_guard_keeps_conversion_fallbacks(tmp_path, directive, eligible):
    from unienv_sim.assets.exporters.mjcf import _native_obj

    mesh = tmp_path / "model.obj"
    mesh.write_bytes(directive + b"\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 0 1\nf 1 2 3")
    assert _native_obj(mesh) is eligible


def test_obj_dependency_directives_preserve_text_mode_parsing(tmp_path):
    from unienv_sim.assets._resources import resource_files

    source = tmp_path / "mesh.obj"
    source.write_bytes(b"# not a directive: mtllib ignore.mtl\r "
                       b"MTLLIB has spaces.mtl\r\nmtllib other.mtl\n"
                       b"v 0 0 0\n")
    (tmp_path / "has spaces.mtl").write_text('map_Kd "texture file.png"\n')
    assert {p.name for p in resource_files(source)} == {"mesh.obj", "has spaces.mtl", "other.mtl", "texture file.png"}


def test_cached_usd_is_binary_without_changing_explicit_text_export(arm, tmp_path):
    pytest.importorskip("pxr")
    from pxr import Usd

    from unienv_sim.assets.export_cache import export_cached

    asset = Asset(arm)
    authored = asset.export("usd", tmp_path / "text")
    cached = export_cached(arm, get_exporter("usd"), None, False, cache_dir=tmp_path / "cache")
    assert authored.path.suffix == ".usda" and cached.path.suffix == ".usdc"
    assert cached.path.read_bytes().startswith(b"PXR-USDC")
    a, b = (Usd.Stage.Open(str(r.path)) for r in (authored, cached))
    assert a.GetRootLayer().ExportToString() == b.GetRootLayer().ExportToString()


def test_textured_obj_without_normals_keeps_unspecified_shading(tmp_path):
    import struct

    pytest.importorskip("trimesh")
    pytest.importorskip("mujoco")
    from PIL import Image

    Image.new("RGB", (8, 8), (80, 140, 220)).save(tmp_path / "tex.png")
    (tmp_path / "box.mtl").write_text("newmtl m\nKd 1 1 1\nmap_Kd tex.png\n")
    (tmp_path / "box.obj").write_text("""mtllib box.mtl
v 0 0 0
v 1 0 0
v 0 1 0
v 0 0 1
vt 0 0
vt 1 0
vt 0 1
usemtl m
f 1/1 2/2 3/3
f 1/1 4/2 2/3
f 2/1 4/2 3/3
f 3/1 4/2 1/3
""")
    (tmp_path / "asset.urdf").write_text('''<robot name="asset"><link name="base">
<visual><geometry><mesh filename="box.obj"/></geometry></visual>
</link></robot>''')
    asset = Asset.load(tmp_path / "asset.urdf")
    mjcf = asset.export("mjcf", tmp_path / "mj", role="render")
    meshes = [path for path in mjcf.files if path.suffix == ".msh"]
    assert meshes
    assert all(struct.unpack_from("<4i", path.read_bytes())[1] == 0 for path in meshes)
    gltf = asset.export("gltf", tmp_path / "gl", role="render")
    raw = gltf.path.read_bytes()
    length, chunk = struct.unpack_from("<II", raw, 12)
    assert chunk == 0x4E4F534A
    doc = json.loads(raw[20:20 + length])
    attrs = [p["attributes"] for mesh in doc["meshes"] for p in mesh["primitives"]]
    assert attrs and all("TEXCOORD_0" in a and "NORMAL" not in a for a in attrs)


@pytest.mark.parametrize('version', [1, 2], ids=['legacy-flat', 'grouped'])
def test_export_mjcf_scene_preserves_mujoco_adapter_options(version, arm, tmp_path):
    mj = pytest.importorskip('mujoco')
    settings = {'timestep': .005, 'iterations': 7, 'substeps': 2}
    options = settings if version == 1 else {'adapter': settings}
    document = {'schema_version': version, 'control_dt': .02, 'physics': {'backends': {'mujoco': options}}}
    if version == 1:
        with pytest.warns(DeprecationWarning, match="flat adapter settings"):
            scene = SceneSpec.from_dict(document)
    else:
        scene = SceneSpec.from_dict(document)
    scene.robots = (RobotSpec('robot', Asset(arm)),)
    result = export_scene(scene, 'mjcf', tmp_path / 'mjcf')
    model = mj.MjModel.from_xml_path(str(result.path))
    assert model.opt.timestep == pytest.approx(.005)
    assert model.opt.iterations == 7
    assert [e.item for e in result.loss.entries if e.feature == 'physics_option'] == ['mujoco.substeps']


def test_export_usd_scene_names_unmapped_adapter_fields(tmp_path):
    pytest.importorskip('pxr')
    scene = SceneSpec.from_dict({'schema_version': 2, 'control_dt': .02, 'physics': {
        'backends': {'mujoco': {'adapter': {'timestep': .005, 'iterations': 7}}},
    }})
    result = export_scene(scene, 'usd', tmp_path / 'usd')
    assert {e.item for e in result.loss.entries if e.feature == 'physics_option'} == {
        'mujoco.timestep', 'mujoco.iterations',
    }


def test_mjcf_joint_coupling_exports_on_any_mujoco_release(tmp_path, monkeypatch):
    """mjNEQDATA is 11 in MuJoCo 3.x and 12 in 4.x; only the polynomial is ours to set."""
    mj = pytest.importorskip("mujoco")
    from unienv_sim import Asset

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    src = tmp_path / "pair.xml"
    src.write_text("""<mujoco><worldbody><body name="base"><geom size=".05"/>
      <body name="a"><joint name="lead" type="hinge" range="-1 1"/><geom size=".02" pos=".1 0 0"/></body>
      <body name="b"><joint name="follow" type="hinge" range="-1 1"/><geom size=".02" pos="-.1 0 0"/></body>
      </body></worldbody>
      <equality><joint joint1="follow" joint2="lead" polycoef="0 -0.5 0 0 0"/></equality></mujoco>""")
    result = export_cached(Asset.load(src).ir, get_exporter("mjcf"), "physics", False)
    model = mj.MjModel.from_xml_path(str(result.path))
    eq = [i for i in range(model.neq) if model.eq_type[i] == mj.mjtEq.mjEQ_JOINT]
    assert len(eq) == 1
    np.testing.assert_allclose(model.eq_data[eq[0], :5], [0., -.5, 0., 0., 0.])


@pytest.mark.parametrize('kind', ['revolute', 'continuous', 'prismatic'])
def test_usd_spring_units(kind, tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdPhysics
    from unienv_sim.assets import get_importer

    inertia = Inertial(1., inertia=(1., 1., 1., 0., 0., 0.))
    joint = Joint('spring', kind, 'base', 'load', stiffness=.05, springref=.42)
    ir = AssetIR('drive', 'base', (Link('base', inertia), Link('load', inertia)), (joint,))
    exporter = get_exporter('usd')
    angular = kind != 'prismatic'
    assert exporter.cache_tags(ir, 'physics') == (('mjc-springref-usd-v1',) if angular else ())
    assert exporter.cache_tags(ir, 'render') == ()
    assert exporter.cache_tags(replace(ir, joints=(replace(joint, springref=0.),)), 'physics') == ()
    path = exporter.export(ir, tmp_path).path
    stage = Usd.Stage.Open(str(path))
    prim, = [p for p in stage.Traverse() if p.IsA(UsdPhysics.RevoluteJoint) or p.IsA(UsdPhysics.PrismaticJoint)]
    assert prim.GetCustomDataByKey('unienvSimSpringUnits') == 'usd'
    rest = prim.GetAttribute('mjc:springref')
    assert rest.Get() == pytest.approx(np.degrees(.42) if angular else .42)

    def read(name):
        out = tmp_path / (name + '.usda')
        stage.Export(str(out))
        j, = (j for j in get_importer('usd').load(out).ir.joints if j.name == 'spring')
        assert j.stiffness == pytest.approx(.05)
        return j.springref

    assert read('current') == pytest.approx(.42)
    prim.ClearCustomDataByKey('unienvSimSpringUnits')
    rest.Set(.42)
    assert read('legacy') == pytest.approx(.42)
    api = UsdPhysics.Joint(prim)
    target, = api.GetBody1Rel().GetTargets()
    stage.GetPrimAtPath(target).ClearCustomDataByKey('unienvSimLink')
    assert read('thirdparty') == pytest.approx(np.radians(.42) if angular else .42)
    scene = UsdPhysics.Scene.Define(stage, '/PhysicsScene').GetPrim()
    scene.CreateAttribute('mjc:compiler:angle', Sdf.ValueTypeNames.Token).Set('radian')
    assert read('radian') == pytest.approx(.42)
    api.GetBody0Rel().SetTargets([target])
    api.GetBody1Rel().SetTargets([])
    assert read('reversed') == pytest.approx(-.42)


@pytest.mark.parametrize('kind', ['revolute', 'prismatic'])
def test_usd_marked_drive_is_read_as_a_passive_spring(kind, tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdPhysics
    from unienv_sim.assets import get_importer

    inertia = Inertial(1., inertia=(1., 1., 1., 0., 0., 0.))
    ir = AssetIR('drive', 'base', (Link('base', inertia), Link('load', inertia)), (Joint('spring', kind, 'base', 'load'),))
    stage = Usd.Stage.Open(str(get_exporter('usd').export(ir, tmp_path).path))
    prim, = [p for p in stage.Traverse() if p.IsA(UsdPhysics.RevoluteJoint) or p.IsA(UsdPhysics.PrismaticJoint)]
    for name in ('mjc:stiffness', 'mjc:springref'):
        prim.RemoveProperty(name)
    drive = UsdPhysics.DriveAPI.Apply(prim, 'linear' if kind == 'prismatic' else 'angular')
    unit = 1. if kind == 'prismatic' else np.pi / 180
    drive.CreateStiffnessAttr(.05 * unit)
    drive.CreateDampingAttr(.01 * unit)
    drive.CreateTargetPositionAttr(.42 / unit)
    prim.SetCustomDataByKey('unienvSimPassiveSpring', True)

    def read():
        out = tmp_path / 'marked.usda'
        stage.Export(str(out))
        ir = get_importer('usd').load(out).ir
        assert not ir.actuators
        joint, = (j for j in ir.joints if j.name == 'spring')
        assert joint.damping == pytest.approx(.01)
        return joint.stiffness, joint.springref

    assert read() == pytest.approx((.05, .42))
    # Authored MuJoCo attributes take precedence over the drive.
    prim.CreateAttribute('mjc:springref', Sdf.ValueTypeNames.Double).Set(0.)
    assert read() == (0., 0.)
