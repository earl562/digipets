"""Zero-dependency Buddydex web app server."""

from __future__ import annotations

from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse
import json
import mimetypes
import threading

from digipets.core.catalog import list_catalog_entries
from digipets.core.config import StateStore
from digipets.core.evolution import EVOLUTION_THRESHOLDS, evolution_goal, resolve_intelligence, resolve_personality
from digipets.core.pet import active_entry, companion_snapshot

ASSET_PACKAGE = "digipets.web.assets"


def _lineage_payload(entry, *, active_lineage_id: str | None, active_form: int | None = None) -> dict[str, Any]:
    """Build one lineage payload for the web app."""
    return {
        "lineage_id": entry.lineage_id,
        "display_name": entry.display_name,
        "rarity": entry.rarity,
        "primary_attribute": entry.primary_attribute,
        "secondary_attribute": entry.secondary_attribute,
        "attributes": entry.primary_attribute + (f" / {entry.secondary_attribute}" if entry.secondary_attribute else ""),
        "specialty": entry.specialty,
        "signature_skills": list(entry.signature_skills),
        "intelligence_band": list(entry.intelligence_band),
        "personality_pool": list(entry.personality_pool),
        "lore": entry.lore,
        "is_active": entry.lineage_id == active_lineage_id,
        "active_form": active_form if entry.lineage_id == active_lineage_id else None,
        "forms": [
            {
                "form_index": form.form_index,
                "name": form.name,
                "title": form.title,
                "milestone_tokens": form.milestone_tokens,
                "cosmetic_flair": form.cosmetic_flair,
                "capstone_passive": form.capstone_passive,
                "sprite": list(form.sprite),
            }
            for form in entry.forms
        ],
    }


def _pulse_payload(save) -> dict[str, Any]:
    """Build pulse/milestone data for the web app."""
    state = save.state
    host_totals: dict[str, int] = {}
    for event in state.usage_events:
        host_totals[event.host] = host_totals.get(event.host, 0) + event.effective_total_tokens()
    return {
        "host_totals": host_totals,
        "recent_events": [
            {
                "event_id": event.event_id,
                "host": event.host,
                "timestamp": event.timestamp,
                "total_tokens": event.effective_total_tokens(),
                "source": event.source,
            }
            for event in state.usage_events[-20:]
        ],
        "milestones": [
            {
                "form": index + 2,
                "threshold_tokens": threshold,
                "unlocked": state.lifetime_tokens >= threshold and state.bond >= 40,
                "current_tokens": state.lifetime_tokens,
            }
            for index, threshold in enumerate(EVOLUTION_THRESHOLDS)
        ],
    }


def build_web_payload(store: StateStore) -> dict[str, Any]:
    """Build the full client payload for the Buddydex web app."""
    save = store.load()
    entry = active_entry(save)
    profile = companion_snapshot(save)
    current_goal = evolution_goal(entry, save.state)
    dex = [
        _lineage_payload(
            lineage,
            active_lineage_id=save.genome.lineage_id,
            active_form=save.state.current_form,
        )
        for lineage in list_catalog_entries()
    ]
    return {
        "app": {
            "title": "Digipets Buddydex",
            "tagline": "A web habitat for your single evolving code companion.",
            "total_lineages": len(dex),
            "total_forms": sum(len(lineage["forms"]) for lineage in dex),
        },
        "active": {
            **profile,
            "lineage": _lineage_payload(entry, active_lineage_id=save.genome.lineage_id, active_form=save.state.current_form),
            "evolution_goal": current_goal.to_dict(),
            "intelligence": resolve_intelligence(entry, save.genome),
            "personality": resolve_personality(entry, save.genome),
        },
        "dex": dex,
        "pulse": _pulse_payload(save),
        "history": [event.to_dict() for event in save.state.history[-24:]],
    }


def resolve_web_request(store: StateStore, raw_path: str) -> tuple[HTTPStatus, str, bytes]:
    """Resolve one web request path into a status, content type, and body."""
    parsed = urlparse(raw_path)
    path = parsed.path or "/"
    if path == "/":
        return load_asset_response("index.html")
    if path.startswith("/assets/"):
        return load_asset_response(path.removeprefix("/assets/"))
    if path == "/api/app-state":
        return json_response(build_web_payload(store))
    if path == "/api/profile":
        payload = build_web_payload(store)
        return json_response(payload["active"])
    if path == "/api/pulse":
        payload = build_web_payload(store)
        return json_response(payload["pulse"])
    if path.startswith("/api/lineages/"):
        lineage_id = path.split("/", 3)[-1]
        payload = build_web_payload(store)
        for lineage in payload["dex"]:
            if lineage["lineage_id"] == lineage_id:
                return json_response(lineage)
        return json_response({"error": f"Unknown lineage '{lineage_id}'"}, status=HTTPStatus.NOT_FOUND)
    return json_response({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def json_response(payload: Any, *, status: HTTPStatus = HTTPStatus.OK) -> tuple[HTTPStatus, str, bytes]:
    """Build a JSON response tuple for the web app."""
    return status, "application/json; charset=utf-8", json.dumps(payload, indent=2).encode("utf-8")


def load_asset_response(name: str) -> tuple[HTTPStatus, str, bytes]:
    """Load one static asset response tuple."""
    asset = resources.files(ASSET_PACKAGE).joinpath(name)
    if not asset.is_file():
        return json_response({"error": f"Missing asset '{name}'"}, status=HTTPStatus.NOT_FOUND)
    body = asset.read_bytes()
    content_type, _ = mimetypes.guess_type(name)
    return HTTPStatus.OK, (content_type or "text/plain") + "; charset=utf-8", body


class BuddydexRequestHandler(BaseHTTPRequestHandler):
    """Serve the static Buddydex app plus JSON endpoints."""

    store: StateStore

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        """Silence default request logging for cleaner CLI output."""
        return

    def do_GET(self) -> None:  # noqa: N802
        """Serve a static asset or JSON API response."""
        status, content_type, body = resolve_web_request(self.store, self.path)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class BuddydexHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server that stores a StateStore."""

    def __init__(self, server_address: tuple[str, int], handler: type[BuddydexRequestHandler], *, store: StateStore):
        self.store = store
        super().__init__(server_address, handler)


def _handler_factory(store: StateStore) -> type[BuddydexRequestHandler]:
    class _Handler(BuddydexRequestHandler):
        pass

    _Handler.store = store
    return _Handler


def create_web_server(*, state_path: Path | str | None = None, host: str = "127.0.0.1", port: int = 8765) -> BuddydexHTTPServer:
    """Create the Buddydex HTTP server."""
    store = StateStore(state_path)
    handler = _handler_factory(store)
    return BuddydexHTTPServer((host, port), handler, store=store)


def serve_web_app(*, state_path: Path | str | None = None, host: str = "127.0.0.1", port: int = 8765) -> int:
    """Run the Buddydex HTTP server until interrupted."""
    server = create_web_server(state_path=state_path, host=host, port=port)
    actual_host, actual_port = server.server_address
    print(f"Digipets Buddydex running at http://{actual_host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


@contextmanager
def run_web_server_in_thread(*, state_path: Path | str | None = None, host: str = "127.0.0.1", port: int = 0) -> Iterator[tuple[BuddydexHTTPServer, threading.Thread]]:
    """Start the Buddydex server in a background thread for tests."""
    server = create_web_server(state_path=state_path, host=host, port=port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, thread
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
