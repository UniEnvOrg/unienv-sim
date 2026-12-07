"""Stable drift identities consumed by the conformance kit and nightly baseline gate."""

DRIFT_ANCHOR = "mujoco"
DRIFT_CASES = (("two_link_arm", "arm_scene", 1.), ("box_drop", "drift_box_drop_scene", .6))
DRIFT_SCENES = frozenset(name for name, _, _ in DRIFT_CASES)
DRIFT_TEST = "test_report_only_drift"
METRIC_UNITS = frozenset({"m", "rad", "m_s", "rad_s"})
