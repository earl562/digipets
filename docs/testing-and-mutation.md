# Testing and Mutation Workflow

## Standard verification

Run the full automated suite before shipping or committing:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall digipets tests
```

## Mutation suite

A lightweight mutation runner is provided for critical Digipets rules:

```bash
.venv/bin/python scripts/run_mutation_suite.py
```

Current mutation coverage targets:

- evolution bond gate exact-threshold behavior
- usage-event deduplication
- legacy migration history preservation
- Buddydex active-lineage web payload flagging

The script copies the package and tests into a temporary directory, applies one mutant at a time, and runs the targeted test that should kill it. The command exits non-zero if any configured mutant survives.

## Web app smoke

Serve the Buddydex web app locally:

```bash
.venv/bin/python -m digipets web serve --host 127.0.0.1 --port 8765
```

Then verify:

- `/` loads the Digipets Buddydex shell
- `/api/app-state` returns active companion + dex payload
- `/api/lineages/<lineage_id>` returns one lineage detail
- `/api/pulse` returns host totals, milestones, and recent events
