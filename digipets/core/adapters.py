"""Host adapter collectors and install helpers for Digipets."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable
import json
import os
import re
import subprocess

from digipets.core.config import default_adapter_cursor_path
from digipets.core.evolution import record_usage_event
from digipets.core.models import AdapterCursorState, SpeciesCatalogEntry, UsageEvent

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess[str]]


class AdapterCommandError(RuntimeError):
    """Raised when an external adapter command fails."""


def default_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command for adapter discovery."""
    return subprocess.run(command, capture_output=True, text=True, check=False)


def ensure_cursor_file(host: str) -> Path:
    """Ensure the per-host cursor file exists on disk."""
    path = default_adapter_cursor_path(host)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            json.dumps(AdapterCursorState(host=host).to_dict(), indent=2),
            encoding="utf-8",
        )
    return path


def build_codex_install_command(server_name: str = "digipets") -> list[str]:
    """Return the canonical Codex MCP registration command."""
    return ["codex", "mcp", "add", server_name, "--", "digipets", "mcp", "serve"]


def build_opencode_install_command(server_name: str = "digipets") -> list[str]:
    """Return the canonical OpenCode MCP registration intent command."""
    return ["opencode", "mcp", "add", server_name]


def ambient_rules_snippet(pet_name: str = "your Digipet") -> str:
    """Return an optional personal-rules snippet for host ambient behavior."""
    return (
        f"When the Digipets MCP server is available, {pet_name} may answer when addressed by name. "
        "Keep unsolicited Digipets quips to one line, under 140 visible characters, no more than once every 15 minutes or once per milestone."
    )


def install_codex_adapter(*, print_only: bool = False, runner: CommandRunner = default_runner) -> dict[str, Any]:
    """Install the Codex MCP registration and local cursor file."""
    cursor_path = ensure_cursor_file("codex")
    command = build_codex_install_command()
    if not print_only:
        completed = runner(command)
        if completed.returncode != 0:
            raise AdapterCommandError(completed.stderr.strip() or completed.stdout.strip() or "codex mcp add failed")
    return {
        "adapter": "codex",
        "cursor_path": str(cursor_path),
        "command": command,
        "print_only": print_only,
        "rules_snippet": ambient_rules_snippet("your Digipet"),
    }


def _strip_jsonc_comments(raw: str) -> str:
    """Remove // and /* */ comments from a JSONC string."""
    result: list[str] = []
    index = 0
    in_string = False
    while index < len(raw):
        char = raw[index]
        next_char = raw[index + 1] if index + 1 < len(raw) else ""
        if char == '"' and (index == 0 or raw[index - 1] != "\\"):
            in_string = not in_string
            result.append(char)
            index += 1
            continue
        if not in_string and char == "/" and next_char == "/":
            index += 2
            while index < len(raw) and raw[index] not in "\r\n":
                index += 1
            continue
        if not in_string and char == "/" and next_char == "*":
            index += 2
            while index + 1 < len(raw) and raw[index : index + 2] != "*/":
                index += 1
            index += 2
            continue
        result.append(char)
        index += 1
    return "".join(result)


def _opencode_config_path() -> Path:
    if custom := os.environ.get("OPENCODE_CONFIG"):
        return Path(custom).expanduser()
    return Path.home() / ".config" / "opencode" / "opencode.json"


def _load_jsonc(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"$schema": "https://opencode.ai/config.json"}
    return json.loads(_strip_jsonc_comments(path.read_text(encoding="utf-8")) or "{}")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _merge_opencode_mcp_entry(config: dict[str, Any], *, server_name: str = "digipets") -> dict[str, Any]:
    config = dict(config)
    mcp = dict(config.get("mcp", {}))
    mcp[server_name] = {
        "type": "local",
        "command": ["digipets", "mcp", "serve"],
        "enabled": True,
    }
    config.setdefault("$schema", "https://opencode.ai/config.json")
    config["mcp"] = mcp
    return config


def install_opencode_adapter(*, print_only: bool = False) -> dict[str, Any]:
    """Install the OpenCode config entry and local cursor file.

    The current public docs show the CLI add flow as interactive; this function writes the
    equivalent local MCP config entry for reliable non-interactive setup while still surfacing
    the canonical `opencode mcp add` intent command.
    """
    cursor_path = ensure_cursor_file("opencode")
    command = build_opencode_install_command()
    config_path = _opencode_config_path()
    config_preview = _merge_opencode_mcp_entry({})
    if not print_only:
        config = _load_jsonc(config_path)
        merged = _merge_opencode_mcp_entry(config)
        _write_json(config_path, merged)
    return {
        "adapter": "opencode",
        "cursor_path": str(cursor_path),
        "command": command,
        "config_path": str(config_path),
        "config_preview": config_preview,
        "print_only": print_only,
    }


TOKEN_STATS_PATTERN = re.compile(r"(?P<value>[\d,]+)\s+tokens", re.IGNORECASE)


def parse_codex_usage_events(root: Path | str | None = None) -> list[UsageEvent]:
    """Parse token_count events from Codex JSONL session logs."""
    base = Path(root).expanduser() if root else Path.home() / ".codex" / "sessions"
    events: list[UsageEvent] = []
    if not base.exists():
        return events

    for path in sorted(base.glob("**/*.jsonl")):
        session_id = path.stem
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if payload.get("type") != "event_msg":
                    continue
                inner = payload.get("payload", {})
                if inner.get("type") != "token_count":
                    continue
                info = inner.get("info", {})
                usage = info.get("last_token_usage") or info.get("total_token_usage") or {}
                total_tokens = usage.get("total_tokens")
                if total_tokens is None:
                    continue
                events.append(
                    UsageEvent(
                        event_id=f"codex:{path}:{line_number}",
                        host="codex",
                        session_id=session_id,
                        project_id=str(path.parents[3]) if len(path.parents) > 3 else "",
                        timestamp=str(payload.get("timestamp", "")),
                        input_tokens=int(usage.get("input_tokens", 0) or 0),
                        cached_input_tokens=int(usage.get("cached_input_tokens", 0) or 0),
                        output_tokens=int(usage.get("output_tokens", 0) or 0),
                        reasoning_tokens=int(
                            usage.get("reasoning_output_tokens", usage.get("reasoning_tokens", 0)) or 0
                        ),
                        total_tokens=int(total_tokens),
                        source=str(path),
                    )
                )
    return events


