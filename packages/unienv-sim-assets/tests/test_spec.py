from hashlib import sha256
import json

import pytest

from unienv_sim_assets.spec import package_digest, package_json, read_lock, read_spec


REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
HASH = "a" * 64
PART = f"hf://unienv-sim-assets/robots/parts/eefs/gripper@0.1.0#sha256:{HASH}"
SPEC = f'''id = "robots/parts/eefs/gripper"
version = "0.1.0"
kind = "eef"
[interface]
role = "eef"
frames.tcp = {{ link = "tip", pose = [0, 0, 0.1, 1, 0, 0, 0] }}
[sources]
"*" = "gripper.xml"
mjx = {{file = "simpler.xml", strict = false}}
"ovphysx:physics" = {{file = "hulls.xml", strict = false}}
[variants.mjx]
limit = "upstream collision pair unavailable"
found = {{url = "github:google-deepmind/mujoco_menagerie", rev = "{REV}", path = "gripper/mjx.xml"}}
[variants."ovphysx:physics"]
limit = "GPU convex hull vertex cap"
generated = {{tool = "variants.hull_simplify", version = "1", params = {{max_vertices = 64}}}}
[[external]]
name = "menagerie"
url = "github:google-deepmind/mujoco_menagerie"
rev = "{REV}"
path = "gripper"
mount = "."
include = ["gripper.xml", "assets/**", "LICENSE"]
[files]
"simpler.xml" = "repo:files/simpler.xml"
[licenses]
"assets/**" = "CC-BY-4.0"
"**" = "BSD-2-Clause"
[attribution]
notices = ["LICENSE"]
[parity]
required = ["mujoco", "genesis"]
[metadata]
tags = ["gripper"]
'''


def test_read_package_spec(tmp_path):
    path = tmp_path / "package.toml"
    path.write_text(SPEC)
    spec = read_spec(path)
    assert spec.id == "robots/parts/eefs/gripper" and spec.kind == "eef"
    assert str(spec.version) == "0.1.0"
    assert spec.sources["mjx"] == {"file": "simpler.xml", "strict": False}
    assert spec.variants["mjx"]["found"]["rev"] == REV
    assert spec.variants["ovphysx:physics"]["generated"]["params"] == {"max_vertices": 64}
    assert spec.external[0].rev == REV and spec.external[0].mount == "."
    assert spec.external[0].include == ("gripper.xml", "assets/**", "LICENSE")
    assert tuple(spec.licenses) == ("assets/**", "**")
    assert spec.attribution == {"notices": ["LICENSE"]}
    assert spec.parity == {"required": ["mujoco", "genesis"]}
    assert spec.metadata == {"tags": ["gripper"]}
    assert spec.interface["frames"]["tcp"]["link"] == "tip"
    assert spec.composition is None


def test_assembled_recipe_without_supplied_sources(tmp_path):
    path = tmp_path / "package.toml"
    path.write_text('''id = "robots/assembled/arm__gripper"
version = "1.2.3"
kind = "assembled"
[composition]
root = "arm"
parts = {arm = "robots/parts/arms/arm@^0.1", eef = "robots/parts/eefs/gripper@^0.1"}
mounts = [{child = "eef", parent = "arm", at = "flange", prefix = "g_"}]
''')
    spec = read_spec(path)
    assert spec.composition["mounts"][0]["at"] == "flange"
    assert spec.sources == {} and spec.interface is None


@pytest.mark.parametrize("old,new,error", [("robots/parts/eefs/gripper", "robots/eefs/gripper", "does not match"),
                                           ("0.1.0", "0.1", "semantic version"),
                                           (REV, "main", "full Git commit"),
                                           ("repo:files/simpler.xml", "repo:../secret.xml", "relative POSIX")])
def test_reject_invalid_spec(tmp_path, old, new, error):
    path = tmp_path / "package.toml"
    path.write_text(SPEC.replace(old, new))
    with pytest.raises(ValueError, match=error):
        read_spec(path)


@pytest.mark.parametrize("old,new,error", [("strict = false", "strict = true", "strict = false"),
                                            ('version = "1", ', "", "generated.version"),
                                            ('[variants.mjx]', '[variants."mjx:render"]', "physics source key"),
                                            ('generated =', 'made_by =', 'exactly one')])
def test_reject_invalid_variant(tmp_path, old, new, error):
    path = tmp_path / "package.toml"
    path.write_text(SPEC.replace(old, new, 1))
    with pytest.raises(ValueError, match=error):
        read_spec(path)


