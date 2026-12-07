# Feature Parity

A backend can execute a feature natively, convert it without loss, map it to a native parameter, precompute an artifact, approximate it, or leave out an optional appearance feature. A conversion with no matching rule is refused. Ranked asset options cannot substitute non-equivalent physics. A directly specified source may load with a supported physical approximation, but a physics consumer refuses any loss of kinematic or constraint structure. Renderer assets use canonical link and frame poses even if the graphics format has no joints. The [design](../design/index.md#feature-parity-one-ladder-for-everything-a-backend-cant-do-natively) defines the seven categories: `native`, `exact`, `mapped`, `baked`, `approximated`, `dropped`, and `refused`.

## Selection and eligibility

Ranked alternatives first discard refused options. They then prefer options with no counted fallback. Otherwise, the default `fewest_fallbacks` policy counts distinct affected subjects, not the number of transformations. `native`, `exact`, and equivalent `mapped` decisions never count. `fallback="strict"` rejects any counted fallback, and a pin does not bypass eligibility or strictness.

The same rule table classifies losses on every path. For example, a finite passive joint velocity limit that MuJoCo cannot represent is reported as `approximated` on a directly specified asset and makes the same candidate `refused` in ranked selection. If an adapter restores a transport omission from canonical IR, the restore can be `exact`. Role scope matters: losing a texture is not a physics loss. Existing opt-ins include material emission baking and explicit inertial repair; a generic accept-all switch would defeat capability checking and is not available.

## Inspect applied decisions

```python
report = world.build_report()
for item in report["fallbacks"]:
    print(item["consumer"], item["subject_id"], item["rule_id"], item["category"])
```

`version`, `status`, `decisions`, and `fallbacks` describe the latest build attempt. An exception from freeze or build carries `exc.build_report` with the failing stage and its structured refusals. `decisions` includes native records where explicitly selected, while `fallbacks` excludes them. Each item has a stable rule ID and subject ID, role and consumer, and, when refused, a machine-readable `refusal`. Human-readable descriptions are not inputs to policy.

Camera, sensor, and deformable output `fallbacks` contains the subset relevant to that output. For example, a class mask derived from a link-ID image reports the conversion and publishes `derived_from="link"`; a rigid-only depth route alongside splat RGB records the splats it omitted. The lighting, asset, material, and backdrop accessors provide the source-selection details behind this ledger. They can include options considered but not applied. Hosted solvers and renderers contribute their build decisions and structured refusals through RPC; this does not add per-step calls.

The [support matrix](../backends/support-matrix.md#feature-parity-ladder) evaluates representative cases from lightweight backend specs. A checkmark requires a matching passing conformance property in a complete report for the current code. A declaration with no checkmark is not verification evidence. A `✓†` marks matching evidence from an archived report with older source fingerprints; it does not verify this checkout or set the current support tier.
