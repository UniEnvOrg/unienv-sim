#!/usr/bin/env python3
"""Run UniEnv Sim verification serially, in the selected simulator interpreters."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
import fcntl
import getpass
import json
import math
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import sys
import time

import backend_overlay
from _repo import ROOT, projects
from _interpreters import config_path, python_path, read_config
from nightly_gpu import NEEDS, SUITE_NEEDS, Deferred, admit, need

BACKENDS = tuple(NEEDS)
OPTIONAL_INTERPRETERS = frozenset({"ovphysx"})


def cache_dir():
    # The cache implementation is stdlib-only, but importing its package would
    # load NumPy in a scheduler meant to run under system Python.
    cache = runpy.run_path(str(ROOT / "packages/unienv-sim/src/unienv_sim/assets/cache_store.py"))
    return cache["cache_home"]()


# Pairings actually in use. Fused and reference-split paths are covered by the
# renderer's own kit. Each entry here involves a different real physics engine.
DEFAULT_PAIRS = (
    ("mujoco", "blender.cycles"), ("mujoco", "blender.eevee"),
    ("mujoco", "isaaclab-newton.warp"), ("mujoco", "isaaclab-newton.optix"),
    ("mujoco", "mjwarp.raytrace"),
    ("mjx", "mujoco.gl"), ("genesis", "mujoco.filament"),
)
# Experimental renderers need their own interpreter, not the sibling backend's.
# List them in --plan even on installations that have not opted in.
EXPERIMENTAL_PAIRS = (("mujoco", "mjwarp.optix"),)
EXPERIMENTAL_ROUTES = {route for _, route in EXPERIMENTAL_PAIRS}

sys.path.insert(0, str(ROOT / "packages/unienv-sim/src"))
try:
    from unienv_sim import _coverage_ledger
    from unienv_sim.conformance.drift_contract import DRIFT_ANCHOR, DRIFT_SCENES, DRIFT_TEST, METRIC_UNITS
finally:
    sys.path.pop(0)
SMOKE_TESTS = f"test_ranked_sources or test_projection_metric_depth_and_labels or {DRIFT_TEST}"
CORPUS_FIXTURE = ROOT / "packages/unienv-sim/src/unienv_sim/conformance/fixtures"
CORPUS_SUBSET = ("box.urdf", "arm.xml", "free_base.xml")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def metric_floor(metric, floors):
    for unit in sorted(floors, key=len, reverse=True):
        if metric.endswith("_" + unit):
            return floors[unit]
    raise ValueError(f"No numerical floor declared for the units of {metric!r}")


def finite_nonnegative(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def drift_index(rows, floors):
    """Strictly validate pair/scene identities, units, and metrics before checking them."""
    result = {}
    for row in rows:
        key = tuple(row[field] for field in ("anchor", "candidate", "scene"))
        if key in result:
            raise ValueError(f"Duplicate drift result: {'/'.join(key)}")
        metrics = row.get("metrics")
        if not isinstance(metrics, dict) or not metrics:
            raise ValueError(f"{'/'.join(key)}: {row.get('error') or row.get('incompatible') or row.get('unsupported') or 'no metrics'}")
        for name, stats in metrics.items():
            metric_floor(name, floors)
            if not isinstance(stats, dict) or stats.keys() != {"rms", "max_abs"} or not all(finite_nonnegative(v) for v in stats.values()):
                raise ValueError(f"{'/'.join(key)}: invalid metric {name!r}: {stats!r}")
        result[key] = metrics
    return result


def read_baseline(path):
    data = load_json(path)
    if data.get("schema_version") != 1 or not isinstance(data.get("reference"), str) or not data["reference"]:
        raise ValueError(f"{path}: expected baseline version 1 and a reference label")
    floors = data["floors"]
    if floors.keys() != METRIC_UNITS or not all(finite_nonnegative(v) and v > 0 for v in floors.values()):
        raise ValueError(f"{path}: expected positive numerical floors for {', '.join(sorted(METRIC_UNITS))}")
    return data, drift_index(data["drift"], floors)


def check_drift(candidate, rows, baseline, floors):
    observed = drift_index(rows, floors)
    expected = {(DRIFT_ANCHOR, candidate, scene) for scene in DRIFT_SCENES}
    if observed.keys() != expected:
        raise ValueError(f"expected {sorted(expected)}; got {sorted(observed)}")
    regressions, pending = [], []
    for key, metrics in sorted(observed.items()):
        before = baseline.get(key, {})
        if missing := before.keys() - metrics.keys():
            raise ValueError(f"{'/'.join(key)}: baseline metrics missing from run: {', '.join(sorted(missing))}")
        for metric, stats in sorted(metrics.items()):
            floor = metric_floor(metric, floors)
            for stat, value in sorted(stats.items()):
                label = "/".join((*key, metric, stat))
                if metric not in before:
                    pending.append(label)
                    continue
                previous = before[metric][stat]
                # Decimal(str()) makes exactly +10% count, despite binary
                # rounding. Values below the absolute floor never fail, even
                # when the baseline is zero. Exactly the floor is measurable.
                limit = max(Decimal(str(previous)) * Decimal("1.10"), Decimal(str(floor)))
                if Decimal(str(value)) >= limit:
                    regressions.append({"metric": label, "baseline": previous, "current": value,
                                        "threshold": float(limit), "floor": floor})
    return {"status": "regressed" if regressions else "pending" if pending else "passed",
            "regressions": regressions, "unbaselined": pending}


def classify(suite, drift, followups):
    """Evaluate evidence, never a declared/manual tier."""
    if suite["status"] != "passed" or drift["status"] in {"failed", "regressed"} or any(
            job["status"] == "failed" for job in followups):
        return "experimental"
    if any(not row.get("reason") for row in suite["skips"]):
        return "experimental"
    # Role-inapplicable drift is bookkeeping; the separate drift job decides
    # physics coverage. Every other documented skip keeps the tier best effort.
    skips = [r for r in suite["skips"] if f"{DRIFT_TEST}[" not in r["test"]]
    if skips or drift["status"] not in {"passed", "not_applicable"} or not followups or any(
            job["status"] != "passed" for job in followups):
        return "best effort"
    return "verified"


@contextmanager
def exclusive_run(path):
    """One verifier on this host, regardless of the output directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"another nightly holds {path}") from exc
        yield


