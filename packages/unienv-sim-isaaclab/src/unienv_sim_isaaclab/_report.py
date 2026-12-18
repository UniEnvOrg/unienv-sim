"""Isaac-specific parity decisions added to the core build report."""
import math

from unienv_sim.world.build_report import DEFORMABLE_RULES, output_id

from ._contact import REBOUND_NOTE, REBOUND_PROBE
from ._drives import physical_speed_cap
from ._parity import PHYSICS_RULES, RENDER_RULES


def report_sections(report):
    """Project Isaac decisions from the assembled ledger, including hosted routes."""
    decisions = [item for item in report["decisions"] if item["rule_id"].startswith(("physics.isaac.", "output.isaac."))]
    data = {"isaac_parity": decisions}
    if any(item["rule_id"] == "physics.isaac.restitution.solref" for item in decisions):
        data["isaac_restitution_reference"] = dict(REBOUND_PROBE)
    return data


def physics_decisions(world):
    consumer = f"{world.backend_name}:physics"

    def item(rule, subject, detail=""):
        return PHYSICS_RULES.decide(f"physics.isaac.{rule}", subject, detail=detail, consumer=consumer, role="physics")

    def soft(spec, rule, detail):
        return DEFORMABLE_RULES.decide(rule, f"deformable/{spec.name}",
                                      consumer=consumer, role="physics", detail=detail)

    for name, binding in world._rigids.items():
        for (link, geom), digest, _ in world._sdf_paths.get(name, {}).values():
            yield item("sdf.mapped", f"entity/{name}/{link}/{geom}", f"Kit GPU SDF of canonical hull SHA-256 {digest}")
        for constraint in (*binding.ir.couplings, *binding.ir.loop_closures):
            if params := constraint.solver_parameters:
                subject = getattr(constraint, "name", None) or constraint.follower
                yield item("equality_tuning.native" if world.uses_newton else "equality_tuning.omitted",
                           f"entity/{name}/{subject}", f"solref={params.solref}, solimp={params.solimp}")
        for joint in binding.ir.movable_joints:
            if joint.stiffness:
                mode = "native" if world.uses_newton else "drive"
                yield item(f"joint_spring.{mode}", f"entity/{name}/{joint.name}",
                           f"stiffness={joint.stiffness:g}, rest={joint.springref:g} (SI); separate from portable command channels")

    if world.uses_ovphysx:
        enabled = world._runtime_materials_on_cpu
        rule = "physics.isaac.ovphysx_material_host"
        yield PHYSICS_RULES.decide(rule if enabled else rule + ".refused", "runtime_materials", role="physics",
                                  consumer=consumer, accepted=(rule,) if enabled else (),
                                  detail="Friction/restitution: CPU-only Lab shape view. Reads and writes can synchronize and transfer buffers; authored materials are unaffected.")

    for spec in world.scene.deformables:
        radius = None
        if not world.uses_newton:
            # Report providers can also be loaded by a hosted renderer's
            # physics client, where neither Torch nor Isaac is required.
            from ._deformables import physx_contact_radius

            radius = physx_contact_radius(spec)
        if spec.self_collision:
            detail = "non-adjacent capsule contact" if spec.representation == "rod" else "VBD scene-wide particle contact"
            if not world.uses_newton and spec.representation == "volume":
                if world.uses_ovphysx:
                    yield soft(spec, "deformable.self_collision.physx_volume",
                               "OvPhysX volume self-contact: at radius 2 mm the first tested positive minimum gap was "
                               "2.44 mm at 12 mm (six radii); 10 mm still overlapped by 18.87 mm")
                else:
                    yield soft(spec, "deformable.self_collision.physx_volume",
                               "PhysX volume self-contact can miss close rest surfaces; onset measured at about 5 radii "
                               f"({5 * radius:g} m here), with reliable separation at 8 radii in the probe")
            else:
                if radius is not None:
                    detail = f"PhysX filters rest-neighbour pairs within {2 * radius:g} m"
                yield soft(spec, "deformable.self_collision.native", detail)
        if radius is not None:
            yield soft(spec, "deformable.contact.physx_offsets", f"rest={radius:g} m; contact={2 * radius:g} m")
        if world.uses_newton and spec.representation != "rod" and spec.attachments:
            driven = any(not world._rigids[pin.entity].fixed or world._rigids[pin.entity].joints for pin in spec.attachments)
            yield soft(spec, "deformable.attachment.driven_nodal_pin" if driven else "deformable.attachment.nodal_pin",
                       "Public kinematic nodal targets refreshed before each outer tick (no mount reaction); "
                       "loaded probes show about 1–2.5 mm of residual pin motion")

    if world.uses_newton:
        cfg = world.native.cfg.physics.solver_cfg
        if world.scene.deformables:
            native = world.native.cfg.physics
            entries = {entry.name: entry for entry in getattr(cfg, "entries", ())}
            rigid = getattr(entries.get("rigid"), "solver_cfg", None)
            vbd = getattr(entries.get("soft"), "solver_cfg", cfg)
            for spec in world.scene.deformables:
                yield soft(spec, "deformable.coupling.settings",
                           f"substeps={native.num_substeps}; VBD contact buffer={vbd.rigid_body_particle_contact_buffer_size}; "
                           f"soft contact friction={native.soft_contact_cfg.soft_contact_mu:g}; "
                           + (f"MJWarp cone={rigid.cone}; static shapes in VBD; " if rigid else "standalone VBD; ")
                           + f"proxy relaxation={0. if spec.coupling == 'one_way' else .15:g}")
        if getattr(cfg, "proxies", ()):
            for spec in world.scene.deformables:
                one_way = spec.coupling == "one_way"
                yield DEFORMABLE_RULES.decide("deformable.coupling.one_way" if one_way else "deformable.coupling.proxy",
                    f"deformable/{spec.name}", consumer=consumer, role="physics",
                    detail="MJWarp collider proxies enter VBD; " + ("no load is returned" if one_way else
                            "lagged relaxation returns an approximate load to MJWarp"))
        for spec in world.scene.deformables:
            if spec.representation != "rod":
                continue
            def cable(rule, detail):
                return DEFORMABLE_RULES.decide(rule, f"deformable/{spec.name}",
                                              consumer=consumer, role="physics", detail=detail)

            if not spec.self_collision:
                yield cable("deformable.cable.self_contact",
                            "nonadjacent capsule pairs may contact even without a portable self-contact request")
            if spec.friction is not None:
                yield cable("deformable.cable.friction",
                            "requested friction sets the scene default; explicitly authored shape materials take precedence")
            if spec.attachments:
                yield cable("deformable.attachment.cable_pin",
                            "native constraints hold the specified positions at a fixed mount; no end fitting or weld")
            if spec.material.damping:
                yield cable("deformable.material.cable_damping", "copy the requested damping to four native USD material channels")

    for handle in world._scaled_handles:
        if handle.role == "physics":
            for _, items in handle.decisions.values():
                yield from items
    for name, bind in world._rigids.items():
        entity = f"entity/{name}"
        if groups := world._replicated_groups.get(name):
            yield item("clone_groups.pairs", entity, f"compile opt-out exclusions for PhysX replication: {', '.join(groups)}")
        if world._scales.get(name, 1.) != 1.:
            yield item("uniform_scale", entity)
        dynamics = {field: {draw.target for draw in world.physics_plan.override_bindings.get(name, ())
                            if draw.scope == "joint" and draw.field == field}
                    for field in ("armature", "friction", "damping")}
        for joint in bind.ir.movable_joints:
            subject = f"{entity}/joint/{joint.name}"
            for field in ("armature", "friction", "damping"):
                if getattr(joint, field) or joint.name in dynamics[field]:
                    if field == "damping" and joint.name in bind.drive_damped:
                        yield item("drive_damping", subject, "equivalent SI force law, solved implicitly by PhysX")
                    else:
                        yield item(field, subject)
            if world.uses_newton and joint.type == "floating" and joint.name != bind.ir.scene_base:
                yield item("floating.ball_chain", subject, "quaternion ball avoids the Euler singularity; three noncolliding 1e-6 kg translation links add inertia")
            speed = physical_speed_cap(joint)
            if not world.uses_newton and speed is not None and math.isfinite(speed):
                yield item("speed", subject, f"native PhysX DOF cap, {speed:g} SI/s")
            elif world.uses_newton and world._speed_clamp is not None and joint.name in world._speed_clamp.caps.get(name, {}):
                yield item("speed.device_substep_clamp", subject,
                           f"symmetric {speed:g} SI/s at substep boundaries; not a solver constraint")
        if world.uses_newton:
            for _, drive, _ in bind._tendon_commands:
                yield item("tendon.drive", f"{entity}/actuator/{drive.name}",
                           f"command fixed tendon {drive.tendon!r} via native MjcActuator")
            mapped, sampled = world._restitution.get(name, ((), False))
            if sampled:
                yield item("restitution.solref", entity, f"sampled restitution sets per-shape solref; {REBOUND_NOTE}")
            elif mapped:
                yield item("restitution.solref", entity, f"authored per-shape solref on {', '.join(mapped)}; {REBOUND_NOTE}")
        if not world.uses_newton:
            from ._tendons import physx_penalty

            for tendon in bind.ir.tendons:
                if penalty := physx_penalty(world, tendon):
                    bounds, gain = penalty
                    rule = "soft_limit" if tendon.range is not None else "rest_interval"
                    yield item(f"tendon.{rule}", f"{entity}/{tendon.name}",
                               f"bounds={bounds}; limitStiffness={gain:g}; static tendon extension = applied tendon force / stiffness")
        for draw in world.physics_plan.override_bindings.get(name, ()):
            if draw.scope == "actuator" and draw.field in {"kp", "kd"}:
                yield item(draw.field, f"{entity}/actuator/{draw.target}",
                           "per-substep SI effort on the portable servo law, not an implicit OEM drive")


