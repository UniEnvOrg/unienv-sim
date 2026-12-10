"""Read-only validation of a prepared Hub release before its original main CAS."""
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha1, sha256
from math import isfinite
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from unienv_sim.assets.cache_store import lock

from .. import store
from ..spec import _json_bytes
from .common import write_bytes
from .pack import record


@dataclass(frozen=True)
class PreparedRelease:
    plan: Path
    plan_sha256: str
    commit: str
    readback: Path

    def identity(self, repo, parent):
        if (not re.fullmatch(r"[0-9a-f]{40}", self.commit)
                or not re.fullmatch(r"[0-9a-f]{64}", self.plan_sha256)):
            raise ValueError("Prepared recovery requires the full commit OID and approved plan SHA-256")
        data = self.plan.read_bytes()
        if sha256(data).hexdigest() != self.plan_sha256:
            raise ValueError("Approved plan SHA-256 mismatch")
        plan = store.parse_json(data)
        release = plan.get("release", "")
        if (not re.fullmatch(r"release/[0-9]{4}-[0-9]{2}-[0-9]{2}\.[1-9][0-9]*", release)
                or not parent or parent == self.commit or plan.get("parent") != parent or plan.get("repo") != repo):
            raise ValueError("Prepared release repo, main parent or tag disagrees with the approved plan")
        return release

    def check_plan(self, description):
        if sha256(_json_bytes(description) + b"\n").hexdigest() != self.plan_sha256:
            raise ValueError("Recomputed stock plan differs from the approved plan")


def check_prepared_tree(main, prepared, payload):
    """Bind the old tree and every authorized new file to the immutable tag."""
    inherited = {entry.rfilename: entry for entry in main.siblings or ()}
    tree = {entry.rfilename: entry for entry in prepared.siblings or ()}
    if ("index.json" not in inherited or inherited.keys() & payload.keys()
            or tree.keys() != inherited.keys() | payload.keys()
            or any(tree[name].blob_id != row.blob_id for name, row in inherited.items())):
        raise ValueError("Prepared tag does not contain exactly the approved delta over main")
    for name, source in payload.items():
        row = tree[name]
        if row.lfs is not None:
            same = record(source) == {"size": row.lfs.size, "sha256": row.lfs.sha256}
            same = same and row.size == row.lfs.size
        else:
            data = source.read_bytes()
            size = len(data)
            same = row.size == size and row.blob_id == sha1(f"blob {size}\0".encode() + data).hexdigest()
        if not same:
            raise ValueError(f"Prepared tag file differs from the authorized bytes: {name}")


def _retry_delay(headers):
    """Honor the longest advertised wait; otherwise allow a full Hub window."""
    waits = []
    if hint := headers.get("Retry-After"):
        try:
            waits.append(float(hint))
        except ValueError:
            try:
                date = parsedate_to_datetime(hint)
                waits.append((date - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                pass
    for reset in re.findall(r"(?:^|;)\s*t=(\d+)(?=\s*[,;]|\s*$)", headers.get("RateLimit", "")):
        waits.append(int(reset))
    delays = [wait for wait in waits if isfinite(wait) and wait >= 0]
    return max(delays, default=300) + 1


class SidecarReadback:
    """Paced immutable reads; rehash every cached body, never retry mutations."""

    def __init__(self):
        self.next_request = 0
        self.waited = 0

    def run(self, fetch, recovery, payload):
        root = recovery.readback / f"{recovery.commit}-{recovery.plan_sha256}"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (root.is_symlink() or not root.is_dir()
                or (os.name == "posix" and (root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077))):
            raise ValueError("Prepared readback cache must be a private directory owned by the operator")
        with lock(root / ".lock", blocking=False) as acquired:
            if not acquired:
                raise ValueError("Prepared readback cache is already in use")
            with TemporaryDirectory(dir=root, prefix="download-") as tmp:
                for name, source in payload.items():
                    if name.endswith("/sidecar.json"):
                        self.check(fetch, name, recovery.commit, source, root, Path(tmp))

    def check(self, fetch, name, commit, source, root, download):
        from huggingface_hub.errors import HfHubHTTPError

        expected = record(source)
        cached = root / name
        if not cached.exists():
            for attempt in range(3):
                sleep(max(0, self.next_request - monotonic()))
                self.next_request = monotonic() + 0.6  # up to 500 file starts / 5 min before redirects
                try:
                    response = fetch(name, commit, download)
                    if response != download / name or not store._regular(response) or record(response) != expected:
                        raise ValueError(f"Prepared sidecar bytes differ; main was not updated: {name}")
                    cached.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    write_bytes(cached, response.read_bytes())
                    response.unlink()  # completed body is now bound to the commit-specific checkpoint
                    break
                except HfHubHTTPError as exc:
                    if exc.response.status_code != 429:
                        raise
                    delay = _retry_delay(exc.response.headers)
                    if attempt == 2 or self.waited + delay > 650:
                        raise ValueError(f"Prepared readback stopped on rate limit; retry no earlier than {delay:g}s") from exc
                    self.waited += delay
                    self.next_request = max(self.next_request, monotonic() + delay)
        if not store._regular(cached) or record(cached) != expected:
            raise ValueError(f"Prepared sidecar checkpoint differs; main was not updated: {name}")
