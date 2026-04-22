"""High-level companion facade for Digipets V1."""

from __future__ import annotations

from typing import Any

from digipets.core.catalog import build_dex_view, get_catalog_entry, list_catalog_entries, load_catalog
from digipets.core.config import DigipetsSave
from digipets.core.evolution import (
    BOND_GATE,
    EVOLUTION_THRESHOLDS,
    apply_care_action,
    apply_passive_effects,
    build_dex_lines,
    build_profile_lines,
    build_status_lines,
    current_form_for_state,
    dex_entry_view,
    evolution_goal,
    get_companion_reaction,
    hatch_companion,
    mood_label,
    primary_theme,
    profile_snapshot,
    record_usage_event,
    resolve_intelligence,
    resolve_personality,
    restore_legacy_identity,
    sprite_for,
)
from digipets.core.models import (
    AdapterCursorState,
    CompanionGenome,
    CompanionState,
    DexEntryView,
    EvolutionForm,
    SpeciesCatalogEntry,
    TimelineEvent,
    UsageEvent,
)

__all__ = [
    "AdapterCursorState",
    "BOND_GATE",
    "CompanionGenome",
    "CompanionState",
    "DexEntryView",
    "DigipetsSave",
    "EVOLUTION_THRESHOLDS",
    "EvolutionForm",
    "SpeciesCatalogEntry",
    "TimelineEvent",
    "UsageEvent",
    "active_entry",
    "apply_care_action",
    "apply_passive_effects",
    "build_dex_lines",
    "build_profile_lines",
    "build_status_lines",
    "current_form_for_state",
    "dex_entry_view",
    "evolution_goal",
    "get_catalog_entry",
    "get_companion_reaction",
    "hatch_companion",
    "list_catalog_entries",
    "load_catalog",
    "mood_label",
    "primary_theme",
    "profile_snapshot",
    "record_usage_event",
    "resolve_intelligence",
    "resolve_personality",
    "restore_legacy_identity",
    "sprite_for",
]


def active_entry(save: DigipetsSave) -> SpeciesCatalogEntry:
    """Return the catalog entry for the active companion."""
    return get_catalog_entry(save.genome.lineage_id)


def companion_snapshot(save: DigipetsSave) -> dict[str, Any]:
    """Return the structured profile snapshot for the active companion."""
    entry = active_entry(save)
    return profile_snapshot(entry, save.genome, save.state)


def dex_views(save: DigipetsSave) -> list[DexEntryView]:
    """Return Buddydex views with the active lineage highlighted."""
    return build_dex_view(save.genome.lineage_id)