def terminate(proc):
    # RPC hosts can start new sessions; the parent-stdin monitor in the host
    # shuts them down if pytest/the pairing worker is terminated here.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def execute(label, command, cwd, env, args, *, gpu=None):
    log = cwd / f"{label}.log"
    job = {"name": label, "status": "failed", "seconds": 0., "wait_seconds": 0., "log": log.name,
           "command": list(map(str, command))}
    if gpu is not None:
        wait_start = time.monotonic()
        job["gpu_need_mib"] = gpu.free_mib
        try:
            card, waited = admit(gpu, preferred=args.preferred_gpu, fallbacks=args.fallback_gpu,
                                 threshold=args.max_gpu_utilization, timeout=args.gpu_wait, poll=args.gpu_poll)
            env = {**env, **card.environment()}
            job.update(wait_seconds=round(waited, 3), gpu=card.index, gpu_name=card.name,
                       admission={"free_mib": card.free_mib, "utilization": card.utilization})
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            job.update(status="deferred" if isinstance(exc, Deferred) else "failed",
                       reason=f"GPU admission: {exc}", wait_seconds=round(time.monotonic() - wait_start, 3))
            log.write_text(job["reason"] + "\n", encoding="utf-8")
            return job
    start = time.monotonic()
    try:
        with log.open("w", encoding="utf-8") as f:
            child_env = {**env, "PYTHONUNBUFFERED": "1", "PYTHONFAULTHANDLER": "1"}
            proc = subprocess.Popen(command, cwd=cwd, env=child_env, stdout=f, stderr=subprocess.STDOUT,
                                    start_new_session=True, stdin=subprocess.DEVNULL)
            try:
                code = proc.wait(timeout=args.job_timeout)
            except BaseException:
                terminate(proc)
                raise
        job["returncode"] = code
        if code:
            job["reason"] = f"exit {code}"
            if code < 0:
                job["signal"] = signal.Signals(-code).name
                job["reason"] += f" ({job['signal']})"
        else:
            job["status"] = "passed"
    except (OSError, subprocess.TimeoutExpired) as exc:
        job["reason"] = str(exc)
    finally:
        job["seconds"] = round(time.monotonic() - start, 3)
    if job["status"] == "failed":
        # Only append after the child has exited (its inherited descriptors
        # are writing to the same file). Keep a diagnostic even with no child output.
        with log.open("a", encoding="utf-8") as f:
            where = f" on physical GPU {job['gpu']} ({job['gpu_name']})" if "gpu" in job else ""
            f.write(f"\n[nightly] {label}{where}: {job['reason']} after {job['seconds']:.3f}s\n")
    return job


def source_overlay(directory):
    """Use this checkout and its entry points without writing to any runtime env.

    importlib.metadata deduplicates distributions by normalized name, choosing
    the first on sys.path. Include all entry-point groups so an older editable
    install cannot silently supply obsolete native handlers.
    """
    directory.mkdir()
    sources = []
    for package, project in projects():
        name, version = project["name"], project["version"]
        dist = directory / f"{name.replace('-', '_')}-{version}.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8")
        (dist / "entry_points.txt").write_text("\n".join(
            f"[{group}]\n" + "\n".join(f"{k} = {v}" for k, v in entries.items()) + "\n"
            for group, entries in project.get("entry-points", {}).items()), encoding="utf-8")
        sources.append(package / "src")
    return [directory, *sources]


def conformance_report(backend, report_path, job, *, require_gpu=False):
    job["skips"] = []
    report = None
    try:
        report = load_json(report_path)
        if not isinstance(report, dict) or report.get("schema_version") != 1:
            raise ValueError("unrecognized conformance report schema")
        results = report["results"]
        counts = dict(Counter(row["outcome"] for row in results))
        if report["counts"] != counts:
            raise ValueError("report counts do not match collected results")
        job["counts"] = counts
        job["skips"] = [{"test": row["id"], "reason": row.get("skip_reason")} for row in results
                        if row["outcome"] == "skipped"]
        if any(not r["reason"] for r in job["skips"]):
            raise ValueError("one or more skips have no diagnostic reason")
        spec = report["backends"][backend]
        if not spec["enabled"]:
            raise ValueError("backend not enabled")
        if (report["exit_code"] or report["collection_errors"] or report["discovery_error"]
                or not counts.get("passed") or counts.keys() - {"passed", "skipped"}):
            raise ValueError(f"conformance report failed: {counts} (pytest exit {report['exit_code']})")
        role = spec["spec"].get("render")
        if role:
            cap = role["capabilities"]
            expected = {f"{backend}.{v}" for v in cap["renderers"]}
            probes = spec.get("renderer_probes", {})
            optional = cap.get("optional_renderer_dependencies", {})
            paths = report.get("graphics_paths", [])
            for variant, exclusion in probes.get("excluded", {}).items():
                route = f"{backend}.{variant}"
                if (route not in expected or variant not in optional or not optional[variant]
                        or exclusion != {"reason": "optional_dependency_unavailable", "dependency": optional[variant]}
                        or variant in probes["probed"] or any(row["renderer"] == route for row in paths)):
                    raise ValueError(f"unapproved projection exclusion for {route}")
                expected.remove(route)
            exercised = {row["renderer"] for row in paths if row.get("outcome") == "passed"}
            if missing := expected - exercised:
                raise ValueError(f"no passing projection for {', '.join(sorted(missing))}")
            if require_gpu and not any(row.get("render_device") not in (None, "cpu") and row.get("outcome") == "passed"
                                       for row in paths):
                raise ValueError("no GPU drawing path passed")
    except (KeyError, TypeError, OSError, ValueError) as exc:
        # A blocked/timed-out child may not have written a report at all.
        # Preserve the actionable process failure instead of an ENOENT.
        reason = job.get("reason") if report is None else None
        job.update(status="failed", reason=reason or str(exc))
    return report if isinstance(report, dict) and report.get("schema_version") == 1 else None


