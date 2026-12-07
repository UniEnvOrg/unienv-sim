import importlib.util
import io
import json
from pathlib import Path
import subprocess

from packaging.version import Version


spec = importlib.util.spec_from_file_location("upstream_releases", Path(__file__).resolve().parents[1] / "upstream_releases.py")
releases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(releases)


def test_stable_non_yanked_pypi_versions_and_deduplicated_sources(monkeypatch):
    requests = []

    def open_url(req, *, timeout):
        assert timeout == 2
        requests.append(req.full_url)
        return io.StringIO(json.dumps({"releases": {"2.9": [{}], "2.10": [{}], "3.0rc1": [{}],
                                                      "9": [{"yanked": True}], "20": []}}))

    monkeypatch.setattr(releases, "urlopen", open_url)
    lines = releases.release_check_lines({"a": {"My_Package": "2.9"}, "b": {"my-package": "2.10.0"}}, timeout=2)
    assert requests == ["https://pypi.org/pypi/my-package/json"]
    assert lines == ["a: My_Package 2.9 → 2.10; new release → rescan docs/backends/upstream/a.yaml"]


def test_git_tag_source_uses_only_versioned_stable_tags(monkeypatch):
    def ls_remote(cmd, **kw):
        assert cmd[-2:] == ["https://example.test/sim.git", "v*"]
        assert kw["timeout"] == 6
        assert kw["stderr"] == subprocess.PIPE
        return "a\trefs/tags/v1.0\nb\trefs/tags/v1.2\nc\trefs/tags/v2.0rc1\nd\trefs/tags/not-a-version\n"

    monkeypatch.setattr(releases.subprocess, "check_output", ls_remote)
    monkeypatch.setattr(releases, "urlopen", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("queried PyPI for Git source")))
    assert releases.release_check_lines({"demo": {"sim": "1"}}, git_sources={"sim": ("https://example.test/sim.git", "v*")}) == [
        "demo: sim 1 → 1.2; new release → rescan docs/backends/upstream/demo.yaml"]


def test_lookup_failure_is_advisory_and_preserves_other_updates(monkeypatch):
    def lookup(package, timeout):
        if package == "offline":
            raise TimeoutError("request took too long")
        return Version("2")

    monkeypatch.setattr(releases, "_latest_pypi", lookup)
    assert releases.release_check_lines({"demo": {"offline": "1", "online": "1"}}) == [
        "offline: upstream release check unavailable (TimeoutError: request took too long)",
        "demo: online 1 → 2; new release → rescan docs/backends/upstream/demo.yaml",
    ]
    assert releases.release_check_lines({}) == []
