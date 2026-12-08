"""Translate legacy Nyx HDRI placement metadata without modifying the HDR file."""


def core_rotation_deg(rotation_deg: float) -> float:
    """Preserve the authored view along world +X, not the old handedness.

    Legacy Nyx sampled file longitude ``-azimuth - rotation_deg``; the
    portable convention samples ``azimuth - rotation_deg``. Both sample the
    same column at azimuth zero, so reuse the angle without negating it or
    changing the texture. Use radians when passing it to ``DomeLight``.
    """
    return float(rotation_deg)
