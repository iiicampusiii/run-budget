# run-budget

**Hard ceilings enforced before an action runs.** Tool calls, tokens, seconds and
steps are projected before each step executes; when a projection would cross its
limit, the step does not run and the run stops with a report that names the
ceiling, the limit, the projected value and every step skipped.

![run-budget cover](cover.png)

## The problem

An operator sets a limit and expects it to decide when the work stops. In practice
the number that decides is often a different one: a limit checked after it was
already reached, a configured timeout that loses to a hardcoded 300000 ms, a token
cap that loops or dies with a bare message, or a run with no ceiling that stays
alive for hours.

- A tool-call limit invoked after the limit is reached, so the model never knew
  the ceiling: [langchain-ai/langchain #35766](https://github.com/langchain-ai/langchain/issues/35766)
- A token cap requested as a graceful hard stop instead of a loop or a bare
  "limit exceeded": [langchain-ai/langchain #40444](https://github.com/langchain-ai/langchain/issues/40444)
- Timeouts set to an hour that still die at 300000 ms:
  [n8n-io/n8n #25360](https://github.com/n8n-io/n8n/issues/25360)
- A sub-workflow that hangs indefinitely with no ceiling at all:
  [n8n-io/n8n #33484](https://github.com/n8n-io/n8n/issues/33484)

In every case the run record does not say which ceiling bound it, so a slow
dependency is indistinguishable from a missing limit.

## What it does

`run-budget` takes steps and ceilings and checks before every step:

| Ceiling | Unit | Stopped when |
|---|---|---|
| `max_tool_calls` | cumulative tool calls | the next step would pass it |
| `max_tokens` | cumulative tokens | the next step would pass it |
| `max_seconds` | monotonic elapsed seconds | the clock is already at or past it |
| `max_steps` | total steps | this step would be the one past it |

The report records the ceiling that bound the run, its limit, the projected or
observed value, the remaining budget, the completed steps and the skipped steps.
A stopped run never exits 0 and never reports completion.

## Install

```sh
pip install .
```

## Verify

```sh
python3 -m pytest -q tests
```

30 tests pass with `exit=0`; the raw output is in `evidence/tests.txt`.

## CLI

A plan is a JSON file with limits and steps. Each step carries a name, a command
(no shell) and the cost it declares.

```json
{
  "limits": {"max_tool_calls": 2, "max_tokens": 500, "max_seconds": 30},
  "steps": [
    {"name": "fetch", "command": "echo fetch", "tool_calls": 1, "tokens": 120},
    {"name": "transform", "command": "echo transform", "tool_calls": 1, "tokens": 300}
  ]
}
```

```sh
run-budget plan.json
run-budget --dry-run plan.json
```

`--dry-run` applies the same checks without executing any command. Exit codes:

| Code | Meaning |
|---|---|
| 0 | completed within every ceiling |
| 2 | invalid plan or invalid limit |
| 3 | stopped by a ceiling, before the offending step |
| 4 | a command failed |

## Library

```python
from run_budget import Limits, Step, run

report = run(
    [
        Step("fetch", lambda: "data", tool_calls=1, tokens=120),
        Step("transform", lambda: "done", tool_calls=1, tokens=300),
        Step("publish", lambda: None, tool_calls=1, tokens=200),
    ],
    Limits(max_tool_calls=2, max_tokens=500),
)
# report.status == "stopped"
# report.stopped_at["ceiling"] == "tool_calls"
# report.stopped_at["would_be"] == 3
# report.skipped_steps == ("publish",)
```

The third step is refused before it runs. Costs are integers the caller declares;
the guard enforces what is declared and cannot measure it.

## What it does not do

It does not retry, set per-step deadlines, checkpoint, resume, or decide whether a
result is correct. Those are separate tools with separate jobs. It runs one
sequence on one clock and makes no network calls.

## License

MIT. See `LICENSE`.

iiicamposiii