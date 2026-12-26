"""Detached USD/OVRTX stills for narrowly scoped Newton physics refusals.

The canonical asset is never mutated; the USD export authors only its rendered
hierarchy at the supplied pose. No simulator, drive, collider or parity run is
needed to capture this one frame.
"""
from pathlib import Path


def pid_refusal(asset):
    """Probe the loaded route's actual typed PID validator without launching it."""
    if not any(a.kind == "pid" for a in asset.ir.actuators):
        return None
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._pid import validate_pid

    handle = asset.handle("isaaclab-newton", "physics")
    try:
        validate_pid(handle, handle.ir)
    except UnsupportedError as exc:
        if not all(item.rule_id == "asset.actuator.unsupported" and item.role == "physics"
                   and item.consumer == "isaaclab-newton:physics" and item.subject_id.startswith("actuator/")
                   for item in exc.items):
            raise
        return {"message": str(exc), "items": [item.to_metadata() for item in exc.items]}
    return None


def contact_pair_refusal(asset, digest):
    """Probe the exact LEAP part or FR3 closure without creating a simulation world."""
    if digest in {
        "6c0e6ac9ffe7a148fd66e7d26b858227cfdbd8e15cb802e9830fa9f23c42c627",  # FR3 0.1.0
        "2d8f123c107efd990d8bcbb1129581540c4ce0a2683a1bbe3ae65fab598bc159",  # FR3 0.2.0
    }:
        # This is the composition render key (recipe plus pinned parts), not
        # a family-wide exception. Probe the same leaf native source that
        # fails during loaded part-based Newton spawning.
        asset = asset.composition.parts["eef_arm"]
    elif digest not in {
        "cde1825d12ac81427e17e3fe0c62347f88e3b6df3716209a2accf9c2d4dda5b0",  # leap_v2_adv
        "620d52b8763d5b5beb67f0661e3a273f1cc3c2185f2b1dd2fbb76e6a666bf5e3",  # leap_v2_adv_right 0.1.0
        "3878030cb29ad1e6dc2e328a23d5132777eace40dfd80f8548b2c43c01ec1c2e",  # leap_v2_adv_right 0.2.0
    }:
        return None
    from unienv_sim.errors import SelectionError

    # Newton's leaf-asset spawn opens this same physics USD. Its contact
    # pairs don't change canonical geometry or a static view's joint pose.
    handle = asset.handle("isaaclab-newton", "physics")
    try:
        handle.file("usd")
    except SelectionError as exc:
        if not exc.items or not all(
                item.rule_id == "asset.explicit_contact_pair.dropped" and item.category == "refused"
                and item.role == "physics" and item.consumer == "isaaclab-newton:physics"
                and item.subject_id.startswith("mujoco/contact/pair[") for item in exc.items):
            raise
        return {"message": str(exc), "items": [item.to_metadata() for item in exc.items]}
    return None


