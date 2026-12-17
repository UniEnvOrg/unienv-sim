"""What a backend plugin declares. The spec module must import nothing heavy (never the simulator),
so installed backends can be listed and checked without importing them; classes are given as
``"module:attr"`` strings and resolved only when used."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet, Literal, Mapping, Optional, Tuple

from .capabilities import PhysicsCapabilities, RenderCapabilities

#: Entry-point groups.
BACKENDS_GROUP = "unienv_sim.backends"
COMPONENTS_GROUP = "unienv_sim.components"
IMPORTERS_GROUP = "unienv_sim.asset_importers"
EXPORTERS_GROUP = "unienv_sim.asset_exporters"
NATIVE_ELEMENTS_GROUP = "unienv_sim.native_elements"


@dataclass(frozen=True)
class PhysicsRole:
    #: The SimWorld subclass, "module:attr". A fused backend's class is also its Renderer.
    world: str
    capabilities: PhysicsCapabilities
    #: Asset exporter targets this role loads, in preference order (e.g. ("mjcf",)).
    asset_targets: Tuple[str, ...]
    #: Component kind -> class ("module:attr"), e.g. {"Contact": "...:Contact"}.
    components: Mapping[str, str] = field(default_factory=dict)
    #: Generic node kind -> native replacement held to the same contract (e.g. {"LinkPose": ...}).
    overrides: Mapping[str, str] = field(default_factory=dict)
    #: "world" or "funcworld". For the latter, ``world`` names a SimWorld facade
    #: that also subclasses UniEnv's FuncWorldBasedWorld.
    world_type: str = "world"
    #: Component contracts exercised through the typed simulator RPC adapters.
    hosted_components: FrozenSet[str] = frozenset()
    host_nodes: Mapping[str, str] = field(default_factory=dict)
    #: Optional simulator-free "module:callable" accepting (scene, physics_assets).
    #: Invoked at freeze before prepare_assets or importing the native world.
    validate_scene: Optional[str] = None
    #: Optional pure "module:callable" mapping (base capabilities, resolved options)
    #: to the active declaration for a selectable implementation of this role.
    select_capabilities: Optional[str] = None
    #: Optional pure "module:callable" mapping an effective asset IR to the IR
    #: passed to EEF solvers, including when they run on a hosted world's client.
    eef_solver_ir: str | None = None


@dataclass(frozen=True)
class RenderRole:
    #: The Renderer subclass, "module:attr" (the same class as PhysicsRole.world when fused).
    renderer: str
    capabilities: RenderCapabilities
    asset_targets: Tuple[str, ...]
    components: Mapping[str, str] = field(default_factory=dict)
    #: Optional lazy "module:callable" for pre-import graphics availability and loader setup.
    graphics_setup: Optional[str] = None
    #: Optional factory for a separate render instance, including extra variant builds.
    #: Otherwise ``renderer`` must accept construction without a physics SceneSpec.
    standalone_renderer: Optional[str] = None
    #: Portable importer losses that don't apply to this renderer's verbatim
    #: asset path (e.g. "mdl_material" when a native USD renderer evaluates MDL).
    native_asset_features: FrozenSet[str] = frozenset()
    #: Native contribution kind -> host-local handler ("module:callable").
    native_elements: Mapping[str, str] = field(default_factory=dict)
    host_nodes: Mapping[str, str] = field(default_factory=dict)
    #: Simulator-free lighting decisions for a rig and (if supplied) a per-env light edit.
    #: "module:callable" accepting (rig, *, variant, num_envs, options, edited_light=None).
    lighting_rules: Optional[str] = None


@dataclass(frozen=True)
class Hosting:
    """What hosting the simulator needs (for running it in another environment through remote execution)."""
    python: str = ">=3.10"
    #: The package extra that installs the simulator itself (installed only where it is hosted).
    extras: Optional[str] = "sim"
    docker: Optional[str] = None
    #: Extra container environment when the caller requests a GPU.
    docker_gpu_env: Mapping[str, str] = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class BackendSpec:
    name: str
    #: Contract name -> supported version range, e.g. {"World": ">=1.0,<2", "Renderer": ">=1.0,<2", "Contact": ">=1.0,<2"}.
    contracts: Mapping[str, str]
    physics: Optional[PhysicsRole] = None
    render: Optional[RenderRole] = None
    #: Families the backend belongs to, for asset source keys (e.g. ("mujoco",) for mujoco / mjx / mjwarp).
    families: Tuple[str, ...] = ()
    hosting: Hosting = field(default_factory=Hosting)
    #: Native handle type, documentation only (e.g. "genesis.Scene").
    native_handle: str = ""
    #: "simulator" for real simulators; "testing" for contract test doubles such as the built-in
    #: reference backend. Testing backends are left out of the support matrix and of drift
    #: comparisons, which are only meaningful between simulators.
    purpose: Literal["simulator", "testing"] = "simulator"
    #: Optional process-local preparation before eager ranked asset conversion.
    #: Imported only for selected local roles that resolve assets eagerly.
    prepare_assets: Optional[str] = None
    #: Upstream distribution -> verified PEP 440 specifier (bare versions mean ==). Advisory,
    #: not dependency constraints; optional packages may be absent in some scenes.
    verified_with: Mapping[str, str] = field(default_factory=dict)
    #: Static generated option schema, as ``package:resource.json``.
    native_options_schema: Optional[str] = None
    #: Simulator-free ``module:attribute`` references to this backend's ParityRules tables.
    parity_rule_tables: Tuple[str, ...] = ()
    #: Pure ``module:function`` hook in a lightweight module. It receives the assembled
    #: report and returns extra top-level sections; it runs in the client for hosted roles.
    report_sections: Optional[str] = None
