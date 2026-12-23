"""Use the caller's Torch CUDA stream for all Warp launches and captures."""

from contextlib import contextmanager
import gc
from threading import RLock

import numpy as np
import torch
import warp as wp

from unienv_sim.scene.sample import mask_ids


# Automatic GC is interpreter-wide. Overlapping captures must not restore it
# while another thread is still recording. Graph replay never takes this lock.
_capture_lock = RLock()


@contextmanager
def _defer_cyclic_gc():
    # Unrelated finalizers (e.g. JAX unloading CUDA modules) can invalidate
    # a capture on this thread. Defer automatic collection until capture ends.
    with _capture_lock:
        enabled = gc.isenabled()
        gc.disable()
        try:
            yield
        finally:
            if enabled:
                gc.enable()


class Cuda:
    def _init_cuda(self, device):
        self.device = torch.device("cuda" if device is None else device)
        if self.device.type != "cuda" or not torch.cuda.is_available():
            raise ValueError("mjwarp: a CUDA-enabled PyTorch installation and CUDA device are required")
        if self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        self._wp_device = wp.get_device(str(self.device))
        self._capture_stream = wp.Stream(self._wp_device)

    @contextmanager
    def _cuda(self):
        stream = wp.stream_from_torch(torch.cuda.current_stream(self.device))
        with torch.cuda.device(self.device), wp.ScopedStream(stream, sync_enter=False):
            yield

    def _tensor(self, value, dtype=None):
        if isinstance(value, np.ndarray) and not value.flags.writeable:
            value = value.copy()
        if not isinstance(value, (torch.Tensor, np.ndarray, list, tuple, int, float, bool)) and hasattr(value, "__dlpack__"):
            value = self.backend.from_dlpack(value)
        if isinstance(value, torch.Tensor):
            value = value.detach()
        return self.backend.asarray(value, dtype=dtype, device=self.device)

    def _mask(self, mask):
        flag = self._tensor(mask)
        if flag.dtype != torch.bool or flag.shape != (self.batch_size,):
            raise ValueError(f"mjwarp: mask must be boolean with shape ({self.batch_size},)")
        return flag

    def _row_ids(self, mask):
        if mask is None:
            return super()._row_ids(mask)
        return self._rows(mask)

    def _upload_rows(self, ids):
        # The row array is freshly allocated on CPU. Enqueue the transfer
        # without a stream synchronization to wait for the indices.
        return torch.from_numpy(ids).to(self.device, dtype=torch.long, non_blocking=True)

    def _rows(self, mask):
        if mask is None:
            return slice(None)
        if isinstance(mask, (np.ndarray, list, tuple)) or isinstance(mask, torch.Tensor) and mask.device.type == "cpu":
            return self._upload_rows(mask_ids(mask, self.batch_size))
        return self._mask(mask).nonzero(as_tuple=True)[0]

    def _torch_graph(self, cache, key, fn):
        # Warm up eagerly, record on a side stream, replay on the caller's stream.
        # Results alias the graph's buffers until the next replay.
        with torch.cuda.device(self.device):
            if key not in cache:
                cache[key] = None
                return fn()
            entry = cache[key]
            if entry is False or torch.cuda.is_current_stream_capturing():
                return fn()
            if entry is None:
                graph = torch.cuda.CUDAGraph()
                try:
                    with _defer_cyclic_gc(), torch.cuda.stream(torch.cuda.Stream()):
                        graph.capture_begin(capture_error_mode="thread_local")
                        try:
                            result = fn()
                        finally:
                            graph.capture_end()
                except RuntimeError as exc:
                    if "captur" not in str(exc).lower():
                        raise
                    cache[key] = False
                    return fn()
                entry = cache[key] = graph, result
            graph, result = entry
            graph.replay()
            return result

    def _capture(self, fn):
        # Warp does not own Torch's default CUDA stream and cannot capture it.
        # Record on an owned stream and replay in the caller's Torch ordering.
        with (
            _defer_cyclic_gc(),
            wp.ScopedStream(self._capture_stream, sync_enter=False),
            wp.ScopedCapture(stream=self._capture_stream, force_module_load=False) as capture,
        ):
            fn()
        return capture.graph

    @staticmethod
    def _launch(graph):
        wp.capture_launch(graph, stream=wp.stream_from_torch(torch.cuda.current_stream(graph.device.ordinal)))
