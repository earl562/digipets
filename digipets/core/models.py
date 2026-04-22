"""Core typed models for Digipets V1."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_timestamp() -> str:
    """Return an ISO8601 UTC timestamp."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(slots=True)
class EvolutionForm:
    """A single form inside a lineage."""

    form_index: int
    name: str
    title: str
    milestone_tokens: int
    cosmetic_flair: str
    capstone_passive: str | None = None
    sprite: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "EvolutionForm":
        return cls(
            form_index=int(payload["form_index"]),
            name=str(payload["name"]),
            title=str(payload["title"]),
            milestone_tokens=int(payload.get("milestone_tokens", 0)),
            cosmetic_flair=str(payload.get("cosmetic_flair", "")),
            capstone_passive=payload.get("capstone_passive"),
            sprite=[str(line) for line in payload.get("sprite", [])],
        )


@dataclass(slots=True)
class SpeciesCatalogEntry:
    """Catalog metadata for one lineage."""

    lineage_id: str
    display_name: str
    rarity: str
    primary_attribute: str
    secondary_attribute: str | None
    specialty: str
    signature_skills: list[str]
    intelligence_band: tuple[int, int]
    personality_pool: list[str]
    lore: str
    forms: list[EvolutionForm]

    def to_dict(self) -> dict[str, Any]:
        return {
            "lineage_id": self.lineage_id,
            "display_name": self.display_name,
            "rarity": self.rarity,
            "primary_attribute": self.primary_attribute,
            "secondary_attribute": self.secondary_attribute,
            "specialty": self.specialty,
            "signature_skills": list(self.signature_skills),
            "intelligence_band": list(self.intelligence_band),
            "personality_pool": list(self.personality_pool),
            "lore": self.lore,
            "forms": [form.to_dict() for form in self.forms],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SpeciesCatalogEntry":
        return cls(
            lineage_id=str(payload["lineage_id"]),
            display_name=str(payload["display_name"]),
            rarity=str(payload["rarity"]),
            primary_attribute=str(payload["primary_attribute"]),
            secondary_attribute=(
                str(payload["secondary_attribute"])
                if payload.get("secondary_attribute")
                else None
            ),
            specialty=str(payload["specialty"]),
            signature_skills=[str(skill) for skill in payload.get("signature_skills", [])],
            intelligence_band=tuple(int(value) for value in payload.get("intelligence_band", (0, 0))),
            personality_pool=[str(value) for value in payload.get("personality_pool", [])],
            lore=str(payload.get("lore", "")),
            forms=[EvolutionForm.from_dict(item) for item in payload.get("forms", [])],
        )


@dataclass(slots=True)
class CompanionGenome:
    """Immutable generated identity for the active companion."""

    lineage_id: str
    rarity: str
    primary_attribute: str
    secondary_attribute: str | None
    specialty: str
    intelligence_seed: int
    personality_seed: int
    shiny: bool
    hatch_seed: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CompanionGenome":
        return cls(
            lineage_id=str(payload["lineage_id"]),
            rarity=str(payload["rarity"]),
            primary_attribute=str(payload["primary_attribute"]),
            secondary_attribute=(
                str(payload["secondary_attribute"])
                if payload.get("secondary_attribute")
                else None
            ),
            specialty=str(payload["specialty"]),
            intelligence_seed=int(payload["intelligence_seed"]),
            personality_seed=int(payload["personality_seed"]),
            shiny=bool(payload.get("shiny", False)),
            hatch_seed=int(payload["hatch_seed"]),
        )


@dataclass(slots=True)
class UsageEvent:
    """Normalized usage signal ingested from a host adapter."""

    event_id: str
    host: str
    session_id: str
    project_id: str
    timestamp: str
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int | None = None
    source: str = ""

    def effective_total_tokens(self) -> int:
        if self.total_tokens is not None:
            return max(0, int(self.total_tokens))
        return max(
            0,
            int(self.input_tokens)
            + int(self.cached_input_tokens)
            + int(self.output_tokens)
            + int(self.reasoning_tokens),
        )

    def xp_awarded(self) -> int:
        return max(1, self.effective_total_tokens() // 1000)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "host": self.host,
            "session_id": self.session_id,
            "project_id": self.project_id,
            "timestamp": self.timestamp,
            "input_tokens": self.input_tokens,
            "cached_input_tokens": self.cached_input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "total_tokens": self.total_tokens,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "UsageEvent":
        return cls(
            event_id=str(payload["event_id"]),
            host=str(payload["host"]),
            session_id=str(payload.get("session_id", "")),
            project_id=str(payload.get("project_id", "")),
            timestamp=str(payload.get("timestamp", utc_timestamp())),
            input_tokens=int(payload.get("input_tokens", 0) or 0),
            cached_input_tokens=int(payload.get("cached_input_tokens", 0) or 0),
            output_tokens=int(payload.get("output_tokens", 0) or 0),
            reasoning_tokens=int(payload.get("reasoning_tokens", 0) or 0),
            total_tokens=(
                int(payload["total_tokens"])
                if payload.get("total_tokens") is not None
                else None
            ),
            source=str(payload.get("source", "")),
        )


@dataclass(slots=True)
class AdapterCursorState:
    """Persisted cursor and dedupe state for one adapter host."""

    host: str
    cursor: str | None = None
    last_synced_at: str | None = None
    last_session_id: str | None = None
    seen_event_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def knows(self, event_id: str) -> bool:
        return event_id in self.seen_event_ids

    def remember(self, event_id: str, *, limit: int = 4096) -> None:
        if event_id in self.seen_event_ids:
            return
        self.seen_event_ids.append(event_id)
        if len(self.seen_event_ids) > limit:
            self.seen_event_ids = self.seen_event_ids[-limit:]

    def to_dict(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "cursor": self.cursor,
            "last_synced_at": self.last_synced_at,
            "last_session_id": self.last_session_id,
            "seen_event_ids": list(self.seen_event_ids),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AdapterCursorState":
        return cls(
            host=str(payload.get("host", "unknown")),
            cursor=payload.get("cursor"),
            last_synced_at=payload.get("last_synced_at"),
            last_session_id=payload.get("last_session_id"),
            seen_event_ids=[str(value) for value in payload.get("seen_event_ids", [])],
            metadata=dict(payload.get("metadata", {})),
        )


@dataclass(slots=True)
class TimelineEvent:
    """Human-readable timeline entry."""

    kind: str
    message: str
    timestamp: str = field(default_factory=utc_timestamp)
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message,
            "timestamp": self.timestamp,
            "data": dict(self.data),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TimelineEvent":
        return cls(
            kind=str(payload.get("kind", "system")),
            message=str(payload.get("message", "")),
            timestamp=str(payload.get("timestamp", utc_timestamp())),
            data=dict(payload.get("data", {})),
        )


@dataclass(slots=True)
class CompanionState:
    """Mutable soul/progress state for the active companion."""

    nickname: str
    current_form: int
    level: int
    xp: int
    lifetime_tokens: int
    bond: int
    satiety: int
    energy: int
    mischief: int
    active_skills: list[str] = field(default_factory=list)
    last_reaction_at: str | None = None
    adapter_state: dict[str, AdapterCursorState] = field(default_factory=dict)
    history: list[TimelineEvent] = field(default_factory=list)
    usage_events: list[UsageEvent] = field(default_factory=list)

    def record(self, kind: str, message: str, **data: Any) -> None:
        self.history.append(TimelineEvent(kind=kind, message=message, data=data))
        self.history = self.history[-160:]

    def cursor_for(self, host: str) -> AdapterCursorState:
        if host not in self.adapter_state:
            self.adapter_state[host] = AdapterCursorState(host=host)
        return self.adapter_state[host]

    def to_dict(self) -> dict[str, Any]:
        return {
            "nickname": self.nickname,
            "current_form": self.current_form,
            "level": self.level,
            "xp": self.xp,
            "lifetime_tokens": self.lifetime_tokens,
            "bond": self.bond,
            "satiety": self.satiety,
            "energy": self.energy,
            "mischief": self.mischief,
            "active_skills": list(self.active_skills),
            "last_reaction_at": self.last_reaction_at,
            "adapter_state": {
                key: value.to_dict() for key, value in sorted(self.adapter_state.items())
            },
            "history": [event.to_dict() for event in self.history],
            "usage_events": [event.to_dict() for event in self.usage_events],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CompanionState":
        return cls(
            nickname=str(payload.get("nickname", "NovaByte")),
            current_form=int(payload.get("current_form", 1)),
            level=int(payload.get("level", 1)),
            xp=int(payload.get("xp", 0)),
            lifetime_tokens=int(payload.get("lifetime_tokens", 0)),
            bond=int(payload.get("bond", 30)),
            satiety=int(payload.get("satiety", 70)),
            energy=int(payload.get("energy", 70)),
            mischief=int(payload.get("mischief", 40)),
            active_skills=[str(value) for value in payload.get("active_skills", [])],
            last_reaction_at=payload.get("last_reaction_at"),
            adapter_state={
                str(key): AdapterCursorState.from_dict(value)
                for key, value in dict(payload.get("adapter_state", {})).items()
            },
            history=[TimelineEvent.from_dict(item) for item in payload.get("history", [])],
            usage_events=[UsageEvent.from_dict(item) for item in payload.get("usage_events", [])],
        )


@dataclass(slots=True)
class DexEntryView:
    """A UI-friendly Buddydex view for one lineage."""

    lineage_id: str
    display_name: str
    rarity: str
    attributes: str
    specialty: str
    intelligence_band: tuple[int, int]
    personality_pool: list[str]
    skill_summary: list[str]
    form_names: list[str]
    thresholds: list[int]
    is_active: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "lineage_id": self.lineage_id,
            "display_name": self.display_name,
            "rarity": self.rarity,
            "attributes": self.attributes,
            "specialty": self.specialty,
            "intelligence_band": list(self.intelligence_band),
            "personality_pool": list(self.personality_pool),
            "skill_summary": list(self.skill_summary),
            "form_names": list(self.form_names),
            "thresholds": list(self.thresholds),
            "is_active": self.is_active,
        }
