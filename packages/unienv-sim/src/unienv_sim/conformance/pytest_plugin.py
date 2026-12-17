"""Options and machine-readable report for the installed pytest conformance kit."""

import json
import platform
import re
from collections import Counter, defaultdict
from dataclasses import asdict
from importlib.util import find_spec
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .drift_contract import DRIFT_ANCHOR


def pytest_addoption(parser):
    group = parser.getgroup("unienv-sim conformance")
    group.addoption("--backend", action="append", default=None, help="installed backend(s) to check; repeat or separate by commas")
    group.addoption("--drift-anchor", default=None,
                     help="simulator backend the others are compared against in the report-only drift test "
                          f"(default: {DRIFT_ANCHOR} when requested); testing backends are never compared")
    group.addoption("--drift-same-backend", action="store_true",
                    help="compare a second version of the anchor backend against --anchor-python")
    group.addoption("--graphics-path", action="append", default=None,
                     help="force a projection conformance probe for BACKEND.VARIANT/API/DEVICE (also unverified paths)")
    group.addoption("--anchor-subprocess", action="store_true",
                    help="host the drift anchor in a separate process using the current interpreter")
    group.addoption("--curobo", action="store_true", help="Run optional CUDA motion-planning conformance")
    group.addoption("--host-sensors", action="store_true", help="run analytic sensor cases with physics in a local RPC host")
    group.addoption("--anchor-python", default=None,
                    help="interpreter for --anchor-subprocess, if the anchor needs a different environment")
    group.addoption("--report", default=None, help="JSON report path (kit default: conformance-<backend(s)>.json in the invocation directory)")


def requested_backends(config):
    return tuple(dict.fromkeys(b.strip() for group in config.getoption("--backend") or ["reference"]
                               for b in group.split(",") if b.strip()))


def _excluded_variants(caps):
    return {variant: {"reason": "optional_dependency_unavailable", "dependency": module}
            for variant, module in caps.optional_renderer_dependencies.items() if find_spec(module) is None}


def probed_variants(caps):
    """Only omit declared optional imports. Explicit --graphics-path overrides this."""
    excluded = _excluded_variants(caps)
    return tuple(v for v in caps.renderers if v not in excluded)


def graphics_cases(metafunc):
    import pytest

    from unienv_sim.plugins import get_backend

    cases = []
    force = set(metafunc.config.getoption("--graphics-path") or ())
    for backend in requested_backends(metafunc.config):
        role = get_backend(backend).render
        if role is None:
            if not force:
                cases.append(pytest.param(backend, None, id=backend))
            continue
        caps = role.capabilities
        for variant in caps.renderers if force else probed_variants(caps):
            paths = caps.for_variant(variant).graphics
            for g in paths:
                for device in g.devices:
                    path = f"{backend}.{variant}/{g.api}/{device}"
                    if (path in force if force else device in g.verified):
                        cases.append(pytest.param(backend, (variant, g.api, device, path in force), id=path))
            if not force:
                if not paths:
                    cases.append(pytest.param(backend, (variant, None, None, False), id=f"{backend}.{variant}/undeclared"))
                elif not any(g.verified for g in paths):
                    cases.append(pytest.param(backend, None, id=f"{backend}.{variant}/unverified",
                                              marks=pytest.mark.skip(reason="no verified graphics path; use --graphics-path")))
    if force:
        unknown = force - {p.id for p in cases}
        if unknown:
            raise pytest.UsageError(f"Unknown --graphics-path: {sorted(unknown)} (check --backend and declarations)")
    metafunc.parametrize(("sim_backend", "graphics_path"), cases)

def _version(dist):
    try:
        return version(dist)
    except PackageNotFoundError:
        return None


def _json_default(value):
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(type(value).__name__)


class _Results:
    def __init__(self):
        self.results = {}
        self.collection_errors = []

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append({"id": report.nodeid, "message": report.longreprtext})

    def pytest_runtest_logreport(self, report):
        row = self.results.setdefault(report.nodeid, {"id": report.nodeid, "outcome": "not_run", "seconds": 0.})
        row["seconds"] += report.duration
        if report.failed or (report.skipped and row["outcome"] != "failed") or report.when == "call":
            row["outcome"] = report.outcome
            if report.longrepr:
                row["message"] = report.longreprtext
                if report.skipped and isinstance(report.longrepr, tuple):
                    row["skip_reason"] = report.longrepr[2].removeprefix("Skipped: ")
        props = defaultdict(list)
        for key, value in report.user_properties:
            props[key].append(value)
        for key, values in props.items():
            value = values[-1]
            if len(values) > 1:
                row.setdefault("repeated_properties", {})[key] = values
            namespace, _, qualified = key.partition(".")
            backend, _, field = qualified.partition(".")
            if namespace == "backend" and backend and field:
                row.setdefault("backend_extensions", {}).setdefault(backend, {})[field] = value
            elif key in {"id", "outcome", "seconds", "message", "skip_reason", "properties", "backend_extensions", "repeated_properties"}:
                row.setdefault("properties", {})[key] = value
            else:
                row[key] = value


