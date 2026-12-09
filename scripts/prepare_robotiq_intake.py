"""Regenerate the hash-locked Physics USD for FR3 × Robotiq; never publish."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from unienv_sim_assets.spec import read_lock
from unienv_sim_collection.stage_robotiq import ASSEMBLY, stage


LIBRARY = Path(__file__).resolve().parents[1] / "library"
USD = "isaac/asset.usda"


def prepare(arm_library: Path, menagerie: Path, out: Path):
    out = out.resolve()
    if out.exists():
        raise ValueError(f"Use a new intake directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = read_lock(LIBRARY / ASSEMBLY / "package.lock.json")
    with TemporaryDirectory(prefix=".robotiq-intake-", dir=out.parent) as temp:
        scratch = Path(temp)
        source = stage(arm_library, menagerie, scratch / "source") / USD
        data = source.read_bytes()
        if sha256(data).hexdigest() != lock.files[USD]:
            raise ValueError("Generated Robotiq Physics USD differs from the package lock")
        intake = scratch / "intake"
        dest = intake / ASSEMBLY / USD
        dest.parent.mkdir(parents=True)
        dest.write_bytes(data)
        intake.rename(out)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm_library", type=Path, help="local library with the audited Menagerie FR3 package")
    parser.add_argument("menagerie", type=Path, help="local Menagerie Git object store at the pinned revision")
    parser.add_argument("out", type=Path, help="new local intake root")
    args = parser.parse_args()
    prepare(args.arm_library, args.menagerie, args.out)
