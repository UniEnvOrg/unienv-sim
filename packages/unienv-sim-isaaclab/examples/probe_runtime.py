"""Measure native Isaac Lab launch, clone/reset and first three RGBD frames.

Run once with fresh caches and again with those same caches; it starts a new
runtime per invocation. This probe doesn't load the UniEnv adapter.
"""
import argparse
from importlib.metadata import version
from time import perf_counter


def main():
    start = perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("physics", choices=("isaacsim_physx", "newton_mjwarp"))
    parser.add_argument("renderer", choices=("rtx", "warp"))
    args = parser.parse_args()

    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab.sensors.camera import CameraCfg
    from isaaclab.utils.version import has_kit

    if args.physics == "isaacsim_physx":
        from isaaclab_physx.physics import PhysxCfg

        physics = PhysxCfg()
    else:
        from isaaclab_newton.physics import NewtonCfg

        physics = NewtonCfg()
    if args.renderer == "rtx":
        from isaaclab_physx.renderers import IsaacRtxRendererCfg

        renderer = IsaacRtxRendererCfg(colorize_semantic_segmentation=False)
    else:
        from isaaclab_newton.renderers import NewtonWarpRendererCfg

        renderer = NewtonWarpRendererCfg()
    cfg = SimulationCfg(physics=physics, device="cuda:0", dt=.005, create_stage_in_memory=True)
    camera_cfg = CameraCfg(prim_path="/World/Env[^/]+/Cam", width=64, height=48, renderer_cfg=renderer,
                           data_types=["rgb", "distance_to_image_plane", "semantic_segmentation", "normals"], spawn=None)
    rtx = args.renderer == "rtx"
    launch_args = dict(headless=True, require_kit=rtx, enable_cameras=rtx, device="cuda:0",
                       kit_args="--/renderer/multiGpu/enabled=false" if rtx else "")
    with launch_simulation(cfg, launch_args):
        print("LAUNCH", perf_counter() - start, flush=True)
        import numpy as np
        import torch
        from pxr import Gf, UsdGeom, UsdLux, UsdPhysics
        from isaaclab.assets import RigidObjectCfg
        from isaaclab.cloner import CloneCfg, clone_plan_from_env_0, replicate, usd_replicate
        from isaaclab.sim.utils.semantics import add_labels
        from isaaclab.utils import instantiate

        packages = ("isaaclab", "newton", "warp-lang", "torch", "mujoco")
        print("VERSIONS", {p: version(p) for p in packages}, "KIT", has_kit(), flush=True)
        sim = SimulationContext(cfg)
        try:
            stage = sim.stage
            UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(stage, 1.)
            UsdGeom.Xform.Define(stage, "/World/Env0")
            cube = UsdGeom.Cube.Define(stage, "/World/Env0/box")
            cube.CreateSizeAttr(.2)
            cube.AddTranslateOp().Set(Gf.Vec3d(0, 0, 1))
            cube.CreateDisplayColorAttr([Gf.Vec3f(1, 0, 0)])
            UsdPhysics.RigidBodyAPI.Apply(cube.GetPrim())
            UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
            UsdPhysics.MassAPI.Apply(cube.GetPrim()).CreateMassAttr(1.)
            add_labels(cube.GetPrim(), ["box"], "class")
            cam = UsdGeom.Camera.Define(stage, "/World/Env0/Cam")
            cam.CreateFocalLengthAttr(20.)
            cam.CreateHorizontalApertureAttr(20.)
            cam.CreateVerticalApertureAttr(15.)
            cam.CreateClippingRangeAttr(Gf.Vec2f(.02, 5.))
            cam.AddRotateXOp().Set(180.)
            UsdLux.DomeLight.Define(stage, "/World/Dome").CreateIntensityAttr(1000.)
            rigid_cfg = RigidObjectCfg(prim_path="/World/Env[^/]+/box", spawn=None)
            positions = np.array([[0., 0., 0.], [3., 0., 0.]])
            template = "/World/Env{}"
            plan = clone_plan_from_env_0(CloneCfg(clone_template=template), [rigid_cfg, camera_cfg], 2, 3.,
                                         positions=positions)
            usd_replicate(stage, ["/World/Env0"], [template], np.arange(2), positions=positions)
            rigid, camera = instantiate(rigid_cfg), instantiate(camera_cfg)
            replicate(plan)
            sim.reset()
            print("RESET", perf_counter() - start, rigid.data.root_link_pose_w.torch, flush=True)
            for _ in range(3):
                sim.step(render=False)
                rigid.update(cfg.dt)
                sim.render()
                camera.update(cfg.dt)
            data = camera.data.output
            torch.cuda.synchronize()
            print("FIRST STEPS", perf_counter() - start, rigid.data.root_link_pose_w.torch, flush=True)
            print("CAMERA", {k: (v.torch.shape, v.torch.dtype, v.torch[0, 24, 32].tolist())
                             for k, v in data.items()}, flush=True)
        finally:
            SimulationContext.clear_instance()


if __name__ == "__main__":
    main()
