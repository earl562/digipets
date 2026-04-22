"""MCP and TUI smoke tests for Digipets."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from textual.widgets import DataTable, Static, TabbedContent

from digipets.core.config import StateStore
from digipets.core.evolution import recompute_progress
from digipets.core.mcp_server import DigipetsMCPServer
from digipets.core.pet import active_entry
from digipets.ui.tui import DigipetApp


class DigipetsMCPTests(unittest.TestCase):
    def test_initialize_and_list_tools(self) -> None:
        server = DigipetsMCPServer(state_path=Path(tempfile.gettempdir()) / "digipets-mcp-state.json")
        init = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0.0"},
                },
            }
        )
        self.assertEqual(init["result"]["capabilities"], {"tools": {"listChanged": False}})
        tools = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(len(tools["result"]["tools"]), 8)
        self.assertEqual(tools["result"]["tools"][0]["name"], "get_companion_profile")

    def test_tool_call_updates_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            store = StateStore(state_path)
            store.save(store.fresh(nickname="Nova", lineage_id="emberbyte"))
            server = DigipetsMCPServer(state_path=state_path)
            result = server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "record_usage_event",
                        "arguments": {
                            "event_id": "evt-1",
                            "host": "manual",
                            "session_id": "session-1",
                            "project_id": "project-1",
                            "timestamp": "2026-04-22T16:00:00Z",
                            "total_tokens": 50000,
                            "source": "manual",
                        },
                    },
                }
            )
            payload = result["result"]["content"][0]["text"]
            self.assertIn('"applied": true', payload.lower())

            goal = server.handle_request(
                {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "get_evolution_goal", "arguments": {}}}
            )
            self.assertIn("milestone_label", goal["result"]["content"][0]["text"])


class DigipetsTUISmokeTests(unittest.IsolatedAsyncioTestCase):
    async def test_common_pet_views_render(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            save = store.fresh(nickname="Nova", lineage_id="emberbyte")
            app = DigipetApp(store=store, save=save)
            async with app.run_test() as pilot:
                await pilot.pause()
                self.assertEqual(app.query_one("#dex-table", DataTable).row_count, 32)
                self.assertGreaterEqual(app.query_one("#pulse-table", DataTable).row_count, 1)
                brand_panel = app.query_one("#brand-card", Static).visual._renderable
                self.assertEqual(brand_panel.title, "Signal Deck")
                self.assertEqual(app.query_one("#views", TabbedContent).active, "habitat")

    async def test_legendary_profile_and_tab_switch_render(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            save = store.fresh(nickname="Sol", lineage_id="solwyrm")
            save.state.bond = 45
            save.state.lifetime_tokens = 1_000_000
            recompute_progress(active_entry(save), save.state)
            app_ui = DigipetApp(store=store, save=save)
            async with app_ui.run_test() as pilot:
                app_ui.action_show_tab("profile")
                await pilot.pause()
                self.assertEqual(app_ui.query_one("#views", TabbedContent).active, "profile")
                profile_text = str(app_ui.query_one("#profile-view", Static).visual._renderable.renderable)
                self.assertIn("Empyreal Solwyrm", profile_text)
                self.assertIn("Intelligence:", profile_text)


if __name__ == "__main__":
    unittest.main()
