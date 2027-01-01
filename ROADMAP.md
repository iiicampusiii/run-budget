# ROADMAP

## Shipped

- Four ceilings: tool calls, tokens, seconds, steps.
- Pre-execution checks with projected totals and a fixed check order.
- JSON report naming the ceiling, limit, projected or observed value, remaining
  budget, completed steps and skipped steps.
- CLI with `--dry-run` and distinct exit codes (0, 2, 3, 4).
- Injected clock for deterministic time-ceiling tests.

## Next, only if a real need appears

- A plan format that carries a per-step cost estimate source, so callers do not
  hand-maintain numbers.
- A JSONL streaming report for long runs, written incrementally.

## Explicitly not planned

- Retries, checkpoints, resume, per-step deadlines or result verdicts. Those are
  separate concerns with separate tools.
- Any network service, account or paid dependency.