"""MJCF import using MuJoCo's native spec and compiled local coordinates."""

import os
import re
from collections import defaultdict
from dataclasses import replace
from itertools import combinations, combinations_with_replacement
from pathlib import Path
from time import time_ns
from xml.parsers.expat import ExpatError

import numpy as np

from ...scene.spec import Pose
from .._actuator_input_mjcf import scalar_control_address
from ..convert import AssetError, native_exception
from ..ir import (
    Actuator,
    AssetIR,
    Box,
    Capsule,
    CollisionFilter,
    CollisionGeom,
    ContactParams,
    Cylinder,
    Ellipsoid,
    EqualitySolverParameters,
    Frame,
    FixedSumDrive,
    Inertial,
    Joint,
    JointCoupling,
    JointLimits,
    Link,
    LoopClosure,
    Mesh,
    PBRMaterial,
    SCALAR_JOINT_TYPES,
    Plane,
    Provenance,
    Sphere,
    SpatialTendonDrive,
    Tendon,
    VisualGeom,
    find_scene_base,
)
from .primitives import (
    Findings,
    Location,
    compose_pose,
    inverse,
    name_for,
    read_xml,
    rotation,
    tensor_components,
    vec,
)

def read_spec(spec) -> AssetIR:
    """Read the compiled canonical IR of an in-memory MuJoCo spec, without XML serialization."""
    import mujoco

    reader = _Reader(Findings(Path(spec.modelfiledir or ".") / "<in-memory-mjcf>"), mujoco)
    reader.spec = spec
    try:
        reader.model = spec.compile()
        ir = reader.read_compiled().ir
        # Relative mesh and texture references are rooted at the spec's model
        # directory, not at the caller's current working directory.
        return ir
    except AssetError:
        raise
    except (ValueError, OSError) as exc:
        raise AssetError(f"Cannot read composed MJCF spec {spec.modelname!r}: {exc}") from exc


_VIRTUAL_LINK_PREFIX = "__mj_intermediate_"


def is_virtual_link(name: str) -> bool:
    """Identify a link inserted to split an MJCF body with several joints."""
    return name.startswith(_VIRTUAL_LINK_PREFIX)


class MJCFImporter:
    formats = ("mjcf", "xml")
    version = "33"  # discover supported native spatial tendon servos

    def load(self, path: Path, *, material_defaults=False):
        return self._load(path, track_inputs=False, material_defaults=material_defaults)[0]

    def _load_cacheable(self, path):
        return self._load(path, track_inputs=True)

    def _load(self, path, *, track_inputs, material_defaults=False):
        findings = Findings(path)
        try:
            from ...mujoco_gl import default_mujoco_gl

            default_mujoco_gl()
            import mujoco
        except (ImportError, OSError) as exc:
            findings.add("error", "MJCF_MUJOCO_UNAVAILABLE", str(exc), None,
                         "Install unienv-sim[mjcf] (requires MuJoCo 4.1).")
            findings.check()
        # Snapshot the same native dependencies with or without the disk cache.
        reader = _Reader(findings, mujoco, track_inputs=True)
        try:
            reader.material_defaults = material_defaults
            result = reader.load()
            inputs = reader.cache_inputs()
            files = reader.source_hashes(inputs, result.ir.provenance.source_hash)
            result = replace(result, native_files=files, authored_equality_tuning=reader.authored_equality_tuning(result.ir),
                             source_timesteps=(float(reader.model.opt.timestep),))
            return result, inputs if track_inputs and files is not None and reader.stat_cacheable else None
        except AssetError:
            raise
        except Exception as exc:
            # An error outside native compilation should remain distinguishable in corpus reports.
            findings.add("error", "MJCF_CONVERSION_ERROR", f"{type(exc).__name__}: {exc}", reader.current,
                         "Report this model and diagnostic to the MJCF importer maintainer.", native=native_exception("MuJoCo", exc))
            findings.check()


# This index is used only for diagnostics. MjSpec, not ElementTree, interprets the model.
_XML_UNSUPPORTED = {
    "extension": "plugins", "plugin": "plugins", "flexcomp": "flex", "composite": "composite",
    "flex": "flex", "skin": "skin",
    "light": "light", "camera": "camera",
    "custom": "custom_data", "hfield": "height_field", "deformable": "deformable",
}


