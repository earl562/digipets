"""Core behavior tests for Digipets V1."""

from __future__ import annotations

from pathlib import Path
import json
import tempfile
import unittest

from digipets.core.adapters import parse_codex_usage_events, parse_opencode_stats, parse_opencode_usage_events, sync_events
from digipets.core.catalog import build_dex_view, get_catalog_entry, list_catalog_entries
from digipets.core.config import StateStore, migrate_legacy_payload
from digipets.core.evolution import (
    BOND_GATE,
    active_skills_for,
    evolution_goal,
    hatch_companion,
    recompute_progress,
    resolve_intelligence,
)
from digipets.core.models import UsageEvent

FIXTURES = Path(__file__).parent / "fixtures"


class FakeCompletedProcess:
    def __init__(self, *, stdout: str = "", stderr: str = "", returncode: int = 0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class DigipetsCoreTests(unittest.TestCase):
    def test_catalog_validation_has_8_lineages_and_32_forms(self) -> None:
        entries = list_catalog_entries()
        self.assertEqual(len(entries), 8)
        self.assertEqual(sum(len(entry.forms) for entry in entries), 32)
        self.assertEqual(entries[0].display_name, "Bubbloom")

    def test_hatch_is_deterministic_for_a_seed(self) -> None:
        entry = get_catalog_entry("emberbyte")
        genome_a, state_a = hatch_companion(entry, nickname="Nova", hatch_seed=12345)
        genome_b, state_b = hatch_companion(entry, nickname="Nova", hatch_seed=12345)
        self.assertEqual(genome_a.to_dict(), genome_b.to_dict())
        self.assertEqual(state_a.to_dict(), state_b.to_dict())

    def test_intelligence_stays_within_rarity_band(self) -> None:
        for entry in list_catalog_entries():
            genome, _ = hatch_companion(entry, nickname=entry.display_name, hatch_seed=entry.lineage_id)
            intelligence = resolve_intelligence(entry, genome)
            self.assertGreaterEqual(intelligence, entry.intelligence_band[0])
            self.assertLessEqual(intelligence, entry.intelligence_band[1])

    def test_evolution_thresholds_require_bond_gate(self) -> None:
        entry = get_catalog_entry("voltad")
        _, state = hatch_companion(entry, nickname="Zed", hatch_seed=1)
        state.lifetime_tokens = 50_000
        state.bond = BOND_GATE - 1
        recompute_progress(entry, state)
        self.assertEqual(state.current_form, 1)
        self.assertFalse(evolution_goal(entry, state).eligible)

        state.bond = BOND_GATE
        recompute_progress(entry, state)
        self.assertEqual(state.current_form, 2)

    def test_skill_unlock_order_matches_form_progression(self) -> None:
        entry = get_catalog_entry("ferroxolotl")
        self.assertEqual(active_skills_for(entry, 1), [entry.signature_skills[0]])
        self.assertEqual(active_skills_for(entry, 2), entry.signature_skills[:2])
        self.assertEqual(active_skills_for(entry, 3), [f"{entry.signature_skills[0]}+", f"{entry.signature_skills[1]}+"])
        form_four = active_skills_for(entry, 4)
        self.assertIn(entry.signature_skills[2], form_four)
        self.assertIn(entry.forms[-1].capstone_passive, form_four)

    def test_migration_preserves_legacy_nickname_meters_and_history(self) -> None:
        legacy_payload = {
            "pet": {
                "name": "Arc",
                "pet_type": "air",
                "stage": "ADULT",
                "level": 7,
                "experience": 88,
                "happiness": 73,
                "hunger": 61,
                "energy": 44,
                "created_at": 123.0,
            },
            "gateway": {"gateway_type": "manual", "config": {"legacy": True}},
            "history": [{"kind": "boot", "message": "Legacy hello", "timestamp": "2026-04-22T10:00:00Z"}],
        }
        migrated = migrate_legacy_payload(legacy_payload)
        self.assertEqual(migrated.state.nickname, "Arc")
        self.assertEqual(migrated.genome.lineage_id, "mistralynx")
        self.assertEqual(migrated.state.satiety, 61)
        self.assertEqual(migrated.state.energy, 44)
        self.assertEqual(migrated.state.history[0].message, "Legacy hello")
        self.assertEqual(migrated.schema_version, 2)

    def test_usage_event_deduplication_skips_replays(self) -> None:
        entry = get_catalog_entry("emberbyte")
        _, state = hatch_companion(entry, nickname="Nova", hatch_seed=99)
        event = UsageEvent(
            event_id="evt-1",
            host="manual",
            session_id="s1",
            project_id="p1",
            timestamp="2026-04-22T12:00:00Z",
            total_tokens=2_000,
            source="manual",
        )
        result = sync_events(entry, state, [event, event])
        self.assertEqual(result["applied"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(state.lifetime_tokens, 2_000)

    def test_codex_and_opencode_collectors_match_token_totals(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            codex_root = Path(temp_dir) / "codex" / "2026" / "04" / "22"
            codex_root.mkdir(parents=True)
            fixture = FIXTURES / "codex_session.jsonl"
            session_path = codex_root / "rollout-sample.jsonl"
            session_path.write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
            codex_events = parse_codex_usage_events(codex_root.parent.parent.parent)
            self.assertEqual(sum(event.effective_total_tokens() for event in codex_events), 5_500)

        export_payload = (FIXTURES / "opencode_export.json").read_text(encoding="utf-8")

        def fake_runner(command: list[str]):
            if command[:3] == ["opencode", "export", "open-session-1"]:
                return FakeCompletedProcess(stdout=export_payload)
            raise AssertionError(f"Unexpected command: {command}")

        opencode_events = parse_opencode_usage_events(
            runner=fake_runner,
            session_list_payload=[{"id": "open-session-1", "projectId": "project-xyz"}],
        )
        self.assertEqual(sum(event.effective_total_tokens() for event in opencode_events), 5_500)
        self.assertEqual(parse_opencode_stats((FIXTURES / "opencode_stats.txt").read_text(encoding="utf-8")), 5_500)

    def test_acceptance_lifecycle_crosses_all_thresholds(self) -> None:
        entry = get_catalog_entry("emberbyte")
        _, state = hatch_companion(entry, nickname="Nova", hatch_seed=7)
        state.bond = 45
        sync_events(entry, state, [UsageEvent("a", "manual", "s", "p", "2026-04-22T12:00:00Z", total_tokens=49_999, source="manual")])
        self.assertEqual(state.current_form, 1)
        sync_events(entry, state, [UsageEvent("b", "manual", "s", "p", "2026-04-22T12:05:00Z", total_tokens=1, source="manual")])
        self.assertEqual(state.current_form, 2)
        sync_events(entry, state, [UsageEvent("c", "manual", "s", "p", "2026-04-22T12:10:00Z", total_tokens=200_000, source="manual")])
        self.assertEqual(state.current_form, 3)
        sync_events(entry, state, [UsageEvent("d", "manual", "s", "p", "2026-04-22T12:15:00Z", total_tokens=750_000, source="manual")])
        self.assertEqual(state.current_form, 4)
        self.assertIn(entry.signature_skills[2], state.active_skills)


class StateStoreTests(unittest.TestCase):
    def test_state_store_round_trip_schema_v2(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            save = store.fresh(nickname="Arc", lineage_id="solwyrm")
            save.state.record("test", "Round-trip event")
            store.save(save)

            restored = store.load(create_if_missing=False)
            self.assertEqual(restored.state.nickname, "Arc")
            self.assertEqual(restored.genome.lineage_id, "solwyrm")
            self.assertEqual(restored.state.history[-1].message, "Round-trip event")

    def test_build_dex_view_marks_active_lineage(self) -> None:
        views = build_dex_view("solwyrm")
        active = [view for view in views if view.is_active]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].lineage_id, "solwyrm")


if __name__ == "__main__":
    unittest.main()
