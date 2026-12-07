"""Numerical projection and masked surface assertions shared by kit and nightly."""

import numpy as np

from unienv_sim.state import fields as f

from .scenes import host


def check_box_projection(camera, frames, labels, name, xyz, *, bounds_atol, depth_atol):
    """Check the front depth and optional link-ID footprint of the projection box."""
    k = camera.intrinsics
    x, y, z = xyz
    front = z - .09  # optical-axis depth, not range from the camera center
    u, v = round(k.fx * x / front + k.cx), round(k.fy * y / front + k.cy)
    if "seg_link" in frames:
        seg = frames["seg_link"][0]
        label = seg[v, u]
        assert labels[label] == f"{name}/box", (u, v, label)
        yy, xx = np.nonzero(seg == label)
        corners = [(k.fx * (x + dx) / (z + dz) + k.cx, k.fy * (y + dy) / (z + dz) + k.cy)
                   for dx in (-.04, .04) for dy in (-.07, .07) for dz in (-.09, .09)]
        np.testing.assert_allclose((xx.min(), yy.min()), np.min(corners, axis=0), atol=bounds_atol)
        np.testing.assert_allclose((xx.max(), yy.max()), np.max(corners, axis=0), atol=bounds_atol)
    evidence = {"expected_depth_m": float(front), "pixel": [u, v]}
    if "depth" in frames:
        width, height = camera.resolution
        depth = frames["depth"]
        assert depth.shape == (1, height, width), depth.shape
        observed = float(depth[0, v, u])
        np.testing.assert_allclose(observed, front, rtol=0., atol=depth_atol)
        evidence["depth_m"] = observed
    return evidence


def offset_cloth(world, entity, mask, dx):
    """Move only the selected cloth vertices in world X."""
    positions = host(world.state(mask)[entity][f.VERTEX_POS]).copy()
    positions[..., 0] += dx
    world.write_state({entity: {f.VERTEX_POS: positions}}, mask=mask)


def check_cloth_pixel(pipe, camera, frame, entity, *, row, pixel, depth, atol, background):
    """A moved cloth ID and metric depth appear at the new pixel, not the old one."""
    x, y = pixel
    old_x, old_y = background
    ids = host(frame["seg_visual"])
    assert ids[row, old_y, old_x] == 0, "renderer retained the pre-sync surface"
    assert pipe.segmentation_labels(camera, "visual")[ids[row, y, x]] == f"{entity}/surface/surface"
    observed = float(host(frame["depth"])[row, y, x])
    np.testing.assert_allclose(observed, depth, rtol=0., atol=atol)
    return observed
