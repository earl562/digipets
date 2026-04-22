# Manual Host Dry-Run Checklist

## Codex

1. Install the adapter in print-only mode and confirm the generated command is:
   - `codex mcp add digipets -- digipets mcp serve`
2. Run the real install command in a non-test environment.
3. Confirm `codex mcp list` shows `digipets`.
4. Ask the host to call `get_companion_profile`.
5. Trigger a manual token event with `record_usage_event` and confirm `lifetime_tokens` increases.
6. Confirm unsolicited quips stay under 140 visible characters and do not repeat inside 15 minutes.

## OpenCode

1. Install the adapter in print-only mode and confirm the generated intent command is:
   - `opencode mcp add digipets`
2. Confirm the generated config preview contains a local MCP entry for `digipets mcp serve`.
3. Apply the real install in a non-test environment.
4. Confirm `opencode mcp list` shows the Digipets MCP entry.
5. Run `opencode session list --format json` and `opencode export <sessionID>` to confirm session discovery works.
6. Run `digipets adapters sync --host opencode` and confirm lifetime tokens reconcile into the shared companion.

## Regression sanity

1. `digipets status`
2. `digipets profile`
3. `digipets dex`
4. `digipets evolve --check`
5. `digipets mcp serve` starts and responds to `initialize`, `tools/list`, and `tools/call`.
