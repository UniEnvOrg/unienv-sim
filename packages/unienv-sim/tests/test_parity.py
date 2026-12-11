import json

import pytest

from unienv_sim import Alternative, Alternatives, FallbackItem, ParityRule, ParityRules, SelectionError, choose


RULES = ParityRules("demo", (
    ParityRule("demo.pack", "demo.texture", "exact", "pack"),
    ParityRule("demo.fit", "demo.dynamics", "approximated", "fit", requires_opt_in=True),
    ParityRule("demo.shadows", "demo.shadows", "dropped", "disable"),
    ParityRule("demo.mapping", "demo.shading", "mapped", "map"),
))


def test_opt_in_is_for_the_exact_rule_and_round_trips():
    decision = RULES.decide("demo.fit", "joint/arm/wrist", subject="wrist", role="physics", consumer="a:physics")
    assert decision.category == "refused" and decision.refusal.code == "opt_in_required"
    assert decision.refusal.requested_category == "approximated"
    assert FallbackItem(**json.loads(json.dumps(decision.to_metadata()))) == decision
    accepted = RULES.decide("demo.fit", "joint/arm/wrist", accepted={"demo.fit"})
    assert accepted.category == "approximated" and accepted.requires_opt_in and accepted.opted_in and accepted.counted
    unknown = RULES.decide("demo.typo", "joint/arm/wrist", accepted={"demo.typo"})
    assert unknown.category == "refused" and unknown.refusal.code == "no_rule"


@pytest.mark.parametrize("rule, category", [("demo.pack", "exact"), ("demo.mapping", "mapped")])
def test_equivalent_decisions_are_free_and_reported_with_or_without_a_pin(rule, category):
    high = RULES.decide(rule, "geom/panel")
    visits = []

    def evaluate(items):
        visits.append(items)
        return items

    for overrides in ({}, {"*": 10}):
        visits.clear()
        options = Alternatives(Alternative(10, (high,)), Alternative(0, ()), fallback="strict", overrides=overrides)
        selected = choose(options, evaluate, consumer="a", override_keys=("*",))
        assert visits == [(high,)] and selected.option.priority == 10
        assert selected.fallbacks[0].category == category and selected.fallbacks[0].consumer == "a"


def test_distinct_subjects_are_counted_after_blockers():
    options = Alternatives(
        Alternative(30, (RULES.decide("demo.typo", "geom/p"),)),
        Alternative(20, tuple(RULES.decide("demo.shadows", f"geom/{name}") for name in "pq")),
        Alternative(10, tuple(RULES.decide(rule, "geom/r", subject=rule) for rule in
                              ("demo.shadows", "demo.mapping", "demo.pack"))),
    )
    selected = choose(options, iter, consumer="a")
    assert selected.option.priority == 10 and len(selected.fallbacks) == 3
    with pytest.raises(SelectionError, match="pinned") as exc:
        choose(Alternatives(*options.options, overrides={"*": 30}), iter, consumer="a", override_keys=("*",))
    assert exc.value.items[0].refusal.code == "no_rule"
    with pytest.raises(SelectionError, match="strict") as exc:
        choose(Alternatives(*options.options, fallback="strict"), iter, consumer="a")
    assert {item.refusal.code for item in exc.value.items} == {"no_rule", "strict"}
    assert "exact" not in {item.refusal.requested_category for item in exc.value.items}


def test_legacy_fields_cannot_guess_a_category_or_waive_a_refusal():
    with pytest.raises(TypeError, match="category"):
        FallbackItem("example", "subject", "substitute")
    with pytest.raises(TypeError, match="changes_meaning"):
        FallbackItem("example", "subject", "substitute", category="mapped", changes_meaning=True)


def test_loaded_joint_state_roundtrip_accounts_for_state_dtype_without_relaxing_fk(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    xml = tmp_path / 'wide_hinge.xml'
    xml.write_text('''<mujoco model="wide-hinge"><compiler angle="radian"/><worldbody>
      <body name="arm"><joint name="bearing" range="-1096.6 1096.6" limited="true"/>
      <geom type="box" pos=".06 0 0" size=".06 .03 .02" mass="1"/></body>
    </worldbody></mujoco>''')
    report = run_loaded(Asset.load(xml), 'mujoco', samples=5)
    assert report['checks']['joint_state'] == {'passed': 5}
    assert report['checks']['kinematics.orientation'] == {'passed': 10}
    assert report['tolerances']['limits'] == 1e-5
