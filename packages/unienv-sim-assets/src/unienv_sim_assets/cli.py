"""Build and release UniEnv Sim asset source packages."""
import argparse
import json
from pathlib import Path
import sys

from unienv_sim.errors import UnienvSimError

from . import external, store
from .publish import attribution, parity, release, stage, verify
from .publish.catalog import Catalog
from .publish.common import REPOS
from .publish.recovery import PreparedRelease


def _parser():
    parser = argparse.ArgumentParser(prog="unienv-sim-assets", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    s = commands.add_parser("stage", help="Materialize and pack authored asset sources")
    s.add_argument("ids", nargs="+")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--intake", type=Path)
    s.add_argument("--library", type=Path, default=Path("library"))
    v = commands.add_parser("verify", help="Run publication gates and write verify-report.json")
    v.add_argument("staging", type=Path)
    v.add_argument("--library", type=Path, default=Path("library"), help="also consult this library's denylist.toml")
    v.add_argument("--backends", default="release", help="release (MuJoCo + OvPhysX), all for full diagnostics, or none")
    v.add_argument("--ovrtx-store", type=Path, help="A8 render store containing digest-matched OVRTX stills")
    v.add_argument("--published-renders", type=Path, help="Pinned card mirror for descriptive-only parent stills")
    v.add_argument("--frame-sheets", action="store_true", help="also generate CPU orthographic frame sheets for advisory versions")
    v.add_argument("--disposition-row", type=Path, action="append", default=[], metavar="FILE",
                   help="use a digest-bound administrative gave_up JSON row instead of running that backend")
    v.add_argument("--support-hold", action="store_true",
                   help="also measure the 20 s resting hold on MuJoCo and OvPhysX (diagnostic, never binding)")
    v.add_argument("--skip-settled-bump", action="store_true",
                   help="skip the G8 comparison when the declared bump is already the largest for the version line")
    v.add_argument("--host-env", action="append", default=[], metavar="BACKEND=ENV")
    p = commands.add_parser("publish", help="Publish one verified immutable release after confirmation")
    p.add_argument("staging", type=Path)
    p.add_argument("--create-repo", action="store_true")
    p.add_argument("--human-validated", action="store_true", help="explicitly attest to human validation and review of the verified frame sheet")
    p.add_argument("--approver", help="public approver name or role to record with --human-validated")
    p.add_argument("--resume-prepared", nargs=4, metavar=("PLAN", "SHA256", "COMMIT", "READBACK_DIR"),
                   help="revalidate an approved stock plan and an existing immutable Hub tag; never stage or retag it")
    y = commands.add_parser("yank", help="Flag an exact version without deleting its files")
    y.add_argument("ref")
    y.add_argument("--reason", required=True)
    f = commands.add_parser("fill-local-copies", help="Copy locked external files from local trees, without network access")
    f.add_argument("sources", type=Path, nargs="+")
    f.add_argument("--library", type=Path, default=Path("library"))
    f.add_argument("--out", type=Path, required=True)
    for command in (s, v, p):
        command.add_argument("--local-copies", type=Path, help="Check pinned Hub files against local copies and Hub metadata")
        command.add_argument("--max-downloads", type=int, help="download budget with --local-copies (default: 100)")
    for command in (s, v, p, y):
        command.add_argument("--repo", choices=REPOS, default="public")
        command.add_argument("--target", help="use dir://PATH instead of a Hub dataset")
        command.add_argument("--peer-target", help="dir://PATH for the other tier (composition parts)")
    for command in (p, y):
        command.add_argument("--dry-run", action="store_true", help="show the plan without writing to a repository")
    l = commands.add_parser("licenses", help="Read recorded licence provenance and assemble NOTICE")
    l.add_argument("input", type=Path)
    l.add_argument("--out", type=Path, help="new output directory for NOTICE and licenses.json")
    l.add_argument("--offline", action="store_true", default=None)
    return parser


def _show(plan):
    # Show the parity summary before asking for approval; raw runner output is local.
    if "packages" in plan:
        packages = []
        for package in plan["packages"]:
            summary = {key: package[key] for key in
                       ("id", "version", "digest", "tier", "licenses", "parity", "human_validated", "approver")
                       if key in package}
            summary["archive_bytes"] = sum(row["size"] for row in package["archives"])
            packages.append(summary)
        plan = {**plan, "packages": packages}
    print(json.dumps(plan, indent=2), flush=True)


def _approve(plan):
    _show(plan)
    return input("Type 'yes' to commit these changes: ").strip() == "yes"


def main(argv=None, *, supervisor=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == "licenses":
            print(attribution.bundle(args.input, out=args.out, offline=args.offline), end="")
            return 0
        if args.command == "fill-local-copies":
            print(f"Copied {external.fill_local_copies(args.library, args.sources, args.out)} locked files")
            return 0
        catalog = Catalog(args.repo, args.target, args.peer_target, local_copies=getattr(args, "local_copies", None),
                          max_downloads=getattr(args, "max_downloads", None))
        if args.command == "stage":
            for path in stage.stage(args.ids, library=args.library, intake=args.intake, out=args.out, catalog=catalog):
                print(path)
        elif args.command == "verify":
            backends = {"release": parity.RELEASE_BACKENDS, "all": parity.BACKENDS, "none": ()}.get(args.backends, args.backends.split(","))
            rows = []
            for path in args.disposition_row:
                document = store.read_json(path)
                if not isinstance(document, dict) or document.keys() != {"row"}:
                    raise ValueError("Expected a disposition JSON object with one 'row'")
                rows.append(document["row"])
            reports = verify.verify(args.staging.resolve(), catalog=catalog, backends=backends,
                                    host_env=args.host_env, library=args.library, frame_sheets=args.frame_sheets,
                                    supervisor=supervisor, disposition_rows=rows, ovrtx_store=args.ovrtx_store,
                                    published_renders=args.published_renders, support_hold=args.support_hold,
                                    skip_settled_bump=args.skip_settled_bump)
            for report in reports:
                for gate, result in report["gates"].items():
                    if result["status"] == "failed":
                        print(f"{report['id']}@{report['version']} {gate}: {result['detail']}", file=sys.stderr)
            return int(not all(report["ok"] for report in reports))
        elif args.command == "publish":
            recovery = None
            if args.resume_prepared:
                plan_path, digest, commit, readback = args.resume_prepared
                recovery = PreparedRelease(Path(plan_path), digest, commit, Path(readback))
            plan = release.publish(args.staging, catalog=catalog, dry_run=args.dry_run,
                                   create_repo=args.create_repo, approve=_approve,
                                   human_validated=args.human_validated, approver=args.approver,
                                   recovery=recovery)
            if args.dry_run:
                _show(plan)
            else:
                print(plan["release"])
        elif args.command == "yank":
            plan = release.yank(args.ref, args.reason, catalog=catalog, dry_run=args.dry_run, approve=_approve)
            if args.dry_run:
                _show(plan)
        return 0
    except (UnienvSimError, KeyError, OSError, TypeError, ValueError, EOFError) as exc:
        print(f"unienv-sim-assets: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