def _register(config):
    if not config.pluginmanager.has_plugin("unienv_sim_report_results"):
        config.pluginmanager.register(_Results(), "unienv_sim_report_results")


def pytest_configure(config):
    if config.getoption("--report") or any("unienv_sim.conformance" in arg for arg in config.args):
        _register(config)


def pytest_collection_modifyitems(config, items):
    directory = Path(__file__).resolve().parent
    if any(item.path.resolve().is_relative_to(directory) for item in items):
        _register(config)


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    recorder = config.pluginmanager.get_plugin("unienv_sim_report_results")
    if recorder is None:
        return
    path = config.getoption("--report")
    if path is None:
        names = "-".join(re.sub(r"[^a-zA-Z0-9_.-]", "_", name) for name in requested_backends(config))
        path = f"conformance-{names}.json"
    path = config.invocation_params.dir / path
    from unienv_sim.plugins import backends as list_backends

    rows = list(recorder.results.values())
    discovery_error = None
    try:
        installed = list_backends()
    except Exception as exc:
        # If a plugin failed during collection, still preserve the collection
        # diagnostics instead of replacing pytest's result with a second error.
        installed = {}
        discovery_error = f"{type(exc).__name__}: {exc}"
    backends = {}
    for name in (*requested_backends(config), config.getoption("--drift-anchor")):
        if name in installed:
            status = installed[name]
            backends[name] = {"distribution": status.distribution, "version": _version(status.distribution),
                              "enabled": status.enabled, "spec": asdict(status.spec),
                              "counts": dict(Counter(r["outcome"] for r in rows if r.get("backend") == name))}
    runtime_dependencies = {dep for name in backends for dep in installed[name].spec.verified_with}
    report = {"schema_version": 1, "core_version": _version("unienv-sim"), "exit_code": int(exitstatus),
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "numpy": _version("numpy"), "unienv": _version("unienv"),
                              "dependencies": {dep: _version(dep) for dep in sorted(runtime_dependencies)}},
              "backends": backends, "counts": dict(Counter(r["outcome"] for r in rows)),
              "results": rows, "drift": [pair for r in rows for pair in r.get("drift", ())],
              "collection_errors": recorder.collection_errors, "discovery_error": discovery_error}
    from .parity_evidence import checkout_fingerprints

    distributions = tuple(entry["distribution"] for entry in backends.values() if entry["distribution"])
    checkout = next((parent for parent in Path(__file__).resolve().parents if (parent / "packages").is_dir()),
                    config.invocation_params.dir)
    report["verification"] = {
        "full_kit": (config.getoption("pyargs") and config.args == ["unienv_sim.conformance"]
                     and not config.getoption("keyword") and not config.getoption("markexpr")
                     and not config.getoption("--deselect") and not config.getoption("--ignore")
                     and not config.getoption("--ignore-glob") and not config.getoption("--lf", False)
                     and not config.getoption("--ff", False) and not config.getoption("--sw", False)
                     and not config.getoption("--graphics-path")),
        "backend_names": list(requested_backends(config)), "collected": session.testscollected,
        "fingerprints": checkout_fingerprints(checkout, distributions),
    }
    report["graphics_paths"] = [dict((row.get("render_devices") or [row["graphics_path"]])[0], outcome=row["outcome"],
                                     **({"skip_reason": row["skip_reason"]} if "skip_reason" in row else {}))
                                for row in rows if "graphics_path" in row]
    # Record actual projection attempts (including skipped/failed draws), not just
    # the advertised capabilities. Forced probes must never double as exclusions.
    for name in requested_backends(config):
        if name not in backends or not (role := installed[name].spec.render):
            continue
        probed = {path["renderer"].split(".", 1)[1] for path in report["graphics_paths"]
                  if path["renderer"].startswith(f"{name}.")}
        excluded = {} if config.getoption("--graphics-path") else _excluded_variants(role.capabilities)
        backends[name]["renderer_probes"] = {"probed": sorted(probed), "excluded": excluded}
    # A combined invocation reports ratios across backends too. Separate
    # invocations have a common analytic denominator for offline comparison.
    brightness = {variant: values for row in rows for variant, values in row.get("brightness", {}).items()}
    report["lighting_brightness_ratios"] = {
        f"{a}/{b}": {kind: va[kind]["pixel"] / vb[kind]["pixel"] for kind in sorted(va.keys() & vb.keys())
                     if vb[kind]["pixel"] > 0}
        for a, va in sorted(brightness.items()) for b, vb in sorted(brightness.items()) if a < b}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, default=_json_default, allow_nan=False) + "\n", encoding="utf-8")
    terminal = config.pluginmanager.get_plugin("terminalreporter")
    if terminal is not None:
        terminal.write_line(f"UniEnv Sim conformance report: {path}")
