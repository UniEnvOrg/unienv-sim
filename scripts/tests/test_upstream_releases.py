import importlib.util
import io
import json
from pathlib import Path
import subprocess

from packaging.version import Version


spec = importlib.util.spec_from_file_location("upstream_releases", Path(__file__).resolve().parents[1] / "upstream_releases.py")
releases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(releases)


def test_stable_non_yanked_pypi_versions_and_deduplicated_sources(monkeypatch, tmp_path):
    requests = []

    def open_url(req, *, timeout):
        assert timeout == 2
        requests.append(req.full_url)
        return io.StringIO(json.dumps({"releases": {"2.9": [{}], "2.10": [{}], "3.0rc1": [{}],
                                                      "9": [{"yanked": True}], "20": []}}))

    monkeypatch.setattr(releases, "urlopen", open_url)
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    sharp_bits = tmp_path / "sharp-bits"
    sharp_bits.mkdir()
    (upstream / "a.yaml").write_text("- feature: cap\n  reason: >-\n    The cap is imposed by My_Package.\n")
    (upstream / "b.yaml").write_text("- feature: cap\n  reason: Missing support in another-my-package.\n"
                                     "  checked_with: {my-package: '2.9'}\n")
    (sharp_bits / "c.yaml").write_text("- route: render\n  evidence: Probe of my-package.\n")
    versions = {"a": {"My_Package": "2.9"}, "b": {"my-package": "2.9"},
                "c": {"my-package": "2.9"}, "d": {"my-package": "2.10.0"}}
    lines = releases.release_check_lines(versions, timeout=2, docs=tmp_path)
    assert requests == ["https://pypi.org/pypi/my-package/json"]
    assert lines == ["a: My_Package 2.9 → 2.10; new release → rescan docs/backends/upstream/a.yaml",
                     "b: my-package 2.9 → 2.10",
                     "c: my-package 2.9 → 2.10; new release → rescan docs/backends/upstream/c.yaml"]


def test_git_tag_source_uses_only_versioned_stable_tags(monkeypatch):
    def ls_remote(cmd, **kw):
        assert cmd[-2:] == ["https://example.test/sim.git", "v*"]
        assert kw["timeout"] == 6
        assert kw["stderr"] == subprocess.PIPE
        return "a\trefs/tags/v1.0\nb\trefs/tags/v1.2\nc\trefs/tags/v2.0rc1\nd\trefs/tags/not-a-version\n"

    monkeypatch.setattr(releases.subprocess, "check_output", ls_remote)
    monkeypatch.setattr(releases, "urlopen", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("queried PyPI for Git source")))
    assert releases.release_check_lines({"demo": {"mujoco": "1"}}, git_sources={"mujoco": ("https://example.test/sim.git", "v*")}) == [
        "demo: mujoco 1 → 1.2; new release → rescan docs/backends/upstream/demo.yaml"]


def test_lookup_failure_is_advisory_and_preserves_other_updates(monkeypatch):
    def lookup(package, timeout):
        if package == "offline":
            raise TimeoutError("request took too long")
        return Version("2")

    monkeypatch.setattr(releases, "_latest_pypi", lookup)
    assert releases.release_check_lines({"demo": {"offline": "1", "online": "1"}}) == [
        "offline: upstream release check unavailable (TimeoutError: request took too long)",
        "demo: online 1 → 2",
    ]
    assert releases.release_check_lines({}) == []


def test_rescan_only_when_upstream_passes_the_range_top(monkeypatch):
    monkeypatch.setattr(releases, '_latest_pypi', lambda *_: Version('4.3'))
    accepted = ('>=4.3,<4.4', '>=4.1,<=4.3', '>=5', '!=4.3', '==4.3.*', '~=4.2')
    for specifier in accepted:
        assert not releases.release_check_lines({'demo': {'mujoco': specifier}})
    for specifier in ('>=4.1.0,<4.3', '==4.2.*', '~=4.2.0', '4.2.0'):
        assert releases.release_check_lines({'demo': {'mujoco': specifier}}) == [
            f'demo: mujoco {specifier} → 4.3; new release → rescan docs/backends/upstream/demo.yaml']
