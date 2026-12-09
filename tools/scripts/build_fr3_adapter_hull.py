"""Generate the Apache-2.0 unit round-prism collider shared by the FR3 adapters.

MJX-JAX supports mesh contact with existing wrist meshes, but not cylinder ×
mesh contact. The 24-sided polygon bounds the radial error by 0.33 mm at the
largest seat. The MJCF sets radius and full height independently and retains
analytical solid-cylinder inertia and the smooth cylinder visuals.
"""
from math import cos, pi, sin
from pathlib import Path


def obj(sides=24):
    lines = ["# SPDX-License-Identifier: Apache-2.0", "# UniEnv unit-radius round prism, z in [-0.5, 0.5]"]
    for z in (-.5, .5):
        for i in range(sides):
            theta = i * 2 * pi / sides
            lines.append(f"v {cos(theta):.10f} {sin(theta):.10f} {z}")
    for i in range(1, sides - 1):
        lines.extend((f"f 1 {i + 2} {i + 1}", f"f {sides + 1} {sides + i + 1} {sides + i + 2}"))
    for i in range(sides):
        a, b = i + 1, (i + 1) % sides + 1
        lines.extend((f"f {a} {b} {b + sides}", f"f {a} {b + sides} {a + sides}"))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / "library/robots/parts/mounts"
    for name in ("allegro_fr3_adapter", "aloha_fr3_adapter"):
        (root / name / "round-prism.obj").write_text(obj(), encoding="utf-8")