def _rtx_decisions(world, variant, sample):
    cameras = [camera for camera in world.scene.cameras if ("rgb", variant) in world.render_plan.routes.get(camera.name, ())]
    if not cameras:
        return
    consumer = f"{world.backend_name}.{variant}"
    outputs = [output_id(camera.name, "rgb") for camera in cameras]

    def item(rule, subject, detail="", affected=outputs):
        decision = RENDER_RULES.decide(f"output.isaac.{rule}", subject, consumer=consumer, role="render", detail=detail)
        return {**decision.to_metadata(), "outputs": affected}

    # IsaacRtxRenderer packs the entire batch into a near-square tiled target.
    cols = math.ceil(math.sqrt(world.batch_size))
    rows = math.ceil(world.batch_size / cols)
    for camera in cameras:
        w, h = camera.resolution
        width, height = cols * w, rows * h
        target = f"RTX atlas {width}×{height}"
        affected = [output_id(camera.name, "rgb")]
        if min(width, height) < 64:
            yield item("rtx_rgb_denoising_small", f"camera/{camera.name}/rgb",
                       f"{target}; RTX skips DLAA below 64×64", affected)
        else:
            yield item("rtx_rgb_denoising", f"camera/{camera.name}/rgb",
                       f"{target}; native-resolution DLAA, two subframes without a physics step", affected)
    if world.batch_size > 1:
        from ._cameras import kit_direct_lights

        direct = kit_direct_lights(world.lighting(variant).batch(sample))
        names = {light.name for row, rig in direct.items() if row is not None for light in rig.lights}
        for name in sorted(names):
            yield item("rtx_light_partition", f"light/{name}",
                       "omni:scenePartition=env_i isolates the analytic light without light-sampled dome radiance")
    for entity, handle in world._built_visual_assets.items():
        for link in handle.ir.links:
            for visual in link.visuals:
                material = visual.material
                if material is None:
                    continue
                subject = f"entity/{entity}/{link.name}/{visual.name}"
                if material.alpha_mode == "mask":
                    yield item("rtx_opacity_mask", subject)
                    if material.opacity_texture:
                        yield item("rtx_opacity_texture", subject)
                if material.normal_texture:
                    yield item("rtx_normal_texture", subject, "contrast sign verified; tangent basis and angular strength are native")


