"""Route camera outputs from scene and capabilities without importing simulators."""
from numbers import Real

import numpy as np

from ..cameras.lens import rays
from ..errors import UnsupportedError, unsupported
from .build_report import OUTPUT_RULES, output_id
from .segmentation import SEG_OUTPUTS, segmentation_sources


def _alternative(capabilities, backend, variant, method, *args, **kwargs):
    caps = capabilities[backend]
    choices = [f"{backend}.{v}" for v in caps.renderers
               if v != variant and getattr(caps.for_variant(v), method)(*args, **kwargs)]
    return f"; select {' or '.join(choices)}" if choices else ""


def require_optics(name, optics, route, capabilities):
    required = set()
    if optics.exposure_ev100 is not None:
        required.add("exposure")
    if optics.f_stop is not None:
        required.add("focus")
    supported = capabilities[route[0]].for_variant(route[1]).camera_optics if route else frozenset()
    if not (missing := required - supported):
        return

    from ..plugins import backends

    known = {key: status.spec.render.capabilities for key, status in backends().items()
             if status.enabled and status.spec.render}
    choices = sorted(f"{key}.{variant}" for key, caps in {**known, **capabilities}.items()
                     for variant in caps.renderers if required <= caps.for_variant(variant).camera_optics
                     and "rgb" in caps.for_variant(variant).outputs)
    consumer = ".".join(route) if route else None
    reason = f"{consumer} lacks {', '.join(sorted(missing))}" if route else "no RGB output"
    hint = f"select {' or '.join(choices)}" if choices else "no compatible renderer found"
    raise unsupported(OUTPUT_RULES, "output.unsupported", output_id(name, "rgb"),
                      f"Camera {name!r} optics: {reason}; {hint}",
                      subject=f"{name}/rgb", consumer=consumer, role="render")


def needs_cubemap(camera, caps):
    return (camera.distortion.model == "equidistant" and "equidistant" not in caps.lens_models
            and caps.cubemap_faces and "none" in caps.lens_models)


def geometry_source(camera, output, caps):
    """Which distance image supplies this pass, if it isn't native?"""
    cube = needs_cubemap(camera, caps)
    fisheye = camera.distortion.model == "equidistant" and not cube
    if output == "position" or (output == "normals" and caps.depth_normals):
        return "range" if fisheye else "depth"
    if output == "range" and (cube or (not fisheye and output not in caps.outputs)):
        return "depth"
    return output


