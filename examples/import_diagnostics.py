"""Import a URDF and an MJCF, read the diagnostics and the loss report, validate the IR."""

from pathlib import Path
import tempfile

from unienv_sim.assets import AssetError, get_importer, validate_ir

with tempfile.TemporaryDirectory() as tmp:
    urdf = Path(tmp) / "gripper.urdf"
    urdf.write_text("""<robot name="gripper">
  <link name="palm">
    <inertial><mass value="0.4"/><inertia ixx="1e-3" iyy="1e-3" izz="1e-3" ixy="0" ixz="0" iyz="0"/></inertial>
    <visual><geometry><box size=".08 .04 .02"/></geometry></visual>
  </link>
  <link name="finger"/>
  <joint name="slide" type="prismatic">
    <parent link="palm"/><child link="finger"/><axis xyz="0 1 0"/>
    <limit lower="0.04" upper="0" effort="20" velocity="0.2"/>
  </joint>
</robot>""")
    result = get_importer("urdf").load(urdf)
    for diagnostic in result.diagnostics:
        print(diagnostic)                     # file:line: severity [CODE] message (element path) -- hint
    print("loss:", result.loss.features())
    print("validation:", [d.code for d in validate_ir(result.ir)])

    broken = Path(tmp) / "broken.urdf"
    broken.write_text("<robot name='broken'><link name='a'><visual><geometry>"
                      "<mesh filename='meshes/a.obj'/></geometry></visual></link></robot>")
    try:
        get_importer("urdf").load(broken)
    except AssetError as error:
        print("AssetError:", error)
        for diagnostic in error.diagnostics:
            print("  ", diagnostic.severity, diagnostic.code, diagnostic.message)

# MJCF goes through MuJoCo's own loader (install the `mjcf` extra).
arm = get_importer("mjcf").load(Path(__file__).parent / "assets" / "arm.xml")
print(arm.ir.name, [link.name for link in arm.ir.links], [a.name for a in arm.ir.actuators])
print([str(d) for d in arm.diagnostics])
