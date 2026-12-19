"""Experimental offline shadow catcher for paired RGB-D replay archives."""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np


def composite(plate, background, depth, mask, *, quantile, power, fade):
    """Modulate only the floor in a single uint8 RGB frame, in display space."""
    if not mask.any():
        return background.copy()

    def blur(image):
        return cv2.GaussianBlur(image, (7, 7), 1.35)

    # Exclude antialiased edges from both the lighting estimate and the blur.
    # Normalize the blur near silhouettes so dark objects cannot bleed onto the floor.
    interior = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8))
    if not interior.any():
        return background.copy()
    luma = cv2.cvtColor(plate, cv2.COLOR_RGB2GRAY)
    counts = np.cumsum(cv2.calcHist([luma], [0], interior, [256], [0, 256]))
    lit = max(1, int(counts.searchsorted(quantile * counts[-1])))
    weights = blur(interior.astype(np.float32))
    local = blur(luma.astype(np.float32) * interior) / np.maximum(weights, 1e-6)
    # A two-code dead band suppresses low-level render noise in unshadowed areas.
    ratio = np.minimum((local + 2.) / lit, 1.) ** power
    shadow = np.where(mask & (weights >= .02), 1. - ratio, 0.)
    # The finite plate can end in front of a very bright patch of sky.
    near, far = fade
    strength = blur(shadow) * np.clip((far - depth.astype(np.float32)) / (far - near), 0., 1.)
    gain = np.where(mask, 1. - strength, 1.)
    return np.rint(background * gain[..., None]).clip(0, 255).astype(np.uint8)


def run(plate, hidden, output, *, floor_ids, quantile=.75, power=1.65, fade=(2.8, 3.8)):
    """Read one pair of NPZ archives, preserving the hidden pass's numeric arrays."""
    if not (0 < quantile <= 1 and math.isfinite(power) and power > 0 and 0 <= fade[0] < fade[1] < math.inf):
        raise ValueError("Expected 0 < quantile <= 1, positive power and increasing nonnegative fade distances")
    if not floor_ids or min(floor_ids) <= 0:
        raise ValueError("Provide at least one positive floor ID (0 is background)")
    with np.load(plate, allow_pickle=False) as a, np.load(hidden, allow_pickle=False) as b:
        data = dict(b)
        rgb, visible = data["rgb"], a["rgb"]
        if rgb.shape != visible.shape or rgb.dtype != np.uint8 or visible.dtype != np.uint8:
            raise ValueError("Both RGB arrays must have the same shape and uint8 dtype")
        if rgb.ndim != 4 or rgb.shape[-1] != 3:
            raise ValueError("Expected one episode with RGB shape (frames, height, width, 3)")
        for key in ("depth", "seg", "frames"):
            if not np.array_equal(a[key], data[key]):
                raise ValueError(f"Mismatched {key}; use identical replay, camera and tile order")
    if data["frames"].shape != rgb.shape[:1] or any(data[k].shape != rgb.shape[:-1] for k in ("depth", "seg")):
        raise ValueError("Expected frame indices (T,) and depth and seg arrays (T,H,W)")
    found = False
    for i, sg in enumerate(data["seg"]):
        mask = np.isin(sg, floor_ids)
        found |= bool(mask.any())
        rgb[i] = composite(visible[i], rgb[i], data["depth"][i], mask, quantile=quantile, power=power, fade=fade)
    if not found:
        raise ValueError("No pixels with the requested floor IDs")
    with output.open("xb") as stream:
        np.savez_compressed(stream, **data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plate", "hidden", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--floor-ids", type=int, nargs="+", required=True, help="Positive floor seg_link IDs")
    parser.add_argument("--quantile", type=float, default=.75, help="Lit-floor luminance quantile")
    parser.add_argument("--power", type=float, default=1.65, help="Shadow contrast exponent")
    parser.add_argument("--fade", type=float, nargs=2, default=(2.8, 3.8), metavar=("START_M", "END_M"))
    run(**vars(parser.parse_args()))