def full_specs(directory, cpu_python, env):
    out = subprocess.check_output([cpu_python, "-c", """
import json
from unienv_sim.plugins import backends
print(json.dumps({name: {"physics": bool(s.spec.physics),
                        "renderers": list(s.spec.render.capabilities.renderers) if s.spec.render else [],
                        "physics_devices": list(s.spec.physics.capabilities.devices) if s.spec.physics else [],
                        "verified_with": dict(s.spec.verified_with)}
                  for name, s in backends().items() if s.enabled and s.spec.purpose == "simulator"}))
"""], cwd=directory, env=env, text=True, timeout=30)
    return json.loads(out)


def upstream_advisories(directory, cpu_python, env, specs):
    """Check outside the scheduler's interpreter, which need not have packaging."""
    verified = {name: row["verified_with"] for name, row in specs.items()}
    try:
        out = subprocess.check_output([cpu_python, "-c", """
import json, sys
sys.path.insert(0, sys.argv[1])
from upstream_releases import release_check_lines
print(json.dumps(release_check_lines(json.load(sys.stdin))))
""", ROOT / "scripts"], input=json.dumps(verified), cwd=directory, env=env, text=True,
                                      timeout=30, stderr=subprocess.PIPE)
        lines = json.loads(out)
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            raise ValueError("expected a JSON list of advisory messages")
        return lines
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return [f"Upstream release check unavailable ({short_reason(str(exc))})."]


def scrub_report(report):
    """Remove local identities from the public copy, including embedded diagnostics."""
    # Match paths at token boundaries, not in URLs, relative asset names or USD paths.
    start = r"(?<![\w./~>-])"
    end = r"(?=/|$|[\s'\",;:)\]])"
    # A pytest root may already be checkout-relative (build/private/tmp/pytest-of-…).
    pytest_root = re.compile(start + r"/?(?:[\w.~-]+/)*pytest-of-[\w.@-]+" + end)
    home = re.compile(start + rf"(?:{re.escape(str(Path.home()))}|/(?:home|Users)/[\w.@-]+|~)" + end)
    roots = {"/tmp": "<tmp>", "/var/tmp": "<tmp>", "/dev/shm": "<tmp>"}
    for name, label in (("TMPDIR", "<tmp>"), ("CONDA_PREFIX", "<env>"), ("VIRTUAL_ENV", "<env>"),
                        ("XDG_CACHE_HOME", "<cache>"), ("UNIENV_SIM_CACHE", "<cache>"), ("WARP_CACHE_PATH", "<cache>")):
        path = os.environ.get(name, "").rstrip("/")
        if path.startswith("/"):
            roots.setdefault(path, label)
    prefixes = "|".join(map(re.escape, sorted(roots, key=len, reverse=True)))
    local = re.compile(start + rf"(?:{prefixes})" + end)
    user = re.compile(rf"(?<![\w<]){re.escape(getpass.getuser())}(?![\w>])")

    def clean(value):
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if not isinstance(value, str):
            return value
        value = value.replace(str(ROOT) + "/", "")
        value = pytest_root.sub("<tmp>", value)
        value = home.sub("<home>", value)
        value = local.sub(lambda m: roots[m[0]], value)
        return user.sub("<user>", value)

    return clean(report)


def archived_report(report, backend, job):
    if report is None:
        report = {"schema_version": 1, "exit_code": 1, "counts": job.get("counts", {}), "backends": {},
                  "results": [], "drift": [], "collection_errors": [{"message": job.get("reason", "no report")}]}
    clean = dict(report, kind="conformance-suite", backend=backend, results=list(report["results"]))
    clean["nightly"] = {"backend": backend, "timestamp": job["timestamp"], "source_commit": job["source_commit"],
                        "status": job["status"], "tier": job["tier"], "drift": job["drift"]["status"],
                        "checks": job["checks"]}
    return clean