def _stage(path, ir, floor, positions, camera_pose, intrinsics, lift, resolution, lighting):
    """Author just meshes, materials, camera, lights and the RT render product."""
    import numpy as np
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender
    from unienv_sim import Pose
    from unienv_sim.assets.exporters.primitives import Output
    from unienv_sim.assets.exporters.usd import add_asset, transform
    from unienv_sim.state.kinematics import compose_pose
    from unienv_sim.world.lighting import radiance_gain
    from unienv_sim_isaaclab._cameras import author_direct_lights, author_dome
    from unienv_sim_isaaclab._dome_texture import prepare_rtx_dome_texture
    from unienv_sim_isaaclab._ovrtx import EXTRA_SPECULAR_AND_TRANSMISSIVE_BOUNCES

    stage = Usd.Stage.CreateNew(str(path))
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    subject = Output(ir, path.parent, "render", False, "usd")
    add_asset(stage, subject, "/World/Asset", pose=Pose((0., 0., lift)), initial_positions=positions)
    add_asset(stage, Output(floor, path.parent, "render", False, "usd"), "/World/Floor",
              pose=Pose((0., 0., -.01)))

    w, h = resolution
    if (intrinsics.cx, intrinsics.cy) != (w / 2, h / 2):
        raise ValueError("The studio OVRTX still needs a centred camera")
    camera_path = "/World/Camera"
    camera = UsdGeom.Camera.Define(stage, camera_path)
    focal = 24.
    camera.CreateFocalLengthAttr(focal)
    camera.CreateHorizontalApertureAttr(w * focal / intrinsics.fx)
    camera.CreateVerticalApertureAttr(h * focal / intrinsics.fy)
    camera.CreateClippingRangeAttr(Gf.Vec2f(.01, 100.))
    # Core cameras look along +Z with +Y down; USD looks along -Z with +Y up.
    usd_pose = compose_pose(np.array((*camera_pose.position, *camera_pose.quat)), np.array((0., 0., 0., 0., 1., 0., 0.)))
    transform(camera.GetPrim(), Pose(tuple(usd_pose[:3]), tuple(usd_pose[3:])))
    sky = lighting.background
    background = None
    if sky is not None:
        background = np.clip(np.asarray(sky.color) * radiance_gain(sky.intensity, lighting.exposure_ev100), 0., 1.)
    elif lighting.dome is not None and not lighting.dome.visible:
        background = (0., 0., 0.)
    if lighting.dome is not None:
        author_dome(stage, lighting, prepare_rtx_dome_texture(lighting.dome))
    author_direct_lights(stage, lighting, 0, partitioned=False)

    product_path, color_path = "/Render/Product", "/Render/Vars/HdrColor"
    stage.DefinePrim("/Render", "Scope")
    stage.DefinePrim("/Render/Vars", "Scope")
    product = UsdRender.Product.Define(stage, product_path)
    product.CreateCameraRel().SetTargets([camera_path])
    product.CreateResolutionAttr(Gf.Vec2i(w, h))
    color = UsdRender.Var.Define(stage, color_path)
    color.CreateSourceNameAttr("HdrColor")
    product.CreateOrderedVarsRel().SetTargets([color_path])
    prim = product.GetPrim()
    prim.AddAppliedSchema("OmniRtxSettingsCommonAdvancedAPI_1")
    prim.CreateAttribute("deviceIds", Sdf.ValueTypeNames.UIntArray, custom=False).Set([0])
    prim.CreateAttribute("omni:rtx:rendermode", Sdf.ValueTypeNames.Token, custom=False).Set("RealTimePathTracing")
    prim.CreateAttribute("omni:rtx:rtpt:extraSpecularAndTransmissiveBounces", Sdf.ValueTypeNames.UInt, custom=False).Set(
        EXTRA_SPECULAR_AND_TRANSMISSIVE_BOUNCES)
    prim.CreateAttribute("omni:rtx:rt:ambientLight:intensity", Sdf.ValueTypeNames.Float, custom=False).Set(0.)
    prim.CreateAttribute("omni:rtx:waitForEvents", Sdf.ValueTypeNames.TokenArray, custom=False).Set(
        ["AllLoadingFinished", "OnlyOnFirstRequest"])
    prim.CreateAttribute("omni:rtx:background:source:type", Sdf.ValueTypeNames.Token, custom=False).Set(
        "domeLight" if background is None else "color")
    if background is not None:
        prim.CreateAttribute("omni:rtx:background:source:color", Sdf.ValueTypeNames.Color3f, custom=False).Set(
            Gf.Vec3f(*map(float, background)))
    stage.GetRootLayer().Save()
    return product_path, color_path


def capture(directory, ir, floor, positions, camera_pose, intrinsics, lift, resolution, lighting, route):
    """Draw one detached USD scene using the existing stock OVRTX SDK."""
    import numpy as np
    from ovrtx import Device, Renderer, RendererConfig, TextureStreamingMode, register_schema_paths
    from unienv_sim.world.light_texture import linear_to_srgb
    from unienv_sim.world.lighting import resolve
    from unienv_sim_isaaclab._ovrtx import check_available, set_ray_offset
    from unienv_sim_isaaclab.spec import NEWTON

    check_available()
    register_schema_paths()
    caps = NEWTON.render.capabilities.for_variant("ovrtx").lighting
    resolved = resolve(lighting, caps, consumer=route, num_envs=1)
    path = Path(directory) / "scene.usda"
    product, color = _stage(path, ir, floor, positions, camera_pose, intrinsics, lift, resolution, resolved.lighting)
    cfg = RendererConfig(active_cuda_gpus="0", log_level="warn", suppress_deprecation_warnings=True,
                         texture_streaming_mode=TextureStreamingMode.SYNCHRONOUS)
    renderer = Renderer(cfg)
    try:
        renderer.open_usd(str(path))
        set_ray_offset(renderer, [product], max(abs(lift), .01))  # subject and floor origins
        # The result set owns the native output handles. Keep it alive until
        # mapping and copying are complete, and release it before the renderer.
        results = renderer.step(render_products={product}, delta_time=.02)
        try:
            frame = results[product].frames[-1]
            with frame.render_vars[color].map(device=Device.CPU) as pixels:
                rgb = np.from_dlpack(pixels)[..., :3].astype(np.float32, copy=True)
        finally:
            del results
    finally:
        renderer.destroy()
    if rgb.shape != (resolution[1], resolution[0], 3) or not np.isfinite(rgb).all():
        raise ValueError(f"OVRTX visual still returned invalid RGB: {rgb.shape}")
    frame = np.rint(255 * linear_to_srgb(rgb.clip(0., 1.))).astype(np.uint8)
    return frame, {"selection": resolved.selection.to_metadata(),
                   "fallbacks": [item.to_metadata() for item in resolved.selection.fallbacks]}