def _usage_from_mapping(mapping: dict[str, Any]) -> tuple[int, int, int, int, int | None] | None:
    keys = {
        "input_tokens": mapping.get("input_tokens", mapping.get("inputTokens")),
        "cached_input_tokens": mapping.get("cached_input_tokens", mapping.get("cachedInputTokens")),
        "output_tokens": mapping.get("output_tokens", mapping.get("outputTokens")),
        "reasoning_tokens": mapping.get("reasoning_tokens", mapping.get("reasoningTokens")),
        "total_tokens": mapping.get("total_tokens", mapping.get("totalTokens")),
    }
    if all(value is None for value in keys.values()):
        return None
    return (
        int(keys["input_tokens"] or 0),
        int(keys["cached_input_tokens"] or 0),
        int(keys["output_tokens"] or 0),
        int(keys["reasoning_tokens"] or 0),
        int(keys["total_tokens"]) if keys["total_tokens"] is not None else None,
    )


def _extract_opencode_events(payload: Any, *, session_id: str, project_id: str, source: str) -> list[UsageEvent]:
    events: list[UsageEvent] = []

    def walk(node: Any, breadcrumb: str) -> None:
        if isinstance(node, dict):
            usage_mapping = node.get("usage") if isinstance(node.get("usage"), dict) else node
            usage = _usage_from_mapping(usage_mapping)
            if usage:
                input_tokens, cached_input_tokens, output_tokens, reasoning_tokens, total_tokens = usage
                event_id = str(node.get("id") or node.get("event_id") or f"{session_id}:{breadcrumb}")
                timestamp = str(node.get("timestamp") or node.get("createdAt") or node.get("updatedAt") or "")
                events.append(
                    UsageEvent(
                        event_id=f"opencode:{event_id}",
                        host="opencode",
                        session_id=session_id,
                        project_id=project_id,
                        timestamp=timestamp,
                        input_tokens=input_tokens,
                        cached_input_tokens=cached_input_tokens,
                        output_tokens=output_tokens,
                        reasoning_tokens=reasoning_tokens,
                        total_tokens=total_tokens,
                        source=source,
                    )
                )
            for key, value in node.items():
                if usage and key == "usage" and usage_mapping is not node:
                    continue
                walk(value, f"{breadcrumb}.{key}" if breadcrumb else str(key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{breadcrumb}[{index}]")

    walk(payload, "")
    deduped: dict[str, UsageEvent] = {}
    for event in events:
        deduped[event.event_id] = event
    return list(deduped.values())


def parse_opencode_usage_events(
    *,
    runner: CommandRunner = default_runner,
    session_list_payload: list[dict[str, Any]] | None = None,
) -> list[UsageEvent]:
    """Discover and export OpenCode sessions using only official CLI surfaces."""
    sessions = session_list_payload
    if sessions is None:
        listed = runner(["opencode", "session", "list", "--format", "json"])
        if listed.returncode != 0:
            raise AdapterCommandError(listed.stderr.strip() or listed.stdout.strip() or "opencode session list failed")
        sessions = json.loads(listed.stdout or "[]")

    events: list[UsageEvent] = []
    for session in sessions:
        session_id = str(session.get("id") or session.get("sessionID") or session.get("session_id") or "")
        if not session_id:
            continue
        project_id = str(
            session.get("project")
            or session.get("projectId")
            or session.get("project_id")
            or session.get("cwd")
            or ""
        )
        exported = runner(["opencode", "export", session_id])
        if exported.returncode != 0:
            raise AdapterCommandError(exported.stderr.strip() or exported.stdout.strip() or f"opencode export {session_id} failed")
        payload = json.loads(exported.stdout or "{}")
        events.extend(
            _extract_opencode_events(
                payload,
                session_id=session_id,
                project_id=project_id,
                source=f"opencode export {session_id}",
            )
        )
    return events


def parse_opencode_stats(text: str) -> int | None:
    """Best-effort parser for aggregate token totals from `opencode stats`."""
    matches = TOKEN_STATS_PATTERN.findall(text)
    if not matches:
        return None
    values = [int(match.replace(",", "")) for match in matches]
    return max(values) if values else None


def sync_events(entry: SpeciesCatalogEntry, state: Any, events: Iterable[UsageEvent]) -> dict[str, int]:
    """Apply normalized usage events into the active companion state."""
    applied = 0
    skipped = 0
    token_total = 0
    for event in events:
        if record_usage_event(entry, state, event):
            applied += 1
            token_total += event.effective_total_tokens()
        else:
            skipped += 1
    return {"applied": applied, "skipped": skipped, "token_total": token_total}


def manual_usage_event(*, tokens: int, host: str = "manual", source: str = "manual") -> UsageEvent:
    """Create a synthetic usage event for manual syncs."""
    from digipets.core.models import utc_timestamp

    timestamp = utc_timestamp()
    return UsageEvent(
        event_id=f"{host}:{timestamp}:{tokens}",
        host=host,
        session_id="manual",
        project_id="manual",
        timestamp=timestamp,
        total_tokens=int(tokens),
        source=source,
    )