def markdown(summary):
    lines = [f"# UniEnv Sim verification — {summary['started']}", "",
             f"**{summary['status'].upper()}** · {summary['mode']} · `{summary['source_commit']}` · baseline `{summary['baseline']}`", "",
             "| Backend | Conformance | Pass / skip / fail | Drift | Support tier | Time (s) | GPU | GPU wait (s) |",
             "|---|---|---:|---|---|---:|---:|---:|"]
    runs = {**summary["backends"], **summary.get("range_top", {})}
    for backend, row in runs.items():
        c = row.get("counts", {})
        lines.append(f"| {backend} | [{row['status']}]({row['log']}) | {c.get('passed', 0)} / {c.get('skipped', 0)} / "
                     f"{c.get('failed', 0)} | {row['drift']['status']} | {row['tier']} | {row['seconds']:.1f} | {row.get('gpu', '—')} | {row['wait_seconds']:.1f} |")
    lines.extend(("", "## Asset parity and pairings", ""))
    for job in (*summary["assets"], *summary["pairings"]):
        gpu = f", GPU {job['gpu']}" if "gpu" in job else ""
        documented = job.get("documented_coverage", ())
        coverage = f" — {len(documented)} with documented coverage gaps" if documented else ""
        lines.append(f"- [{job['name']}]({job['log']}): **{job['status']}** ({job['seconds']:.1f} s{gpu}){coverage}")
    lines.extend(("", "## Drift regressions", ""))
    lines.extend(f"- `{r['metric']}`: {r['baseline']:.6g} → {r['current']:.6g} (gate {r['threshold']:.6g})"
                 for r in summary["regressions"])
    if not summary["regressions"]:
        lines.append("None.")
    pending = [(name, len(row["drift"]["unbaselined"])) for name, row in runs.items() if row["drift"]["unbaselined"]]
    if pending:
        lines.extend(("", "## Unbaselined drift", "", *(f"- {name}: {count} statistics measured but not gated" for name, count in pending)))
    if summary.get("deferred"):
        lines.extend(("", "## Deferred (no support reports published)", "", *(f"- {text}" for text in summary["deferred"])))
    if summary["failures"]:
        lines.extend(("", "## Other failures", "", *(f"- {text}" for text in summary["failures"])))
    lines.extend(("", "## Upstream releases (advisory)", ""))
    if summary["upstream_advisories"]:
        lines.extend(f"- {text}" for text in summary["upstream_advisories"])
    else:
        lines.append("No newer stable upstream releases found.")
    lines.append("")
    return "\n".join(lines)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/nightly")
    parser.add_argument("--reports-dir", type=Path, default=ROOT / "docs/backends/reports")
    parser.add_argument("--baseline", type=Path, default=ROOT / "baselines/drift.json")
    parser.add_argument("--uni-env-source", type=Path,
                        help="compatible UniEnv source checkout, if present (otherwise use installed UniEnv)")
    parser.add_argument("--config", type=Path, default=config_path(), help="TOML file with a [python] executable map")
    parser.add_argument("--python", action="append", default=[], metavar="BACKEND=/ABS/PYTHON",
                        help="override a simulator interpreter (repeatable)")
    parser.add_argument("--backend", action="append", choices=BACKENDS, help="run only these backends; no publication")
    parser.add_argument("--pair", action="append", metavar="PHYSICS=RENDERER.VARIANT",
                        help="additional in-use pairing to validate (repeatable)")
    parser.add_argument("--asset-package", action="append", type=Path, default=[], help="extra hosted manifest or tree")
    parser.add_argument("--corpus-source", action="append", type=Path, default=[], help="extra local corpus source")
    parser.add_argument("--dry-run", action="store_true", help="run selected smoke tests, gather timings, never publish")
    parser.add_argument("--range-top", action="store_true",
                        help="also run conformance and drift at the upper endpoints in version_matrix.toml")
    parser.add_argument("--plan", action="store_true", help="show resolved interpreters and pairings; start no simulators")
    parser.add_argument("--no-publish", action="store_true", help="keep reports in the dated output directory only")
    parser.add_argument("--preferred-gpu", type=int, default=0, help="preferred NVIDIA physical device index")
    parser.add_argument("--fallback-gpu", action="append", type=int, help="additional physical device indexes, default: 1")
    parser.add_argument("--no-gpu-fallback", action="store_true",
                        help="only use the preferred GPU for jobs that are not pinned to GPU 0")
    parser.add_argument("--gpu-wait", type=float, default=60., help="maximum admission wait per job (seconds)")
    parser.add_argument("--gpu-poll", type=float, default=5., help="admission poll interval (seconds)")
    parser.add_argument("--max-gpu-utilization", type=int, default=50, help="maximum admitted utilization percent")
    parser.add_argument("--job-timeout", type=float, default=2400., help="per-command cap (seconds)")
    parser.add_argument("--lock", type=Path, default=cache_dir() / "nightly-gpu0.lock")
    args = parser.parse_args(argv)
    fallbacks = () if args.no_gpu_fallback else args.fallback_gpu if args.fallback_gpu is not None else (1,)
    args.fallback_gpu = tuple(i for i in dict.fromkeys(fallbacks) if i != args.preferred_gpu)
    if not (0 < args.gpu_wait < math.inf and 0 < args.gpu_poll < math.inf and 0 <= args.max_gpu_utilization <= 100
            and 0 < args.job_timeout < math.inf and min(args.preferred_gpu, *args.fallback_gpu, 0) >= 0):
        parser.error("invalid GPU admission/job timeout configuration")
    try:
        sources, source_checkout = read_config(args.config)
        if args.uni_env_source is None and source_checkout is not None:
            args.uni_env_source = Path(source_checkout).expanduser()
        if args.uni_env_source is not None and not (args.uni_env_source / "unienv_interface").is_dir():
            raise ValueError(f"Not a UniEnv source checkout: {args.uni_env_source}")
        for spec in args.python:
            backend, sep, value = spec.partition("=")
            if not sep or not value:
                raise ValueError(f"invalid --python {spec!r}; expected BACKEND=/ABS/PYTHON")
            sources[backend] = value
        if unknown := sources.keys() - set(BACKENDS) - EXPERIMENTAL_ROUTES:
            raise ValueError(f"Unknown backends in interpreter map: {', '.join(sorted(unknown))}")
        required = set(args.backend or BACKENDS) | {"mujoco"}
        unconfigured = required - sources.keys()
        if missing := unconfigured - OPTIONAL_INTERPRETERS:
            raise ValueError(f"Missing Python interpreters for {', '.join(sorted(missing))}; "
                             f"set [python] in {args.config} or pass --python BACKEND=/ABS/PYTHON")
        args.interpreters = {name: python_path(sources[name]) for name in BACKENDS if name in required and name in sources}
        args.interpreters.update({route: python_path(sources[route]) for route in EXPERIMENTAL_ROUTES
                                  if route in sources and route.partition(".")[0] in required})
        args.unconfigured = {name: f"no [python].{name} interpreter configured; pass --python {name}=/ABS/PYTHON"
                             for name in sorted(unconfigured)}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    pairs = list(DEFAULT_PAIRS)
    pairs.extend(pair for pair in EXPERIMENTAL_PAIRS if pair[1] in args.interpreters)
    for spec in args.pair or ():
        physics, sep, renderer = spec.partition("=")
        match = re.fullmatch(r"([a-z][a-z0-9-]*)\.([a-z][a-z0-9_-]*)", renderer)
        if not sep or physics not in BACKENDS or not match or match[1] not in BACKENDS or physics == match[1]:
            parser.error(f"invalid --pair {spec!r}")
        if renderer in EXPERIMENTAL_ROUTES and renderer not in args.interpreters:
            parser.error(f"experimental renderer requires --python {renderer}=/ABS/PYTHON")
        pairs.append((physics, renderer))
    args.pairs = tuple(dict.fromkeys(pairs))
    args.range_profiles = {}
    if args.range_top:
        profiles = backend_overlay.wheel_sets()
        args.range_profiles = {name: profiles[name] for name in args.backend or BACKENDS if name in profiles}
        if not args.range_profiles:
            parser.error("no selected backend has a range-top wheel set")
    return args