def test_lock_digest_covers_variant_provenance(tmp_path):
    path = tmp_path / "package.toml"
    path.write_text(SPEC)
    staged = package_json(read_spec(path))
    assert json.loads(staged)["variants"]["ovphysx:physics"]["generated"]["params"] == {"max_vertices": 64}
    metadata_hash = sha256(staged).hexdigest()
    before = package_digest({"manifest.json": HASH, "package.json": metadata_hash})
    assert before == package_digest({"package.json": metadata_hash, "manifest.json": HASH})
    path.write_text(SPEC.replace("max_vertices = 64", "max_vertices = 32"))
    after = package_digest({"manifest.json": HASH, "package.json": sha256(package_json(read_spec(path))).hexdigest()})
    assert after != before


def test_read_lock(tmp_path):
    lock = tmp_path / "package.lock.json"
    data = {"files": {"manifest.json": HASH, "package.json": HASH, "composition.json": HASH},
            "external": {"menagerie": {"rev": REV, "files": {"gripper.xml": HASH}}},
            "parts": {"eef": PART}, "digest": f"sha256:{HASH}"}
    lock.write_text(json.dumps(data))
    parsed = read_lock(lock)
    assert parsed.files == data["files"] and parsed.digest == data["digest"]
    assert parsed.external["menagerie"].rev == REV
    assert parsed.external["menagerie"].files == {"gripper.xml": HASH}
    assert parsed.parts == data["parts"]
    data["parts"] = {"eef": "robots/parts/eefs/gripper@^0.1"}
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="exact part reference"):
        read_lock(lock)


ALIAS_TARGET = 'hf://UniEnvOrg/unienv-sim-assets/objects/abo/original@1.2.3'
ALIAS_SPEC = f'''id = "objects/abo/copy"
kind = "object"
[alias]
of = "{ALIAS_TARGET}"
'''


@pytest.mark.parametrize('extra', ['[sources]', '[variants]', 'external = []', '[composition]', '[physics]',
                                   '[files]\n"box.xml" = "repo:box.xml"', '[metadata]\nscale = 0.5',
                                   'scale = false', 'scale = -1', 'scale = nan', 'scale = inf', 'scale = 0',
                                   'mass = false', 'mass = 0', 'mass = nan', 'mass = inf',
                                   'mass = 1.0\n[metadata]\nmass = 0.5'])
def test_invalid_alias_fields(tmp_path, extra):
    path = tmp_path / 'package.toml'
    path.write_text(extra + '\n' + ALIAS_SPEC if extra.startswith('external') else ALIAS_SPEC + extra)
    with pytest.raises(ValueError, match='alias'):
        read_spec(path)


@pytest.mark.parametrize('bad', [ALIAS_SPEC.replace('@1.2.3', '@^1.2'),
                                 ALIAS_SPEC.replace('hf://UniEnvOrg/unienv-sim-assets/', ''),
                                 ALIAS_SPEC.replace('object', 'scene')])
def test_invalid_alias_target_or_kind(tmp_path, bad):
    path = tmp_path / 'package.toml'
    path.write_text(bad)
    with pytest.raises(ValueError):
        read_spec(path)


def test_alias_lock_and_recipe_digest(tmp_path):
    path = tmp_path / 'package.toml'
    lock = tmp_path / 'package.lock.json'
    parts = {'alias': ALIAS_TARGET + '#sha256:' + HASH}
    digests = set()
    for extra in ('', 'scale = 0.5', 'scale = 0.5\nmass = 0.3'):
        path.write_text(ALIAS_SPEC + extra)
        spec = read_spec(path)
        assert spec.alias['scale'] == (.5 if extra else 1.)
        if 'mass' in extra:
            assert spec.metadata['mass'] == spec.alias['mass'] == .3
        files = {'package.json': sha256(package_json(spec)).hexdigest()}
        digest = package_digest(files, alias_parts=parts)
        digests.add(digest)
    assert len(digests) == 3
    lock.write_text(json.dumps({'files': files, 'digest': digest, 'parts': parts}))
    assert read_lock(lock).parts == parts
    lock.write_text(json.dumps({'files': files, 'digest': digest, 'parts': {'alias': ALIAS_TARGET}}))
    with pytest.raises(ValueError, match='digest'):
        read_lock(lock)
