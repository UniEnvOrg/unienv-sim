"""Material intake rewrites shading fields, not physical MJCF properties."""
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import pytest

pytest.importorskip('unienv_sim_assets')

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_a6_intake import shade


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
