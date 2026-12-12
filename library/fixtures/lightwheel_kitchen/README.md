# Lightwheel Kitchen v1.1 (NC)

These recipes use only named, reviewed module members from the [official v1.1
release](https://github.com/LightwheelAI/Lightwheel_Kitchen/releases/tag/v1.1).
Lightwheel AI licenses these assets under [CC BY-NC 4.0](https://github.com/LightwheelAI/Lightwheel_Kitchen/blob/fb210850c4919cbcc928197a1b2a49d331849138/LICENSE.txt).
The upstream license and an attribution/change notice ship in every package.
Use the gated NC lane, not the public asset repository. The assembled kitchen
and the NVIDIA/cache payloads are not sources for these packages.

1. Download `Lightwheel_Kitchen.zip` from the official release. The intake script
   independently checks the release SHA-256 and each selected member.
2. Run `python scripts/prepare_lightwheel_kitchen_intake.py Lightwheel_Kitchen.zip <new-intake>`
   with the same OpenUSD version used by asset tooling. This copies only audited
   members, makes joint names unique where needed, and lowers the hood's OmniPBR
   graph to Preview Surface without loading or redistributing the MDL library.
3. Stage these fixtures and `objects/lightwheel_kitchen/kitchen_disk001` with
   `unienv-sim-assets stage ... --intake <new-intake> --repo nc --out <stage>`.

The per-package wrappers document estimated mass/contact and portable collider
changes. This revision does not bundle lights, room geometry, or studio defaults.