def plan_routes(scene, capabilities, default, num_envs, *, fused=None, split_count=None, fused_device=None):
    """Validate the wiring using specs alone; no simulator import is needed."""
    routes = {}

    def refuse(rule, camera, output, consumer, message):
        item = OUTPUT_RULES.decide(rule, output_id(camera.name, output), subject=f"{camera.name}/{output}",
                                   detail=message, consumer=consumer, role="render")
        raise UnsupportedError(message, items=(item,))

    for camera in scene.cameras:
        routes[camera.name] = selected = {}
        if (isinstance(camera.oversample, bool) or not isinstance(camera.oversample, Real)
                or not np.isfinite(camera.oversample) or camera.oversample <= 0):
            raise ValueError(f"Camera {camera.name!r}: oversample must be a finite number > 0")
        if not camera.distortion.is_default:
            rays(camera.resolution, camera.intrinsics, camera.distortion)
        for output, selector in camera.outputs.items():
            if output == "position" and selector is None:
                selector = camera.outputs.get("range" if camera.distortion.model == "equidistant" else "depth")
            if output == "rgb_debug" and selector is None:
                rgb_selector = camera.outputs.get("rgb") or default
                if rgb_selector in capabilities:
                    rgb_backend, rgb_variant = rgb_selector, ""
                else:
                    rgb_backend, _, rgb_variant = (rgb_selector or "").partition(".")
                rgb_caps = capabilities.get(rgb_backend)
                if rgb_caps is not None and rgb_caps.renderers:
                    rgb_caps = rgb_caps.for_variant(rgb_variant or rgb_caps.renderers[0])
                    if rgb_caps.debug_draw_separate_pass and "rgb_debug" in rgb_caps.outputs:
                        selector = rgb_selector
            if output == "rgb_debug" and selector in (None, "overlay"):
                selected[output] = None
                continue
            selector = selector or default
            if selector is None:
                refuse("output.instance.unsupported", camera, output, None,
                       f"Camera {camera.name!r} output {output!r} has no default renderer")
            # A full backend name takes precedence over a renderer inside a backend.
            backend, sep, variant = (selector, "", "") if selector in capabilities else selector.partition(".")
            if backend not in capabilities:
                refuse("output.instance.unsupported", camera, output, selector,
                       f"Camera {camera.name!r}: unknown renderer {selector!r}")
            caps = capabilities[backend]
            if not caps.renderers:
                refuse("output.instance.unsupported", camera, output, backend,
                       f"Backend {backend!r} declares no renderer variants")
            variant = variant if sep else caps.renderers[0]
            if variant not in caps.renderers:
                refuse("output.instance.unsupported", camera, output, selector,
                       f"Backend {backend!r} does not provide renderer {variant!r} for {camera.name!r}")
            caps = caps.for_variant(variant)
            fallback = needs_cubemap(camera, caps)
            if camera.distortion.model not in caps.lens_models and not fallback:
                refuse("output.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} does not support {camera.distortion.model!r} "
                       f"lenses for camera {camera.name!r}; offers {sorted(caps.lens_models)}")
            source = geometry_source(camera, output, caps) if output in ("position", "range") else output
            if fallback and output in SEG_OUTPUTS | {"normals"} and "depth" not in caps.outputs:
                refuse("output.unsupported", camera, output, f"{backend}.{variant}",
                       f"Camera {camera.name!r}: cubemap {output} requires depth for clipping")
            is_fused = backend == fused and not caps.render_only
            if is_fused and fused_device is not None and fused_device not in caps.output_devices:
                refuse("output.device.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} cannot return fused output arrays on {fused_device!r} "
                       f"for {camera.name!r}; offers {caps.output_devices}")
            if output in SEG_OUTPUTS and scene.splats and not caps.rigid_segmentation_with_splats:
                consumer = f"{backend}.{variant}"
                refuse("output.splats.unsupported", camera, output, consumer,
                       f"Renderer {consumer}: camera {camera.name!r} requests segmentation "
                       "in a scene with Gaussian splats; this variant cannot label splats. "
                       "Select a separate rigid-only segmentation renderer or remove the output.")
            if output in SEG_OUTPUTS and segmentation_sources((output,), caps.seg_levels) is None:
                consumer = f"{backend}.{variant}"
                refuse("output.segmentation.unsupported", camera, output, consumer,
                       f"Renderer {consumer} does not support {output!r} for {camera.name!r}; "
                       f"seg_levels={sorted(caps.seg_levels)} (seg_class needs link or finer)")
            if source not in caps.outputs or (output == "rgb_debug" and not caps.debug_draw_separate_pass):
                refuse("output.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} does not support {output!r} for {camera.name!r}"
                       + (" (position requires optical depth)" if output == "position" else ""))
            count = num_envs if is_fused or split_count is None else split_count
            if count > 1 and not caps.batched:
                refuse("output.batch.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} does not support batched camera environments")
            for entity in scene.deformables:
                route = "fused" if is_fused else "split"
                if entity.visual_material is not None and route not in caps.cloth_material_routes:
                    refuse("output.cloth_material.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant} ({route}) cannot render visual_material on cloth {entity.name!r}")
                if entity.representation == "particles" and not caps.particle_surfaces:
                    refuse("output.deformables.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: particle surfaces needed by {entity.name!r} are unsupported")
                if entity.representation != "particles" and not caps.draws_deformable(
                        entity.representation, source, split=not is_fused):
                    refuse("output.deformables.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: {entity.representation} surface {output!r} needed by "
                           f"{entity.name!r} is unsupported on this route"
                           + _alternative(capabilities, backend, variant, "draws_deformable",
                                          entity.representation, source, split=backend != fused))
            if output == "position":
                k = camera.intrinsics
                if (not np.isfinite([k.fx, k.fy, k.cx, k.cy, camera.near, camera.far]).all()
                        or min(k.fx, k.fy) <= 0 or not 0 < camera.near < camera.far):
                    refuse("output.unsupported", camera, output, f"{backend}.{variant}",
                           f"Camera {camera.name!r}: invalid intrinsics or clipping planes for position")
            selected[output] = backend, variant
        if camera.optics is not None:
            require_optics(camera.name, camera.optics, selected.get("rgb"), capabilities)
        if scene.splats:
            rgb_route = selected.get("rgb")
            rgb_has_splats = rgb_route is not None and capabilities[rgb_route[0]].for_variant(rgb_route[1]).draws_splats("rgb")
            for output, route in selected.items():
                if route is None:
                    continue
                caps = capabilities[route[0]].for_variant(route[1])
                source = geometry_source(camera, output, caps) if output in ("position", "range") else output
                if caps.draws_splats(source):
                    continue
                # An explicit geometry route can exclude splats even if that
                # variant could render RGB splats (e.g. Blender). Do not silently
                # use undefined geometry passes from the selected splat RGB route.
                backend, variant = route
                if rgb_has_splats and source in ({"depth", "range", "normals"} | SEG_OUTPUTS):
                    if route != rgb_route:
                        continue
                    refuse("output.splats.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: {output!r} is not available with Gaussian splats; "
                           "this output needs a separate rigid-only route")
                refuse("output.splats.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant}: splats needed by {scene.splats[0].name!r}"
                       + _alternative(capabilities, backend, variant, "draws_splats", source))
        if "rgb_debug" in selected and selected["rgb_debug"] is None:
            if camera.distortion.model != "none":
                refuse("output.overlay.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: rgb_debug overlay requires a pinhole camera")
            if not {"rgb", "depth"} <= selected.keys():
                refuse("output.overlay.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: rgb_debug overlay requires both rgb and depth outputs")
            depth_backend, depth_variant = selected["depth"]
            if scene.splats and not capabilities[depth_backend].for_variant(depth_variant).draws_splats("depth"):
                refuse("output.splats.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: rgb_debug overlay needs depth that sees the splats")
            k = camera.intrinsics
            if (not np.isfinite([k.fx, k.fy, k.cx, k.cy, camera.near, camera.far]).all()
                    or min(k.fx, k.fy) <= 0 or not 0 < camera.near < camera.far):
                refuse("output.overlay.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: invalid intrinsics or clipping planes for overlay")
    return routes
