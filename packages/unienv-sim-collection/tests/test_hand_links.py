"""Hand topology and profile binding, without a simulator or network access."""
import json
from collections import Counter

import pytest
from unienv_sim import Asset
from unienv_sim.assets import AssetIR, CollisionGeom, Joint, Link, Sphere
from unienv_sim_collection.embodiments import (
    EEFS, DigitLinks, EefControl, HandLinks, HandProfile, assemble, hand_links,
)


@pytest.fixture
def tree():
    # Deliberately put the distal before its base in IR link order. The
    # sensor is on a side branch, not on the path to the distal.
    names = ("arm", "root", "end", "base", "plate", "sensor", "other", "palm_sensor", "shared")
    collidable = {"arm", "end", "base", "sensor", "palm_sensor", "shared"}
    links = tuple(Link(name, collisions=(CollisionGeom(name, Sphere(.01)),) if name in collidable else ())
                  for name in names)
    return AssetIR("robot", "arm", links, (
        Joint("mount", "fixed", "arm", "root"),
        Joint("palm_sensor", "fixed", "root", "palm_sensor"),
        Joint("metacarpal", "revolute", "root", "shared"),
        Joint("first", "revolute", "shared", "base"),
        Joint("last", "revolute", "base", "end"),
        Joint("plate", "fixed", "base", "plate"),
        Joint("sensor", "fixed", "plate", "sensor"),
        Joint("second", "revolute", "shared", "other"),
    ))


def test_shared_branch_and_welded_sensors(tree):
    digits = {"b": "other", "a": "end"}
    hand = hand_links(tree, "root", digits)
    assert tuple(hand.digits) == ("b", "a")
    assert hand == HandLinks("root", {
        "b": DigitLinks("other", "other", ("other",), ("other",), ()),
        "a": DigitLinks("base", "end", ("base", "end"), ("end", "base", "plate", "sensor"), ("end", "base", "sensor")),
    }, ("root", "palm_sensor", "shared"), ("palm_sensor", "shared"))
    assert hand_links(tree, "root", dict(reversed(digits.items()))).digits == hand.digits


def test_single_digit_starts_immediately_below_root(tree):
    hand = hand_links(tree, "root", {"solo": "end"})
    digit = hand.digits["solo"]
    assert digit.base == "shared"
    assert digit.chain == ("shared", "base", "end")
    assert digit.links == ("end", "base", "plate", "sensor", "other", "shared")
    assert hand.palm == ("root", "palm_sensor")


@pytest.mark.parametrize("root,digits,error", [
    ("missing", {"a": "end"}, "root 'missing'"),
    ("root", {}, "empty"),
    ("root", {"a": "missing"}, "distal link 'missing'"),
    ("root", {"a": "arm"}, "outside"),
    ("root", {"a": "end", "b": "end"}, "share distal"),
    ("root", {"a": "end", "b": "base"}, "ancestor"),
    ("root", {"a": "root"}, "below hand root"),
])
def test_invalid_digits(tree, root, digits, error):
    with pytest.raises(ValueError, match=error):
        hand_links(tree, root, digits)


def _rigid_part(path, role, frames):
    path.mkdir()
    ir = AssetIR(path.name, "base", (Link("base"),))
    (path / "model.json").write_text(json.dumps(ir.to_dict()))
    (path / "manifest.json").write_text(json.dumps({
        "package": {"id": f"robots/parts/{role}s/{path.name}"}, "sources": {"*": "model.json"},
        "interface": {"role": role, "frames": {name: {"link": "base"} for name in frames}},
    }))
    return Asset.load(path)


@pytest.fixture
def mount(tmp_path):
    # No arm package is needed to test a hand, even in a partial asset cache.
    return _rigid_part(tmp_path / "stand", "mount", ("parent", "child_right"))


def test_digits_optional_but_validated_at_binding(mount, tmp_path, monkeypatch):
    part = _rigid_part(tmp_path / "custom", "eef", ("mount", "tcp"))
    monkeypatch.setitem(EEFS, "custom", EefControl(hand=HandProfile((), {})))
    assert assemble(mount, {"right": part}).hands == {}
    monkeypatch.setitem(EEFS, "custom", EefControl(hand=HandProfile((), {}, digits={"a": "missing"})))
    with pytest.raises(ValueError, match="right_g_missing"):
        assemble(mount, {"right": part})


def _load_hand(name):
    assets = pytest.importorskip("unienv_sim_assets")
    ref = f"robots/parts/eefs/{name}"
    for selector in (ref, f"local://{ref}"):
        try:
            return assets.load(selector, offline=True)
        except (assets.PackageNotFound, assets.GatedAccessRequired, assets.LicensePolicyError):
            continue
    pytest.skip(f"No cached or staged {ref}")


@pytest.mark.parametrize("name", [name for name, eef in EEFS.items() if eef.hand])
def test_packaged_hand_links(name, mount):
    profile = EEFS[name].hand
    assert profile.digits
    part = _load_hand(name)
    robot = assemble(mount, {"right": part})
    hand = robot.hands["right"]
    prefix = "right_g_"
    assert hand.root == prefix + part.ir.root
    assert tuple(hand.digits) == tuple(profile.digits)
    renamed = {key: prefix + distal for key, distal in profile.digits.items()}
    assert robot.eefs["right"].hand.digits == renamed
    assert {key: digit.distal for key, digit in hand.digits.items()} == renamed
    assert set(renamed.values()) <= {joint.child for joint in robot.asset.ir.movable_joints}

    collidable = Counter(hand.palm_collidable)
    for digit in hand.digits.values():
        collidable.update(digit.collidable)
    assert collidable == Counter(prefix + link.name for link in part.ir.links if link.collisions)

    if name.startswith("wuji2_"):
        for key, digit in hand.digits.items():
            assert f"{prefix}{key}_tip_sensor_frame" in digit.links
    elif name.startswith("shadow_hand_"):
        assert hand.digits["pinky"].chain[0] == prefix + "lf_metacarpal"
    elif name.startswith("sharpa_wave_"):
        side = name.removeprefix("sharpa_wave_")
        for key, digit in hand.digits.items():
            assert digit.distal == f"{prefix}{side}_{key}_DP"
