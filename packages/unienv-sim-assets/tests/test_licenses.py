from pathlib import Path

import pytest

from unienv_sim_assets.licenses import LicensePolicyError, file_license, license_tier, package_tier, read_denylist


@pytest.mark.parametrize("label, tier", [
    ("Apache-2.0", "public"), ("MIT", "public"), ("BSD-2-Clause", "public"), ("BSD-3-Clause", "public"),
    ("CC-BY-4.0", "public"), ("CC0-1.0", "public"), ("CC-BY-NC-4.0", "nc"), ("CC-BY-NC-SA-4.0", "nc"),
    ("LicenseRef-Tianji-Marvin", "nc"), ("LicenseRef-Wuji-Legacy", "local"), ("unknown", "local"),
])
def test_license_tier(label, tier):
    assert license_tier(label) == tier


def test_package_tier_is_most_restrictive():
    assert package_tier(["MIT", "CC0-1.0"]) == "public"
    assert package_tier(["MIT", "LicenseRef-Tianji-Marvin"]) == "nc"
    assert package_tier(["MIT", "unknown", "CC-BY-NC-4.0"]) == "local"
    assert package_tier([]) == "local"


def test_first_file_rule_wins():
    rules = {"assets/*.obj": "MIT", "assets/**": "CC-BY-NC-4.0", "**": "BSD-2-Clause"}
    assert file_license("assets/mesh.obj", rules) == "MIT"
    assert file_license("assets/robot/mesh.obj", rules) == "CC-BY-NC-4.0"
    assert file_license("LICENSE", rules) == "BSD-2-Clause"
    with pytest.raises(LicensePolicyError, match="No .* rule matches"):
        file_license("LICENSE", {"assets/**": "CC0-1.0"})


def test_legacy_wuji_is_denied_by_name_and_hash_not_wuji2():
    denylist = read_denylist(Path(__file__).parents[1] / "library" / "denylist.toml")
    with pytest.raises(LicensePolicyError, match="legacy name"):
        denylist.check("robots/eef/Tianji_Wuji_Left.xml", "0" * 64)
    digest = next(key for key, path in denylist.sha256.items() if path.endswith("eef/wuji.xml"))
    with pytest.raises(LicensePolicyError, match="SHA-256.*eef/wuji.xml"):
        denylist.check("robots/parts/eefs/renamed/model.xml", digest)
    denylist.check("robots/parts/eefs/wuji2/tianji_wuji2_left.xml", "0" * 64)
