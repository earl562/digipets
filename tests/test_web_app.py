"""Web Buddydex tests for Digipets."""

from __future__ import annotations

from pathlib import Path
import json
import tempfile
import unittest

from digipets.core.config import StateStore
from digipets.core.models import UsageEvent
from digipets.core.pet import active_entry
from digipets.core.evolution import record_usage_event
from digipets.web.server import build_web_payload, resolve_web_request


class DigipetsWebTests(unittest.TestCase):
    def test_build_web_payload_marks_active_lineage_and_forms(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            store = StateStore(state_path)
            save = store.fresh(nickname="Nova", lineage_id="solwyrm")
            entry = active_entry(save)
            record_usage_event(
                entry,
                save.state,
                UsageEvent(
                    event_id="evt-1",
                    host="manual",
                    session_id="session-1",
                    project_id="project-1",
                    timestamp="2026-04-22T17:00:00Z",
                    total_tokens=50_000,
                    source="manual",
                ),
            )
            save.state.bond = 45
            store.save(save)
            payload = build_web_payload(store)
            self.assertEqual(payload["app"]["total_lineages"], 8)
            self.assertEqual(payload["app"]["total_forms"], 32)
            active_lineages = [lineage for lineage in payload["dex"] if lineage["is_active"]]
            self.assertEqual(len(active_lineages), 1)
            self.assertEqual(active_lineages[0]["lineage_id"], "solwyrm")
            self.assertEqual(payload["active"]["lineage"]["active_form"], save.state.current_form)

    def test_web_request_resolver_serves_assets_and_json_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            store = StateStore(state_path)
            store.save(store.fresh(nickname="Nova", lineage_id="emberbyte"))
            status, content_type, body = resolve_web_request(store, "/")
            self.assertEqual(status.value, 200)
            self.assertIn("text/html", content_type)
            self.assertIn("Digipets Buddydex", body.decode("utf-8"))

            status, _, body = resolve_web_request(store, "/api/app-state")
            self.assertEqual(status.value, 200)
            app_state = json.loads(body.decode("utf-8"))
            self.assertEqual(app_state["active"]["lineage_id"], "emberbyte")
            self.assertTrue(any(lineage["is_active"] for lineage in app_state["dex"]))

            status, _, body = resolve_web_request(store, "/api/lineages/emberbyte")
            self.assertEqual(status.value, 200)
            lineage = json.loads(body.decode("utf-8"))
            self.assertEqual(lineage["display_name"], "Emberbyte")
            self.assertEqual(len(lineage["forms"]), 4)

            status, _, body = resolve_web_request(store, "/api/pulse")
            self.assertEqual(status.value, 200)
            pulse = json.loads(body.decode("utf-8"))
            self.assertIn("milestones", pulse)


if __name__ == "__main__":
    unittest.main()
