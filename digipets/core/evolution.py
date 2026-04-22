"""Progression, care, flavor, and reaction helpers for Digipets V1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
import math

from digipets.core.catalog import ATTRIBUTE_ORDER, build_dex_view, get_catalog_entry
from digipets.core.models import CompanionGenome, CompanionState, DexEntryView, SpeciesCatalogEntry, UsageEvent

EVOLUTION_THRESHOLDS = (50_000, 250_000, 1_000_000)
BOND_GATE = 40
UNSOLICITED_COOLDOWN_SECONDS = 15 * 60
RARITY_STAT_FLOORS = {
    "common": 20,
    "uncommon": 28,
    "rare": 36,
    "epic": 48,
    "legendary": 60,
}
RARITY_SKILL_CEILING = {
    "common": "adept",
    "uncommon": "veteran",
    "rare": "elite",
    "epic": "mythic",
    "legendary": "apex",
}
ATTRIBUTE_THEMES: dict[str, dict[str, str]] = {
    "flame": {
        "accent": "#ff7a45",
        "label": "Flame Circuit",
        "trait": "turns momentum into visible spectacle",
    },
    "tide": {
        "accent": "#49c6ff",
        "label": "Tide Lattice",
        "trait": "smooths chaos into a recoverable flow",
    },
    "stone": {
        "accent": "#89c676",
        "label": "Stone Frame",
        "trait": "holds the line and stabilizes pressure",
    },
    "gale": {
        "accent": "#c6f3ff",
        "label": "Gale Vector",
        "trait": "moves first and scouts the cleanest lane",
    },
    "volt": {
        "accent": "#f7ec7d",
        "label": "Volt Relay",
        "trait": "chains fast wins into louder ones",
    },
    "shade": {
        "accent": "#a48cff",
        "label": "Shade Veil",
        "trait": "finds patterns in silence and shadow",
    },
    "aether": {
        "accent": "#ff9edb",
        "label": "Aether Halo",
        "trait": "thinks wide and talks in elegant leaps",
    },
    "machine": {
        "accent": "#9dd7ff",
        "label": "Machine Forge",
        "trait": "builds repeatable systems from scraps",
    },
}
LEGACY_TYPE_TO_LINEAGE = {
    "fire": "emberbyte",
    "water": "bubbloom",
    "earth": "gravemole",
    "air": "mistralynx",
    "light": "solwyrm",
    "dark": "nocturnib",
}
LEGACY_STAGE_TO_FORM = {
    "EGG": 1,
    "BABY": 1,
    "CHILD": 2,
    "TEEN": 2,
    "ADULT": 3,
    "EVOLVED": 4,
}
CARE_ALIASES = {
    "feed": "feed",
    "play": "play",
    "rest": "rest",
    "train": "train",
    "pet": "pet",
}


@dataclass(slots=True)
class EvolutionGoal:
    """Calculated next milestone status."""

    next_form: int | None
    threshold_tokens: int | None
    remaining_tokens: int
    bond_needed: int
    eligible: bool
    milestone_label: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "next_form": self.next_form,
            "threshold_tokens": self.threshold_tokens,
            "remaining_tokens": self.remaining_tokens,
            "bond_needed": self.bond_needed,
            "eligible": self.eligible,
            "milestone_label": self.milestone_label,
        }


def clamp(value: int, minimum: int = 0, maximum: int = 100) -> int:
    """Clamp a meter to safe bounds."""
    return max(minimum, min(maximum, int(value)))


def parse_timestamp(timestamp: str | None) -> datetime | None:
    """Parse an ISO8601 timestamp if one is available."""
    if not timestamp:
        return None
    cleaned = timestamp.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def utc_now() -> datetime:
    """Return the current UTC datetime."""
    return datetime.now(timezone.utc)


def stable_seed(*parts: Any) -> int:
    """Build a deterministic integer seed from mixed inputs."""
    material = "::".join(str(part) for part in parts)
    return int(sha256(material.encode("utf-8")).hexdigest()[:16], 16)


def primary_theme(genome: CompanionGenome | SpeciesCatalogEntry) -> dict[str, str]:
    """Return the visual theme for a genome or entry."""
    attribute = genome.primary_attribute
    return ATTRIBUTE_THEMES.get(attribute, ATTRIBUTE_THEMES[ATTRIBUTE_ORDER[0]])


def rarity_floor(rarity: str) -> int:
    """Return the base floor granted by rarity."""
    return RARITY_STAT_FLOORS[rarity]


def resolve_intelligence(entry: SpeciesCatalogEntry, genome: CompanionGenome) -> int:
    """Compute the numeric intelligence value from the entry band and genome seed."""
    minimum, maximum = entry.intelligence_band
    span = maximum - minimum
    return minimum + (genome.intelligence_seed % (span + 1))


def resolve_personality(entry: SpeciesCatalogEntry, genome: CompanionGenome) -> str:
    """Pick the active archetype from the allowed pool."""
    pool = entry.personality_pool
    return pool[genome.personality_seed % len(pool)]


def effective_total_tokens(event: UsageEvent) -> int:
    """Return the event token total using the v1 precedence rules."""
    return event.effective_total_tokens()


def xp_from_tokens(total_tokens: int) -> int:
    """Award at least one XP per usage event."""
    return max(1, math.floor(total_tokens / 1000))


def current_form_for_state(state: CompanionState) -> int:
    """Return the highest unlocked form gated by bond."""
    form = 1
    for threshold in EVOLUTION_THRESHOLDS:
        if state.lifetime_tokens >= threshold and state.bond >= BOND_GATE:
            form += 1
    return min(4, form)


def active_skills_for(entry: SpeciesCatalogEntry, current_form: int) -> list[str]:
    """Resolve the active skill list by current form."""
    skill_one, skill_two, skill_three = entry.signature_skills
    if current_form <= 1:
        return [skill_one]
    if current_form == 2:
        return [skill_one, skill_two]
    if current_form == 3:
        return [f"{skill_one}+", f"{skill_two}+"]
    capstone = entry.forms[-1].capstone_passive or f"{entry.display_name} Capstone"
    return [f"{skill_one}+", f"{skill_two}+", skill_three, capstone]


def evolution_goal(entry: SpeciesCatalogEntry, state: CompanionState) -> EvolutionGoal:
    """Describe the next evolution requirement."""
    current_form = current_form_for_state(state)
    if current_form >= 4:
        return EvolutionGoal(
            next_form=None,
            threshold_tokens=None,
            remaining_tokens=0,
            bond_needed=0,
            eligible=True,
            milestone_label="Final form reached",
        )
    threshold_tokens = EVOLUTION_THRESHOLDS[current_form - 1]
    remaining_tokens = max(0, threshold_tokens - state.lifetime_tokens)
    bond_needed = max(0, BOND_GATE - state.bond)
    eligible = remaining_tokens == 0 and bond_needed == 0
    return EvolutionGoal(
        next_form=current_form + 1,
        threshold_tokens=threshold_tokens,
        remaining_tokens=remaining_tokens,
        bond_needed=bond_needed,
        eligible=eligible,
        milestone_label=f"Reach {threshold_tokens:,} lifetime tokens and bond {BOND_GATE}+",
    )


def sprite_for(entry: SpeciesCatalogEntry, current_form: int, shiny: bool = False) -> str:
    """Return the current sprite art."""
    form = entry.forms[current_form - 1]
    lines = list(form.sprite)
    if shiny:
        lines.append("    ✦ shiny signal ✦")
    return "\n".join(lines)


def mood_label(state: CompanionState) -> str:
    """Compute a readable ambient mood label."""
    signal = (state.bond + state.satiety + state.energy + (100 - state.mischief)) // 4
    if signal >= 86:
        return "Mythic"
    if signal >= 70:
        return "Locked In"
    if signal >= 55:
        return "Stable"
    if signal >= 35:
        return "Gremlin"
    return "Overclocked"


def _recent_xp(state: CompanionState, window: int = 20) -> int:
    recent_events = state.usage_events[-window:]
    return sum(event.xp_awarded() for event in recent_events)


def recompute_progress(entry: SpeciesCatalogEntry, state: CompanionState) -> None:
    """Recompute short-term level, current form, and active skills."""
    previous_form = state.current_form
    recent_xp = _recent_xp(state)
    state.level = max(1, min(50, 1 + recent_xp // 20))
    state.xp = recent_xp % 20
    state.current_form = current_form_for_state(state)
    state.active_skills = active_skills_for(entry, state.current_form)
    floor = rarity_floor(entry.rarity)
    state.satiety = clamp(state.satiety, minimum=floor, maximum=100)
    state.energy = clamp(state.energy, minimum=floor, maximum=100)
    state.mischief = clamp(state.mischief, minimum=floor // 2, maximum=100)
    state.bond = clamp(state.bond)
    if state.current_form > previous_form:
        form = entry.forms[state.current_form - 1]
        state.record(
            "evolution",
            f"{entry.display_name} evolved into form {state.current_form}: {form.name}.",
            form=form.name,
            specialty=entry.specialty,
        )


def _system_cursor(state: CompanionState):
    return state.cursor_for("_system")


def apply_passive_effects(entry: SpeciesCatalogEntry, state: CompanionState, now: datetime | None = None) -> dict[str, int]:
    """Apply idle decay in 30-minute slices while respecting rarity floors."""
    now = now or utc_now()
    cursor = _system_cursor(state)
    last_decay = parse_timestamp(cursor.metadata.get("last_decay_at")) or now
    elapsed_seconds = max(0, int((now - last_decay).total_seconds()))
    steps = elapsed_seconds // 1800
    if steps <= 0:
        return {"satiety": 0, "energy": 0, "mischief": 0}

    satiety_delta = -(steps * 2)
    energy_delta = -max(1, steps)
    mischief_delta = min(steps * 2, 10)

    floor = rarity_floor(entry.rarity)
    state.satiety = clamp(state.satiety + satiety_delta, minimum=floor, maximum=100)
    state.energy = clamp(state.energy + energy_delta, minimum=floor, maximum=100)
    state.mischief = clamp(state.mischief + mischief_delta, minimum=floor // 2, maximum=100)
    cursor.metadata["last_decay_at"] = now.replace(microsecond=0).isoformat()
    if steps:
        state.record(
            "pulse",
            "Ambient drift nudged the habitat while the companion was offline.",
            satiety_delta=satiety_delta,
            energy_delta=energy_delta,
            mischief_delta=mischief_delta,
        )
    return {
        "satiety": satiety_delta,
        "energy": energy_delta,
        "mischief": mischief_delta,
    }


def hatch_companion(
    entry: SpeciesCatalogEntry,
    *,
    nickname: str,
    hatch_seed: int | str | None = None,
    shiny: bool | None = None,
) -> tuple[CompanionGenome, CompanionState]:
    """Create a new immutable genome and mutable state pair."""
    base_seed = stable_seed(entry.lineage_id, nickname, hatch_seed or utc_now().isoformat())
    genome = CompanionGenome(
        lineage_id=entry.lineage_id,
        rarity=entry.rarity,
        primary_attribute=entry.primary_attribute,
        secondary_attribute=entry.secondary_attribute,
        specialty=entry.specialty,
        intelligence_seed=stable_seed(base_seed, "intelligence"),
        personality_seed=stable_seed(base_seed, "personality"),
        shiny=(base_seed % 128 == 0) if shiny is None else shiny,
        hatch_seed=base_seed,
    )
    state = CompanionState(
        nickname=nickname,
        current_form=1,
        level=1,
        xp=0,
        lifetime_tokens=0,
        bond=32,
        satiety=max(72, rarity_floor(entry.rarity)),
        energy=max(78, rarity_floor(entry.rarity)),
        mischief=42,
        active_skills=active_skills_for(entry, 1),
    )
    _system_cursor(state).metadata["last_decay_at"] = utc_now().replace(microsecond=0).isoformat()
    state.record(
        "hatch",
        f"{nickname} hatched from the {entry.display_name} lineage.",
        lineage=entry.lineage_id,
        specialty=entry.specialty,
    )
    return genome, state


def apply_care_action(entry: SpeciesCatalogEntry, state: CompanionState, action: str, *, focus: str | None = None) -> None:
    """Apply a care or play command to the companion."""
    normalized = CARE_ALIASES.get(action, action)
    if normalized == "feed":
        state.satiety = clamp(state.satiety + 18)
        state.energy = clamp(state.energy + 3)
        state.bond = clamp(state.bond + 6)
        state.mischief = clamp(state.mischief - 2)
        state.record("care", "Fed the companion a packet of ember fruit.")
    elif normalized == "play":
        state.bond = clamp(state.bond + 8)
        state.energy = clamp(state.energy - 6)
        state.satiety = clamp(state.satiety - 3)
        state.mischief = clamp(state.mischief + 5)
        state.record("care", "Played a quick arcade chase through the habitat.")
    elif normalized == "rest":
        state.energy = clamp(state.energy + 20)
        state.bond = clamp(state.bond + 3)
        state.mischief = clamp(state.mischief - 4)
        state.record("care", "Queued a recovery loop and let the pet cool off.")
    elif normalized == "train":
        state.energy = clamp(state.energy - 12)
        state.bond = clamp(state.bond + 5)
        state.mischief = clamp(state.mischief + 6)
        state.record(
            "train",
            f"Drilled the companion's {focus or entry.specialty} routines.",
            focus=focus or entry.specialty,
        )
    elif normalized == "pet":
        state.bond = clamp(state.bond + 4)
        state.mischief = clamp(state.mischief - 1)
        state.record("care", "Gave the companion a reassuring scritch between the antennae.")
    else:
        raise ValueError(f"Unknown care action: {action}")
    recompute_progress(entry, state)


def record_usage_event(entry: SpeciesCatalogEntry, state: CompanionState, event: UsageEvent) -> bool:
    """Record a normalized usage event and recompute progression."""
    cursor = state.cursor_for(event.host)
    if cursor.knows(event.event_id):
        return False

    total_tokens = effective_total_tokens(event)
    cursor.remember(event.event_id)
    cursor.last_synced_at = event.timestamp
    cursor.last_session_id = event.session_id
    cursor.cursor = event.event_id
    state.usage_events.append(event)
    state.usage_events = state.usage_events[-512:]
    state.lifetime_tokens += total_tokens
    if state.bond < 39:
        state.bond = min(39, clamp(state.bond + min(3, total_tokens // 100_000)))
    state.energy = clamp(state.energy - min(8, max(1, total_tokens // 50_000)))
    state.mischief = clamp(state.mischief + min(6, max(1, total_tokens // 200_000)))
    state.record(
        "usage",
        f"Ingested {total_tokens:,} tokens from {event.host}.",
        host=event.host,
        session_id=event.session_id,
        total_tokens=total_tokens,
        source=event.source,
    )
    recompute_progress(entry, state)
    return True


def profile_snapshot(entry: SpeciesCatalogEntry, genome: CompanionGenome, state: CompanionState) -> dict[str, Any]:
    """Build a structured profile view of the companion."""
    goal = evolution_goal(entry, state)
    theme = primary_theme(genome)
    return {
        "nickname": state.nickname,
        "lineage": entry.display_name,
        "lineage_id": entry.lineage_id,
        "rarity": entry.rarity,
        "current_form": state.current_form,
        "current_form_name": entry.forms[state.current_form - 1].name,
        "level": state.level,
        "xp": state.xp,
        "lifetime_tokens": state.lifetime_tokens,
        "bond": state.bond,
        "satiety": state.satiety,
        "energy": state.energy,
        "mischief": state.mischief,
        "active_skills": list(state.active_skills),
        "specialty": entry.specialty,
        "primary_attribute": entry.primary_attribute,
        "secondary_attribute": entry.secondary_attribute,
        "intelligence": resolve_intelligence(entry, genome),
        "intelligence_band": entry.intelligence_band,
        "personality": resolve_personality(entry, genome),
        "skill_ceiling": RARITY_SKILL_CEILING[entry.rarity],
        "theme": theme,
        "mood": mood_label(state),
        "goal": goal.to_dict(),
        "shiny": genome.shiny,
    }


def build_status_lines(entry: SpeciesCatalogEntry, genome: CompanionGenome, state: CompanionState) -> list[str]:
    """Create the CLI status view."""
    profile = profile_snapshot(entry, genome, state)
    goal = profile["goal"]
    secondary = f" / {entry.secondary_attribute}" if entry.secondary_attribute else ""
    return [
        f"DIGIPETS // {state.nickname}",
        f"Lineage: {entry.display_name} ({entry.rarity.upper()})",
        f"Form {state.current_form}: {profile['current_form_name']}  Mood: {profile['mood']}",
        f"Attributes: {entry.primary_attribute}{secondary}  Specialty: {entry.specialty}",
        f"Level: {state.level}  XP Meter: {state.xp}/20  Lifetime Tokens: {state.lifetime_tokens:,}",
        f"Bond: {state.bond}%  Satiety: {state.satiety}%  Energy: {state.energy}%  Mischief: {state.mischief}%",
        f"Skills: {', '.join(state.active_skills)}",
        f"Next: {goal['milestone_label']} (need {goal['remaining_tokens']:,} tokens, {goal['bond_needed']} bond)",
    ]


def build_profile_lines(entry: SpeciesCatalogEntry, genome: CompanionGenome, state: CompanionState) -> list[str]:
    """Create the verbose CLI profile output."""
    profile = profile_snapshot(entry, genome, state)
    form_names = " -> ".join(form.name for form in entry.forms)
    return [
        *build_status_lines(entry, genome, state),
        f"Intelligence: {profile['intelligence']} within band {entry.intelligence_band[0]}-{entry.intelligence_band[1]}",
        f"Personality: {profile['personality']}  Skill ceiling: {profile['skill_ceiling']}",
        f"Evolution path: {form_names}",
        f"Signature skills: {', '.join(entry.signature_skills)}",
        f"Personality pool: {', '.join(entry.personality_pool)}",
        f"Lore: {entry.lore}",
    ]


def build_dex_lines(active_lineage_id: str | None = None) -> list[str]:
    """Create a CLI Buddydex encyclopedia output."""
    lines = ["BUDDYDEX // all lineages unlocked"]
    for view in build_dex_view(active_lineage_id):
        marker = "★" if view.is_active else "-"
        lines.append(
            f"{marker} {view.display_name:<18} [{view.rarity}] {view.attributes:<15} {', '.join(view.form_names)}"
        )
    return lines


def visible_len(text: str) -> int:
    """Approximate visible length for quip truncation."""
    return len(text)


def shorten_visible(text: str, limit: int = 140) -> str:
    """Clamp a quip to one line and the requested visible length."""
    squashed = " ".join(text.splitlines()).strip()
    if visible_len(squashed) <= limit:
        return squashed
    return squashed[: limit - 1].rstrip() + "…"


def last_reaction_text(state: CompanionState) -> str | None:
    """Return the most recent recorded reaction text without mutating state."""
    for event in reversed(state.history):
        if event.kind == "reaction":
            return event.message
    return None


def reaction_cooldown_remaining(state: CompanionState, now: datetime | None = None) -> int:
    """Return seconds until the next unsolicited reaction is allowed."""
    now = now or utc_now()
    last_reaction = parse_timestamp(state.last_reaction_at)
    if last_reaction is None:
        return 0
    elapsed = int((now - last_reaction).total_seconds())
    return max(0, UNSOLICITED_COOLDOWN_SECONDS - elapsed)


def get_companion_reaction(
    entry: SpeciesCatalogEntry,
    genome: CompanionGenome,
    state: CompanionState,
    *,
    prompt: str = "",
    host: str = "manual",
    addressed: bool = False,
    milestone: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Generate a rate-limited ambient or direct-response quip."""
    now = now or utc_now()
    last_reaction = parse_timestamp(state.last_reaction_at)
    cursor = _system_cursor(state)
    last_milestone = cursor.metadata.get("last_milestone_reaction")
    cooldown_active = (
        not addressed
        and milestone is None
        and last_reaction is not None
        and (now - last_reaction).total_seconds() < UNSOLICITED_COOLDOWN_SECONDS
    )
    milestone_blocked = bool(milestone) and milestone == last_milestone and not addressed
    if cooldown_active or milestone_blocked:
        remaining = 0
        if cooldown_active and last_reaction is not None:
            remaining = max(0, UNSOLICITED_COOLDOWN_SECONDS - int((now - last_reaction).total_seconds()))
        return {
            "allowed": False,
            "cooldown_seconds": remaining,
            "reaction": "",
        }

    personality = resolve_personality(entry, genome)
    intelligence = resolve_intelligence(entry, genome)
    form_name = entry.forms[state.current_form - 1].name
    if addressed:
        if intelligence >= 80:
            reaction = f"{state.nickname}/{form_name}: pattern confirmed—{entry.specialty} will carry the next push cleanly."
        elif intelligence >= 50:
            reaction = f"{state.nickname}: I see the lane—lean on {entry.specialty} and keep the rhythm steady."
        else:
            reaction = f"{state.nickname}: hey, we got this—more {entry.specialty}, less panic."
    elif milestone:
        reaction = f"{state.nickname}: milestone hit—{milestone}. My {entry.specialty} circuits are singing."
    else:
        mood = mood_label(state).lower()
        personality_note = {
            "cheeky": "I stole a tiny win while you blinked.",
            "loyal": "Still here. Still synced.",
            "showboat": "Tell them that combo looked easy.",
            "gentle": "Breathe. The loop is still kind.",
            "dreamy": "The next step already feels lighter.",
            "playful": "One more clean move and I cartwheel.",
            "stoic": "Pressure is just terrain.",
            "gruff": "Keep digging. The bedrock is close.",
            "guardian": "I've got the flank; you take the front.",
            "restless": "I can already smell the next shortcut.",
            "curious": "Something interesting is wobbling nearby.",
            "teasing": "You call it chaos. I call it entertainment.",
            "competitive": "Give me a target and watch me lap it.",
            "focused": "Signal clean. Hands steady. Go.",
            "snarky": "Would've been faster if the universe respected my schedule.",
            "wry": "I noticed the bug pretending to be subtle.",
            "watchful": "Quiet room. Loud clues.",
            "mischievous": "I nudged the odds a little. You're welcome.",
            "inventive": "I can build a bridge from whatever's left on the bench.",
            "earnest": "We can make this sturdy and still pretty.",
            "proud": "That was premium craftsmanship.",
            "regal": "Proceed. The campaign is favorable.",
            "cryptic": "The answer keeps circling the bright edge of the map.",
            "protective": "I won't let the loop collapse on you.",
        }[personality]
        reaction = f"{state.nickname}: {personality_note} ({mood})"

    reaction = shorten_visible(reaction, limit=140)
    state.last_reaction_at = now.replace(microsecond=0).isoformat()
    if milestone:
        cursor.metadata["last_milestone_reaction"] = milestone
    state.record("reaction", reaction, host=host, addressed=addressed, milestone=milestone)
    return {
        "allowed": True,
        "cooldown_seconds": UNSOLICITED_COOLDOWN_SECONDS,
        "reaction": reaction,
    }


def dex_entry_view(lineage_id: str, *, active_lineage_id: str | None = None) -> DexEntryView:
    """Return a single Buddydex view entry."""
    for view in build_dex_view(active_lineage_id):
        if view.lineage_id == lineage_id:
            return view
    raise KeyError(f"Unknown dex lineage '{lineage_id}'.")


def restore_legacy_identity(legacy_type: str | None) -> SpeciesCatalogEntry:
    """Resolve a legacy elemental type to a lineage entry."""
    lineage_id = LEGACY_TYPE_TO_LINEAGE.get((legacy_type or "").lower(), "emberbyte")
    return get_catalog_entry(lineage_id)
