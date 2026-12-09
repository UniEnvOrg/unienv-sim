"""Resolve native audit observations against the checkout's upstream ledger."""
from pathlib import Path
import re


REGISTRY = Path("docs/backends/upstream")
_SOURCE = Path(__file__).resolve()
CHECKOUT = next((p for p in _SOURCE.parents if p / "packages/unienv-sim/src/unienv_sim" == _SOURCE.parent), None)
_FIELDS = {"feature", "rung", "fallback", "reason", "recheck_when"}


def entries(backend, *, root=CHECKOUT):
    if root is None or not re.fullmatch(r"[a-z][a-z0-9-]*", backend):
        return {}
    ledger = root / REGISTRY / f"{backend}.yaml"
    try:
        text = ledger.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    import yaml

    try:
        records = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid upstream limitation ledger {ledger}: {exc}") from exc
    result = {}
    if isinstance(records, list):
        for entry in records:
            if (not isinstance(entry, dict)
                    or not all(isinstance(entry.get(key), str) and entry[key].strip() for key in _FIELDS)
                    or not isinstance(entry.get("checked_with"), dict) or not entry["checked_with"]
                    or "probe" not in entry):
                continue
            feature = entry["feature"]
            if feature in result:
                raise ValueError(f"Duplicate upstream limitation {feature!r} in {ledger}")
            result[feature] = entry
    return result


def observation_key(item, backend, ledger, *, legacy=False):
    """Only honor modern references scoped to this backend and exact check."""
    if item.get("status") != "unavailable":
        return None
    if item.get("coverage") == "documented_limitation":
        prefix = f"{REGISTRY.as_posix()}/{backend}.yaml:"
        ref = item.get("limitation")
        if not isinstance(ref, str) or not ref.startswith(prefix):
            return None
        key = ref[len(prefix):]
        record = ledger.get(key, {})
        if (record.get("rung") == "refused"
                and isinstance(item.get("check"), str) and record.get("coverage_check") == item["check"]):
            return key
    elif legacy and item.get("cause") == "coverage":
        key = item.get("ledger_key")
        if isinstance(key, str) and key in ledger:
            return key
    return None
