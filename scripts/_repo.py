"""Read distribution and entry-point declarations from the source checkout."""
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
BACKEND_ENTRY_POINTS = "unienv_sim.backends"


def projects(root=ROOT):
    for manifest in sorted((root / "packages").glob("*/pyproject.toml")):
        yield manifest.parent, tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]


def backend_entries(root=ROOT):
    for package, project in projects(root):
        for name, target in project.get("entry-points", {}).get(BACKEND_ENTRY_POINTS, {}).items():
            yield name, target, package, project["name"]


def native_option_snapshots(root=ROOT):
    return sorted((root / "packages").glob("*/src/*/native_options_*.json"))
