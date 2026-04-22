"""Textual dashboard for Digipets V1."""

from __future__ import annotations

from rich.align import Align
from rich.columns import Columns
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Header, Static, TabbedContent, TabPane

from digipets.core.catalog import build_dex_view, get_catalog_entry
from digipets.core.config import DigipetsSave, StateStore
from digipets.core.evolution import (
    apply_care_action,
    apply_passive_effects,
    build_profile_lines,
    evolution_goal,
    get_companion_reaction,
    last_reaction_text,
    mood_label,
    primary_theme,
    reaction_cooldown_remaining,
    resolve_intelligence,
    resolve_personality,
    sprite_for,
)
from digipets.core.pet import active_entry


class DigipetApp(App[None]):
    """Y2K arcade habitat for the active companion."""

    CSS = """
    Screen {
        background: #050816;
        color: #f4f7ff;
    }

    Header {
        background: #090f2a;
        color: #f4f7ff;
        text-style: bold;
    }

    Footer {
        background: #070b1d;
        color: #c6d5ff;
    }

    #shell {
        height: 1fr;
        layout: horizontal;
    }

    #rail {
        width: 28;
        min-width: 26;
        padding: 1;
        background: #0a1027;
        border-right: heavy #ff73d8 35%;
    }

    #brand-card {
        height: 10;
        margin-bottom: 1;
    }

    #status-strip {
        height: 7;
        margin: 1 2 1 2;
    }

    #main {
        width: 1fr;
    }

    #views {
        height: 1fr;
        margin: 0 2 1 2;
    }

    .dock-button {
        width: 100%;
        margin-bottom: 1;
        background: #101738;
        color: #dce6ff;
        border: tall #6ce7ff 15%;
    }

    .dock-button:hover {
        background: #1a2455;
        border: tall #ff73d8 45%;
    }

    .primary {
        background: #84f7ff;
        color: #07111e;
        text-style: bold;
        border: tall #84f7ff;
    }

    DataTable {
        height: 1fr;
        background: #091024;
    }

    TabbedContent {
        background: transparent;
    }

    TabbedContent Tabs {
        background: #0a1027;
    }

    TabbedContent ContentSwitcher {
        border: round #6ce7ff 20%;
        background: #07101f;
    }
    """

    TITLE = "Digipets"
    SUB_TITLE = "Hybrid Core V1"
    BINDINGS = [
        Binding("f", "feed", "Feed"),
        Binding("p", "play", "Play"),
        Binding("r", "rest", "Rest"),
        Binding("t", "train", "Train"),
        Binding("s", "sync_reaction", "Pulse"),
        Binding("1", "show_tab('habitat')", "Habitat"),
        Binding("2", "show_tab('dex')", "Buddydex"),
        Binding("3", "show_tab('pulse')", "Pulse"),
        Binding("4", "show_tab('profile')", "Profile"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, *, store: StateStore, save: DigipetsSave):
        super().__init__()
        self.store = store
        self.save = save
        self._quote = "Ambient gremlin mode armed."

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="shell"):
            with Vertical(id="rail"):
                yield Static(id="brand-card")
                yield Button("Feed [F]", id="feed", classes="dock-button primary")
                yield Button("Play [P]", id="play", classes="dock-button")
                yield Button("Rest [R]", id="rest", classes="dock-button")
                yield Button("Train [T]", id="train", classes="dock-button")
                yield Button("Pulse [S]", id="pulse", classes="dock-button")
                yield Button("Quit [Q]", id="quit", classes="dock-button")
            with Vertical(id="main"):
                yield Static(id="status-strip")
                with TabbedContent(initial="habitat", id="views"):
                    with TabPane("Habitat", id="habitat"):
                        yield Static(id="habitat-view")
                    with TabPane("Buddydex", id="dex"):
                        yield DataTable(id="dex-table")
                    with TabPane("Pulse", id="pulse"):
                        yield DataTable(id="pulse-table")
                    with TabPane("Profile", id="profile"):
                        yield Static(id="profile-view")
        yield Footer()

    def on_mount(self) -> None:
        self._init_tables()
        self.set_interval(30.0, self._passive_tick)
        self.refresh_views()

    def _entry(self):
        return active_entry(self.save)

    def _theme(self) -> dict[str, str]:
        return primary_theme(self.save.genome)

    def _persist(self) -> None:
        self.store.save(self.save)

    def _init_tables(self) -> None:
        dex_table = self.query_one("#dex-table", DataTable)
        pulse_table = self.query_one("#pulse-table", DataTable)
        dex_table.add_columns("Active", "Lineage", "Form", "Rarity", "Attributes", "Specialty")
        pulse_table.add_columns("When", "Host", "Tokens", "Source")
        dex_table.zebra_stripes = True
        pulse_table.zebra_stripes = True

    def _passive_tick(self) -> None:
        entry = self._entry()
        delta = apply_passive_effects(entry, self.save.state)
        if any(delta.values()):
            self._persist()
            self.refresh_views()

    def refresh_views(self) -> None:
        self.query_one("#brand-card", Static).update(self.render_brand())
        self.query_one("#status-strip", Static).update(self.render_status_strip())
        self.query_one("#habitat-view", Static).update(self.render_habitat())
        self.query_one("#profile-view", Static).update(self.render_profile())
        self._refresh_dex_table()
        self._refresh_pulse_table()

    def render_brand(self) -> Panel:
        entry = self._entry()
        theme = self._theme()
        personality = resolve_personality(entry, self.save.genome)
        block = Group(
            Align.center(Text("DIGIPETS", style=f"bold {theme['accent']}")),
            Align.center(Text(entry.display_name.upper(), style="bold white")),
            Align.center(Text(f"{entry.specialty} // {personality}", style="#dce6ff")),
            Align.center(Text(theme["label"], style=theme["accent"])),
        )
        return Panel(block, title="Signal Deck", border_style=theme["accent"])

    def render_status_strip(self) -> Panel:
        entry = self._entry()
        state = self.save.state
        goal = evolution_goal(entry, state)
        profile_lines = [
            f"{state.nickname} // {entry.forms[state.current_form - 1].name}",
            f"Mood: {mood_label(state)}  Bond {state.bond}%  Satiety {state.satiety}%  Energy {state.energy}%  Mischief {state.mischief}%",
            f"Lifetime Tokens: {state.lifetime_tokens:,}  Level {state.level}  XP {state.xp}/20",
            f"Next: {goal.milestone_label}  Remaining tokens {goal.remaining_tokens:,}  Bond need {goal.bond_needed}",
        ]
        return Panel("\n".join(profile_lines), title="Companion Pulse", border_style="#6ce7ff")

    def render_habitat(self) -> Panel:
        entry = self._entry()
        state = self.save.state
        intelligence = resolve_intelligence(entry, self.save.genome)
        quote = last_reaction_text(state) or self._quote
        cooldown = reaction_cooldown_remaining(state)
        sprite = Text(sprite_for(entry, state.current_form, shiny=self.save.genome.shiny), style=self._theme()["accent"])
        habitat_table = Table.grid(padding=(0, 1))
        habitat_table.add_row("Attribute", entry.primary_attribute + (f" / {entry.secondary_attribute}" if entry.secondary_attribute else ""))
        habitat_table.add_row("Specialty", entry.specialty)
        habitat_table.add_row("Intelligence", str(intelligence))
        habitat_table.add_row("Skills", ", ".join(state.active_skills))
        habitat_table.add_row("Cooldown", "ready" if cooldown == 0 else f"{cooldown}s")
        return Panel(
            Columns(
                [
                    Panel(Group(Align.center(sprite), Text(self._quote, style="#dce6ff")), title="Habitat", border_style=self._theme()["accent"]),
                    Panel(habitat_table, title="Vitals", border_style="#ff73d8"),
                ],
                equal=True,
                expand=True,
            ),
            title="Ambient Gremlin Habitat",
            subtitle="one buddy, many hosts",
            border_style="#84f7ff",
        )

    def render_profile(self) -> Panel:
        lines = build_profile_lines(self._entry(), self.save.genome, self.save.state)
        return Panel("\n".join(lines), title="Profile", border_style="#ff73d8")

    def _refresh_dex_table(self) -> None:
        entry = self._entry()
        table = self.query_one("#dex-table", DataTable)
        table.clear(columns=False)
        rows = []
        for view in build_dex_view(self.save.genome.lineage_id):
            detail_entry = get_catalog_entry(view.lineage_id)
            for form in detail_entry.forms:
                rows.append(
                    (
                        "★" if view.is_active else "",
                        view.display_name,
                        form.name,
                        view.rarity,
                        view.attributes,
                        view.specialty,
                    )
                )
        table.add_rows(rows)

    def _refresh_pulse_table(self) -> None:
        table = self.query_one("#pulse-table", DataTable)
        table.clear(columns=False)
        rows = []
        for event in self.save.state.usage_events[-16:]:
            rows.append(
                (
                    event.timestamp.replace("T", " ").replace("Z", "")[:16],
                    event.host,
                    f"{event.effective_total_tokens():,}",
                    event.source,
                )
            )
        if not rows:
            rows.append(("--", "none", "0", "No host usage synced yet"))
        table.add_rows(rows)

    def action_show_tab(self, tab_id: str) -> None:
        self.query_one("#views", TabbedContent).active = tab_id

    def _run_care(self, action: str, *, focus: str | None = None) -> None:
        entry = self._entry()
        apply_care_action(entry, self.save.state, action, focus=focus)
        self._persist()
        self.refresh_views()

    def action_feed(self) -> None:
        self._run_care("feed")

    def action_play(self) -> None:
        self._run_care("play")

    def action_rest(self) -> None:
        self._run_care("rest")

    def action_train(self) -> None:
        self._run_care("train")

    def action_sync_reaction(self) -> None:
        entry = self._entry()
        reaction = get_companion_reaction(entry, self.save.genome, self.save.state, host="dashboard", addressed=True)
        if reaction.get("reaction"):
            self._quote = reaction["reaction"]
        self._persist()
        self.refresh_views()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        action_map = {
            "feed": self.action_feed,
            "play": self.action_play,
            "rest": self.action_rest,
            "train": self.action_train,
            "pulse": self.action_sync_reaction,
            "quit": self.action_quit,
        }
        handler = action_map.get(event.button.id or "")
        if handler:
            handler()