def job_environment(directory, args):
    paths = source_overlay(directory / "checkout-metadata")
    if args.uni_env_source is not None:
        paths.append(args.uni_env_source.absolute())
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               PYTHONNOUSERSITE="1", CUDA_VISIBLE_DEVICES="", CUDA_DEVICE_ORDER="PCI_BUS_ID",
               XLA_PYTHON_CLIENT_PREALLOCATE="false", OPENBLAS_NUM_THREADS="1", PXR_WORK_THREAD_LIMIT="2",
               PYOPENGL_PLATFORM="egl", MUJOCO_GL="egl", MUJOCO_EGL_DEVICE_ID="0",
               UNIENV_BLENDER_THREADS="2",
               WARP_CACHE_PATH=os.environ.get("WARP_CACHE_PATH", str(cache_dir() / "nightly-warp")))
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("UNIENV_SIM_DISABLE", None)
    return env


def make_hosted_fixture(directory):
    fixture = directory / "hosted-fixture"
    fixture.mkdir()
    source = ROOT / "packages/unienv-sim/src/unienv_sim/conformance/fixtures/box.urdf"
    shutil.copyfile(source, fixture / "box.urdf")
    write_json(fixture / "manifest.json", {"version": 1, "canonical": "*", "licenses": {"*": "Apache-2.0"},
        "sources": {"*": "box.urdf", "mujoco:physics": {"options": [
            {"name": "checked", "priority": 10, "file": "box.urdf"},
            {"name": "fallback", "priority": 0, "file": "box.urdf"}]}}})
    return fixture


def run_assets(directory, python, env, args, selected, specs):
    packages = [make_hosted_fixture(directory)]
    if any((ROOT / "assets").rglob("manifest.json")):
        packages.append(ROOT / "assets")
    packages.extend(p.absolute() for p in args.asset_package)
    jobs = []
    for i, package in enumerate(packages):
        name = f"asset-parity-{i}"
        output = directory / (name + ".json")
        job = execute(name, [python, "-m", "unienv_sim", "assets", "parity", package, "--out", output,
                             "--workers", "1"], directory, env, args)
        job.update(report=output.name)
        jobs.append(job)
    # Check export/re-import of an offline subset and load the generated
    # MJCF and USD with their native readers in the CPU interpreter.
    name = "asset-corpus"
    output = directory / (name + ".json")
    command = [python, "-m", "unienv_sim.assets.corpus", "--out", output, "--workers", "1", "--through", "load",
               "--backend", "mujoco", "--backend", "usd", "--combined-only", "--source", f"bundled={CORPUS_FIXTURE}"]
    for filename in CORPUS_SUBSET:
        command.extend(("--pattern", f"bundled={filename}"))
    for i, path in enumerate(args.corpus_source):
        command.extend(("--source", f"extra{i}={path.absolute()}"))
    job = execute(name, command, directory, env, args)
    job.update(report=output.name)
    jobs.append(job)
    for job in jobs:
        if job["status"] != "passed":
            continue
        try:
            rows = load_json(directory / job["report"])["outcomes"]
            if not rows or any(row["failed"] for row in rows):
                raise ValueError(f"{sum(bool(r['failed']) for r in rows)} failed of {len(rows)} assets")
            job["assets"] = len(rows)
        except (KeyError, OSError, ValueError, TypeError) as exc:
            job.update(status="failed", reason=str(exc))
    for backend in selected:
        if specs[backend]["physics"]:
            jobs.append(loaded_asset_job(directory, env, args, backend, specs[backend], packages))
    return jobs


def documented_coverage(rows, backend):
    candidates = [row for row in rows if row["status"] in {"incomplete", "passed_with_documented_gaps"}]
    if not candidates:
        return []
    ledger = _coverage_ledger.entries(backend, root=ROOT)
    documented = []
    for row in candidates:
        gaps = [item for item in row.get("items", ()) if item["status"] not in {"skipped", "approximated"}]
        matched = {_coverage_ledger.observation_key(item, backend, ledger, legacy=True) for item in gaps}
        if matched and None not in matched:
            documented.append({"source": row["source"], "ledger_keys": sorted(matched)})
    return documented


