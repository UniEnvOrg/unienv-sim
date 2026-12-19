from pathlib import Path
import sys

import numpy as np
import pytest

pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shadow_composite.composite import run


def test_shadow_composite(tmp_path):
    plate, hidden, output = [tmp_path / name for name in ("plate.npz", "hidden.npz", "out.npz")]
    shape = (2, 48, 48)
    rgb = np.full((*shape, 3), 180, np.uint8)
    seg = np.ones(shape, np.uint16)
    seg[0, :, :8] = 2
    seg[1] = 0
    depth = np.ones(shape, np.float16)
    depth[:, 32:] = 5.
    frames = np.array([9, 10])
    np.savez(hidden, rgb=rgb, depth=depth, seg=seg, frames=frames)
    foreground = rgb.copy()
    foreground[:, :, :25] = 50
    np.savez(plate, rgb=foreground, depth=depth, seg=seg, frames=frames)
    run(plate, hidden, output, floor_ids=[1])
    with np.load(output) as data:
        assert data["rgb"][0, 15, 15].max() < 90
        protected = (seg != 1) | (depth > 4.)
        np.testing.assert_array_equal(data["rgb"][protected], rgb[protected])
        np.testing.assert_array_equal(data["seg"], seg)
        np.testing.assert_array_equal(data["depth"], depth)
    with pytest.raises(FileExistsError):
        run(plate, hidden, output, floor_ids=[1])
    np.savez(plate, rgb=foreground, depth=depth, seg=seg, frames=frames[::-1])
    with pytest.raises(ValueError, match="Mismatched frames"):
        run(plate, hidden, output, floor_ids=[1])
