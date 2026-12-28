"""Plan the public live asset catalogue independently of the docs build."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote

from unienv_sim_assets.ref import Version, parse_ref

INDEX = "catalog/index.json"
SCHEMA = 1
PAGE_SIZE = 200
SECTIONS = ("robots", "ycb", "gso", "objects", "fixtures", "scenes", "hdri", "textures", "tests")
PREFERRED_MEDIA = ("ray-traced-pbr", "raster-pbr", "raster-no-pbr", "frame")
GEOMETRY = frozenset(PREFERRED_MEDIA)
OPTIONAL_PREVIEW_CLASSES = GEOMETRY - {"ray-traced-pbr"}
FILAMENT_REASON = "Vulkan GPU pinning is unverified"
FILAMENT_UNTIL = "a verified GPU1 Filament path exists"
# Measured upstream YCB scan artefacts; version-scoped so a corrected future scan does not inherit a note.
SCAN_NOTES = {
    ("objects/ycb/a_colored_wood_blocks", "0.1.0"): "The clear plastic tub did not scan: its walls are missing, and the neck under the lid is dark and distorted. See objects/ycb_improved/a_colored_wood_blocks for the repaired variant.",
    ("objects/ycb_improved/a_colored_wood_blocks", "0.1.0"): "A thin clear shell follows the rounded-square tub and tapers to the round lid. Distorted scan geometry remains visible inside.",
    ("objects/ycb/windex_bottle", "0.1.0"): "The trigger head floats about 19.6 mm above the bottle; the translucent neck did not reconstruct. See objects/ycb_improved/windex_bottle for the repaired variant.",
    ("objects/ycb_improved/windex_bottle", "0.1.0"): "The trigger sits 15 mm lower and a short translucent neck closes the gap. The original bottle and trigger scan textures are unchanged.",
    ("objects/ycb/spoon", "0.1.0"): "The reflective spoon bowl was scanned with visible dents and ripples. See objects/ycb_improved/spoon for the repaired variant.",
    ("objects/ycb_improved/spoon", "0.1.0"): "The bowl has a cleaned steel base colour and the handle stays red plastic. Some dents and ripples remain in the scan.",
    ("objects/ycb_improved/spoon", "0.2.0"): "A fitted thin bowl and continuous neck replace rippled and ragged scan geometry. The red handle is unchanged.",
    ("objects/ycb_improved/spoon", "0.3.0"): "The bowl’s smooth convex back faces +Z and the concavity opens toward −Z, matching the scan’s orientation.",
    ("objects/ycb/skillet_lid", "0.1.0"): "A gap of about 46 mm separates the handle and rim; the glass was never reconstructed. See objects/ycb_improved/skillet_lid for the repaired variant.",
    ("objects/ycb_improved/skillet_lid", "0.1.0"): "A shallow glass-like dome and two mounts connect the scanned rim and bridge handle. The glass uses alpha blending, not refraction.",
    ("objects/ycb/a_marbles", "0.1.0"): "The marble cluster reconstructed as a fused, distorted mass rather than separate spheres.",
    ("objects/ycb/adjustable_wrench", "0.1.0"): "The reflective jaws and shaft are dark and roughly reconstructed. See objects/ycb_improved/adjustable_wrench for the repaired variant.",
    ("objects/ycb_improved/adjustable_wrench", "0.1.0"): "The wrench has a cleaned satin-steel finish. The jaw and shaft geometry retain scan roughness.",
    ("objects/ycb_improved/adjustable_wrench", "0.2.0"): "A smooth steel body replaces the rough scan. The jaw opening, thumbwheel and lanyard hole are modelled; the jaws are fixed.",
    ("objects/ycb_improved/adjustable_wrench", "0.3.0"): "The fixed adjuster uses a coarser helical worm fitted to the slot, with about six visible crests inferred from the YCB Tool photo and partial scan.",
    ("objects/ycb/b_marbles", "0.1.0"): "This card shows one marble; its uneven shape and fixed bright reflections come from the upstream scan.",
    ("objects/ycb/bowl", "0.1.0"): "Bright studio reflections are baked into the enamel scan and remain under different lighting.",
    ("objects/ycb/chain", "0.1.0"): "The scan has fused links and is packaged as one rigid object, not an articulated chain.",
    ("objects/ycb/fork", "0.1.0"): "The reflective metal and tine edges appear dark and rough. See objects/ycb_improved/fork for the repaired variant.",
    ("objects/ycb_improved/fork", "0.1.0"): "The metal has a cleaned steel base colour and the handle stays red plastic. The tine edges retain scan roughness.",
    ("objects/ycb_improved/fork", "0.2.0"): "Four smooth, tapered tines replace the rough scan. Each tine has its own collision pieces, and the red handle is unchanged.",
    ("objects/ycb/knife", "0.1.0"): "The reflective blade is dark and warped, especially near its tip. See objects/ycb_improved/knife for the repaired variant.",
    ("objects/ycb_improved/knife", "0.1.0"): "The blade has a cleaned steel base colour and the handle stays red plastic. The tip retains the scan warp.",
    ("objects/ycb_improved/knife", "0.2.0"): "A smooth tapered blade with a clean bevel replaces the warped scan. The red handle is unchanged.",
    ("objects/ycb/mini_soccer_ball", "0.1.0"): "The ball is slightly uneven and parts of the printed pattern are smeared or doubled.",
    ("objects/ycb/mug", "0.1.0"): "Bright studio reflections are baked into the enamel scan and remain under different lighting.",
    ("objects/ycb/padlock", "0.1.0"): "The reflective U-shaped shackle collapsed into a flattened tab. See objects/ycb_improved/padlock for the repaired variant.",
    ("objects/ycb_improved/padlock", "0.1.0"): "A round steel U-shackle replaces the flattened tab. Its opening is clear in collision; the shackle is fixed.",
    ("objects/ycb_improved/padlock", "0.1.1"): "The round shackle keeps the same fitted geometry and open collision gap, with a darker neutral steel finish.",
    ("objects/ycb_improved/gelatin_box", "0.1.0"): "The repaired scan uses 8,200 triangles with the original print retained.",
    ("objects/ycb_improved/plum", "0.1.0"): "Reduced the strongest baked glare; some reflected studio patches remain.",
    ("objects/ycb_improved/potted_meat_can", "0.1.0"): "The muted metal ends are separate from the printed label, with the scanned pull-tab shape retained.",
    ("objects/ycb_improved/bowl", "0.1.0"): "Open segmented bowl collision follows the enamel dish; the strongest baked studio reflections were reduced.",
    ("objects/ycb_improved/mug", "0.1.0"): "Open collision preserves the mug cavity and handle; the strongest baked reflections were reduced.",
    ("objects/ycb_improved/plate", "0.1.0"): "Segmented collision preserves the shallow dish; red enamel retains its scanned texture with less baked glare.",
    ("objects/ycb_improved/pitcher_base", "0.1.0"): "Fitted collision preserves the exposed handle opening. The scanned lid remains fixed.",
    ("objects/ycb_improved/extra_large_clamp", "0.1.0"): "Separate convex pieces follow the branches while keeping the jaw and handle openings clear; the jaws are fixed.",
    ("objects/ycb_improved/master_chef_can", "0.1.0"): "The scanned lid retains its stamps and original appearance. Collision follows the can more closely.",
    ("objects/ycb_improved/c_toy_airplane", "0.1.0"): "Segmented collision leaves the driver bit’s blind hex socket open.",
    ("objects/ycb_improved/e_lego_duplo", "0.1.0"): "Three collision pieces preserve the arch opening.",
    ("objects/ycb_improved/a_marbles", "0.1.0"): "The fused marble pile retains its scanned shape and collision and is simulated as one rigid body, not as separate rolling marbles.",
    ("objects/ycb_improved/chain", "0.1.0"): "The fused source remains one rigid object; separate articulated links are not modelled.",
    ("objects/ycb_improved/mini_soccer_ball", "0.1.0"): "The mesh was rounded while preserving its original size. Parts of the printed pattern are still smeared or doubled.",
    ("objects/ycb_improved/flat_screwdriver", "0.1.0"): "Straight chrome shaft and fitted flat blade; the last 8.1 mm retains the scan’s distinctive black-oxide tip.",
    ("objects/ycb_improved/phillips_screwdriver", "0.2.0"): "Straight chrome shaft and fitted four-flute tip; the last 13.2 mm retains the scan’s distinctive black-oxide finish.",
    ("objects/ycb_improved/windex_bottle", "0.2.0"): "A fitted bottle shell has a broad, flat base and a clean blue shoulder. The original labels are reprojected and the earlier trigger and neck repair is retained.",
    ("objects/ycb_improved/spoon", "0.4.0"): "The one-piece collar and neck remove the raised join, and the thinner rounded lip preserves the bowl orientation and original red grip.",
}
# These are catalogue display metadata, not package metadata or an asset-version change.
COLLISION_NOTES = {
    **{(f"objects/ycb/{letter}_cups", "0.1.0"):
       "The two drain holes are intentional, but the simplified collision mesh narrows the opening and may obstruct nesting or insertion."
       for letter in "abcdefghij"},
    **{(f"objects/ycb/{size}_clamp", "0.1.0"):
       "The clamp is a fixed-pose scan, and its simplified collision mesh occupies part of the visible jaw opening."
       for size in ("large", "medium")},
    ("objects/ycb/nine_hole_peg_test", "0.1.0"):
        "This is a rigid display scan with no separate pegs or movable drawer, and its collision mesh blocks peg insertion.",
}
CARD_COPY = {
    ("objects/ycb/b_toy_airplane", "0.1.0"): ("Toy Airplane Kit — Driver", "The red toy driver from the YCB airplane kit, not the airplane itself."),
    ("objects/ycb/c_toy_airplane", "0.1.0"): ("Toy Airplane Kit — Socket Bit", "The blue socket bit from the YCB airplane kit, not the airplane itself."),
    ("objects/ycb/d_toy_airplane", "0.1.0"): ("Toy Airplane Kit — Cross-head Bit", "The blue cross-head bit from the YCB airplane kit, not the airplane itself."),
    ("objects/ycb/e_toy_airplane", "0.1.0"): ("Toy Airplane Kit — Flat-head Bit", "The blue flat-head bit from the YCB airplane kit, not the airplane itself."),
    ("objects/ycb/pitcher_base", "0.1.0"): ("Pitcher with Lid", "The pitcher was scanned with its lid fitted and is supplied as one rigid piece with no removable lid."),
}
DIGEST = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
# Explicit public-metadata approval for an exact gated release. No match on a newer
# version, a staged candidate, or an asset whose previews are allowed publicly.
GATED_PREVIEW_NOTES = {
    (f"robots/{path}", version, digest):
        "MuJoCo passed verification with all 59 authored contact-pair overrides. OvPhysX does not support those "
        "overrides and did not substitute other contacts. Other backends were not verified. The gated OVRTX "
        "preview shows the home pose only; it does not exercise Newton physics. The mount frame is an authored "
        "alignment, not a verified mechanical mounting datum."
    for path, version, digest in (
        ("parts/eefs/leap_v2_adv", "0.1.0", "cde1825d12ac81427e17e3fe0c62347f88e3b6df3716209a2accf9c2d4dda5b0"),
        ("parts/eefs/leap_v2_adv_right", "0.1.0", "620d52b8763d5b5beb67f0661e3a273f1cc3c2185f2b1dd2fbb76e6a666bf5e3"),
        ("assembled/fr3__leap_v2_adv_right", "0.1.0", "f9c6daa62c5c6e94551621977d92288b54aaa6899ce61ba7b3987164430e4d8e"),
        ("parts/eefs/leap_v2_adv_right", "0.2.0", "3878030cb29ad1e6dc2e328a23d5132777eace40dfd80f8548b2c43c01ec1c2e"),
        ("assembled/fr3__leap_v2_adv_right", "0.2.0", "17d91830f65634b9a634ceeb5123b0ef2afa61cbf2374ff0bf481df4a6b2f6b4"),
    )
}
GATED_PREVIEW_NOTES.update({
    (f"fixtures/replicacad/{name}", "0.1.0", digest):
        "OvPhysX passed loaded physics verification. MuJoCo cannot enforce the authored joint speed limits "
        "and refused rather than silently ignoring them. Other backends were not verified."
    for name, digest in (
        ("cabinet", "526a363871149b7e2798d2ce91482153873155ab9018bbfacfacd86f1b3f16d6"),
        ("chest_of_drawers_01", "4cbf38d1de7b7d880c59f4c8e3b566ea62d1a5fe89551f90edf09fe4ed211998"),
        ("door1", "0ad2a82440422120bd869467ba9ddfe9d661614bde503fe65638a36802880ab7"),
        ("door2", "fb552a7d27b2e3814285dcea9e6cb3f080880faed68f7ee375a5569329056423"),
        ("door3", "76971e822cdab2aee6a9e78433f9eec4288e05afcd1d9a4fd39ea6c43258c5a2"),
        ("doubledoor", "a49b00cd144f3a4bd0203020101c8cfe4dedc86575285c0a35107570b3b0861b"),
        ("fridge", "45a03fb48c0096c78cf80ac7cb3e9d29de7166064462a3a2f9245f16146cbce3"),
        ("kitchen_counter", "ff9378c3179a1dd423c5b2420924395c0a2ea8bd8bb302c4fed19a1eae125b5e"),
        ("kitchen_cupboard_01", "21bf28f80dd74d7757cde67fb386b469cfd6af52636ffcc42bbb7fa05535363d"),
    )
})


def gated_preview_note(card):
    if card.get("published") and card.get("tier") == "nc":
        return GATED_PREVIEW_NOTES.get(tuple(card.get(k) for k in ("id", "version", "digest")))
    return None


def section(card):
    pid, kind = card["id"], card["kind"]
    if card.get("group") == "test":
        return "tests"
    if kind in {"hdri", "texture", "material"}:
        return "hdri" if kind == "hdri" else "textures"
    if pid.startswith("robots/"):
        return "robots"
    if kind in {"scene", "layout"} or pid.startswith("scenes/"):
        return "scenes"
    if kind in {"fixture", "prop"} or pid.startswith(("fixtures/", "props/", "objects/props/")):
        return "fixtures"
    # Keep the YCB storage section stable. The object browser groups by the
    # ID's collection segment, so the improved assets appear as YCB Improved.
    if pid.startswith(("objects/ycb/", "objects/ycb_improved/")):
        return "ycb"
    if pid.startswith("objects/gso/"):
        return "gso"
    return "objects"


def compatibility(metadata):
    """Optional authored loader requirement, not the asset's own version."""
    extra = (metadata.get("metadata") or {}).get("catalog") or {}
    required = extra.get("min_unienv_sim")
    spec = extra.get("asset_spec")
    output = {}
    if required is not None:
        if not isinstance(required, str):
            raise ValueError("metadata.catalog.min_unienv_sim must be a SemVer string")
        output["min_unienv_sim"] = str(Version.parse(required))
    if spec is not None:
        if type(spec) is not int or spec < 1:
            raise ValueError("metadata.catalog.asset_spec must be a positive integer")
        output["asset_spec"] = spec
    return output


