"""Command-line entry point for serving a simulator role."""
from __future__ import annotations

import argparse
import signal
import sys
from contextlib import suppress
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from queue import Empty
from threading import Event, Thread


def host(args):
    if args.kill_on_parent_stdin:
        from ._owned_process import arm_host

        arm_host()
    from packaging.specifiers import SpecifierSet
    from unienv_interface.remote import RemoteServer

    from .remote.endpoint import DisposableAssetAudit, MainThread
    from .remote.services import service_endpoint, service_spec

    spec = service_spec(args.backend)
    endpoint = service_endpoint(spec)
    if args.disposable_asset_audit and (args.backend != "isaaclab" or not args.kill_on_parent_stdin):
        raise ValueError("Disposable asset audit requires an owned Kit host")
    python_version = '.'.join(map(str, sys.version_info[:3]))
    if python_version not in SpecifierSet(spec.hosting.python):
        raise RuntimeError(f"{spec.name} requires Python {spec.hosting.python}; found {python_version}. "
                           f"Install the plugin's {spec.hosting.extras!r} extra in its own environment.")
    executor, stop = MainThread(), Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    if args.parent_stdin:
        def watch_parent():
            sys.stdin.buffer.read(1)
            stop.set()
        Thread(target=watch_parent, daemon=True).start()
    factory = (partial(DisposableAssetAudit().endpoint, endpoint, spec, executor)
               if args.disposable_asset_audit else partial(endpoint, spec, executor))
    server = RemoteServer()
    try:
        server.register_factory(spec.name, factory, release_after=0)
        address = server.listen(args.address)
        if args.ready_file:
            ready = Path(args.ready_file)
            tmp = ready.with_suffix('.tmp')
            tmp.write_text(address)
            tmp.replace(ready)
        else:
            print(address, flush=True)
        while not stop.is_set():
            with suppress(Empty):
                executor.run_one(timeout=.1)
    finally:
        # RemoteServer closes resources on its workers, which hand native teardown
        # back to this main thread. Keep servicing the executor until they join.
        closing = Thread(target=server.close)
        closing.start()
        while closing.is_alive():
            with suppress(Empty):
                executor.run_one(timeout=.1)
        closing.join()


def backends_command():
    from .plugins import backends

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


def parity_rules_command(names):
    from .plugins.parity import parity_rule_catalog

    for rule_id, rule in sorted(parity_rule_catalog(*names).items()):
        print(f"{rule_id}\t{rule.category}\t{rule.action}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('backends', help='List installed backend declarations')
    rules = sub.add_parser('parity-rules', help='List core and selected backend parity rules')
    rules.add_argument('--backend', action='append', default=[])
    p = sub.add_parser('host', help='Serve a backend over UniEnv RPC (trusted clients only)')
    p.add_argument('backend')
    p.add_argument('--address', default='tcp://127.0.0.1:0')
    p.add_argument('--ready-file', help=argparse.SUPPRESS)
    p.add_argument('--disposable-asset-audit', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--kill-on-parent-stdin', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--parent-stdin', action='store_true', help=argparse.SUPPRESS)
    from .assets.commands import install_parser

    install_parser(sub)
    args = parser.parse_args()
    if args.command == "backends":
        backends_command()
    elif args.command == "parity-rules":
        parity_rules_command(args.backend)
    elif args.command == "host":
        host(args)
    else:
        raise SystemExit(args.handler(args))


if __name__ == '__main__':
    main()
