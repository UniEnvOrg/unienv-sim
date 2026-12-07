"""Where the examples find their assets. Set MENAGERIE_DIR to a clone of
https://github.com/google-deepmind/mujoco_menagerie (default: ./mujoco_menagerie)."""

import os
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
MENAGERIE = Path(os.environ.get("MENAGERIE_DIR", "mujoco_menagerie")).expanduser()


def fr3_asset(*, native_hull=True):
    """Choose the portable rigid FR3 model; the examples author their own startup state."""
    from dataclasses import replace

    from unienv_sim import Asset
    from unienv_sim.assets import Mesh

    imported = Asset.load(MENAGERIE / "franka_fr3" / "fr3.xml")
    # Menagerie's MJCF also has a keyframe library. The examples intentionally
    # consume the rigid IR only. Preserve the authored MuJoCo convex collision
    # interpretation explicitly rather than asking a solver to guess.
    ir = imported.ir
    links = tuple(replace(link, collisions=tuple(replace(geom, mesh_approximation="convex_hull")
                    if native_hull and isinstance(geom.geometry, Mesh) else geom for geom in link.collisions)) for link in ir.links)
    return Asset(replace(ir, links=links))
