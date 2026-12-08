import pytest
from hypothesis import given, strategies as st

from unienv_sim_assets.ref import Version, parse_ref


_segment = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789_", min_size=1, max_size=16)
_id = st.lists(_segment, min_size=2, max_size=5).map("/".join)
_repos = st.sampled_from(["unienv-sim-assets", "unienv-sim-assets-nc", "UniEnvOrg/assets.test-v2"])
_digest = st.binary(min_size=32, max_size=32).map(lambda value: "sha256:" + value.hex())


@given(_id, _repos, _digest, *(st.integers(0, 1000) for _ in range(3)))
def test_full_ref_round_trip(id, repo, digest, major, minor, patch):
    version = Version(major, minor, patch)
    text = f"hf://{repo}/{id}@={version}#{digest}"
    ref = parse_ref(text)
    assert (ref.repo, ref.id, ref.digest) == (repo, id, digest)
    assert str(ref) == text
    assert ref.matches(version)
    assert not ref.matches(Version(major, minor, patch + 1))


@given(_id, st.integers(0, 1000), st.integers(0, 1000), st.integers(0, 1000))
def test_prefix_and_caret(id, major, minor, patch):
    prefix = parse_ref(f"{id}@{major}.{minor}")
    caret = parse_ref(f"{id}@^{major}.{minor}")
    assert str(prefix) == f"{id}@{major}.{minor}"
    assert prefix.matches(Version(major, minor, patch))
    assert not prefix.matches(Version(major, minor + 1, patch))
    assert caret.matches(Version(major, minor + 1, patch)) is (major != 0)
    assert caret.matches(Version(major, minor, patch))
    assert not caret.matches(Version(major + 1, minor, patch))
    if minor:
        assert not caret.matches(Version(major, minor - 1, patch))


def test_documented_versions():
    id = "robots/parts/arms/fr3"
    release = Version.parse("1.2.3")
    assert parse_ref(id).matches(release)
    assert parse_ref(f"{id}@^1").matches(release)
    assert parse_ref(f"hf://unienv-sim-assets/{id}").matches(release)
    assert parse_ref(f"{id}@1.2.3").matches(release)
    local = parse_ref(f"local://{id}@^1.2")
    assert local.local and local.repo is None and local.matches(release)
    assert str(local) == f"local://{id}@^1.2"
    with pytest.raises(ValueError):
        parse_ref("local://../fr3@^1")
    prerelease = Version.parse("1.2.3-beta.11+build.009")
    assert str(prerelease) == "1.2.3-beta.11+build.009"
    assert Version.parse("1.2.3-beta.2").precedence < prerelease.precedence < release.precedence
    assert not parse_ref(f"{id}@1.2.3-beta.11").matches(prerelease)


@pytest.mark.parametrize("ref", ["", "fr3", "robots/../fr3", "robots/FR3", "robots/fr3@1", "robots/fr3@1.02",
                                 "robots/fr3@1.2.3-alpha.01", "robots/fr3@", "hf://unienv-sim-assets/robots/fr3#abc",
                                 "hf://../name/robots/fr3", "compose:sha256:" + "0" * 64])
def test_malformed_ref(ref):
    with pytest.raises(ValueError):
        parse_ref(ref)