def unconfigured_job(directory, label, args, *backends):
    reasons = [args.unconfigured[name] for name in dict.fromkeys(backends) if name in args.unconfigured]
    if not reasons:
        return None
    reason = "; ".join(reasons)
    log = directory / f"{label}.log"
    log.write_text(f"[nightly] {label}: deferred: {reason}\n", encoding="utf-8")
    return {"name": label, "status": "deferred", "reason": reason, "seconds": 0., "wait_seconds": 0.,
            "log": log.name, "command": []}


def loaded_asset_job(directory, env, args, backend, spec, packages):
    """Run one native audit per physics backend with its own admission and report."""
    label = f"asset-loaded-{backend}"
    path = directory / f"{label}.json"
    if job := unconfigured_job(directory, label, args, backend):
        return {**job, "report": path.name, "backend": backend}
    python = args.interpreters[backend]
    command = [python, "-m", "unienv_sim", "assets", "parity", *packages,
               "--backends", backend, "--out", path, "--timeout", "300"]
    # Exact fixture inputs keep unrelated files (including geometry under a
    # corpus root) out of the default gate; explicit extra roots are opt-in.
    for source in (*(CORPUS_FIXTURE / filename for filename in CORPUS_SUBSET), *args.corpus_source):
        command.extend(("--source", source.absolute()))
    gpu = "cuda" in spec["physics_devices"]
    command.extend(("--device", "cuda:0" if gpu else "cpu"))
    runtime_env = {**env, "JAX_PLATFORMS": "cuda"} if backend == "mjx" and gpu else env
    job = execute(label, command, directory, runtime_env, args, gpu=need(backend) if gpu else None)
    job.update(report=path.name, backend=backend)
    if job["status"] == "deferred" or (job["status"] == "failed" and not path.is_file()):
        return job
    try:
        data = load_json(path)
        rows = data["reports"]
        sources = {Path(row["source"]).resolve() for row in rows}
        expected = {(CORPUS_FIXTURE / filename).resolve() for filename in CORPUS_SUBSET}
        # Require the bundled fixture and the hosted control manifest to appear,
        # not merely a successful exit or a seemingly green empty report.
        expected.add((packages[0] / "manifest.json").resolve())
        counts = Counter(row["status"] for row in rows)
        if (data["schema"] != 1 or not expected <= sources or len(rows) != len(sources)
                or any(row["backend"] != backend for row in rows)
                or counts.keys() - {"passed", "passed_with_approximation", "passed_with_documented_gaps", "failed", "incomplete", "excluded"}
                or counts["failed"] != data["failed"] or counts["incomplete"] != data["incomplete"]
                or counts["excluded"] != data.get("excluded", 0)):
            raise ValueError("missing or inconsistent loaded asset parity evidence")
        job.update(assets=len(rows), counts=dict(counts), failure_causes=data.get("failure_causes", {}),
                   exclusion_causes=data.get("exclusion_causes", {}), approximation_causes=data.get("approximation_causes", {}),
                   incomplete_causes=data.get("incomplete_causes", {}),
                   documented_unavailable=data.get("documented_unavailable", {}))
        if counts["failed"] or counts["excluded"]:
            job.update(status="failed", reason=f"loaded parity: {counts['failed']} failed, {counts['incomplete']} incomplete, "
                       f"{counts['excluded']} excluded of {len(rows)} assets")
            return job
        if job["status"] != "passed" or job.get("returncode") != 0:
            raise ValueError(job.get("reason") or "loaded parity did not exit normally")
        documented = documented_coverage(rows, backend)
        if documented:
            job["documented_coverage"] = documented
        covered_sources = {record["source"] for record in documented}
        missing = sum(row["status"] in {"incomplete", "passed_with_documented_gaps"}
                      and row["source"] not in covered_sources for row in rows)
        if missing:
            job.update(status="failed", reason=f"loaded parity: {missing} incomplete or unverified coverage of {len(rows)} assets")
    except (ImportError, KeyError, OSError, TypeError, ValueError) as exc:
        job.update(status="failed", reason=str(exc))
    return job


def run_suites(directory, args, env, selected, specs, cpu_python, source, config, baseline, *, top=False):
    # Blender's conformance driver uses the CPU interpreter and starts the 3.13
    # renderer via RPC. Both parent and host see the same checkout overlay.
    suites, raw = {}, {}
    interpreters = args.interpreters
    # Pytest's default FD capture hides native stderr (and faulthandler) if
    # a simulator aborts before the test can return its captured output.
    drift_candidates = {name for name, spec in specs.items() if spec["physics"] and (top or name != DRIFT_ANCHOR)}
    for name in selected:
        label = f"range-top-{name}" if top else name
        report = directory / f"{label}.json"
        job = unconfigured_job(directory, label, args, name)
        anchor = cpu_python
        if job is None:
            python = cpu_python if name == "blender" else interpreters[name]
            if top:
                try:
                    python, anchor = backend_overlay.prepare(args.range_profiles[name], directory / "overlays",
                                                             python, cpu_python, env=env)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    reason = f"range-top setup: {exc}"
                    log = directory / f"{label}.log"
                    log.write_text(reason + "\n", encoding="utf-8")
                    job = {"name": label, "status": "failed", "reason": reason, "log": log.name,
                           "seconds": 0., "wait_seconds": 0., "command": []}
        if job is None:
            command = [python, "-m", "pytest", "-p", "unienv_sim_conformance", "--pyargs",
                       "unienv_sim.conformance", "--backend", name, "--report", report, "-v", "--capture=no",
                       "-p", "no:cacheprovider"]
            if name in drift_candidates:
                command += ["--drift-anchor", DRIFT_ANCHOR, "--anchor-subprocess", "--anchor-python", anchor]
                if name == DRIFT_ANCHOR:
                    command.append("--drift-same-backend")
            if args.dry_run:
                command += ["-k", SMOKE_TESTS]
            runtime_env = {**env, "JAX_PLATFORMS": "cuda"} if name == "mjx" else env
            job = execute(label, command, directory, runtime_env, args, gpu=SUITE_NEEDS[name])
        job.update(timestamp=now(), source_commit=source, report=report.name)
        raw[name] = None if job["status"] == "deferred" else conformance_report(name, report, job, require_gpu=name != "mujoco")
        drift = {"status": "not_applicable", "regressions": [], "unbaselined": []}
        if job["status"] == "deferred":
            job["skips"] = []
            drift["status"] = "deferred" if name in drift_candidates else "not_applicable"
        elif name in drift_candidates:
            try:
                drift = check_drift(name, (raw[name] or {}).get("drift", []), baseline, config["floors"])
            except (KeyError, TypeError, ValueError) as exc:
                drift.update(status="failed", reason=str(exc))
        job["drift"] = drift
        suites[label] = job
    return suites, raw