class _Reader:
    def __init__(self, findings, mj, *, track_inputs=False):
        self.f = findings
        self.inputs = {} if track_inputs else None
        self.cache_supported = track_inputs
        self.stat_cacheable = True
        self.mj = mj
        self.current = None
        self.locations = defaultdict(list)
        self.kind_locations = defaultdict(list)
        self.xml_errors = {}
        self.attachments = []
        self.unindexed_includes = []
        self.equality_declarations = {}
        self.equality_defaults = set()
        self.geom_mass_declarations = set()
        self.geom_mass_defaults = set()
        self.material_defaults = False
        self.friction_defaults = set()
        self.friction_declarations = set()
        self.mass_authored_bodies = set()
        self.default_parents = {}
        self.geometry = {}
        self.materials = {}
        self.textures = {}

    def _snapshot(self, path):
        if self.inputs is None:
            return
        from .._stat_cache import snapshot

        path = Path(os.path.abspath(path))
        try:
            self.inputs.setdefault(str(path), snapshot(path))
        except (OSError, ValueError):
            self.cache_supported = False

    def cache_inputs(self):
        if not self.cache_supported or not self.inputs:
            return None
        from .._stat_cache import snapshot

        from .._resources import mjcf_model_paths

        # Native paths can include files not represented in the IR.
        required = mjcf_model_paths(self.f.path, self.model)
        for path in required:
            self._snapshot(path)
        try:
            # Native paths were discovered after compiling. Refuse to publish
            # files changed during import, as well as unresolved resources.
            if any(self.inputs.get(str(p)) is None for p in required):
                return None
            if all(snapshot(Path(p)) == s and (s is None or s[-1] <= self.started_ns) for p, s in self.inputs.items()):
                return self.inputs
        except (OSError, ValueError):
            pass
        return None

    def source_hashes(self, inputs, source_hash):
        """Pin audited includes, compiled asset paths, and their side files."""
        from .._resources import resource_files
        from .._stat_cache import snapshot
        from ..ir import file_hash

        if inputs is None:
            return None
        try:
            paths = {Path(p) for p in inputs}
            for path in tuple(paths):
                if path.suffix.lower() not in {'.xml', '.mjcf'} and path.is_file():
                    paths.update(resource_files(path))
            paths = sorted(paths)
            before = {str(p): snapshot(p) for p in paths}
            if any(before[p] != stat for p, stat in inputs.items()):
                return None
            if any(stat is not None and stat[-1] > self.started_ns for stat in before.values()):
                return None
            hashes = {os.path.relpath(p, self.f.path.parent): file_hash(p) if before[str(p)] is not None else None
                      for p in paths}
            if hashes[self.f.path.name] == source_hash and all(snapshot(Path(p)) == stat for p, stat in before.items()):
                inputs.update(before)
                return hashes
        except (OSError, ValueError):
            pass  # An otherwise valid import need not be usable as a native oracle.
        return None

    def load(self):
        self.started_ns = time_ns()
        self.index_xml()
        self.f.check()
        try:
            self.spec = self.mj.MjSpec.from_file(str(self.f.path))
            # Leave native file loading and by-reference textures untouched.
            # MuJoCo 4.1.0 (src/user/user_vfs.cc:48-87) stamps filesystem
            # assets by path and whole-second st_mtime, without size. An edit
            # to an already-loaded path in the same mtime second and process
            # can be stale; a newly preferred path is unaffected.
            self.model = self.spec.compile()
        except Exception as exc:  # Native errors vary with the parser/compiler and OS.
            message = str(exc)
            match = re.search(r"\bElement(?: name)? ['\"]([^'\"]*)['\"]", message)
            line = re.search(r"\bline (\d+)", message)
            line_no = (int(line[1]) or None) if line else None
            name = match[1] if match else ""
            candidates = self.locations.get(name, ())
            located = [item for item in candidates if line_no is None or item.line == line_no]
            reason = native_exception("MuJoCo", exc)
            xml_error = self.xml_errors.get(self.f.path)
            if len(located) == 1:
                loc = located[0]
            elif xml_error is not None:
                loc = Location(name or "mujoco", xml_error.lineno, column=xml_error.offset + 1)
                reason += native_exception("Expat", xml_error)
            else:
                loc = Location(name or "mujoco", line_no)
            self.f.add("error", "MJCF_COMPILE_ERROR", "MuJoCo rejected the MJCF specification", loc,
                       "Correct the reported element or dependency and retry with MuJoCo 4.1. For an include fragment, load its top-level model.",
                       native=reason)
            self.f.check()
        return self.read_compiled(file_backed=True)

    def read_compiled(self, *, file_backed=False):
        m = self.model
        self.paths = m.paths
        self.spec_by_id = {kind: {item.id: item for item in getattr(self.spec, attr)}
                           for kind, attr in (("body", "bodies"), ("joint", "joints"), ("geom", "geoms"),
                                              ("site", "sites"), ("actuator", "actuators"), ("mesh", "meshes"),
                                              ("material", "materials"), ("texture", "textures"),
                                              ("tendon", "tendons"), ("equality", "equalities"), ("sensor", "sensors"))}
        self.names = {kind: self.object_names(kind, n) for kind, n in
                      (("body", m.nbody), ("joint", m.njnt), ("geom", m.ngeom), ("site", m.nsite),
                       ("actuator", m.nactuator), ("tendon", m.ntendon), ("equality", m.neq), ("sensor", m.nsensor))}
        self.body_names_used = set(self.names["body"])
        self.joint_names_used = set(self.names["joint"])
        self.groups = {}
        self.link_groups = {}
        self.collision_bodies = set()
        self.f.add("info", "MJCF_GEOM_CONVENTION",
                   "nonzero contact masks mark collision geoms; geoms in default-visible groups 0–2 with nonzero alpha "
                   "are visual (a geom can be both); explicit contact pairs require separate support",
                   Location("mujoco/worldbody"), "Use contact masks and geom groups to separate visuals from collisions.")
        self.native_locations = self.match_locations()
        # Enumerate the compiled sensors rather than the XML section. Replicate,
        # includes and attachment can introduce additional native observations.
        for i, name in enumerate(self.names['sensor']):
            if m.sensor_type[i] == int(self.mj.mjtSensor.mjSENS_JOINTACTFRC):
                self.f.add('info', 'MJCF_TORQUE_SENSOR_METADATA', f'jointactuatorfrc telemetry {name!r} stays native',
                           self.loc('sensor', i), 'Inspect the telemetry only on the native route.')
                continue
            kind = self.mj.mjtSensor(int(m.sensor_type[i])).name.removeprefix('mjSENS_').lower()
            self.unsupported('sensor', f'sensor {name!r} ({kind}) is not represented in the rigid asset IR',
                             self.loc('sensor', i), collision_exact=True)
        for loc in self.unindexed_includes:
            self.f.add('error', 'MJCF_INCLUDE_UNVERIFIED', 'Native include not available to the local XML audit',
                       loc, 'Use a local, readable MJCF include.')
        for loc in self.attachments:
            self.f.add('error', 'MJCF_ATTACHMENT_UNVERIFIED',
                       'File-backed <attach> is not supported: child declarations and omissions cannot be audited',
                       loc, 'Flatten the attachment to a reviewed MJCF or use a UniEnv composition.')
        self.f.check()
        for i, (a, b) in enumerate(zip(m.pair_geom1, m.pair_geom2)):
            ga, gb = (self.names["geom"][g] for g in (a, b))
            self.unsupported("explicit_contact_pair", f"{ga!r} / {gb!r}: native pair overrides masks and contact parameters",
                             Location(f"mujoco/contact/pair[{i}]"), collision_exact=False)
        links, joints = self.links_and_joints()
        frames = tuple(Frame(name, self.names["body"][m.site_bodyid[i]], Pose(vec(m.site_pos[i]), vec(m.site_quat[i])),
                             self.f.source(self.loc("site", i)))
                       for i, name in enumerate(self.names["site"]))
        tendons = self.tendons()
        couplings, loops = self.equalities(tendons)
        actuators, fixed_sum_drives, spatial_tendon_drives = self.actuators(tendons, couplings)
        filt = self.collision_filter()
        # An isolated free root describes the entity's placement, not an
        # internal joint. Keep the world link for genuine multi-root scenes,
        # world geometry/sites, or constraints that refer to it.
        top = [joint for joint in joints if joint.parent == links[0].name]
        world = links[0]
        world_tree = self.spec.text("unienv_sim_explicit_world_tree")
        explicit_tree = world_tree is not None and world_tree.data == "1"
        if (not explicit_tree and len(top) == 1 and top[0].type == "floating"
                and not world.visuals and not world.collisions
                and not any(frame.link == world.name for frame in frames)
                and not any(world.name in (loop.link_a, loop.link_b) for loop in loops)
                and not any(top[0].name == joint for tendon in tendons for joint, _ in tendon.joints)):
            links, joints = links[1:], [joint for joint in joints if joint != top[0]]
            self.f.add("info", "MJCF_FREE_BASE", "isolated free base is represented by the scene root pose and twist",
                       Location("mujoco/worldbody"), "Set initial placement with SceneSpec.")
        scene_base = None
        if not explicit_tree and links[0] is world and (wrapper := find_scene_base(world.name, links, joints)) is not None:
            scene_base = wrapper[0].name
            self.f.add("info", "MJCF_SCENE_FREE_BASE", "a free root separates the moving asset from anchored scenery",
                       self.loc("body", 0), "Keep the world root anchored; the free coordinate places its mobile subtree.")
        scalar = {j.name for j in joints if j.type in SCALAR_JOINT_TYPES}
        columns = tuple((name, m.jnt_qposadr[i]) for i, name in enumerate(self.names["joint"]) if name in scalar)
        keys = {}
        for i in range(m.nkey):
            name = m.key(i).name
            if name:
                keys[name] = {joint: float(m.key_qpos[i, col]) for joint, col in columns}
            portable = m.qpos0.copy()
            for _, col in columns:
                portable[col] = m.key_qpos[i, col]
            if (not name or m.key_time[i] or any(np.any(data[i]) for data in (m.key_qvel, m.key_act, m.key_ctrl))
                    or not np.array_equal(portable, m.key_qpos[i])
                    or not np.array_equal(m.key_mpos[i], m.body_pos[m.body_mocapid >= 0].ravel())
                    or not np.array_equal(m.key_mquat[i], m.body_quat[m.body_mocapid >= 0].ravel())):
                self.unsupported("keyframe", f"key {name or i!r}: only named scalar positions are portable",
                                 Location(f"mujoco/keyframe/key[{i}]"))
        default_key = self.spec.text("unienv_sim_default_keyframe")
        default_name = default_key.data if default_key is not None else "home"
        if self.spec.text("unienv_sim_no_default_keyframe") is not None:
            default_name = None
        importer = f"mjcf+mujoco-{self.mj.__version__}"
        version = MJCFImporter.version
        provenance = (self.f.provenance("mjcf", importer, version) if file_backed else
                      Provenance(str(self.f.path), "mjcf", "", importer, version))
        ir = AssetIR(self.spec.modelname or self.f.path.stem, links[0].name, tuple(links), tuple(joints), frames,
                     tuple(actuators), tuple(couplings), tuple(loops), tuple(tendons), filt, provenance=provenance,
                     scene_base=scene_base, keyframes=keys, default_keyframe=default_name if default_name in keys else None,
                     fixed_sum_drives=tuple(fixed_sum_drives), spatial_tendon_drives=tuple(spatial_tendon_drives))
        if file_backed:
            from ..repair import derive_missing_inertia

            # MuJoCo already applied authored mass properties, including zero
            # on fixed bodies. Only fill in properties the source left unspecified.
            ir = derive_missing_inertia(ir, self.f, skip=self.mass_authored_bodies | {world.name})
        return self.f.result(ir)

    def authored_equality_tuning(self, ir):
        # Compiled values equal to MuJoCo's defaults are elided from the IR.
        # Remember explicit authoring at the import boundary, not at probe time.
        for constraint in (*ir.loop_closures, *ir.couplings):
            if constraint.solver_parameters is not None:
                return True
            loc = constraint.source
            row = self.equality_declarations.get((loc.file, loc.line, loc.column)) if loc else None
            if row is None:
                continue
            name, authored = row
            if authored or 'main' in self.equality_defaults:
                return True
            while name is not None:
                if name in self.equality_defaults:
                    return True
                name = self.default_parents.get(name)
        return False

    def index_xml(self):
        from .._mujoco_pid import PLUGIN
        from .._resources import mjcf_has_compiler_asset_dir, mjcf_include_paths, mjcf_include_visit

        todo = [(self.f.path, None, frozenset())]
        seen = set()
        while todo:
            path, include_loc, active = todo.pop()
            self._snapshot(path)
            ancestry, cycle = mjcf_include_visit(path, seen, active)
            if ancestry is None:
                if cycle:
                    self.unindexed_includes.append(include_loc)
                    self.cache_supported = False
                continue
            try:
                root, index = read_xml(path)
            except ExpatError as exc:
                self.xml_errors[path] = exc
                self.cache_supported = False
                if include_loc is not None:
                    self.unindexed_includes.append(include_loc)
                continue  # Native errors remain authoritative; Expat can add column info.
            except (OSError, ValueError):
                self.cache_supported = False
                if include_loc is not None:
                    self.unindexed_includes.append(include_loc)
                continue
            parents = {child: owner for owner in root.iter() for child in owner}
            in_world = {}
            owners = {}
            for item, loc in index.items():
                owner = parents.get(item)
                if owner is not None and owner.tag == 'equality':
                    self.equality_declarations[str(path), loc.line, loc.column] = (
                        item.get('class', 'main'), bool(item.attrib.keys() & {'solref', 'solimp'}))
                if item.tag == 'default':
                    name = item.get('class', 'main')
                    if any(row.attrib.keys() & {'solref', 'solimp'} for row in item.findall('equality')):
                        self.equality_defaults.add(name)
                    if owner is not None and owner.tag == 'default' and item.get('class'):
                        self.default_parents[name] = owner.get('class', 'main')
                if self.material_defaults and item.tag == 'geom' and 'friction' in item.attrib:
                    if owner is not None and owner.tag == 'default':
                        self.friction_defaults.add(owner.get('class', 'main'))
                    else:
                        self.friction_declarations.add(loc)
                if item.tag == 'geom' and item.attrib.keys() & {'mass', 'density'}:
                    if owner is not None and owner.tag == 'default':
                        self.geom_mass_defaults.add(owner.get('class', 'main'))
                    else:
                        self.geom_mass_declarations.add(loc)
                owners[item] = (owner.get("name", "") if owner.tag == "body" else owners[owner]) if owner is not None else "world"
                in_world[item] = item.tag in ("worldbody", "body") or in_world.get(owner, False)
                self.locations[item.tag].append(loc)
                kind = item.tag
                if owner is not None and owner.tag in ("actuator", "equality", "tendon", "sensor"):
                    kind = owner.tag
                elif kind == "freejoint":
                    kind = "joint"
                if (kind in ("geom", "body", "site", "joint") and in_world[item]
                    or kind in ("actuator", "equality", "tendon", "mesh", "material", "texture", "sensor")):
                    self.kind_locations[kind].append((loc, item.get("name", ""), owners[item]))
                if item.get("name") and item.get("name") != item.tag:
                    self.locations[item.get("name")].append(loc)
                if item.tag == "include":
                    try:
                        first, local, chosen = mjcf_include_paths(self.f.path.parent, path.parent, item.get("file"))
                    except ValueError as exc:
                        self.f.add("error", "MJCF_INCLUDE_UNVERIFIED", str(exc), loc,
                                   "Flatten the model or use one unambiguous local include.")
                    else:
                        self._snapshot(first)
                        self._snapshot(local)
                        self.stat_cacheable &= local.parent == self.f.path.parent
                        todo.append((chosen, loc, ancestry))
                if item.tag == "attach":
                    self.attachments.append(loc)
                if mjcf_has_compiler_asset_dir(item):
                    self.stat_cacheable = False
                pid_extension = (item.tag == 'extension' and all(child.get('plugin') == PLUGIN for child in item))
                pid_plugin = (item.tag == 'plugin' and owner is not None and (
                    (owner.tag == 'extension' and item.get('plugin') == PLUGIN)
                    or (owner.tag == 'actuator' and item.get('plugin', PLUGIN) == PLUGIN)))
                if item.tag in {'plugin', 'extension', 'attach', 'model'} and not (pid_extension or pid_plugin):
                    self.cache_supported = False  # Arbitrary plugins can load untracked files.
                known_custom = item.tag == "custom" and len(item) and all(
                    (field.tag == "text" and field.get("name") in {
                        "unienv_sim_explicit_world_tree", "unienv_sim_default_keyframe", "unienv_sim_no_default_keyframe"})
                    or (field.tag == "numeric" and field.get("name") in {"mount_pos", "mount_quat"})
                    for field in item)
                generated_flex = item.tag == "flex" and owner is not None and owner.tag == "deformable"
                if item.tag in {"geom", "flex", "flexcomp", "contact"} and "solmix" in item.attrib:
                    self.f.add("error", "MJCF_REMOVED_SOLMIX", "MuJoCo 4.1 removed per-geom and per-flex solmix", loc,
                               "Remove the attribute. Use the scene-wide option.solmix (average or series); "
                               "use an explicit contact pair or priority to retain particular pair behavior.")
                if item.tag == "option" and item.attrib.keys() & {"solmix", "fricmix"}:
                    self.f.add("warning", "MJCF_SCENE_CONTACT_MIX", "Scene-wide contact mixing is not an asset property", loc,
                               "Set option.solmix and option.fricmix in PhysicsSpec.backends for the destination backend.")
                if item.tag == "spatial":
                    self.unsupported("spatial_tendon", "spatial tendon dynamics are not realized by the portable asset IR", loc)
                elif item.tag in _XML_UNSUPPORTED and not (known_custom or generated_flex or pid_extension or pid_plugin):
                    self.unsupported(_XML_UNSUPPORTED[item.tag], f"<{item.tag}> is not represented in the rigid asset IR", loc)

    def match_locations(self):
        """Map compiled objects to original XML rather than the expanded include text.

        MuJoCo usually returns line 0 for includes. Authored names, owning bodies and
        order disambiguate ordinary unnamed elements. Replicated/generated objects
        that cannot be mapped unambiguously retain an explicit compiled index.
        """
        result = {}
        body_fields = {"geom": self.model.geom_bodyid, "site": self.model.site_bodyid,
                       "joint": self.model.jnt_bodyid}
        for kind, by_id in self.spec_by_id.items():
            hits = defaultdict(list)
            for loc, name, owner in self.kind_locations[kind]:
                hits[name or owner if kind in body_fields else name].append((loc, name, owner))
            claims = set()
            for i, item in sorted(by_id.items()):
                line = re.search(r"\bline ([1-9]\d*)", item.info)
                line = int(line[1]) if line else None
                name = item.name
                owner = self.names["body"][body_fields[kind][i]] if kind in body_fields else None
                candidates = [loc for loc, authored, parent in hits[name or owner if kind in body_fields else name]
                              if loc not in claims and authored == name
                              and (line is None or loc.line == line)
                              and (owner is None or name or parent == owner)]
                if len(candidates) == 1 or (candidates and not name):
                    result[kind, i] = loc = candidates[0]
                    claims.add(loc)
                else:
                    result[kind, i] = Location(f"mujoco/{kind}[{i}]" + (f"[@name={name!r}]" if name else ""), line)
        if self.locations["worldbody"]:
            result["body", 0] = self.locations["worldbody"][0]
        return result

    def loc(self, kind, i):
        return self.native_locations.get((kind, i), Location(f"mujoco/{kind}[{i}]"))

    def unsupported(self, feature, message, loc, *, collision_exact=None):
        self.f.loss("UNSUPPORTED_ELEMENT", feature, message, loc,
                    "Remove this feature or use the original MJCF for backend-specific behavior.",
                    collision_exact=collision_exact)

    def object_names(self, kind, count):
        attr = self.mj.mjtObj.__members__[f"mjOBJ_{'EQUALITY' if kind == 'equality' else kind.upper()}"]
        names = [self.mj.mj_id2name(self.model, attr, i) for i in range(count)]
        used = set(filter(None, names))
        return [n or name_for(f"__mj_{kind}_{i}", used) for i, n in enumerate(names)]

    def geom_mass_authored(self, i):
        if self.loc("geom", i) in self.geom_mass_declarations:
            return True
        geom = self.spec_by_id["geom"].get(i)
        if geom is None:
            return False
        # Compiled effective values also handle generated or replicated geoms
        # that have no unambiguous location in the XML.
        if np.isfinite(geom.mass) or geom.density != 1000.:
            return True
        return self.has_default(geom, self.geom_mass_defaults)

    def has_default(self, geom, defaults):
        name = geom.classname.name if geom.classname is not None else 'main'
        while name is not None:
            if name in defaults:
                return True
            name = self.default_parents.get(name)
        return False

    def links_and_joints(self):
        m = self.model
        links, joints = [], []
        geoms = defaultdict(list)
        for i, body in enumerate(m.geom_bodyid):
            geoms[int(body)].append(i)
        # Compiled body IDs are depth-first; several joints in a body are evaluated in authored order.
        for i, name in enumerate(self.names["body"]):
            self.current = body_loc = self.loc("body", i)
            if i:
                parent = self.names["body"][m.body_parentid[i]]
                pose = Pose(vec(m.body_pos[i]), vec(m.body_quat[i]))
                start, count = int(m.body_jntadr[i]), int(m.body_jntnum[i])
                if not count:
                    joints.append(Joint(name_for(f"__mj_fixed_{name}", self.joint_names_used), "fixed", parent, name, pose,
                                        source=self.f.source(body_loc)))
                if count > 1:
                    self.f.add("info", "MJCF_MULTI_JOINT_BODY", f"inserted {count-1} massless intermediate link(s)", self.current,
                               "The intermediate links share the authored body's frame at the reference configuration.")
                for index in range(start, start + count):
                    last = index == start + count - 1
                    child = name if last else name_for(f"{_VIRTUAL_LINK_PREFIX}{name}_{index-start+1}", self.body_names_used)
                    joints.append(self.joint(index, parent, child, pose))
                    if not last:
                        links.append(Link(child, source=self.f.source(self.loc("joint", index))))
                    parent, pose = child, Pose()
                if m.body_mocapid[i] >= 0:
                    self.unsupported("mocap", "mocap body is represented as a fixed link", self.current)
            inertial = None
            spec_body = self.spec_by_id["body"].get(i)
            authored = spec_body is not None and spec_body.explicitinertial
            if m.body_mass[i] > 0:
                R = rotation(m.body_iquat[i])
                I = (R * m.body_inertia[i]) @ R.T
                inertia_from_geom = int(self.spec.compiler.inertiafromgeom) == 1
                inertial = Inertial(float(m.body_mass[i]), vec(m.body_ipos[i]), tensor_components(I),
                                    "file" if authored and not inertia_from_geom else "computed")
                if self.material_defaults and any(self.geom_mass_authored(g) for g in geoms[i]):
                    inertial = replace(inertial, source='file')
            elif authored or any(self.geom_mass_authored(g) for g in geoms[i]):
                self.mass_authored_bodies.add(name)
            visuals, collisions = [], []
            for g in geoms[i]:
                self.current = self.loc("geom", g)
                self.geom(g, visuals, collisions)
            if collisions:
                self.collision_bodies.add(i)
                self.link_groups[name] = {g.groups[0] for g in collisions}
            links.append(Link(name, inertial, tuple(visuals), tuple(collisions), self.f.source(body_loc),
                              gravity_compensation=float(m.body_gravcomp[i])))
        return links, joints

    def joint(self, i, parent, child, pose):
        m, enums = self.model, self.mj.mjtJoint
        kind = {enums.mjJNT_FREE: "floating", enums.mjJNT_BALL: "spherical", enums.mjJNT_SLIDE: "prismatic",
                enums.mjJNT_HINGE: "revolute" if m.jnt_limited[i] else "continuous"}[enums(int(m.jnt_type[i]))]
        routed = bool(m.jnt_actgravcomp[i])
        force = vec(m.jnt_actfrcrange[i]) if m.jnt_actfrclimited[i] else None
        effort = max(map(abs, force)) if force is not None else None
        limits = None
        if m.jnt_limited[i] or effort is not None:
            lo, hi = vec(m.jnt_range[i]) if m.jnt_limited[i] else (-float("inf"), float("inf"))
            signed = force if routed and force is not None and force[0] != -force[1] else None
            limits = JointLimits(lo, hi, effort, effort_range=signed)
        axis = vec(m.jnt_axis[i]) if kind not in ("floating", "spherical") else (0., 0., 1.)
        ref = float(m.qpos0[m.jnt_qposadr[i]]) if kind not in ("floating", "spherical") else 0.
        dof = m.jnt_dofadr[i]
        scalar = kind in SCALAR_JOINT_TYPES
        stiffness = float(m.jnt_stiffness[i]) if scalar else 0.
        springref = float(m.qpos_spring[m.jnt_qposadr[i]]) if scalar else 0.
        if (not scalar and m.jnt_stiffness[i]) or np.any(m.jnt_stiffnesspoly[i]):
            self.unsupported("joint_spring", "multi-DoF and nonlinear springs are native-only", self.loc("joint", i))
        if np.any(m.dof_dampingpoly[dof]):
            self.unsupported("joint_passive_force", "nonlinear joint damping is native-only", self.loc("joint", i))
        return Joint(self.names["joint"][i], kind, parent, child, pose, axis, limits, float(m.dof_damping[dof]),
                     float(m.dof_frictionloss[dof]), float(m.dof_armature[dof]), ref, vec(m.jnt_pos[i]),
                     self.f.source(self.loc("joint", i)), actuator_gravity_compensation=routed,
                     stiffness=stiffness, springref=springref)

    def geom(self, i, visuals, collisions):
        m, G = self.model, self.mj.mjtGeom
        name = self.names["geom"][i]
        xyz = vec(m.geom_size[i]); x, y, z = xyz
        typ = G(int(m.geom_type[i]))
        pose = Pose(vec(m.geom_pos[i]), vec(m.geom_quat[i]))
        contact = int(m.geom_contype[i]), int(m.geom_conaffinity[i])
        if typ == G.mjGEOM_MESH:
            meshid = int(m.geom_dataid[i])
            shape = self.mesh(meshid)
            if shape is None:
                if any(contact):
                    self.unsupported("collision_geometry", "colliding mesh omitted", self.current, collision_exact=False)
                return
            mesh_spec = self.spec_by_id["mesh"].get(meshid)
            if any(contact) and mesh_spec is not None and 0 < mesh_spec.maxhullvert < m.mesh_vertnum[meshid]:
                self.f.loss("UNSUPPORTED_ELEMENT", "mesh_collision", "native convex hull vertex cap is not retained",
                            self.current, "Remove maxhullvert or use the original MJCF.",
                            action="approximated", collision_exact=False)
            # Compilation recenters and rotates mesh vertex data, and bakes the inverse
            # adjustment into geom_pos/quat. Remove it when keeping the authored mesh file.
            pose = compose_pose(pose, inverse(Pose(vec(m.mesh_pos[meshid]), vec(m.mesh_quat[meshid]))))
        elif typ == G.mjGEOM_BOX:
            shape = Box((2*x, 2*y, 2*z))
        elif typ == G.mjGEOM_SPHERE:
            shape = Sphere(x)
        elif typ == G.mjGEOM_ELLIPSOID:
            shape = Ellipsoid(xyz)
        elif typ == G.mjGEOM_CAPSULE:
            shape = Capsule(x, 2*y)
        elif typ == G.mjGEOM_CYLINDER:
            shape = Cylinder(x, 2*y)
        elif typ == G.mjGEOM_PLANE:
            shape = Plane((2*x, 2*y))
        else:
            self.unsupported("geometry", f"{typ.name} cannot be represented as a rigid IR geometry", self.current,
                             collision_exact=False if any(contact) else None)
            return
        if any(contact):
            group = f"mjcf:{contact[0]:x}/{contact[1]:x}"
            self.groups.setdefault(contact, group)
            params = ContactParams(float(m.geom_friction[i, 0]), backends={"mujoco": {
                "friction": vec(m.geom_friction[i]), "solref": vec(m.geom_solref[i]), "solimp": vec(m.geom_solimp[i]),
                "condim": int(m.geom_condim[i]), "margin": float(m.geom_margin[i]), "gap": float(m.geom_gap[i]),
                "priority": int(m.geom_priority[i]),
            }})
            if (self.material_defaults and self.current not in self.friction_declarations
                    and (spec_geom := self.spec_by_id['geom'].get(i)) is not None
                    and not self.has_default(spec_geom, self.friction_defaults)
                    and m.geom_friction[i, 0] == 1.):
                params.backends['mujoco'].pop('friction')
                params = replace(params, friction=None)
            # MJCF mesh geoms collide as convex hulls, regardless of the mesh
            # surface or its inertia integration mode. Keep that authored intent.
            collisions.append(CollisionGeom(name, shape, pose, params, (group,),
                                            mesh_approximation="convex_hull" if typ == G.mjGEOM_MESH else None,
                                            source=self.f.source(self.current)))
        if m.geom_group[i] < 3:
            rgba = vec(m.geom_rgba[i])
            mat_id = int(m.geom_matid[i])
            if mat_id >= 0:
                material = self.material(mat_id)
                if rgba != (0.5, 0.5, 0.5, 1.):
                    material = replace(material, base_color=rgba, alpha_mode="blend" if rgba[3] < 1 else material.alpha_mode)
            else:
                material = PBRMaterial(base_color=rgba, alpha_mode="blend" if rgba[3] < 1 else "opaque", source=self.f.source(self.current))
            if material.base_color[3] > 0:
                visuals.append(VisualGeom(name, shape, pose, material, self.f.source(self.current)))

    def model_path(self, address):
        if address < 0:
            return None
        path = Path(os.fsdecode(self.paths[address:self.paths.index(b"\0", address)]))
        if not path.is_absolute():
            path = self.f.path.parent / path
        return os.path.relpath(path, self.f.path.parent)

    def mesh(self, i):
        if i not in self.geometry:
            m = self.model
            path = self.model_path(m.mesh_pathadr[i])
            spec = self.spec_by_id["mesh"].get(i)
            if path is None:
                self.unsupported("inline_mesh", "inline mesh has no source file to reference", self.loc("mesh", i))
                self.geometry[i] = None
            else:
                ref = Pose()
                if spec is not None:
                    ref = Pose(vec(spec.refpos), vec(spec.refquat / np.linalg.norm(spec.refquat)))
                # Open CAD parts may intentionally request surface integration.
                # MuJoCo's asset compiler uses it even for zero-mass visuals.
                mode = spec.inertia.name.removeprefix("mjMESH_INERTIA_").lower() if spec is not None else None
                self.geometry[i] = Mesh(path, vec(m.mesh_scale[i]), ref, mode)
        return self.geometry[i]

    def texture(self, i):
        if i not in self.textures:
            m = self.model
            tex = self.spec_by_id["texture"].get(i)
            loc = self.loc("texture", i)
            path = self.model_path(m.tex_pathadr[i])
            if path is None or m.tex_type[i] != int(self.mj.mjtTexture.mjTEXTURE_2D):
                self.unsupported("texture", "procedural, embedded, or cube texture cannot be referenced as a 2-D file", loc)
                path = None
            elif tex is not None and (tex.hflip or tex.vflip):
                self.f.loss("UNSUPPORTED_ELEMENT", "texture_transform", "texture flip not represented; using the unflipped file",
                            loc, "Bake the flip into a separate texture file.", action="approximated")
            self.textures[i] = path
        return self.textures[i]

    def material(self, i):
        if i not in self.materials:
            m = self.model
            r = self.mj.mjtTextureRole
            ids = m.mat_texid[i]

            def layer(*roles):
                return next((self.texture(int(ids[role])) for role in map(int, roles) if role < len(ids) and ids[role] >= 0), None)

            rgba = vec(m.mat_rgba[i])
            orm = layer(r.mjTEXROLE_ORM)
            opacity = layer(r.mjTEXROLE_OPACITY)
            metallic = layer(r.mjTEXROLE_METALLIC)
            emissive = layer(r.mjTEXROLE_EMISSIVE)
            emission = float(m.mat_emission[i])
            if emissive:
                self.f.loss("UNSUPPORTED_ELEMENT", "emissive_exposure", "emissive layer alpha (exposure weight) is not represented",
                            self.loc("material", i), "Use the RGB emissive texture for glTF-style emission.", action="approximated")
            if m.mat_texuniform[i] or not np.allclose(m.mat_texrepeat[i], 1):
                self.f.loss("UNSUPPORTED_ELEMENT", "texture_transform", "texture tiling is not represented in the IR",
                            self.loc("material", i), "Bake texture tiling into mesh UVs.", action="approximated")
            self.materials[i] = PBRMaterial(
                name=self.mj.mj_id2name(m, self.mj.mjtObj.mjOBJ_MATERIAL, i) or "", base_color=rgba,
                base_color_texture=layer(r.mjTEXROLE_RGBA, r.mjTEXROLE_RGB),
                metallic=float(m.mat_metallic[i]) if m.mat_metallic[i] >= 0 else (1. if (metallic or orm) else 0.),
                roughness=float(m.mat_roughness[i]) if m.mat_roughness[i] >= 0 else 1.,
                metallic_roughness_texture=orm, normal_texture=layer(r.mjTEXROLE_NORMAL),
                occlusion_texture=layer(r.mjTEXROLE_OCCLUSION) or orm,
                emissive=(1., 1., 1.) if emissive else tuple(min(1., emission * c) for c in rgba[:3]),
                emissive_texture=emissive,
                alpha_mode="blend" if rgba[3] < 1 or opacity or ids[int(r.mjTEXROLE_RGBA)] >= 0 else "opaque",
                metallic_texture=metallic, roughness_texture=layer(r.mjTEXROLE_ROUGHNESS),
                opacity_texture=opacity, source=self.f.source(self.loc("material", i)))
        return self.materials[i]

    def actuators(self, tendons, couplings):
        m, mj = self.model, self.mj
        tendons = {t.name: t for t in tendons}
        scalar_types = (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))
        joint_types = dict(zip(self.names["joint"], m.jnt_type))
        out, fixed_sum, spatial = [], [], []
        for i, name in enumerate(self.names["actuator"]):
            self.current = self.loc("actuator", i)
            source = int(m.actuator_trnid[i, 0])
            trn = m.actuator_trntype[i]
            if m.actuator_plugin[i] >= 0:
                from .._mujoco_pid import read_pid

                try:
                    gear, controls, pid = read_pid(m, i, allow_packed_control=True)
                except ValueError as exc:
                    self.unsupported('actuator', f'plugin actuator {name!r}: {exc}', self.current, collision_exact=True)
                    continue
                out.append(Actuator(name, self.names['joint'][source], 'pid', pid.kp * gear**2, pid.kd * gear**2,
                                    max(map(abs, pid.force_range)) * abs(gear) if pid.force_range else None,
                                    ctrl_range=controls, gear=gear, source=self.f.source(self.current), pid=pid))
                continue
            tendon_name = (self.names["tendon"][source]
                           if trn == int(mj.mjtTrn.mjTRN_TENDON) and source >= 0 else None)
            if (m.actuator_dyntype[i] != int(mj.mjtDyn.mjDYN_NONE) or m.actuator_gaintype[i] != int(mj.mjtGain.mjGAIN_FIXED)
                or m.actuator_biastype[i] not in (int(mj.mjtBias.mjBIAS_NONE), int(mj.mjtBias.mjBIAS_AFFINE))):
                message = f"actuator {name!r}: only stateless motors and affine servos are represented"
                if tendon_name is not None:
                    self.unsupported("tendon_actuator", f"{message} (tendon {tendon_name!r})", self.current, collision_exact=True)
                else:
                    self.unsupported("actuator", message, self.current, collision_exact=True)
                continue
            slope, offset = 1., 0.
            if trn in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT)) and source >= 0:
                joint = self.names["joint"][source]
            elif tendon_name is not None:
                tendon = tendons.get(tendon_name)
                if tendon is None:
                    from .._spatial_tendon_mjcf import read_spatial_servo

                    try:
                        if not (m.actuator(i).name and m.tendon(source).name):
                            raise ValueError('spatial tendon and actuator must have authored names')
                        spatial.append(SpatialTendonDrive(name, tendon_name, *read_spatial_servo(m, i),
                                                          source=self.f.source(self.current)))
                        problem = 'spatial position drive is metadata only in portable IR; native MJCF is required'
                    except ValueError as exc:
                        problem = str(exc)
                    self.unsupported('tendon_actuator', f'actuator {name!r}: tendon {tendon_name!r}: {problem}',
                                     self.current, collision_exact=True)
                    continue
                terms = tendon.joint_terms()
                pair = next((c for c in couplings if {c.follower, c.leader} == terms.keys()), None)
                if len(terms) == 1:
                    joint, slope = next(iter(terms.items()))
                elif len(terms) == 2 and pair is not None:
                    joint = pair.leader
                    slope = terms[joint] + terms[pair.follower] * pair.multiplier
                    offset = terms[pair.follower] * pair.offset
                else:
                    if len(terms) > 1 and all(joint_types[j] in scalar_types for j in terms):
                        from .._fixed_sum_mjcf import read_tendon_position_servo

                        # Preserve exact native position servo metadata; legacy and
                        # generic conversion still cannot realize this drive.
                        try:
                            gear, kp, kd, ctrl, force = read_tendon_position_servo(m, i)
                            fixed_sum.append(FixedSumDrive(name, tendon_name, tuple(terms.items()), gear, kp, kd,
                                                          ctrl, force, self.f.source(self.current)))
                        except ValueError as exc:
                            self.unsupported('tendon_actuator', f'actuator {name!r}: tendon {tendon_name!r}: {exc}',
                                             self.current, collision_exact=True)
                            continue
                    self.unsupported("tendon_actuator", f"actuator {name!r}: tendon {tendon_name!r} does not reduce to one scalar "
                                     "coordinate (requires one joint or two joints with an explicit affine coupling)", self.current, collision_exact=True)
                    continue
                if not slope or joint_types.get(joint) not in scalar_types:
                    self.unsupported("tendon_actuator", f"actuator {name!r}: tendon {tendon_name!r} has no nonzero scalar "
                                     "transmission along its joint equality", self.current, collision_exact=True)
                    continue
                self.f.loss("MJCF_TENDON_TRANSMISSION_REDUCED", "tendon_actuator", f"actuator {name!r}: tendon {tendon_name!r} "
                            f"transmission reduced to joint {joint!r} on its equality manifold", self.current,
                            "Use the original MJCF if force distribution away from the equality manifold matters.",
                            action="approximated")
            else:
                self.unsupported("actuator", "only scalar joint or reducible fixed-tendon transmissions are represented", self.current, collision_exact=True)
                continue
            if joint_types.get(joint) not in scalar_types:
                self.unsupported("actuator", f"actuator {name!r} does not drive a scalar joint", self.current, collision_exact=True)
                continue
            b0, b1, b2 = (vec(m.actuator_biasprm[i, :3]) if m.actuator_biastype[i] == int(mj.mjtBias.mjBIAS_AFFINE) else (0.,)*3)
            source_gear = float(m.actuator_gear[i, 0]); gain = float(m.actuator_gainprm[i, 0])
            gear = source_gear * slope
            b0 += b1 * source_gear * offset
            kp, kd, scale = -b1, -b2, 1.
            if kp:
                kind, scale = "position", gain / kp
            elif kd:
                kind, scale = "velocity", gain / kd
            else:
                kind = "effort"
            try:
                addr = scalar_control_address(m, i, kind)
                if not all(np.isfinite((source_gear, gain, b0, b1, b2, gear))) or not gear or not gain:
                    raise ValueError('scalar affine drive has no finite nonzero gear and input gain')
            except ValueError as exc:
                self.unsupported('tendon_actuator' if tendon_name is not None else 'actuator',
                                 f'actuator {name!r}: {exc}', self.current, collision_exact=True)
                continue
            force = float(np.abs(m.actuator_forcerange[i]).max() * abs(gear)) if m.actuator_forcelimited[i] else None
            if m.actuator_forcelimited[i] and m.actuator_forcerange[i, 0] != -m.actuator_forcerange[i, 1]:
                self.f.loss("UNSUPPORTED_ELEMENT", "actuator_force_range", "asymmetric force limit reduced to a magnitude",
                            self.current, "Use a symmetric range for equivalent bidirectional limits.", action="approximated")
            spec = self.spec_by_id["actuator"].get(i)
            if spec is not None and (spec.delay or spec.armature or np.any(spec.damping)):
                self.unsupported("actuator_dynamics", "actuator delay, armature or passive damping was not converted", self.current, collision_exact=True)
            out.append(Actuator(name, joint, kind, kp * gear**2, kd * gear**2, force,
                                ctrl_range=vec(m.actuator_ctrlrange[addr]) if m.actuator_ctrllimited[addr] else None,
                                gear=gear, effort_gain=gain if kind == "effort" else 1., control_scale=scale, effort_bias=b0 * gear,
                                source=self.f.source(self.current), tendon=tendon_name))
        return out, fixed_sum, spatial

    def equalities(self, tendons):
        m, mj = self.model, self.mj
        tendons = {t.name: t for t in tendons}
        couplings, loops = [], []
        if self.names["equality"]:
            default_spec = mj.MjSpec()
            default = default_spec.add_equality()
        for i, name in enumerate(self.names["equality"]):
            self.current = self.loc("equality", i)
            typ = m.eq_type[i]
            a, b = int(m.eq_obj1id[i]), int(m.eq_obj2id[i])
            data = m.eq_data[i]
            ref, imp = vec(m.eq_solref[i]), vec(m.eq_solimp[i])
            solver = (EqualitySolverParameters(ref, imp)
                      if ref != vec(default.solref) or imp != vec(default.solimp) else None)
            if not m.eq_active0[i] or m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_EQUALITY):
                self.unsupported("inactive_equality", "inactive equality constraint was not imported", self.current)
            elif typ == int(mj.mjtEq.mjEQ_JOINT):
                if b >= 0 and np.any(data[2:5]):
                    self.unsupported("joint_equality", "nonlinear joint equality cannot be expressed as a linear coupling", self.current)
                    continue
                offset = float(data[0] + m.qpos0[m.jnt_qposadr[a]])
                multiplier = float(data[1]) if b >= 0 else 0.
                if b >= 0:
                    offset -= multiplier * m.qpos0[m.jnt_qposadr[b]]
                couplings.append(JointCoupling(self.names["joint"][a], self.names["joint"][b] if b >= 0 else None,
                                               multiplier, float(offset), self.f.source(self.current), solver))
            elif typ == int(mj.mjtEq.mjEQ_TENDON):
                names = [self.names["tendon"][j] for j in (a, b) if j >= 0]
                label = f"tendon equality {name!r} ({', '.join(names)})"
                terms = defaultdict(float)
                if any(n not in tendons for n in names):
                    self.unsupported("tendon_equality", f"{label}: spatial tendon equality is unsupported", self.current)
                    continue
                if b >= 0 and np.any(data[2:5]):
                    self.unsupported("tendon_equality", f"{label}: nonlinear tendon polynomial is unsupported", self.current)
                    continue
                slope = float(data[1]) if b >= 0 else 0.
                length = float(data[0] + m.tendon_length0[a] - (slope * m.tendon_length0[b] if b >= 0 else 0.))
                for joint, coef in tendons[names[0]].joints:
                    terms[joint] += coef
                if b >= 0:
                    for joint, coef in tendons[names[1]].joints:
                        terms[joint] -= slope * coef
                terms = {joint: coef for joint, coef in terms.items() if coef}
                if not terms and length == 0:
                    continue  # identically satisfied
                if not 1 <= len(terms) <= 2:
                    self.unsupported("tendon_equality", f"{label}: equation must reduce to one or two scalar joints", self.current)
                    continue
                follower = max(terms, key=lambda joint: abs(terms[joint]))
                leader = next((joint for joint in terms if joint != follower), None)
                couplings.append(JointCoupling(follower, leader, -terms[leader] / terms[follower] if leader else 0.,
                                               length / terms[follower], self.f.source(self.current), solver))
            elif typ in (int(mj.mjtEq.mjEQ_CONNECT), int(mj.mjtEq.mjEQ_WELD)):
                kind = "point" if typ == int(mj.mjtEq.mjEQ_CONNECT) else "weld"
                if kind == "weld" and data[10] == 0:
                    kind = "point"  # MuJoCo disables the rotational component when torquescale is zero.
                if m.eq_objtype[i] == int(mj.mjtObj.mjOBJ_SITE):
                    pa, pb = (Pose(vec(m.site_pos[s]), vec(m.site_quat[s])) for s in (a, b))
                    a, b = int(m.site_bodyid[a]), int(m.site_bodyid[b])
                elif typ == int(mj.mjtEq.mjEQ_CONNECT):
                    pa, pb = Pose(vec(data[:3])), Pose(vec(data[3:6]))
                else:
                    pa, pb = Pose(vec(data[3:6]), vec(data[6:10])), Pose(vec(data[:3]))
                loops.append(LoopClosure(name, self.names["body"][a], self.names["body"][b], pa, pb, kind, self.f.source(self.current), solver))
            else:
                self.unsupported("equality", f"equality type {mj.mjtEq(int(typ)).name} is not represented", self.current)
        return couplings, loops

    def tendons(self):
        m = self.model
        out = []
        for i, name in enumerate(self.names["tendon"]):
            self.current = self.loc("tendon", i)
            start, count = int(m.tendon_adr[i]), int(m.tendon_num[i])
            ids = range(start, start + count)
            if not all(m.wrap_type[j] == int(self.mj.mjtWrap.mjWRAP_JOINT) for j in ids):
                # Includes and generated specs may not have a reliable raw XML source location.
                if not self.locations.get(name) or not any("/spatial" in p.element for p in self.locations[name]):
                    self.unsupported("spatial_tendon", "spatial tendon dynamics are not realized by the portable asset IR", self.current)
                continue
            if (m.tendon_armature[i] or m.tendon_frictionloss[i] or np.any(m.tendon_stiffnesspoly[i])
                or np.any(m.tendon_dampingpoly[i])):
                self.unsupported("tendon_passive_force", f"tendon {name!r}: armature, friction or nonlinear forces were not converted",
                                 self.current)
            out.append(Tendon(name, tuple((self.names["joint"][m.wrap_objid[j]], float(m.wrap_prm[j])) for j in ids),
                              float(m.tendon_stiffness[i]), float(m.tendon_damping[i]),
                              vec(m.tendon_range[i]) if m.tendon_limited[i] else None,
                              vec(m.tendon_lengthspring[i]), self.f.source(self.current)))
        return out

    def collision_filter(self):
        m, mj = self.model, self.mj
        # A link with mixed signatures must opt in per geom, not inherit all its geoms' groups.
        groups = {name: tuple(link for link, members in self.link_groups.items() if members == {name})
                  for name in self.groups.values()}
        # One (mutually exclusive) group per complete mask signature. Independent groups
        # per bit cannot express MuJoCo's OR of the two directed compatibility tests.
        exclusions = []
        for (ta, aa), (tb, ab) in combinations_with_replacement(self.groups, 2):
            if not ((ta & ab) or (tb & aa)) or m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_CONTACT):
                exclusions.append((self.groups[ta, aa], self.groups[tb, ab]))
        pairs = {(int(sig) >> 16, int(sig) & 0xffff) for sig in m.exclude_signature}
        parent_collisions = bool(m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT))
        # Fixed descendants inherit the collision behavior of their nearest moving body.
        for a, b in combinations(sorted(self.collision_bodies), 2):
            wa, wb = int(m.body_weldid[a]), int(m.body_weldid[b])
            if (wa == wb or (not parent_collisions and wa and wb and
                (wa == m.body_weldid[m.body_parentid[wb]] or wb == m.body_weldid[m.body_parentid[wa]]))):
                pairs.add((a, b))
        names = self.names["body"]
        # Pairs encode the fully resolved native parent policy (weld tree,
        # plus the special exemption for the world weld island). Leaving
        # implicit IR tree-parent pruning on would wrongly exclude base/child
        # pairs that the standalone native file allows.
        return CollisionFilter(groups, tuple(exclusions), tuple((names[a], names[b]) for a, b in sorted(pairs)), True)
