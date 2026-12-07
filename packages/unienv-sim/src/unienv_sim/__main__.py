"""Inspect installed backend declarations without loading their implementations."""

import argparse
from importlib.metadata import PackageNotFoundError, version

from .plugins import backends


def main():
    parser = argparse.ArgumentParser(prog="python -m unienv_sim")
    parser.add_argument("command", choices=("backends",))
    parser.parse_args()
    for name, status in backends().items():
        try:
            release = version(status.distribution) if status.distribution != "unregistered" else ""
        except PackageNotFoundError:
            release = ""
        purpose = getattr(status.spec, "purpose", "simulator")
        print(f"{name} ({status.distribution}{' ' + release if release else ''}): "
              f"{'enabled' if status.enabled else status.reason}"
              + (f" [{purpose} backend, not a simulator]" if purpose != "simulator" else ""))
        for kind, role in (("physics", status.spec.physics), ("render", status.spec.render)):
            if role is not None:
                print(f"  {kind}: {role.capabilities}")
                if role.components:
                    print(f"  components: {', '.join(role.components)}")
        if status.spec.contracts:
            print(f"  contracts: {dict(status.spec.contracts)}")


if __name__ == "__main__":
    main()
