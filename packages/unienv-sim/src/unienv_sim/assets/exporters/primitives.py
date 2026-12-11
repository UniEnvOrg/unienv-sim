"""Shared export bookkeeping; the native libraries are imported only when used."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import re

from ..convert import AssetError, Diagnostic, ExportResult, LossEntry, LossReport, native_exception


def usd_identifier(name):
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)[:60] or "asset"


class Output:
    def __init__(self, ir, out_dir, role, proxy, target):
        if role not in (None, "physics", "render"):
            raise ValueError(f"invalid export role: {role!r}")
        self.ir = ir
        self.root = Path(out_dir).absolute()
        self.root.mkdir(parents=True, exist_ok=True)
        self.physics = role != "render"
        self.visual = role != "physics" or proxy
        self.proxy = proxy
        self.target = target
        self.files = []
        self._file_set = set()
        self.losses = []
        self._loss_set = set()
        self.diagnostics = []
        if self.physics:
            for drive in ir.fixed_sum_drives:
                self.loss('tendon_actuator', drive.name,
                          'fixed-sum position drive requires the authored native MJCF; this exporter does not realize it',
                          collision_exact=True)
            if target != 'ir-json':
                for drive in ir.spatial_tendon_drives:
                    self.loss('tendon_actuator', drive.name,
                              'spatial tendon position drive requires the authored native MJCF; this exporter does not realize it',
                              collision_exact=True)
        self.memo = {}
        from ._mesh import MeshMemo

        self.meshes = MeshMemo()
        if proxy:
            self.loss("visual_proxy", ir.name, "untextured visuals (low quality cap)", "approximated")
        if ir.deformable_rest:
            self.loss("deformable_rest", ir.name, "rigid asset exporter")

    def require_supported_drives(self):
        if self.physics:
            drives = [a.name for a in self.ir.actuators if a.kind == 'pid']
            if drives:
                raise self.fail('UNSUPPORTED_PID', f'{self.target} export cannot preserve the PID actuators {drives}')

    def report_equality_tuning_loss(self):
        if self.physics:
            for constraint in (*self.ir.couplings, *self.ir.loop_closures):
                if constraint.solver_parameters is not None:
                    item = getattr(constraint, "name", None) or constraint.follower
                    self.loss("equality_solver_parameters", item, f"{self.target} has no standard equality solver tuning")

    def path(self, relative):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if path not in self._file_set:
            self._file_set.add(path)
            self.files.append(path)
        return path

    def discard_file(self, path):
        self._file_set.remove(path)
        self.files.remove(path)

    def resource(self, suffix):
        return self.path(f"resources/{len(self.files):05d}{suffix}")

    def png(self, image, mode):
        """Reuse identical pixels within an export, independent of shader slots."""
        img = image.convert(mode)
        key = ("png", mode, img.size, sha256(img.tobytes()).digest())
        path = self.memo.get(key)
        if path is None:
            path = self.resource(".png")
            img.save(path, compress_level=1)
            self.memo[key] = path
        return path

    def loss(self, feature, item, detail, action="dropped", *, collision_exact=None):
        entry = LossEntry(feature, item, action, detail, collision_exact=collision_exact)
        if entry not in self._loss_set:
            self._loss_set.add(entry)
            self.losses.append(entry)

    def fail(self, code, message, *, element=None, file=None, native=()):
        if isinstance(message, Exception):
            library = {"mjcf": "MuJoCo", "usd": "OpenUSD", "gltf": "trimesh", "urdf+glb": "URDF exporter"}.get(self.target, self.target)
            native = (*native, *native_exception(library, message))
        file = file or (self.ir.provenance.source_path if self.ir.provenance else None)
        return AssetError(f"Unable to export {self.ir.name!r} as {self.target}", (*self.diagnostics,
                          Diagnostic("error", code, str(message), file, element=element,
                                     hint=f"Check the indicated resource and target {self.target!r} constraints.", native=native)))

    def result(self, main):
        return ExportResult(main, (main, *(p for p in self.files if p != main)),
                            LossReport(tuple(self.losses)), tuple(self.diagnostics))


def groups_for(filt, link, geom):
    return frozenset(geom.groups) | frozenset(g for g, members in filt.groups.items() if link in members)


def collision_groups_exclude(exclusions, a, b):
    return any((x in a and y in b) or (y in a and x in b) for x, y in exclusions)
