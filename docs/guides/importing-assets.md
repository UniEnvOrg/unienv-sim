# Importing Assets

`Asset.load(path)` is the usual entry point: it picks an importer by file type, builds the [asset IR](../concepts/assets.md) and keeps the diagnostics. This guide uses the importers directly, which return everything an import produced.

## Importers

```text
result = get_importer("urdf").load(Path("robot.urdf"))      # or "mjcf"
result.ir            # AssetIR
result.diagnostics   # tuple of Diagnostic, in source order
result.loss          # LossReport: what the conversion dropped or approximated
```

| Format | Importer | Requirements |
| --- | --- | --- |
| URDF | `get_importer("urdf")` | None. The `mesh` extra computes missing inertials from collision meshes. |
| MJCF | `get_importer("mjcf")` | The `mjcf` extra (MuJoCo 4). The model is compiled by MuJoCo's own `MjSpec` loader, so defaults, includes and asset paths resolve exactly as in MuJoCo. |
| USD | `get_importer("usd")` | The `usd` extra. Reads UsdPhysics and UsdPreviewSurface from the composed stage. |
| glTF / GLB | `get_importer("gltf")` | The `mesh` extra. The default scene becomes one rigid, file-backed asset. |

How MJCF maps onto the IR: the compiled world body becomes the root link. Geoms with nonzero contact masks are collision geometry; geoms in the default-visible groups 0–2 with nonzero alpha are visuals; a geom can be both. Zero-mass frames and synthetic intermediate links (for bodies with several joints) have no `Inertial`. Elements without a portable equivalent are reported, never silently converted into different constraints or drives.

## Diagnostics

Every importer reports structured diagnostics, like a compiler:

| Field | Example |
| --- | --- |
| `severity` | `"info"`, `"warning"` or `"error"` |
| `code` | A stable code: `URDF_MISSING_INERTIAL`, `MESH_NOT_FOUND`, `JOINT_LIMIT_INVERTED`, `UNSUPPORTED_ELEMENT`, ... |
| `message`, `hint` | What happened, and what to do about it |
| file, line, column, element path | Where, e.g. `robot[@name='gripper']/joint[@name='slide']/limit[1]` |

`str(diagnostic)` prints `file:line:column: severity [CODE] message (element path) -- hint`, omitting the coordinates when they are unavailable. Recoverable problems are warnings with a stated fallback (an inverted limit is swapped; a missing inertial makes the link massless). Importers keep going so one run reports everything; if the asset can't be imported, they raise `AssetError`, whose `diagnostics` holds every finding gathered, never a bare traceback.

Invalid authored inertials are reported, not silently fixed. `repair_inertia(ir)` recomputes them from collision volumes when you opt in, and returns diagnostics for each change.

`validate_ir(ir)` runs the IR checks independently of any importer: a connected tree, unique names, valid inertia, ordered limits, referenced files that exist. It returns diagnostics; an empty tuple means the IR passed.

## Example

```python
--8<-- "examples/import_diagnostics.py"
```

Output (temporary paths shortened):

```text
/tmp/.../gripper.urdf:6:3: warning [URDF_MISSING_INERTIAL] no <inertial> or usable collision volume; link is massless (robot[@name='gripper']/link[@name='finger']) -- Add an explicit <inertial> block to control the dynamics.
/tmp/.../gripper.urdf:9:5: warning [JOINT_LIMIT_INVERTED] swapped inverted lower and upper limits (robot[@name='gripper']/joint[@name='slide']/limit[1]) -- Correct the lower and upper limit values.
loss: ('joint_limits',)
validation: []
AssetError: Cannot import broken.urdf
  /tmp/.../broken.urdf:1:55: error [MESH_NOT_FOUND] could not resolve 'meshes/a.obj' (robot[@name='broken']/link[@name='a']/visual[1]/geometry[1]/mesh[1]) -- Restore the file or fix its path relative to this URDF.
  /tmp/.../broken.urdf:1:22: warning [URDF_MISSING_INERTIAL] no <inertial> or usable collision volume; link is massless (robot[@name='broken']/link[@name='a']) -- Add an explicit <inertial> block to control the dynamics.
   error MESH_NOT_FOUND could not resolve 'meshes/a.obj'
   warning URDF_MISSING_INERTIAL no <inertial> or usable collision volume; link is massless
two_link_arm ['world', 'base', 'upper', 'lower'] ['bend', 'raise']
['.../examples/assets/arm.xml: info [MJCF_GEOM_CONVENTION] nonzero contact masks mark collision geoms; geoms in default-visible groups 0–2 with nonzero alpha are visual (a geom can be both); explicit contact pairs require separate support (mujoco/worldbody) -- Use contact masks and geom groups to separate visuals from collisions.']
```

Note the MJCF import's first link, `world`: the compiled world body is the root.

## Diagnostics through `Asset`

`Asset.load` raises the same `AssetError` when an import fails, and keeps the diagnostics of a successful one in `asset.diagnostics`, together with override diagnostics and the consistency findings of supplied per-backend files. `asset.export(...)` results carry them too.

## Many assets at once

To see how an importer change affects hundreds of published assets, run the [asset corpus](asset-corpus.md); its report groups outcomes by stage and diagnostic code.
