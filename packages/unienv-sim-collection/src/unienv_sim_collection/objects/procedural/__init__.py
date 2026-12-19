"""Deterministic, inline procedural objects. Recipe geometry needs no asset cache."""
from __future__ import annotations

from importlib import import_module

from unienv_sim import Asset, ObjectSpec, Pose

from ._common import CATEGORIES, GENERATOR_VERSION, ProceduralInfo, Recipe, _natural, recipe_rng

__all__ = [
    "CATEGORIES", "GENERATOR_VERSION", "Recipe", "SpongeRecipe", "CupRecipe", "BowlRecipe", "HandleRecipe",
    "ProceduralInfo", "generate", "recipe_rng", "sample_sponge_recipe", "sample_cup_recipe", "sample_bowl_recipe",
    "procedural_asset", "procedural_object", "procedural_info", "procedural_metadata",
]


# Import builders only for the requested family. In particular the sponge
# pipeline need not load a convex-hull or vessel implementation.
def _family(category):
    if category not in CATEGORIES:
        raise ValueError(f"Unknown procedural category {category!r}; expected one of {CATEGORIES}")
    module = f"{__name__}._sponge" if category == "sponge" else f"{__name__}._vessel"
    try:
        return import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name != module:
            raise
        raise NotImplementedError(f"Missing {category} generator") from exc


def _recipe_type(category):
    return getattr(_family(category), f"{category.title()}Recipe")


def __getattr__(name):
    if name == "HandleRecipe":
        return _family("cup").HandleRecipe
    for category in CATEGORIES:
        if name in (f"{category.title()}Recipe", f"sample_{category}_recipe"):
            return getattr(_family(category), name)
    raise AttributeError(name)


def generate(category, count, seed, *, start=1, **fixed) -> list[tuple[str, Recipe]]:
    """Return individually reproducible named recipes; ``fixed`` pins recipe fields."""
    count, start = _natural("count", count), _natural("start", start)
    sample = getattr(_family(category), f"sample_{category}_recipe")
    return [(f"{category}_{i}", sample(recipe_rng(seed, category, i), **fixed))
            for i in range(start, start + count)]


def _builder(recipe):
    if not isinstance(recipe, Recipe) or not isinstance(recipe, _recipe_type(recipe.category)):
        raise TypeError("Expected a procedural object recipe")
    return _family(recipe.category)


def procedural_asset(recipe, *, name) -> Asset:
    """Build an inline asset, resolving the pinned material maps as needed."""
    family = _builder(recipe)
    build = family.sponge_asset if recipe.category == "sponge" else family.vessel_asset
    return build(recipe, name=name)


def procedural_object(name, recipe, pose=Pose(), *, fixed=False) -> ObjectSpec:
    """Place the centre of the underside at pose (Z up, X front)."""
    return ObjectSpec(name, procedural_asset(recipe, name=name), pose=pose, fixed=fixed)


def procedural_info(recipe) -> ProceduralInfo:
    """Compute geometry, contact and catalogue facts without loading materials."""
    family = _builder(recipe)
    return family.sponge_info(recipe) if recipe.category == "sponge" else family.vessel_info(recipe)


def procedural_metadata(recipe) -> dict:
    """Return catalogue-style annotations; persist the recipe alongside a recording."""
    return procedural_info(recipe).metadata
