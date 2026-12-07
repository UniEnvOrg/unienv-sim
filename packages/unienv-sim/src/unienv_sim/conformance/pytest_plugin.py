"""Options and machine-readable report for the installed pytest conformance kit."""

import json
import platform
from collections import Counter
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def pytest_addoption(parser):
    group = parser.getgroup("unienv-sim conformance")
    group.addoption("--backend", action="append", default=None, help="installed backend(s) to check; repeat or separate by commas")
    group.addoption("--reference-backend", default=None, help="add a report-only drift comparison against this backend")
    group.addoption("--report", default=None, help="write the JSON conformance report here")


def requested_backends(config):
    return tuple(dict.fromkeys(b.strip() for group in config.getoption("--backend") or ["reference"]
                               for b in group.split(",") if b.strip()))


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
        props = dict(report.user_properties)
        row.update({key: props[key] for key in ("backend", "drift", "assets", "controller") if key in props})


def pytest_configure(config):
    if config.getoption("--report"):
        config.pluginmanager.register(_Results(), "unienv_sim_report_results")


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    path = config.getoption("--report")
    if not path:
        return
    from unienv_sim.plugins import backends as list_backends

    recorder = config.pluginmanager.get_plugin("unienv_sim_report_results")
    rows = list(recorder.results.values())
    installed = list_backends()
    backends = {}
    for name in (*requested_backends(config), config.getoption("--reference-backend")):
        if name in installed:
            status = installed[name]
            backends[name] = {"distribution": status.distribution, "version": _version(status.distribution),
                              "enabled": status.enabled, "spec": asdict(status.spec),
                              "counts": dict(Counter(r["outcome"] for r in rows if r.get("backend") == name))}
    report = {"schema_version": 1, "core_version": _version("unienv-sim"), "exit_code": int(exitstatus),
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "numpy": _version("numpy"), "unienv": _version("unienv"), "mujoco": _version("mujoco")},
              "backends": backends, "counts": dict(Counter(r["outcome"] for r in rows)),
              "results": rows, "drift": [pair for r in rows for pair in r.get("drift", ())],
              "collection_errors": recorder.collection_errors}
    Path(path).write_text(json.dumps(report, indent=2, default=_json_default, allow_nan=False) + "\n", encoding="utf-8")
