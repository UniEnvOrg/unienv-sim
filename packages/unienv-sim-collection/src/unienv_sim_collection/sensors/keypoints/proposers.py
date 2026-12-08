"""Reset-time pixel proposal."""


class UniformPixelProposer:
    """Choose up to ``max_points`` eligible pixels per row without replacement."""

    def __call__(self, depth, seg_link, eligible, uniform, *, max_points, backend):
        n = depth.shape[0]
        scores = backend.where(eligible, uniform, -1).reshape(n, -1)
        picks = backend.argsort(scores, axis=-1, descending=True)[:, :max_points]
        device = getattr(depth, "device", None)
        rows = backend.arange(n, dtype=backend.default_index_dtype, device=device)[:, None]
        picks = backend.where(scores[rows, picks] >= 0, picks, -1)
        if picks.shape[1] < max_points:
            pad = backend.full((n, max_points - picks.shape[1]), -1, dtype=picks.dtype, device=device)
            picks = backend.concat((picks, pad), axis=1)
        return picks
