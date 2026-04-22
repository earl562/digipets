"""Catalog loading and validation for Digipets species data."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Iterable
import json

from digipets.core.models import DexEntryView, SpeciesCatalogEntry

CANONICAL_LINEAGES = {
    "emberbyte",
    "bubbloom",
    "gravemole",
    "mistralynx",
    "voltad",
    "nocturnib",
    "ferroxolotl",
    "solwyrm",
}
ATTRIBUTE_ORDER = (
    "flame",
    "tide",
    "stone",
    "gale",
    "volt",
    "shade",
    "aether",
    "machine",
)
RARITY_ORDER = ("common", "uncommon", "rare", "epic", "legendary")


class CatalogValidationError(ValueError):
    """Raised when the checked-in catalog content is invalid."""


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, SpeciesCatalogEntry]:
    """Load and validate the shipped species catalog."""
    payload = json.loads(
        resources.files("digipets.catalog").joinpath("species.json").read_text(encoding="utf-8")
    )
    entries = [SpeciesCatalogEntry.from_dict(item) for item in payload]
    validate_catalog(entries)
    return {entry.lineage_id: entry for entry in entries}


def list_catalog_entries() -> list[SpeciesCatalogEntry]:
    """Return catalog entries in deterministic rarity/name order."""
    catalog = load_catalog().values()
    return sorted(
        catalog,
        key=lambda entry: (RARITY_ORDER.index(entry.rarity), entry.display_name.lower()),
    )


def get_catalog_entry(lineage_id: str) -> SpeciesCatalogEntry:
    """Fetch one lineage by id."""
    try:
        return load_catalog()[lineage_id]
    except KeyError as exc:
        raise KeyError(f"Unknown lineage '{lineage_id}'.") from exc


def validate_catalog(entries: Iterable[SpeciesCatalogEntry]) -> None:
    """Validate the shipped catalog for structural correctness."""
    items = list(entries)
    lineage_ids = {entry.lineage_id for entry in items}
    if lineage_ids != CANONICAL_LINEAGES:
        raise CatalogValidationError(
            f"Catalog lineages mismatch. Expected {sorted(CANONICAL_LINEAGES)}, got {sorted(lineage_ids)}."
        )

    seen_forms: set[tuple[str, int]] = set()
    for entry in items:
        if entry.rarity not in RARITY_ORDER:
            raise CatalogValidationError(f"Invalid rarity for {entry.lineage_id}: {entry.rarity}")
        if entry.primary_attribute not in ATTRIBUTE_ORDER:
            raise CatalogValidationError(
                f"Invalid primary attribute for {entry.lineage_id}: {entry.primary_attribute}"
            )
        if entry.secondary_attribute and entry.secondary_attribute not in ATTRIBUTE_ORDER:
            raise CatalogValidationError(
                f"Invalid secondary attribute for {entry.lineage_id}: {entry.secondary_attribute}"
            )
        if len(entry.signature_skills) != 3:
            raise CatalogValidationError(f"{entry.lineage_id} must define exactly 3 signature skills.")
        if len(entry.personality_pool) != 3:
            raise CatalogValidationError(f"{entry.lineage_id} must define exactly 3 personalities.")
        if len(entry.forms) != 4:
            raise CatalogValidationError(f"{entry.lineage_id} must define exactly 4 forms.")
        minimum, maximum = entry.intelligence_band
        if not 0 <= minimum <= maximum <= 100:
            raise CatalogValidationError(f"Invalid intelligence band for {entry.lineage_id}: {entry.intelligence_band}")
        for expected_index, form in enumerate(entry.forms, start=1):
            if form.form_index != expected_index:
                raise CatalogValidationError(
                    f"{entry.lineage_id} form order is invalid at {form.name}: expected {expected_index}."
                )
            pair = (entry.lineage_id, form.form_index)
            if pair in seen_forms:
                raise CatalogValidationError(f"Duplicate form key detected for {pair!r}")
            seen_forms.add(pair)


def build_dex_view(active_lineage_id: str | None = None) -> list[DexEntryView]:
    """Produce the Buddydex encyclopedia views."""
    views: list[DexEntryView] = []
    for entry in list_catalog_entries():
        attributes = entry.primary_attribute
        if entry.secondary_attribute:
            attributes += f" / {entry.secondary_attribute}"
        views.append(
            DexEntryView(
                lineage_id=entry.lineage_id,
                display_name=entry.display_name,
                rarity=entry.rarity,
                attributes=attributes,
                specialty=entry.specialty,
                intelligence_band=entry.intelligence_band,
                personality_pool=list(entry.personality_pool),
                skill_summary=list(entry.signature_skills),
                form_names=[form.name for form in entry.forms],
                thresholds=[form.milestone_tokens for form in entry.forms],
                is_active=entry.lineage_id == active_lineage_id,
            )
        )
    return views
