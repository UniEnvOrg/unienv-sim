"""Map of the MuJoCo family's friend modules (not core interfaces).

Import from the module owning the contract:

- ``family_spec``: engine-free plugin declarations and GL default.
- ``options``, ``assembly``, ``model``, ``flex``, ``scaling``: spec creation
  and native attachment, including model addresses.
- ``bindings``, ``world_hooks``, ``sensors``, ``contacts``: portable state
  spaces, lifecycle hooks and native sensors/contact properties.
- ``checkpoint``, ``overrides``: native integration state and model edits.
- ``render_bind``, ``lighting``, ``segmentation``, ``visual_materials``:
  native camera, scene geometry and material bindings (not frame execution).
- ``gpu``: engine-free GPU discovery.
"""
