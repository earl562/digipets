#!/usr/bin/env python3
"""Run a lightweight mutation suite against critical Digipets rules."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile


@dataclass(frozen=True, slots=True)
class MutationCase:
    name: str
    relative_path: str
    original: str
    mutated: str
    tests: tuple[str, ...]


CASES = (
    MutationCase(
        name="bond-gate-exact-threshold",
        relative_path="digipets/core/evolution.py",
        original="if state.lifetime_tokens >= threshold and state.bond >= BOND_GATE:",
        mutated="if state.lifetime_tokens >= threshold and state.bond > BOND_GATE:",
        tests=("tests.test_core_behaviors.DigipetsCoreTests.test_evolution_thresholds_require_bond_gate",),
    ),
    MutationCase(
        name="usage-dedupe-disabled",
        relative_path="digipets/core/evolution.py",
        original="if cursor.knows(event.event_id):",
        mutated="if False and cursor.knows(event.event_id):",
        tests=("tests.test_core_behaviors.DigipetsCoreTests.test_usage_event_deduplication_skips_replays",),
    ),
    MutationCase(
        name="migration-history-dropped",
        relative_path="digipets/core/config.py",
        original="state.history.append(TimelineEvent.from_dict(item))",
        mutated="state.history = state.history",
        tests=("tests.test_core_behaviors.DigipetsCoreTests.test_migration_preserves_legacy_nickname_meters_and_history",),
    ),
    MutationCase(
        name="web-active-flag-broken",
        relative_path="digipets/web/server.py",
        original='"is_active": entry.lineage_id == active_lineage_id,',
        mutated='"is_active": False,',
        tests=("tests.test_web_app.DigipetsWebTests.test_build_web_payload_marks_active_lineage_and_forms",),
    ),
)


def apply_mutation(repo_root: Path, case: MutationCase) -> None:
    target = repo_root / case.relative_path
    text = target.read_text(encoding="utf-8")
    if text.count(case.original) != 1:
        raise RuntimeError(f"Mutation source for {case.name!r} was not found exactly once in {target}.")
    target.write_text(text.replace(case.original, case.mutated), encoding="utf-8")


def run_case(source_root: Path, case: MutationCase) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_root = Path(temp_dir)
        shutil.copytree(source_root / "digipets", temp_root / "digipets")
        shutil.copytree(source_root / "tests", temp_root / "tests")
        apply_mutation(temp_root, case)
        env = dict(os.environ)
        env["PYTHONPATH"] = str(temp_root)
        completed = subprocess.run(
            [sys.executable, "-m", "unittest", *case.tests],
            cwd=temp_root,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        killed = completed.returncode != 0
        output = (completed.stdout + completed.stderr).strip()
        return killed, output


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    survivors: list[str] = []
    print("Running Digipets mutation suite...")
    for case in CASES:
        killed, output = run_case(repo_root, case)
        status = "KILLED" if killed else "SURVIVED"
        print(f"- {case.name}: {status}")
        if not killed:
            survivors.append(case.name)
            if output:
                print(output)
    if survivors:
        print(f"Mutation suite failed. Surviving mutants: {', '.join(survivors)}")
        return 1
    print("Mutation suite passed. All configured mutants were killed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
