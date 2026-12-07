"""Isaac-specific parity decisions added to the core build report."""
import math

from unienv_sim.world.build_report import output_id

from ._drives import bound, physical_speed_cap
from ._parity import PHYSICS_RULES, RENDER_RULES


def report_sections(report):
    """Project Isaac decisions from the assembled ledger, including hosted routes."""
    return {"isaac_parity": [item for item in report["decisions"]
                             if item["rule_id"].startswith(("physics.isaac.", "output.isaac."))]}


def physics_decisions(world):
    consumer = f"{world.backend_name}:physics"

    def item(rule, subject, detail=""):
        return PHYSICS_RULES.decide(f"physics.isaac.{rule}", subject, detail=detail, consumer=consumer, role="physics")

    for handle in world._scaled_handles:
        if handle.role == "physics":
            for _, items in handle.decisions.values():
                yield from items
    for name, bind in world._rigids.items():
        entity = f"entity/{name}"
        if world._scales.get(name, 1.) != 1.:
            yield item("uniform_scale", entity)
        dynamics = {field: {draw.target for draw in world.physics_plan.override_bindings.get(name, ())
                            if draw.scope == "joint" and draw.field == field}
                    for field in ("armature", "friction", "damping")}
        for joint in bind.ir.movable_joints:
            subject = f"{entity}/joint/{joint.name}"
            for field in ("armature", "friction", "damping"):
                if getattr(joint, field) or joint.name in dynamics[field]:
                    if field == "damping" and world.uses_vbd:
                        yield item("vbd_damping", subject, "F = -damping × velocity sampled at the start of the VBD tick")
                    elif field == "damping" and joint.name in bind.drive_damped:
                        yield item("drive_damping", subject, "equivalent SI force law, solved implicitly by PhysX")
                    else:
                        yield item(field, subject)
            speed = physical_speed_cap(joint)
            if world.uses_kit and speed is not None and math.isfinite(speed):
                yield item("speed", subject)
        if world.uses_vbd:
            caps = {draw.target for draw in world.physics_plan.override_bindings.get(name, ())
                    if draw.scope == "actuator" and draw.field == "effort_limit"}
            for _, a, _, j in bind.explicit:
                if a.kind != "effort" and (a.name in caps or math.isfinite(bound(a.effort_limit, getattr(j.limits, "effort", None)))):
                    yield item("vbd_effort_cap", f"{entity}/actuator/{a.name}", "VBD does not consume native drive force caps")
        for draw in world.physics_plan.override_bindings.get(name, ()):
            if draw.scope == "actuator" and draw.field in {"kp", "kd"}:
                yield item(draw.field, f"{entity}/actuator/{draw.target}",
                           "per-substep SI effort on the portable servo law, not an implicit OEM drive")

def render_decisions(world, rows, variants):
    for handle in world._scaled_handles:
        if handle.role == "render":
            for _, items in handle.decisions.values():
                rows.extend(item.to_metadata() for item in items)
    for variant in variants:
        soft_outputs = [output_id(camera, output) for camera, routes in world.render_plan.routes.items()
                        for output, renderer in routes if renderer == variant]
        if soft_outputs and variant == "rtx":
            for name in world._soft_visuals:
                decision = RENDER_RULES.decide("output.isaac.deformable_mirror", f"deformable/{name}",
                                              consumer=f"{world.backend_name}.{variant}", role="render", subject=name)
                rows.append({**decision.to_metadata(), "outputs": soft_outputs})
        affected = [output_id(camera, output) for camera, routes in world.render_plan.routes.items()
                    for output, renderer in routes if output == "rgb" and renderer == variant]
        if affected:
            for name in world._splats:
                item = RENDER_RULES.decide("output.isaac.splat.dc", f"splat/{name}", subject=name,
                                          consumer=f"{world.backend_name}.{variant}", role="render",
                                          detail="degree-zero spherical harmonics, RGB only")
                rows.append({**item.to_metadata(), "outputs": affected})
    return rows