def _dump(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _hub_url(repo, rev, path):
    return f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{quote(path, safe='/')}"


def _validate_path(path, pid, version, repo):
    # Validate incoming relative paths and previously pinned URLs. Never carry
    # external, floating, another package's, or private-repo URLs into a shard.
    prefix = f"https://huggingface.co/datasets/{repo}/resolve/"
    if path.startswith(prefix):
        rev, _, relative = path.removeprefix(prefix).partition("/")
        if not SHA.fullmatch(rev) or path != _hub_url(repo, rev, unquote(relative)):
            raise ValueError(f"Unpinned or noncanonical media for {pid}@{version}")
        path = unquote(relative)
    elif ":" in path:
        raise ValueError(f"Foreign media URL for {pid}@{version}")
    relative = path.removeprefix(f"renders/{pid}/{version}/")
    if relative == path or not re.fullmatch(r"[a-zA-Z0-9_.-]+/(?:still\.webp|motion\.webm)", relative):
        raise ValueError(f"Media path does not belong to {pid}@{version}")
    return path


def _deferral_keys(deferrals):
    row = (deferrals or {}).get("filament", {})
    values = row.get("render_keys", [])
    if not row:
        return set()
    if (row.get("reason") != FILAMENT_REASON or row.get("until") != FILAMENT_UNTIL
            or not isinstance(values, list) or any(not isinstance(k, str) or not DIGEST.fullmatch(k) for k in values)):
        raise ValueError("Invalid Filament deferral: require exact render keys, reason and expiry")
    return set(values)


def _public_nc_card(card):
    # Only public-facing card metadata and exact renders, never gated evidence
    # or an archive location. The client links to the gated repo's access page.
    fields = ("id", "kind", "title", "version", "licenses", "license_complete", "group", "min_unienv_sim",
              "asset_spec", "render_key", "digest", "media", "correction_pending", "layout_parts", "no_public_preview",
              "alias_of", "scale", "variant_of")
    if "alias_of" in card:
        fields += ("mass",)
    if "no_public_preview" not in card:
        fields += ("license_rows", "keyframes")
    return {**{k: deepcopy(card[k]) for k in fields if k in card}, "tier": "nc", "nc": True, "published": True}


def _exact_layout_parts(parts):
    if not isinstance(parts, list) or not parts:
        return False
    try:
        refs = [parse_ref(ref) for ref in parts]
        return all(ref.repo in {"UniEnvOrg/unienv-sim-assets", "UniEnvOrg/unienv-sim-assets-nc"}
                   and ref.digest and ref.spec and Version.parse(ref.spec.removeprefix("=")) for ref in refs)
    except ValueError:
        return False


def _check_card(card, repo, available, filament, previous):
    pid, version = card["id"], card["version"]
    if "no_public_preview" in card:
        note = gated_preview_note(card)
        if (not note or card["no_public_preview"] != note or card["media"] or not card.get("license_complete")
                or not DIGEST.fullmatch(card.get("render_key") or "") or card.get("correction_pending")):
            raise ValueError(f"{pid}@{version}: no-public-preview requires an exact licensed gated card without media")
        card.pop("filament_pending", None)
        return
    want = {"preview"} if card["kind"] in {"hdri", "texture", "material"} else GEOMETRY
    if card["kind"] == "layout":
        parts = card.get("layout_parts")
        if (not card.get("license_complete") or not _exact_layout_parts(parts)
                or not DIGEST.fullmatch(card.get("render_key") or "")):
            raise ValueError(f"{pid}@{version}: layouts require an exact licensed closure")
        # Carry metadata-only layouts from older exports, but never drop a
        # gallery or accept partial media for a newly published room.
        if (not card["media"] and previous and not previous["media"] and previous["version"] == version
                and previous["render_key"] == card["render_key"]):
            card.pop("filament_pending", None)
            return
        want = GEOMETRY - {"frame"}
        if card["media"].keys() != want or any(
                entry.get("motion") is not None or "keyframe" in entry or entry.get("render_key") != card["render_key"]
                for entry in card["media"].values()):
            raise ValueError(f"{pid}@{version}: layouts require three exact geometry stills only")
    if card.get("correction_pending"):
        if card["media"] or not card.get("license_complete"):
            raise ValueError(f"{pid}@{version}: pending correction cards must have licences and no media")
        return
    missing = want - card["media"].keys() - set(card.get("preview_pending", ()))
    if "raster-pbr" in missing and card.get("render_key") in filament:
        missing -= {"raster-pbr"}
        card["filament_pending"] = {"reason": FILAMENT_REASON, "until": FILAMENT_UNTIL}
    else:
        card.pop("filament_pending", None)
    if missing or not card.get("license_complete"):
        raise ValueError(f"{pid}@{version}: " + (f"missing media {', '.join(sorted(missing))}" if missing else
                         "missing licence data"))
    for entry in card["media"].values():
        if not isinstance(entry.get("still"), str):
            raise ValueError(f"{pid}@{version}: render entry lacks a still")
        for key in ("still", "motion"):
            if value := entry.get(key):
                path = _validate_path(value, pid, version, repo)
                if path not in available:
                    raise ValueError(f"{pid}@{version}: missing render file {path}")


def preview_approval(rows):
    """Exact new public release tuples and the classes approved to be absent."""
    if not isinstance(rows, list):
        raise ValueError("preview pending approval must be a JSON list")
    result = {}
    for row in rows:
        if (not isinstance(row, dict) or not {"ref", "classes"} <= row.keys() <= {"ref", "classes", "corrections"}
                or not isinstance(row["ref"], str)):
            raise ValueError("preview pending requires an exact ref and missing classes")
        ref = parse_ref(row["ref"])
        classes, corrections = row["classes"], row.get("corrections", [])
        if (not isinstance(classes, list) or not classes or not all(isinstance(c, str) for c in classes)
                or len(set(classes)) != len(classes) or not set(classes) <= OPTIONAL_PREVIEW_CLASSES
                or ref.repo != "UniEnvOrg/unienv-sim-assets" or not ref.digest or not ref.spec
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", ref.digest)
                or str(Version.parse(ref.spec)) != ref.spec):
            raise ValueError("invalid preview pending approval: require a public release pin and optional classes")
        if (not isinstance(corrections, list) or not all(isinstance(c, str) for c in corrections)
                or len(set(corrections)) != len(corrections) or not set(corrections) <= set(classes)):
            raise ValueError("preview corrections must name distinct approved missing classes")
        key = (ref.id, ref.spec, ref.digest.removeprefix("sha256:"))
        if key in result:
            raise ValueError("duplicate preview pending approval")
        result[key] = (set(classes), set(corrections))
    return result


def _preview_pending(card, previous, approvals, filament):
    key = tuple(card[k] for k in ("id", "version", "digest"))
    approved = approvals.pop(key, None)
    same_release = previous and all(previous.get(k) == card[k] for k in ("digest", "version", "render_key"))
    carried = previous.get("preview_pending") if same_release else None
    corrections = previous.get("preview_corrections", []) if same_release else []
    card.pop("preview_pending", None)
    card.pop("preview_corrections", None)
    if approved is None and carried is None:
        return
    if (card.get("tier") != "public" or card.get("nc") or card["kind"] in {"layout", "hdri", "texture", "material"}
            or card.get("correction_pending") or "no_public_preview" in card or card["digest"] != card["render_key"]):
        raise ValueError(f"{key[0]}: preview pending requires an exact public geometry leaf")
    entry = card["media"].get("ray-traced-pbr", {})
    if not entry.get("still") or entry.get("render_key") != card["render_key"]:
        raise ValueError(f"{key[0]}: preview pending needs an exact OVRTX still")
    missing = GEOMETRY - card["media"].keys()
    if approved is not None:
        allowed, corrections = approved
        permitted = allowed | ({"raster-pbr"} if card["render_key"] in filament else set())
        if previous is not None or not allowed <= missing <= permitted:
            raise ValueError(f"{key[0]}: preview pending approval must match the actual missing classes of a new card")
    else:
        if (not isinstance(carried, list) or not all(isinstance(c, str) for c in carried)
                or not set(carried) <= OPTIONAL_PREVIEW_CLASSES or set(previous["media"]) - card["media"].keys()):
            raise ValueError(f"{key[0]}: a preview-pending card cannot lose any previously available preview")
        allowed = set(carried)
        permitted = allowed | ({"raster-pbr"} if card["render_key"] in filament else set())
        if (not missing <= permitted or not isinstance(corrections, list)
                or not all(isinstance(c, str) for c in corrections) or not set(corrections) <= allowed):
            raise ValueError(f"{key[0]}: a preview-pending card cannot lose any previously available preview")
    if pending := missing & allowed:
        card["preview_pending"] = sorted(pending)
    if pending_corrections := missing.intersection(corrections):
        card["preview_corrections"] = sorted(pending_corrections)


def source_repos(pairs):
    """The catalogue's bare IDs and media paths cannot represent two source repos."""
    owners = {}
    for pid, repo in pairs:
        if owners.setdefault(pid, repo) != repo:
            # No private version, digest, sidecar, or contents in the diagnostic.
            raise ValueError(f"{pid}: cross-tier source ID overlap; catalogue export has no tier precedence")
    return owners


def check_card_source(card, repo):
    """Check a card against authoritative source ownership, not version/digest alone."""
    tier = "nc" if repo == "UniEnvOrg/unienv-sim-assets-nc" else "public"
    if card.get("tier", "public") != tier or (card.get("nc") and tier == "public"):
        raise ValueError(f"{card['id']}: card tier disagrees with its source index")


def _version_owners(versions):
    return source_repos((pid, row["repo"]) for pid, rows in versions.items() for row in rows)


def default_version(versions):
    """Newest stable version among the caller's non-yanked versions."""
    stable = [(v.precedence, name) for name in versions if not (v := Version.parse(name)).prerelease]
    return max(stable, default=(None, None))[1]


def _version_rows(versions, card):
    by_version = {r["version"]: r for r in versions.get(card["id"], [])}
    return [by_version[v] for v in sorted(by_version, key=lambda v: (Version.parse(v).precedence, v), reverse=True)]


def link_designs(cards):
    """Rebuild reverse links from the current cards, including unchanged designs in a live delta."""
    by_id = {card["id"]: card for card in cards}
    for card in by_id.values():
        card.pop("aliases", None)
        card.pop("variants", None)
    for pid, card in sorted(by_id.items()):
        for field, reverse in (("alias_of", "aliases"), ("variant_of", "variants")):
            if ref := card.get(field):
                design = by_id.get(parse_ref(ref).id)
                if design is not None:
                    design.setdefault(reverse, []).append(pid)


def prepare(cards, previous, versions, *, restricted_ids=(), deferrals=None, repo, available, excluded=(),
            preview_pending=None, selection=None):
    """Merge a release delta against the live catalogue; do not downgrade or lose untouched cards."""
    owners = _version_owners(versions)
    restricted = set(restricted_ids)
    if any(owners.get(pid) == "UniEnvOrg/unienv-sim-assets" for pid in restricted):
        raise ValueError("Public source ID also marked non-commercial; refusing catalogue export")
    restricted.update(pid for pid, repo in owners.items() if repo == "UniEnvOrg/unienv-sim-assets-nc")
    for card in (*previous, *cards):
        if card["id"] in owners and card["published"]:
            check_card_source(card, owners[card["id"]])
    excluded = set(excluded)
    live = {pid: {r["version"]: r for r in rows} for pid, rows in versions.items() if pid not in excluded}
    defaults = {pid: v for pid, rows in live.items() if (v := default_version(rows)) is not None}
    checked = {}
    for card in (*previous, *cards):
        pid = card["id"]
        version = card["version"]
        if (pid not in defaults or not card["published"] or version not in live[pid]
                or Version.parse(version).prerelease):
            continue
        old = checked.get(pid)
        if old is not None and Version.parse(old["version"]).precedence > Version.parse(card["version"]).precedence:
            continue
        checked[pid] = _public_nc_card(card) if pid in restricted else deepcopy(card)
    if missing := defaults.keys() - checked.keys():
        raise ValueError(f"Published assets missing catalogue input: {', '.join(sorted(missing))}")
    filament = _deferral_keys(deferrals)
    approvals = preview_approval(preview_pending if preview_pending is not None else [])
    old_by_id = {c["id"]: c for c in previous}
    if selection is not None:
        if set(selection) != {c["id"] for c in cards} or old_by_id.keys() - checked.keys():
            raise ValueError("Exact selection would drop or change unrelated cards")
    # Match unqualified resolver selection; prereleases are exact opt-ins, not default cards.
    for pid, card in checked.items():
        key = (pid, card["version"])
        for field, label, notes in (("scan_artifact", "Upstream scan artifact", SCAN_NOTES),
                                    ("collision_limitation", "Collision limitation", COLLISION_NOTES)):
            if note := notes.get(key):
                card[field] = {"label": label, "detail": note}
            else:
                card.pop(field, None)
        if key in CARD_COPY:
            card["title"], card["subtitle"] = CARD_COPY[key]
        default = defaults[pid] if selection is None or pid in selection else card["version"]
        expected = live[pid][default]
        if default != card["version"] or expected["digest"] != f"sha256:{card['digest']}":
            raise ValueError(f"{pid}: materialize newest exact published stable version {default} before export")
        _preview_pending(card, old_by_id.get(pid), approvals, filament)
        _check_card(card, repo, available, filament, old_by_id.get(pid))
        if any(entry.get("motion_version") == 2 and entry.get("showcase") and entry.get("motion")
               for entry in card["media"].values()):
            # An exact simulated clip supersedes interpolated clips for this
            # card. Keep the other renderer stills and immutable media bytes.
            for entry in card["media"].values():
                if entry.get("motion_version") != 2:
                    entry["motion"] = None
    if approvals:
        raise ValueError("Unused preview pending approvals must not be carried to a different release")
    link_designs(checked.values())
    if selection is not None:
        # Checks above still apply. Do not silently update copy, links, or media on any other card.
        for pid in old_by_id.keys() - selection:
            if pid in restricted and old_by_id[pid] != checked[pid]:
                raise ValueError(f"{pid}: cannot carry an unselected NC card unchanged")
            checked[pid] = deepcopy(old_by_id[pid])
    return list(checked.values())


def documents(cards, versions, classes, repo, media_commit, *, excluded=(), previous=(), changed_media=()):
    """Small search index plus paged full-data shards; keep the existing pins for unchanged media."""
    if not SHA.fullmatch(media_commit):
        raise ValueError("Expected exact media commit")
    owners = _version_owners(versions)
    release_fields = ("id", "version", "digest", "render_key")
    prior_media = {tuple(c[k] for k in release_fields): c["media"] for c in previous}
    grouped = {s: [] for s in SECTIONS}
    for card in sorted(cards, key=lambda c: c["id"]):
        check_card_source(card, owners[card["id"]])
        card = deepcopy(card)
        old_media = prior_media.get(tuple(card[k] for k in release_fields), {})
        for klass, entry in card["media"].items():
            prior = old_media.get(klass, {})
            paths = ("still", "motion")
            unchanged = ({k: v for k, v in entry.items() if k not in paths}
                         == {k: v for k, v in prior.items() if k not in paths})
            for field in paths:
                value = entry.get(field)
                if value and not value.startswith("https://"):
                    pinned = prior.get(field)
                    if (unchanged and value not in changed_media and pinned and pinned.startswith("https://")
                            and _validate_path(pinned, card["id"], card["version"], repo) == value):
                        entry[field] = pinned
                    else:
                        entry[field] = _hub_url(repo, media_commit, value)
        grouped[section(card)].append(card)
    assets, sections, out = [], {}, {}
    for label, entries in grouped.items():
        pages = []
        for start in range(0, len(entries), PAGE_SIZE):
            page = start // PAGE_SIZE + 1
            path = f"catalog/{label}{f'-{page}' if page > 1 else ''}.json"
            rows = entries[start:start + PAGE_SIZE]
            pages.append({"number": page, "path": path, "count": len(rows)})
            for card in rows:
                media = card["media"]
                poster = next((media[k]["still"] for k in ("preview", *PREFERRED_MEDIA) if k in media), None)
                assets.append({"id": card["id"], "title": card["title"], "kind": card["kind"], "section": label,
                               "version": card["version"], "versions": _version_rows(versions, card), "page": page,
                               "still": poster, "search": card.get("annotations", [])})
            out[path] = _dump({"schema": SCHEMA, "section": label, "page": page, "cards": rows})
        sections[label] = {"count": len(entries), "pages": pages}
    out[INDEX] = _dump({"schema": SCHEMA, "sections": sections, "classes": classes,
                        "assets": assets, "excluded": sorted(excluded)})
    return out


def load_previous(api, repo, head, remote):
    """Read an atomic catalogue generation from a pinned revision, not main."""
    if INDEX not in remote:
        return []

    def get(path):
        return json.loads(Path(api.hf_hub_download(repo, path, repo_type="dataset", revision=head)).read_bytes())

    index = get(INDEX)
    if index.get("schema") != SCHEMA or set(index["sections"]) != set(SECTIONS):
        raise ValueError("Unsupported existing live catalogue schema")
    previous = []
    for label, info in index["sections"].items():
        for row in info["pages"]:
            if not re.fullmatch(rf"catalog/{label}(?:-[2-9]|-[1-9][0-9]+)?\.json", row["path"]):
                raise ValueError("Invalid existing catalogue shard path")
            shard = get(row["path"])
            if shard.get("schema") != SCHEMA or (shard.get("section"), shard.get("page")) != (label, row["number"]):
                raise ValueError("Existing catalogue shard does not match the index")
            previous.extend(shard["cards"])
    if len({c["id"] for c in previous}) != len(previous) or {c["id"] for c in previous} != {a["id"] for a in index["assets"]}:
        raise ValueError("Existing shards do not match the catalogue index")
    return previous
