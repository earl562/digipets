"""Schema-v2 persistence and migration for Digipets."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json
import os

from digipets.core.catalog import get_catalog_entry
from digipets.core.evolution import (
    LEGACY_STAGE_TO_FORM,
    hatch_companion,
    recompute_progress,
    restore_legacy_identity,
)
from digipets.core.models import CompanionGenome, CompanionState, TimelineEvent

DEFAULT_HOME = ".digipets"
DEFAULT_STATE_FILE = "state.json"
DEFAULT_ADAPTERS_DIR = "adapters"
SCHEMA_VERSION = 2


@dataclass(slots=True)
class DigipetsSave:
    """The top-level persisted Digipets document."""

    schema_version: int
    genome: CompanionGenome
    state: CompanionState
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        metadata = dict(self.metadata)
        metadata.setdefault("schema_label", "digipets-v2")
        return {
            "schema_version": self.schema_version,
            "genome": self.genome.to_dict(),
            "state": self.state.to_dict(),
            "metadata": metadata,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DigipetsSave":
        return cls(
            schema_version=int(payload.get("schema_version", SCHEMA_VERSION)),
            genome=CompanionGenome.from_dict(dict(payload.get("genome", {}))),
            state=CompanionState.from_dict(dict(payload.get("state", {}))),
            metadata=dict(payload.get("metadata", {})),
        )


def default_home_dir() -> Path:
    """Resolve the Digipets home directory."""
    if home_override := os.environ.get("DIGIPETS_HOME"):
        return Path(home_override).expanduser()
    return Path.home() / DEFAULT_HOME


def default_state_path() -> Path:
    """Resolve the main state file path."""
    return default_home_dir() / DEFAULT_STATE_FILE


def default_adapter_cursor_path(host: str) -> Path:
    """Resolve the adapter cursor file path for a host."""
    return default_home_dir() / DEFAULT_ADAPTERS_DIR / f"{host}.json"


def utc_metadata() -> dict[str, str]:
    """Return save metadata with timestamps."""
    from digipets.core.models import utc_timestamp

    stamp = utc_timestamp()
    return {
        "created_at": stamp,
        "updated_at": stamp,
        "schema_label": "digipets-v2",
    }


class StateStore:
    """Load and save Digipets state as a JSON document."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_state_path()

    def fresh(
        self,
        *,
        nickname: str = "NovaByte",
        lineage_id: str = "emberbyte",
        hatch_seed: int | str | None = None,
    ) -> DigipetsSave:
        entry = get_catalog_entry(lineage_id)
        genome, state = hatch_companion(entry, nickname=nickname, hatch_seed=hatch_seed)
        return DigipetsSave(
            schema_version=SCHEMA_VERSION,
            genome=genome,
            state=state,
            metadata=utc_metadata(),
        )

    def load(
        self,
        *,
        nickname: str = "NovaByte",
        lineage_id: str = "emberbyte",
        create_if_missing: bool = True,
    ) -> DigipetsSave:
        if not self.path.exists():
            if not create_if_missing:
                raise FileNotFoundError(self.path)
            save = self.fresh(nickname=nickname, lineage_id=lineage_id)
            self.save(save)
            return save

        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if int(payload.get("schema_version", 0) or 0) >= SCHEMA_VERSION and "genome" in payload:
            save = DigipetsSave.from_dict(payload)
        else:
            save = migrate_legacy_payload(payload)
            self.save(save)
        save.metadata.setdefault("created_at", save.metadata.get("updated_at"))
        save.metadata.setdefault("updated_at", save.metadata.get("created_at"))
        if not save.state.history:
            save.state.record("boot", "Recovered Digipets state from storage.")
        return save

    def save(self, save: DigipetsSave) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        save.metadata.setdefault("created_at", utc_metadata()["created_at"])
        from digipets.core.models import utc_timestamp

        save.metadata["updated_at"] = utc_timestamp()
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(save.to_dict(), indent=2), encoding="utf-8")
        temp_path.replace(self.path)


def _legacy_threshold_for_form(form_index: int) -> int:
    return {1: 0, 2: 50_000, 3: 250_000, 4: 1_000_000}[form_index]


def migrate_legacy_payload(payload: dict[str, Any]) -> DigipetsSave:
    """Convert the original single-pet prototype payload into schema v2."""
    pet = dict(payload.get("pet", payload))
    nickname = str(pet.get("name", "NovaByte"))
    entry = restore_legacy_identity(str(pet.get("pet_type", "fire")))
    genome, state = hatch_companion(
        entry,
        nickname=nickname,
        hatch_seed=f"legacy::{nickname}::{pet.get('created_at', '0')}::{entry.lineage_id}",
    )

    mapped_form = LEGACY_STAGE_TO_FORM.get(str(pet.get("stage", "EGG")).upper(), 1)
    state.nickname = nickname
    state.current_form = mapped_form
    state.level = max(1, int(pet.get("level", 1) or 1))
    state.xp = max(0, int(pet.get("experience", 0) or 0))
    state.lifetime_tokens = max(_legacy_threshold_for_form(mapped_form), state.xp * 1000)
    state.bond = max(40 if mapped_form > 1 else 0, min(100, int(pet.get("happiness", 50) or 50)))
    state.satiety = min(100, max(0, int(pet.get("hunger", 50) or 50)))
    state.energy = min(100, max(0, int(pet.get("energy", 50) or 50)))
    state.mischief = 40
    state.history = []

    gateway = dict(payload.get("gateway", {}))
    for item in payload.get("history", []):
        if isinstance(item, dict):
            state.history.append(TimelineEvent.from_dict(item))
    if gateway:
        cursor = state.cursor_for("legacy_gateway")
        cursor.metadata["gateway_type"] = gateway.get("gateway_type")
        cursor.metadata["config"] = dict(gateway.get("config", {}))
        state.record(
            "migration",
            "Imported legacy gateway settings into adapter metadata.",
            gateway_type=gateway.get("gateway_type", "manual"),
        )
    state.record(
        "migration",
        "Migrated a legacy Digipets save into schema v2.",
        previous_stage=pet.get("stage", "EGG"),
        mapped_form=mapped_form,
    )
    recompute_progress(entry, state)
    return DigipetsSave(
        schema_version=SCHEMA_VERSION,
        genome=genome,
        state=state,
        metadata={
            **utc_metadata(),
            "migrated_from": "legacy-v1",
        },
    )


def export_save(save: DigipetsSave, destination: Path) -> None:
    """Export the current save to a path."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(save.to_dict(), indent=2), encoding="utf-8")


def import_save(source: Path) -> DigipetsSave:
    """Load an exported Digipets save from disk."""
    payload = json.loads(source.read_text(encoding="utf-8"))
    if int(payload.get("schema_version", 0) or 0) >= SCHEMA_VERSION and "genome" in payload:
        return DigipetsSave.from_dict(payload)
    return migrate_legacy_payload(payload)
