# Asset package naming

Every hosted package has an ID of the form `<kind path>/<name>`, for example
`objects/ycb_improved/spoon` or `robots/parts/eefs/dex3_right`. The ID never
contains a version; versions live in the package metadata and refs
(`<id>@<version>`). These rules apply to every package published to
`UniEnvOrg/unienv-sim-assets` or `UniEnvOrg/unienv-sim-assets-nc`, and to the
library sources under `library/`.

## General rules

- Lowercase ASCII `snake_case`: `[a-z0-9_]`, starting with a letter.
- Kind paths are fixed: `objects/<collection>/`, `fixtures/<collection>/`,
  `robots/parts/{arms,eefs,mounts,cameras}/`, `robots/assembled/`, `scenes/`,
  `layouts/`, `texture/`, `hdri/`.
- `<collection>` names the upstream source or set (`ycb`, `ycb_improved`,
  `gso`, `simready`, `abo`, `molmospaces`, `ours`, ...). Our own originals use
  `ours`.
- Names follow `<vendor or family>_<model>[_<revision>]`, keeping upstream model
  names where they are well known (`leap_v1`, `leap_v2_adv`, `wuji2`, `wuji2_3`,
  `marvin_ccs_696`). A hardware revision is part of the family name, not a
  package version. For example, `wuji2` names Hand 2.2 and `wuji2_3` names
  Hand 2.3; the optional `_cover` or `_glove` precedes the side. On Hand 2.2,
  `_fabric` and `_fabric_glove` denote visual variants of the padded hand,
  not new hardware revisions.
- A public package ID and an NC package ID must never coincide.

## Handedness

- **Every chiral part ends in `_left` or `_right`.** This covers hands and any
  arm, mount or adapter whose geometry differs between sides
  (`dex3_left`, `dex3_right`, `marvin_ccs_696_left`). A chiral part is never
  published without the suffix, even when only one side exists.
- Symmetric parts take no side suffix (`franka_hand`, `robotiq_2f85`,
  `umi_gripper`, `aloha_gripper`, `shadow_dexee`).
- A left part must be the vendor's left model when one exists. A mirrored right
  model is acceptable only when the vendor publishes no left model, and the
  package description must say so.

## Assembled robots

- Name single-arm assemblies `<arm>__<eef>`, where `<eef>` is the **full part
  name, including its side suffix**: `fr3__dex3_right`, `fr3__allegro_right`,
  `fr3__franka_hand`. The assembly therefore ends in `_left` or `_right`
  whenever its end effector is chiral.
- A chiral arm takes its own suffix too: `<arm>_<side>__<eef>`.
- Bimanual assemblies that carry a matched left/right pair use the family name
  without a side suffix, since they contain both sides:
  `marvin_ccs_696_dual__dex3`. Mixed pairs name both parts in left-to-right
  order: `<base>__<left eef>__<right eef>`.
- Mounted sensors or accessories are appended after the end effector with a
  single underscore (`fr3__aloha_gripper_d405`).

## Renames

A rename creates a new ID starting at `0.1.0`. Delete the old ID's package files
and index rows from the hosting repo, remove it from the catalogue and from
`library/`, and update every dependent assembly pin and collection helper in the
same change. Released package history (git commits and release tags) is not
rewritten.
