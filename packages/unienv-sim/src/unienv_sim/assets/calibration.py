"""Repeatable, measured deformable material calibration, independent of solver internals."""
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Mapping

import numpy as np

from ..world.build_report import DEFORMABLE_RULES
from .export_cache import simulator_versions
from .cache_store import cache_home, entry_lock, lock, mark_used, start_expiry


REFERENCES = {"cloth_sag": "mujoco", "cloth_drape": "mujoco", "rod_cantilever": "mujoco", "rod_cantilever_static": "mujoco",
              "volume_compression": "genesis", "volume_bounce": "genesis",
              "dam_break": "genesis", "angle_of_repose": "genesis"}


@dataclass(frozen=True)
class CalibrationResult:
    backend: str
    reference: str
    cases: tuple[str, ...]
    overrides: Mapping[str, float]
    relative_rmse: Mapping[str, float]
    baseline_relative_rmse: Mapping[str, float]
    evaluations: int
    source: str = ""
    channel_relative_rmse: Mapping[str, tuple[float, ...]] = field(default_factory=dict)
    baseline_channel_relative_rmse: Mapping[str, tuple[float, ...]] = field(default_factory=dict)
    converged: bool | None = None
    termination: str = ""
    validation_channel_relative_rmse: Mapping[str, tuple[float, ...]] = field(default_factory=dict)
    baseline_validation_channel_relative_rmse: Mapping[str, tuple[float, ...]] = field(default_factory=dict)

    def fallback(self, entity):
        errors = ", ".join(f"{case}={value:.4g}" for case, value in self.relative_rmse.items())
        worst_validation = max((max(v) for v in self.validation_channel_relative_rmse.values()), default=None)
        if worst_validation is not None:
            errors += f"; worst held-out channel={worst_validation:.4g}"
        return DEFORMABLE_RULES.decide("deformable.calibration", f"deformable/{entity}", subject=entity,
            detail=f"{self.reference} reference; relative RMSE: {errors}", role="physics",
            consumer=f"{self.backend}:physics", accepted=("deformable.calibration",))

    def apply(self, material, *, max_relative_rmse=.10):
        """Apply an opt-in native fit, rejecting poor fits unless explicitly allowed.

        Check each fitted and held-out observable, not only fixture averages. Pass
        ``max_relative_rmse=None`` to use a measured approximation knowingly.
        """
        if max_relative_rmse is not None:
            if not np.isfinite(max_relative_rmse) or max_relative_rmse < 0:
                raise ValueError("max_relative_rmse must be finite and nonnegative or None")
            errors = {case: (value, *self.channel_relative_rmse.get(case, ()))
                      for case, value in self.relative_rmse.items()}
            errors.update({f"{case} (held out)": values
                           for case, values in self.validation_channel_relative_rmse.items()})
            poor = [case for case, values in errors.items()
                    if any(not np.isfinite(v) or v > max_relative_rmse for v in values)]
            if poor:
                raise ValueError(f"{self.backend}: calibration exceeds relative RMSE {max_relative_rmse:g} "
                                 f"for {', '.join(poor)}; pass max_relative_rmse=None to accept the approximation")
        native = dict(material.overrides.get(self.backend, {}))
        native.update(self.overrides)
        return replace(material, overrides={**material.overrides, self.backend: native},
                       calibration={**material.calibration, self.backend: asdict(self)})


def _as_channels(trace):
    v = np.asarray(trace, dtype=np.float64)
    if not v.size or not np.isfinite(v).all():
        raise ValueError("Calibration traces must be nonempty and finite")
    return v.reshape(len(v), -1) if v.ndim else v.reshape(1, 1)


def _scale(target):
    return np.maximum(np.sqrt(np.mean(target**2, axis=0)), 1e-8)


def _channel_rmse(residual):
    return tuple(map(float, np.sqrt(np.mean(residual**2, axis=0))))


def _normalized_error(actual, expected, scale):
    value = _as_channels(actual)
    if value.shape != expected.shape:
        raise ValueError("Calibrated and reference traces must have the same shape")
    return (value - expected) / scale


def channel_relative_rmse(actual, reference):
    """Relative RMSE per observed channel, using the same scale as the fit."""
    expected = _as_channels(reference)
    return _channel_rmse(_normalized_error(actual, expected, _scale(expected)))


