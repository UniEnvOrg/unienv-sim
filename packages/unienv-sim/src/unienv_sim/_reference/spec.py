"""Reference role declarations; listing them does not import the implementations."""

from ..assets import OverridePath
from ..plugins import (
                             BackendSpec,
                             Hosting,
                             PhysicsCapabilities,
                             PhysicsRole,
                             RenderCapabilities,
                             RenderRole,
)
from ..world.capabilities import Graphics, LightingCapabilities

_WORLD = "unienv_sim._reference.backend:ReferenceWorld"
_RENDER = RenderCapabilities(renderers=("points", "flat"), cubemap_faces=True, outputs=frozenset({"rgb", "depth", "seg_entity", "seg_link", "seg_class"}),
                             seg_levels=frozenset({"entity", "link"}),
                             material_channels=frozenset(), output_devices=("cpu",), graphics=(Graphics("numpy", ("cpu",), ("cpu",)),),
                             lighting=LightingCapabilities(lights=frozenset(), shadows=False,
                                                           background=frozenset(), dome=frozenset()))
BACKEND = BackendSpec(
    "reference", {"World": ">=1,<2", "Renderer": ">=1,<2"},
    physics=PhysicsRole(_WORLD, PhysicsCapabilities(derived_sensors=frozenset({"Range"}), slot_modes=frozenset({"park", "reload"}), devices=("cpu",), seeding="none", deterministic="per_process",
                                                  masked_reload=True, per_env_overrides=frozenset({OverridePath.JOINT_DEFAULT_POSITION.value})), ()),
    render=RenderRole(_WORLD, _RENDER, (), standalone_renderer="unienv_sim._reference.backend:ReferenceRenderer"),
    hosting=Hosting(extras=None),
    purpose="testing",
)
CAMERA = BackendSpec(
    "reference-camera", {"Renderer": ">=1,<2"},
    render=RenderRole("unienv_sim._reference.backend:ReferenceRenderer", _RENDER, ()),
    hosting=Hosting(extras=None),
    purpose="testing",
)
