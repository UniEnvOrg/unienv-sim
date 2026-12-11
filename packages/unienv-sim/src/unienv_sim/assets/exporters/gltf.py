"""Static visual GLB, placed at the asset's default joint configuration."""
from ...state.kinematics import link_pose_map
from .._export_quality import quality_export
from .._kinematics import compose, matrix
from ..convert import AssetError
from .primitives import Output
from ._mesh import Y_TO_Z, glb_bytes, visuals


class GLTFExporter:
    target = "gltf"
    version = "4"  # report loss of equality solver tuning

    @quality_export
    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        out = Output(ir, out_dir, role, proxy_visuals, self.target)
        out.report_equality_tuning_loss()
        try:
            import trimesh

            scene = trimesh.Scene()
            poses = link_pose_map(ir)
            tags = {}
            for link in ir.links:
                if out.visual:
                    for geom in link.visuals:
                        name = f"{link.name}/{geom.name}"
                        for i, mesh in enumerate(visuals(out, geom)):
                            tags[f"{name}/{i}"] = {"unienv_link": link.name, "unienv_visual": geom.name}
                            scene.add_geometry(mesh, node_name=f"{name}/{i}",
                                               geom_name=f"{name}/{i}",
                                               transform=Y_TO_Z.T @ matrix(compose(poses[link.name], geom.origin)))
                if out.physics and link.inertial:
                    out.loss("inertia", link.name, "GLB has no rigid body physics")
                if out.physics:
                    for geom in link.collisions:
                        out.loss("collision", geom.name, "GLB has no collision geometry")
            for joint in ir.movable_joints:
                out.loss("joint", joint.name, "evaluated at the default position", "approximated")
            for frame in ir.frames:
                out.loss("frame", frame.name, "not exported as a visual node")
            if out.physics:
                for feature in ("actuators", "couplings", "loop_closures", "tendons"):
                    for item in getattr(ir, feature):
                        out.loss("joint_coupling" if feature == "couplings" else feature[:-1], getattr(item, "name", getattr(item, "follower", "")), "visual-only format")
                if ir.collision_filter.groups or ir.collision_filter.exclude_pairs or ir.collision_filter.group_exclusions:
                    out.loss("collision_filter", ir.name, "visual-only format")
            path = out.path("asset.glb")
            path.write_bytes(glb_bytes(scene, out.memo.get("glb_exact_pbr_factors"), tags))
        except AssetError:
            raise
        except Exception as exc:
            raise out.fail("GLTF_EXPORT", exc) from exc
        return out.result(path)