def fit_calibration(measure, target, parameters, *, backend, reference, max_evaluations=30):
    """Fit bounded native parameters to sampled traces using normalized least squares.

    ``measure(overrides)`` and ``target`` map case names to real finite arrays of
    matching shape. ``parameters`` maps keys to (initial, min, max). Each case
    contributes the same weight regardless of sample count or units. Columns
    of a (time, channel) trace are independently normalized. A 1D trace is
    one channel. Parameters are transformed to a unit interval so finite
    differences remain well scaled even near zero.
    """
    from scipy.optimize import least_squares

    keys, cases = tuple(parameters), tuple(target)
    if not keys or not cases:
        raise ValueError("Calibration needs at least one parameter and one reference case")
    target = {k: _as_channels(v) for k, v in target.items()}
    scale = {k: _scale(v) for k, v in target.items()}
    start, lo, hi = np.array(list(parameters.values()), dtype=float).T
    if not np.isfinite([start, lo, hi]).all() or np.any(hi <= lo) or np.any((start < lo) | (start > hi)):
        raise ValueError("Use finite bounds with lower < upper and initial within the bounds")
    span = hi - lo

    def values(x):
        return dict(zip(keys, map(float, lo + x*span)))

    def difference(x):
        actual = measure(values(x))
        if actual.keys() != target.keys():
            raise ValueError("Calibrated and reference cases must agree")
        return {k: _normalized_error(actual[k], expected, scale[k]) for k, expected in target.items()}

    evaluations = 0

    def objective(x):
        nonlocal evaluations
        evaluations += 1
        return np.concatenate([v.ravel() / np.sqrt(v.size) for v in difference(x).values()])

    def jacobian(x):
        # scipy's relative diff_step collapses towards zero at a lower bound.
        # Use an explicit central (or one-sided at a bound) step in range units.
        cols = []
        for i in range(len(x)):
            a, b = x.copy(), x.copy()
            a[i], b[i] = max(0., x[i] - .005), min(1., x[i] + .005)
            cols.append((objective(b)-objective(a))/(b[i]-a[i]))
        return np.stack(cols, axis=1)

    x0 = (start-lo)/span
    initial = difference(x0)
    # Start just inside the box: TRF at exactly zero starts with a vanishing
    # trust region and can terminate from the first tiny improvement.
    fit = least_squares(objective, np.clip(x0, .005, .995), jac=jacobian, bounds=(0., 1.),
                        max_nfev=max_evaluations, ftol=1e-6, xtol=1e-6, gtol=1e-8)
    final = difference(fit.x)

    def rms(errors):
        return {k: float(np.sqrt(np.mean(v*v))) for k, v in errors.items()}

    def channel_rms(errors):
        return {k: _channel_rmse(v) for k, v in errors.items()}

    return CalibrationResult(backend, reference, cases, values(fit.x), rms(final), rms(initial), evaluations + 2,
                             channel_relative_rmse=channel_rms(final), baseline_channel_relative_rmse=channel_rms(initial),
                             converged=bool(fit.success), termination=fit.message)


def cache_calibration(document, generate):
    """Cache the JSON report by caller-supplied inputs including suite, material, and versions."""
    home = cache_home()
    start_expiry(home)
    signature = sha256(json.dumps(document, sort_keys=True, allow_nan=False).encode()).hexdigest()
    path = home / "calibration" / f"{signature}.json"
    with lock(entry_lock(path)):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            result = replace(generate(), source=signature)
            data = asdict(result)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
                staged = Path(temp.name)
                try:
                    json.dump(data, temp, indent=2, allow_nan=False)
                    temp.flush()
                    staged.replace(path)
                finally:
                    staged.unlink(missing_ok=True)
        mark_used(path)
    for key in ("channel_relative_rmse", "baseline_channel_relative_rmse",
                "validation_channel_relative_rmse", "baseline_validation_channel_relative_rmse"):
        if key in data:
            data[key] = {case: tuple(values) for case, values in data[key].items()}
    return CalibrationResult(**{**data, "cases": tuple(data["cases"])})


def calibration_versions(backend):
    if backend == "isaaclab-newton":
        return simulator_versions("isaaclab", extra_packages=("newton", "warp-lang", "mujoco-warp"))
    return simulator_versions(backend)


def calibration_inputs(backend, reference, cases, material, parameters):
    # The same installed Lab version can run a different adapter solver plan.
    adapter = {"candidate_solver": "mjwarp-vbd-proxy/1"} if backend == "isaaclab-newton" else {}
    if backend == "isaaclab-newton" and "rod_cantilever" in cases:
        adapter["candidate_rod"] = "native-curve-attachment-and-damping/1"
    return {"suite": 3, "backend": backend, "reference": reference, **adapter,
            "versions": {b: calibration_versions(b) for b in {backend, reference}},
            "cases": list(cases), "material": asdict(material), "parameters": parameters}
