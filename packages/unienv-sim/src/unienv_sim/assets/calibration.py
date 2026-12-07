"""Repeatable, measured deformable material calibration, independent of solver internals."""
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Mapping

import numpy as np

from ..scene.alternatives import FallbackItem
from ._cache import simulator_versions
from ._cache_store import cache_home, entry_lock, lock, mark_used, start_expiry


REFERENCES = {"cloth_sag": "mujoco", "cloth_drape": "mujoco", "rod_cantilever": "mujoco",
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

    def fallback(self, entity):
        errors = ", ".join(f"{case}={value:.4g}" for case, value in self.relative_rmse.items())
        return FallbackItem("deformable.calibration", entity, "approximated", f"{self.reference} reference; relative RMSE: {errors}")

    def apply(self, material):
        """Opt in to this fitted native mapping without changing the authored SI fields."""
        native = dict(material.overrides.get(self.backend, {}))
        native.update(self.overrides)
        return replace(material, overrides={**material.overrides, self.backend: native},
                       calibration={**material.calibration, self.backend: asdict(self)})


def fit_calibration(measure, target, parameters, *, backend, reference, max_evaluations=30):
    """Fit bounded native parameters to sampled traces using normalized least squares.

    ``measure(overrides)`` and ``target`` map case names to real finite arrays of
    matching shape. ``parameters`` maps keys to (initial, min, max). Each case
    contributes the same weight regardless of sample count or units.
    """
    from scipy.optimize import least_squares

    keys, cases = tuple(parameters), tuple(target)
    if not keys or not cases:
        raise ValueError("Calibration needs at least one parameter and one reference case")
    target = {k: np.asarray(v, dtype=np.float64) for k, v in target.items()}
    if any(not v.size or not np.isfinite(v).all() for v in target.values()):
        raise ValueError("Reference traces must be nonempty and finite")
    scale = {k: max(float(np.sqrt(np.mean(v**2))), 1e-8) for k, v in target.items()}

    def difference(p):
        actual = measure(dict(zip(keys, map(float, p))))
        if actual.keys() != target.keys():
            raise ValueError("Calibrated and reference cases must agree")
        residuals = {}
        for k, expected in target.items():
            v = np.asarray(actual[k], dtype=np.float64)
            if v.shape != expected.shape or not np.isfinite(v).all():
                raise ValueError(f"Invalid calibration trace for {k!r}")
            residuals[k] = ((v-expected)/scale[k]).ravel()
        return residuals

    def objective(p):
        return np.concatenate([v / np.sqrt(v.size) for v in difference(p).values()])

    start, lo, hi = np.array(list(parameters.values()), dtype=float).T
    initial = difference(start)
    fit = least_squares(objective, start, bounds=(lo, hi), x_scale="jac", diff_step=.02,
                        max_nfev=max_evaluations, ftol=1e-4, xtol=1e-4, gtol=1e-6)
    rms = lambda errors: {k: float(np.sqrt(np.mean(v*v))) for k, v in errors.items()}
    return CalibrationResult(backend, reference, cases, dict(zip(keys, map(float, fit.x))), rms(difference(fit.x)),
                             rms(initial), fit.nfev)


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
    return CalibrationResult(**{**data, "cases": tuple(data["cases"])})


def calibration_inputs(backend, reference, cases, material, parameters):
    return {"suite": 1, "backend": backend, "reference": reference,
            "versions": {b: simulator_versions(b) for b in {backend, reference}},
            "cases": list(cases), "material": asdict(material), "parameters": parameters}