def run_hosting(directory, cpu_python, env, args):
    """Gate full tiers on the core tests that start real simulator hosts."""
    job = execute("core-hosting", [cpu_python, "-m", "pytest", "-q", "-o", "addopts=", "-m", "hosting",
                                   ROOT / "packages/unienv-sim/tests", "-p", "no:cacheprovider"],
                  directory, env, args)
    # Pytest exits 5 for an empty selection until the core marker lands.
    if job.get("returncode") == 5:
        return []
    return [job]


def run_pairings(directory, args, env, selected, specs):
    pairings = []
    interpreters = args.interpreters
    for physics, renderer in args.pairs:
        backend, _, variant = renderer.partition(".")
        if physics not in selected or backend not in selected:
            continue
        if not specs[physics]["physics"] or variant not in specs[backend]["renderers"]:
            raise ValueError(f"Invalid physics/render pairing {physics}+{renderer}")
        label = f"pair-{physics}+{renderer}"
        path = directory / f"{label}.json"
        experimental = renderer in EXPERIMENTAL_ROUTES
        runtime = renderer if experimental else backend
        job = unconfigured_job(directory, label, args, physics, runtime)
        if job is None:
            job = execute(label, [interpreters[physics], ROOT / "scripts/nightly_pairing.py", physics, renderer,
                                  "--renderer-python", interpreters[runtime], "--report", path], directory,
                          {**env, "JAX_PLATFORMS": "cuda"} if physics == "mjx" else env, args, gpu=need(physics, backend))
        job.update(physics=physics, renderer=renderer, report=path.name)
        if experimental:
            job["tier"] = "experimental"
        if job["status"] == "passed":
            try:
                evidence = load_json(path)
                if evidence["status"] != "passed" or evidence["physics"] != physics or evidence["renderer"] != renderer:
                    raise ValueError("missing passing evidence for this pairing")
                deformable = evidence["deformable"]
                job["deformable"] = deformable["status"]
                if "reason" in deformable:
                    job["deformable_reason"] = deformable["reason"]
            except (KeyError, OSError, TypeError, ValueError) as exc:
                job.update(status="failed", reason=str(exc))
        pairings.append(job)
    return pairings


def classify_all(suites, assets, pairings, *, full):
    failures, regressions, deferred = [], [], []
    for name, job in suites.items():
        relationships = [p for p in pairings if p["physics"] == name or p["renderer"].partition(".")[0] == name]
        checks = [*(job for job in assets if job.get("backend", name) == name), *relationships]
        job["checks"] = {p["name"]: p["status"] for p in checks}
        blocked = job["status"] == "deferred" or any(p["status"] == "deferred" for p in checks)
        actual_failure = job["status"] == "failed" or job["drift"]["status"] in {"regressed", "failed"} or any(
            p["status"] == "failed" for p in checks)
        if not full:
            job["tier"] = "not evaluated (partial run)"
        elif blocked and not actual_failure:
            job["tier"] = "not evaluated (deferred)"
        else:
            job["tier"] = classify(job, job["drift"], checks)
        if job["status"] == "deferred":
            deferred.append(f"{name}: {job['reason']}")
        elif job["status"] != "passed":
            failures.append(f"{name}: {job.get('reason', job['status'])}")
        if job["drift"]["status"] == "failed":
            failures.append(f"{name} drift: {job['drift']['reason']}")
        regressions.extend(job["drift"]["regressions"])
    for job in (*assets, *pairings):
        if job["status"] == "deferred":
            deferred.append(f"{job['name']}: {job['reason']}")
        elif job["status"] != "passed":
            failures.append(f"{job['name']}: {job.get('reason', job['status'])}")
    return failures, regressions, deferred


def write_summary(directory, args, started, source, config, suites, assets, pairings,
                  failures, regressions, deferred, advisories, *, full, top_suites):
    summary = {"schema_version": 1, "started": started, "finished": now(), "source_commit": source,
               "status": "failed" if failures or regressions else "deferred" if deferred else "passed", "mode": "full" if full else "dry run" if args.dry_run else "partial",
               "baseline": config["reference"], "backends": suites, "assets": assets, "pairings": pairings,
               "regressions": regressions, "failures": failures, "deferred": deferred,
               "upstream_advisories": advisories}
    if top_suites:
        summary["range_top"] = top_suites
    write_json(directory / "summary.json", summary)
    (directory / "summary.md").write_text(markdown(summary), encoding="utf-8")
    labels = [short_reason(r["metric"]) for r in regressions]
    problems = [short_reason(row.splitlines()[0]) for row in failures]
    waiting = ", ".join(job["name"] for job in (*suites.values(), *top_suites.values(), *pairings) if job["status"] == "deferred")
    print(f"{summary['status'].upper()} nightly ({summary['mode']}): {len(suites)} backends, "
          f"{len(pairings)} pairings; regressions: {', '.join(labels) or 'none'}; failures: {'; '.join(problems) or 'none'}; "
          f"deferred: {waiting or 'none'}; {directory / 'summary.md'}")
    return summary


