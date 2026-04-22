"""Command-line interface for Digipets V1."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from digipets.core.adapters import (
    install_codex_adapter,
    install_opencode_adapter,
    manual_usage_event,
    parse_codex_usage_events,
    parse_opencode_usage_events,
    sync_events,
)
from digipets.core.catalog import build_dex_view, get_catalog_entry
from digipets.core.config import StateStore, export_save, import_save
from digipets.core.evolution import (
    LEGACY_TYPE_TO_LINEAGE,
    apply_care_action,
    apply_passive_effects,
    build_dex_lines,
    build_profile_lines,
    build_status_lines,
    evolution_goal,
    recompute_progress,
)
from digipets.core.pet import active_entry, companion_snapshot, dex_entry_view
from digipets.core.mcp_server import serve_mcp
from digipets.web.server import serve_web_app


def resolve_initial_lineage(args: argparse.Namespace) -> str:
    """Resolve the preferred lineage from new or legacy CLI flags."""
    if getattr(args, "lineage_id", None):
        return str(args.lineage_id)
    legacy_type = getattr(args, "legacy_type", None)
    if legacy_type:
        return LEGACY_TYPE_TO_LINEAGE.get(str(legacy_type).lower(), "emberbyte")
    return "emberbyte"


def build_parser() -> argparse.ArgumentParser:
    """Create the Digipets argument parser."""
    parser = argparse.ArgumentParser(
        prog="digipets",
        description="A terminal-first companion pet that evolves with your coding workflow.",
    )
    parser.add_argument("--state-path", type=Path, help="Optional path to the Digipets JSON save file.")
    parser.add_argument("--name", default="NovaByte", help="Nickname to use for a fresh hatch.")
    parser.add_argument(
        "--type",
        dest="legacy_type",
        default=None,
        help="Legacy alias for the original elemental pet type; now mapped into a lineage.",
    )
    parser.add_argument("--lineage", dest="lineage_id", default=None, help="Preferred lineage for a fresh hatch.")

    subparsers = parser.add_subparsers(dest="command")

    hatch = subparsers.add_parser("hatch", help="Create a new companion from the species catalog.")
    hatch.add_argument("--lineage", dest="lineage_id", default=None)
    hatch.add_argument("--seed", dest="hatch_seed", default=None)
    hatch.add_argument("--force", action="store_true", help="Overwrite an existing save.")

    subparsers.add_parser("dashboard", help="Launch the full Digipets TUI.")
    subparsers.add_parser("status", help="Print a CLI status snapshot.")
    subparsers.add_parser("feed", help="Feed the companion.")
    subparsers.add_parser("play", help="Play with the companion.")
    subparsers.add_parser("rest", help="Let the companion recover energy.")
    train = subparsers.add_parser("train", help="Train the companion and improve its specialty.")
    train.add_argument("--focus", default=None, help="Optional skill focus for the training routine.")
    profile = subparsers.add_parser("profile", help="Show the verbose companion profile.")
    profile.add_argument("--json", action="store_true", help="Emit JSON instead of the text profile.")

    dex = subparsers.add_parser("dex", help="Browse the Buddydex encyclopedia.")
    dex.add_argument("--lineage-id", default=None, help="Show one detailed lineage entry.")

    evolve = subparsers.add_parser("evolve", help="Check or reconcile the next evolution milestone.")
    evolve.add_argument("--check", action="store_true", help="Report the current evolution goal without other changes.")

    export_cmd = subparsers.add_parser("export", help="Export the current state to JSON.")
    export_cmd.add_argument("path", nargs="?", help="Destination path; defaults to stdout.")

    import_cmd = subparsers.add_parser("import", help="Import a Digipets JSON save.")
    import_cmd.add_argument("path", help="Path to an exported Digipets JSON file.")

    sync = subparsers.add_parser("sync", help="Sync host usage into the companion (legacy alias).")
    configure_sync_arguments(sync)

    adapters = subparsers.add_parser("adapters", help="Install or sync host adapters.")
    adapter_subparsers = adapters.add_subparsers(dest="adapter_command")

    install = adapter_subparsers.add_parser("install", help="Install Codex or OpenCode integration.")
    install.add_argument("host", choices=["codex", "opencode"])
    install.add_argument("--print-only", action="store_true", help="Print the generated commands/config without mutating user files.")

    adapter_sync = adapter_subparsers.add_parser("sync", help="Sync host usage into the companion.")
    configure_sync_arguments(adapter_sync)

    mcp = subparsers.add_parser("mcp", help="Serve Digipets tools over MCP.")
    mcp_subparsers = mcp.add_subparsers(dest="mcp_command")
    mcp_subparsers.add_parser("serve", help="Run the local Digipets MCP stdio server.")

    web = subparsers.add_parser("web", help="Serve the Buddydex web app.")
    web_subparsers = web.add_subparsers(dest="web_command")
    web_serve = web_subparsers.add_parser("serve", help="Run the Buddydex HTTP server.")
    web_serve.add_argument("--host", default="127.0.0.1", help="Host interface to bind.")
    web_serve.add_argument("--port", type=int, default=8765, help="Port to bind.")

    return parser


def configure_sync_arguments(parser: argparse.ArgumentParser) -> None:
    """Add shared sync arguments to a parser."""
    parser.add_argument("--host", choices=["all", "codex", "opencode", "manual"], default="all")
    parser.add_argument("--tokens", type=int, default=None, help="Manual token amount to ingest as a fallback event.")
    parser.add_argument(
        "--codex-sessions-root",
        type=Path,
        default=None,
        help="Optional override for the Codex sessions root.",
    )


def render_meter(label: str, value: int) -> str:
    """Render a compact text meter."""
    filled = int(round((value / 100) * 14))
    bar = "#" * filled + "-" * (14 - filled)
    return f"{label:<9} [{bar}] {value:>3}%"


def print_lines(lines: Iterable[str]) -> None:
    """Print multiple lines exactly once."""
    print("\n".join(lines))


def load_save(args: argparse.Namespace, *, create_if_missing: bool = True):
    """Load the active save using the preferred state path and first-hatch lineage."""
    store = StateStore(args.state_path)
    save = store.load(
        nickname=args.name,
        lineage_id=resolve_initial_lineage(args),
        create_if_missing=create_if_missing,
    )
    return store, save


def drift_and_persist(store: StateStore, save) -> None:
    """Apply passive drift before a visible command and persist if needed."""
    entry = active_entry(save)
    delta = apply_passive_effects(entry, save.state)
    if any(delta.values()):
        store.save(save)


def render_status_text(save) -> list[str]:
    """Render the text status block."""
    entry = active_entry(save)
    lines = build_status_lines(entry, save.genome, save.state)
    lines.extend(
        [
            render_meter("Bond", save.state.bond),
            render_meter("Satiety", save.state.satiety),
            render_meter("Energy", save.state.energy),
            render_meter("Mischief", save.state.mischief),
        ]
    )
    return lines


def render_profile_text(save) -> list[str]:
    """Render the verbose profile text block."""
    entry = active_entry(save)
    lines = build_profile_lines(entry, save.genome, save.state)
    if save.state.adapter_state:
        lines.append("Adapter cursors:")
        for host, cursor in sorted(save.state.adapter_state.items()):
            lines.append(
                f"- {host}: last_session={cursor.last_session_id or '-'} seen={len(cursor.seen_event_ids)}"
            )
    return lines


def run_sync_command(args: argparse.Namespace) -> int:
    """Run a sync against the requested host set."""
    store, save = load_save(args)
    drift_and_persist(store, save)
    entry = active_entry(save)

    events = []
    if args.host in {"all", "codex"}:
        events.extend(parse_codex_usage_events(args.codex_sessions_root))
    if args.host in {"all", "opencode"}:
        try:
            events.extend(parse_opencode_usage_events())
        except Exception as exc:
            save.state.record("sync", f"OpenCode sync skipped: {exc}")
    if args.tokens is not None:
        events.append(manual_usage_event(tokens=args.tokens))
    if args.host == "manual" and args.tokens is None:
        raise SystemExit("Manual sync requires --tokens.")

    result = sync_events(entry, save.state, events)
    save.state.record(
        "sync",
        f"Sync complete: {result['applied']} new events, {result['skipped']} duplicates, {result['token_total']:,} tokens.",
        host=args.host,
    )
    store.save(save)
    print_lines(render_status_text(save))
    print(
        f"\nSync summary: applied={result['applied']} skipped={result['skipped']} token_total={result['token_total']:,}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "dashboard"

    if command == "hatch":
        store = StateStore(args.state_path)
        if store.path.exists() and not args.force:
            parser.error("A Digipets save already exists. Use hatch --force to overwrite it.")
        lineage_id = resolve_initial_lineage(args)
        save = store.fresh(nickname=args.name, lineage_id=lineage_id, hatch_seed=args.hatch_seed)
        store.save(save)
        print_lines(render_profile_text(save))
        return 0

    if command == "dashboard":
        from digipets.ui.tui import DigipetApp

        store, save = load_save(args)
        drift_and_persist(store, save)
        store.save(save)
        app = DigipetApp(store=store, save=save)
        app.run()
        return 0

    if command == "status":
        store, save = load_save(args)
        drift_and_persist(store, save)
        print_lines(render_status_text(save))
        return 0

    if command in {"feed", "play", "rest", "train"}:
        store, save = load_save(args)
        drift_and_persist(store, save)
        entry = active_entry(save)
        focus = getattr(args, "focus", None)
        apply_care_action(entry, save.state, command, focus=focus)
        store.save(save)
        print_lines(render_status_text(save))
        print(f"\n{command.title()} complete.")
        return 0

    if command == "profile":
        store, save = load_save(args)
        drift_and_persist(store, save)
        if args.json:
            print(json.dumps({
                "genome": save.genome.to_dict(),
                "state": save.state.to_dict(),
                "profile": companion_snapshot(save),
            }, indent=2))
        else:
            print_lines(render_profile_text(save))
        return 0

    if command == "dex":
        store, save = load_save(args)
        drift_and_persist(store, save)
        if args.lineage_id:
            view = dex_entry_view(args.lineage_id, active_lineage_id=save.genome.lineage_id)
            entry = get_catalog_entry(args.lineage_id)
            print_lines(
                [
                    f"BUDDYDEX // {view.display_name}",
                    f"Rarity: {view.rarity}",
                    f"Attributes: {view.attributes}",
                    f"Specialty: {view.specialty}",
                    f"Intelligence band: {view.intelligence_band[0]}-{view.intelligence_band[1]}",
                    f"Personalities: {', '.join(view.personality_pool)}",
                    f"Skills: {', '.join(view.skill_summary)}",
                    f"Forms: {' -> '.join(view.form_names)}",
                    f"Thresholds: {', '.join(f'{value:,}' for value in view.thresholds[1:])}",
                    f"Lore: {entry.lore}",
                ]
            )
        else:
            print_lines(build_dex_lines(save.genome.lineage_id))
        return 0

    if command == "evolve":
        store, save = load_save(args)
        drift_and_persist(store, save)
        entry = active_entry(save)
        recompute_progress(entry, save.state)
        goal = evolution_goal(entry, save.state)
        store.save(save)
        print_lines(render_status_text(save))
        print(
            f"\nEvolution check: form={save.state.current_form} next={goal.next_form or 'final'} eligible={goal.eligible}"
        )
        return 0

    if command == "export":
        _, save = load_save(args)
        if args.path:
            export_save(save, Path(args.path))
            print(f"Exported Digipets state to {args.path}")
        else:
            print(json.dumps(save.to_dict(), indent=2))
        return 0

    if command == "import":
        store = StateStore(args.state_path)
        save = import_save(Path(args.path))
        store.save(save)
        print_lines(render_profile_text(save))
        return 0

    if command == "sync":
        return run_sync_command(args)

    if command == "adapters":
        if args.adapter_command == "sync":
            return run_sync_command(args)
        if args.adapter_command == "install":
            if args.host == "codex":
                result = install_codex_adapter(print_only=args.print_only)
                print("Codex install command:")
                print(" ".join(result["command"]))
                print(f"Cursor file: {result['cursor_path']}")
                print(f"Ambient rules snippet: {result['rules_snippet']}")
                return 0
            result = install_opencode_adapter(print_only=args.print_only)
            print("OpenCode install intent:")
            print(" ".join(result["command"]))
            print(f"Cursor file: {result['cursor_path']}")
            print(f"Config path: {result['config_path']}")
            print(json.dumps(result["config_preview"], indent=2))
            return 0

    if command == "mcp" and args.mcp_command == "serve":
        serve_mcp(state_path=args.state_path)
        return 0

    if command == "web" and args.web_command == "serve":
        return serve_web_app(state_path=args.state_path, host=args.host, port=args.port)

    parser.error(f"Unknown command: {command}")
    return 2
