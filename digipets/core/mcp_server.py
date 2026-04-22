"""Minimal stdio MCP server for Digipets."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import sys

from digipets import __version__
from digipets.core.config import StateStore
from digipets.core.evolution import (
    apply_care_action,
    evolution_goal,
    get_companion_reaction,
    profile_snapshot,
    record_usage_event,
)
from digipets.core.pet import active_entry, dex_entry_view
from digipets.core.models import UsageEvent


class DigipetsMCPServer:
    """A tiny MCP server that exposes Digipets tools over stdio."""

    def __init__(self, *, state_path: Path | str | None = None):
        self.store = StateStore(state_path)
        self.protocol_version = "2025-03-26"
        self._initialized = False

    def tool_definitions(self) -> list[dict[str, Any]]:
        """Return deterministic tool metadata."""
        return [
            {
                "name": "get_companion_profile",
                "description": "Return the active companion profile and progression state.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "record_usage_event",
                "description": "Record a normalized host usage event and update lifetime progression.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "event_id": {"type": "string"},
                        "host": {"type": "string"},
                        "session_id": {"type": "string"},
                        "project_id": {"type": "string"},
                        "timestamp": {"type": "string"},
                        "input_tokens": {"type": "integer"},
                        "cached_input_tokens": {"type": "integer"},
                        "output_tokens": {"type": "integer"},
                        "reasoning_tokens": {"type": "integer"},
                        "total_tokens": {"type": ["integer", "null"]},
                        "source": {"type": "string"},
                    },
                    "required": ["event_id", "host", "session_id", "project_id", "timestamp", "source"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_companion_reaction",
                "description": "Return a rate-limited ambient or direct quip from the active companion.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "prompt": {"type": "string"},
                        "host": {"type": "string"},
                        "addressed": {"type": "boolean"},
                        "milestone": {"type": ["string", "null"]},
                    },
                    "additionalProperties": False,
                },
            },
            {
                "name": "pet_companion",
                "description": "Give the companion a small affection boost.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "feed_companion",
                "description": "Feed the companion and improve satiety/bond.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "train_companion_skill",
                "description": "Train the companion along its specialty or an optional focus.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"focus": {"type": "string"}},
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_dex_entry",
                "description": "Return the Buddydex entry for the active lineage or a requested lineage.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"lineage_id": {"type": "string"}},
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_evolution_goal",
                "description": "Describe the next evolution milestone for the active companion.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        ]

    def _json_result(self, payload: Any, *, text: str | None = None, is_error: bool = False) -> dict[str, Any]:
        rendered = text or json.dumps(payload, indent=2, sort_keys=True)
        return {
            "content": [{"type": "text", "text": rendered}],
            "isError": is_error,
        }

    def _success(self, request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _error(self, request_id: Any, code: int, message: str, *, data: Any = None) -> dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
        if data is not None:
            payload["error"]["data"] = data
        return payload

    def _handle_tool_call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        save = self.store.load()
        entry = active_entry(save)
        state = save.state
        genome = save.genome

        if name == "get_companion_profile":
            payload = profile_snapshot(entry, genome, state)
            return self._json_result(payload)

        if name == "record_usage_event":
            event = UsageEvent.from_dict(arguments)
            applied = record_usage_event(entry, state, event)
            self.store.save(save)
            profile = profile_snapshot(entry, genome, state)
            return self._json_result({"applied": applied, "profile": profile})

        if name == "get_companion_reaction":
            payload = get_companion_reaction(
                entry,
                genome,
                state,
                prompt=str(arguments.get("prompt", "")),
                host=str(arguments.get("host", "mcp")),
                addressed=bool(arguments.get("addressed", False)),
                milestone=arguments.get("milestone"),
            )
            self.store.save(save)
            return self._json_result(payload, text=payload.get("reaction") or json.dumps(payload))

        if name == "pet_companion":
            apply_care_action(entry, state, "pet")
            self.store.save(save)
            return self._json_result(profile_snapshot(entry, genome, state))

        if name == "feed_companion":
            apply_care_action(entry, state, "feed")
            self.store.save(save)
            return self._json_result(profile_snapshot(entry, genome, state))

        if name == "train_companion_skill":
            apply_care_action(entry, state, "train", focus=arguments.get("focus"))
            self.store.save(save)
            return self._json_result(profile_snapshot(entry, genome, state))

        if name == "get_dex_entry":
            lineage_id = str(arguments.get("lineage_id", genome.lineage_id))
            payload = dex_entry_view(lineage_id, active_lineage_id=genome.lineage_id).to_dict()
            return self._json_result(payload)

        if name == "get_evolution_goal":
            payload = evolution_goal(entry, state).to_dict()
            return self._json_result(payload)

        raise KeyError(name)

    def handle_request(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Handle one JSON-RPC message."""
        request_id = message.get("id")
        method = message.get("method")
        params = dict(message.get("params", {}) or {})

        if method == "initialize":
            requested_protocol = params.get("protocolVersion") or self.protocol_version
            self.protocol_version = str(requested_protocol)
            return self._success(
                request_id,
                {
                    "protocolVersion": self.protocol_version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "digipets", "version": __version__},
                },
            )

        if method == "notifications/initialized":
            self._initialized = True
            return None

        if method == "ping":
            return self._success(request_id, {})

        if method == "tools/list":
            return self._success(request_id, {"tools": self.tool_definitions()})

        if method == "tools/call":
            try:
                name = str(params["name"])
                arguments = dict(params.get("arguments", {}) or {})
                result = self._handle_tool_call(name, arguments)
                return self._success(request_id, result)
            except KeyError as exc:
                return self._error(request_id, -32601, f"Unknown tool: {exc.args[0]}")
            except Exception as exc:  # pragma: no cover - defensive server guard
                return self._error(request_id, -32000, str(exc))

        if method in {"notifications/cancelled", "$/cancelRequest"}:
            return None

        return self._error(request_id, -32601, f"Unknown method: {method}")

    def serve_stdio(self) -> None:
        """Serve the MCP protocol over newline-delimited stdio."""
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                response = self._error(None, -32700, f"Parse error: {exc}")
                print(json.dumps(response), flush=True)
                continue

            if isinstance(message, list):
                responses = [response for item in message if (response := self.handle_request(item)) is not None]
                if responses:
                    print(json.dumps(responses), flush=True)
                continue

            response = self.handle_request(message)
            if response is not None:
                print(json.dumps(response), flush=True)


def serve_mcp(*, state_path: Path | str | None = None) -> None:
    """Run the Digipets stdio MCP server."""
    DigipetsMCPServer(state_path=state_path).serve_stdio()
