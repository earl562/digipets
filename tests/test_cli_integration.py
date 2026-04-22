"""CLI integration tests for Digipets."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock
import json
import os
import tempfile
import unittest

from digipets.core.config import StateStore
from digipets.ui.cli import main


class DigipetsCLITests(unittest.TestCase):
    def run_cli(self, args: list[str], *, env: dict[str, str] | None = None) -> str:
        buffer = StringIO()
        with mock.patch.dict(os.environ, env or {}, clear=False):
            with redirect_stdout(buffer):
                rc = main(args)
        self.assertEqual(rc, 0)
        return buffer.getvalue()

    def test_hatch_status_dex_and_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            output = self.run_cli([
                "--state-path",
                str(state_path),
                "--name",
                "Nova",
                "hatch",
                "--lineage",
                "solwyrm",
            ])
            self.assertIn("Solwyrm", output)
            status = self.run_cli(["--state-path", str(state_path), "status"])
            self.assertIn("Lifetime Tokens: 0", status)
            dex = self.run_cli(["--state-path", str(state_path), "dex"])
            self.assertIn("BUDDYDEX", dex)
            self.assertIn("Emberbyte", dex)
            profile = self.run_cli(["--state-path", str(state_path), "profile"])
            self.assertIn("Intelligence:", profile)
            self.assertIn("Evolution path:", profile)

    def test_export_and_import_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            export_path = Path(temp_dir) / "export.json"
            self.run_cli(["--state-path", str(state_path), "hatch", "--lineage", "emberbyte"])
            self.run_cli(["--state-path", str(state_path), "export", str(export_path)])
            exported = json.loads(export_path.read_text(encoding="utf-8"))
            self.assertEqual(exported["schema_version"], 2)

            imported_state_path = Path(temp_dir) / "imported.json"
            self.run_cli(["--state-path", str(imported_state_path), "import", str(export_path)])
            imported = StateStore(imported_state_path).load(create_if_missing=False)
            self.assertEqual(imported.genome.lineage_id, "emberbyte")

    def test_legacy_feed_train_and_sync_commands_remain_usable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            self.run_cli(["--state-path", str(state_path), "hatch", "--lineage", "emberbyte"])
            feed = self.run_cli(["--state-path", str(state_path), "feed"])
            self.assertIn("Feed complete", feed)
            train = self.run_cli(["--state-path", str(state_path), "train"])
            self.assertIn("Train complete", train)
            sync = self.run_cli(["--state-path", str(state_path), "sync", "--host", "manual", "--tokens", "2000"])
            self.assertIn("Sync summary", sync)
            self.assertIn("2,000", sync)

    def test_adapters_install_print_only_outputs_commands_without_writing_opencode_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            digipets_home = Path(temp_dir) / "digipets-home"
            opencode_config = Path(temp_dir) / "opencode.json"
            env = {
                "DIGIPETS_HOME": str(digipets_home),
                "OPENCODE_CONFIG": str(opencode_config),
            }
            codex_output = self.run_cli(["adapters", "install", "codex", "--print-only"], env=env)
            self.assertIn("codex mcp add digipets -- digipets mcp serve", codex_output)
            self.assertTrue((digipets_home / "adapters" / "codex.json").exists())

            opencode_output = self.run_cli(["adapters", "install", "opencode", "--print-only"], env=env)
            self.assertIn("opencode mcp add digipets", opencode_output)
            self.assertIn('"type": "local"', opencode_output)
            self.assertFalse(opencode_config.exists())


if __name__ == "__main__":
    unittest.main()