def publish(reports_dir, suites, raw, pairings, started):
    reports_dir.mkdir(parents=True, exist_ok=True)
    for name, job in suites.items():
        path = reports_dir / f"{name}.json"
        previous = load_json(path) if path.exists() else {}
        report = archived_report(raw[name], name, job)
        current_ids = {row["id"] for row in report["results"]}
        # Older reports mixed package probes into the kit. Keep their evidence,
        # but results and counts must describe only this run's collected tests.
        archive = previous.get("package_results", previous.get("results", ()))
        carried = [row for row in archive
                   if row["id"].startswith("tests/") and row["id"] not in current_ids]
        if carried:
            for row in carried:
                row.setdefault("environment", previous.get("environment", {}))
                revision = previous.get("source_commit") or previous.get("source_revision")
                if revision:
                    row.setdefault("source_commit", revision)
            report["package_results"] = carried
        probes = {**previous.get("supplemental_probes", {}), **report.get("supplemental_probes", {})}
        if probes:
            report["supplemental_probes"] = probes
        # Scrub only after merging carried tests and probes; keep the private run intact.
        write_json(path, scrub_report(report))

    path = reports_dir / "nightly-pairings.json"
    previous = load_json(path) if path.exists() else {}
    rows = {(row["physics"], row["renderer"]): row for row in previous.get("pairs", ())}
    for row in rows.values():
        if "timestamp" in previous:
            row.setdefault("timestamp", previous["timestamp"])
    for pair in pairings:
        rows[pair["physics"], pair["renderer"]] = {
            k: pair[k] for k in ("physics", "renderer", "status", "deformable", "deformable_reason") if k in pair}
    report = {**previous, "schema_version": 1, "kind": "nightly-pairings", "timestamp": started,
              "pairs": list(rows.values())}
    write_json(path, scrub_report(report))


def run(args, directory):
    started = now()
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=10).strip()
    config, baseline = read_baseline(args.baseline)
    env = job_environment(directory, args)
    interpreters = args.interpreters
    cpu_python = interpreters["mujoco"]
    selected = tuple(dict.fromkeys(args.backend or BACKENDS))
    full = not args.backend and not args.dry_run
    specs = full_specs(directory, cpu_python, env)
    if full and (difference := specs.keys() ^ set(selected)):
        raise ValueError(f"nightly plan and discovered simulator specs differ: {sorted(difference)}")
    if "blender" in selected:
        (directory / "unienv_sim.toml").write_text(
            f"[hosting.blender]\ninterpreter = {json.dumps(str(interpreters['blender']))}\n"
            "startup_timeout = 300\ncall_timeout = 300\n", encoding="utf-8")
    suites, raw = run_suites(directory, args, env, selected, specs, cpu_python, source, config, baseline)
    assets = run_assets(directory, cpu_python, env, args, selected, specs)
    if full:
        assets.extend(run_hosting(directory, cpu_python, env, args))
    pairings = run_pairings(directory, args, env, selected, specs)
    failures, regressions, deferred = classify_all(suites, assets, pairings, full=full)
    top_suites = {}
    if args.range_profiles:
        # Same admission and gates. Never replace a floor support report with an overlay run.
        top_suites, _ = run_suites(directory, args, env, args.range_profiles, specs, cpu_python,
                                   source, config, baseline, top=True)
        errors, drift, waits = classify_all(top_suites, [], [], full=False)
        failures.extend(errors)
        regressions.extend(drift)
        deferred.extend(waits)
    advisories = upstream_advisories(directory, cpu_python, env, specs)
    summary = write_summary(directory, args, started, source, config, suites, assets, pairings,
                            failures, regressions, deferred, advisories, full=full, top_suites=top_suites)
    if full and not args.no_publish and not deferred:
        publish(args.reports_dir, suites, raw, pairings, started)
    return int(summary["status"] == "failed")


def short_reason(text):
    return " ".join(text.split())[:240]


def main(argv=None):
    args = parse_args(argv)
    if args.plan:
        print(json.dumps({"interpreters": {k: str(v) for k, v in args.interpreters.items()},
                          "backends": args.backend or list(BACKENDS), "pairings": args.pairs,
                          "range_top": list(args.range_profiles),
                          "experimental_pairings": EXPERIMENTAL_PAIRS, "unconfigured": args.unconfigured,
                          "gpu": {"preferred": args.preferred_gpu, "fallback": args.fallback_gpu,
                                  "max_utilization": args.max_gpu_utilization, "wait_s": args.gpu_wait,
                                  "needs_mib": {k: v.free_mib for k, v in NEEDS.items()},
                                  "pinned_to_gpu0": [k for k, v in SUITE_NEEDS.items() if v.primary_only],
                                  "pairing_roles_pinned_to_gpu0": [k for k, v in NEEDS.items() if v.primary_only]}}, indent=2))
        return 0
    directory = None
    try:
        with exclusive_run(args.lock):
            stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%S.%fZ")
            directory = (args.output_dir / stamp).absolute()
            directory.mkdir(parents=True)
            return run(args, directory)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        detail = short_reason(str(exc) or type(exc).__name__)
        if directory is not None:
            write_json(directory / "summary.json", {"schema_version": 1, "status": "failed", "time": now(), "reason": detail})
            (directory / "summary.md").write_text(f"# UniEnv Sim verification\n\n**FAILED:** {detail}\n", encoding="utf-8")
        print(f"FAILED nightly: {detail}; regressions: not evaluated")
        return 1


if __name__ == "__main__":
    sys.exit(main())