def render_decisions(world, rows, variants, sample):
    for handle in world._scaled_handles:
        if handle.role == "render":
            for _, items in handle.decisions.values():
                rows.extend(item.to_metadata() for item in items)
    for variant in variants:
        if variant == "rtx":
            rows.extend(_rtx_decisions(world, variant, sample))
        soft_outputs = [output_id(camera, output) for camera, routes in world.render_plan.routes.items()
                        for output, renderer in routes if renderer == variant]
        rgb_outputs = [output_id(camera, "rgb") for camera, routes in world.render_plan.routes.items()
                       if ("rgb", variant) in routes]
        if rgb_outputs and variant in {"rtx", "ovrtx"}:
            dome = world.lighting(variant).at(sample).dome
            if dome is not None and dome.texture is not None and dome.layout == "latlong":
                item = RENDER_RULES.decide("output.isaac.dome_latlong_orientation", "dome", role="render",
                                          consumer=f"{world.backend_name}.{variant}",
                                          detail="reflect native dome X; preserve the poles and positive world-Z rotation")
                rows.append({**item.to_metadata(), "outputs": rgb_outputs})
        if soft_outputs:
            names, rule = ((world._soft_visuals, "deformable_mirror") if variant == "rtx"
                           else (world._soft_cfgs, f"deformable_{variant}"))
            split_cloth = variant == "ovrtx" and bool(world._mirror.cloths)
            if split_cloth:
                names, rule = world._mirror.cloths, "deformable_mirror"
            deformables = {spec.name: spec for spec in world.scene.deformables}
            for name in names:
                spec = deformables[name]

                def record(rule, outputs, detail="", *, scope="outputs"):
                    item = RENDER_RULES.decide(f"output.isaac.{rule}", f"deformable/{name}",
                                              consumer=f"{world.backend_name}.{variant}", role="render",
                                              subject=name, detail=detail)
                    rows.append({**item.to_metadata(), scope: outputs})

                if split_cloth:
                    record(rule, soft_outputs, "opposite-winding canonical meshes with live vertex normals")
                    if rgb_outputs and spec.visual_material is not None:
                        record("cloth_material", rgb_outputs)
                        rows.extend({**item.to_metadata(), "outputs": rgb_outputs}
                                    for item in names[name].material_decisions)
                        if spec.visual_material.normal_texture:
                            record("rtx_normal_texture", rgb_outputs, "native tangent basis on deforming triangles")
                    elif rgb_outputs:
                        record("deformable_ovrtx_color", rgb_outputs)
                    continue
                if variant == "ovrtx" and spec.representation in {"cloth", "volume"}:
                    detail = ("Curved cloth: 20,915 vs 56,223 depth hits with Warp; "
                              "volume: up to 0.197 m depth difference on shared hits. "
                              "RGB, depth, labels and derived normals inherit the visibility loss.")
                    record(rule, soft_outputs, detail, scope="native_outputs")
                elif variant == "ovrtx":
                    record("deformable_ovrtx_rod", soft_outputs, scope="native_outputs")
                else:
                    record(rule, soft_outputs)
                if not rgb_outputs:
                    continue
                if (variant in {"rtx", "ovrtx"} and spec.representation in {"cloth", "volume"}
                        and world.render_options.get("deformable_shading", "smooth") == "smooth"):
                    record("deformable_rtx_smooth", rgb_outputs,
                           "RTX Catmull–Clark shading at refinement zero preserves canonical geometry")
                if variant == "ovrtx" and spec.representation in {"cloth", "volume"}:
                    record("deformable_ovrtx_color", rgb_outputs)
                if variant == "warp":
                    if spec.representation == "rod":
                        record("deformable_warp_cable_color", rgb_outputs)
                    else:
                        detail = "Synthetic soft-triangle hits cannot address native shape colours."
                        if spec.representation == "cloth":
                            detail += " Back faces retain the winding normal and may appear dark; use OVRTX for two-sided shading."
                        record("deformable_warp_material", rgb_outputs, detail)
                    if spec.color[3] != 1.:
                        record("deformable_warp_opacity", rgb_outputs)
        if rgb_outputs:
            for name in world._splats:
                item = RENDER_RULES.decide("output.isaac.splat.dc", f"splat/{name}", subject=name,
                                          consumer=f"{world.backend_name}.{variant}", role="render",
                                          detail="degree-zero spherical harmonics, RGB only")
                rows.append({**item.to_metadata(), "outputs": rgb_outputs})
    return rows
