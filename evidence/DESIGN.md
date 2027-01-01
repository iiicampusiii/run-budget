# DESIGN — run-budget

## Problem

A run stops when something stops it, not necessarily when the operator's limit
says it should. Four observed failure modes: a limit checked after it is reached,
a configured timeout ignored in favor of a hardcoded 300000 ms, a token cap that
loops or dies with a bare message instead of stopping, and a run with no ceiling
that stays alive for hours. In every case the run record does not identify the
ceiling that bound it.

## What it does

`run-budget` is a small library plus a CLI. It takes a sequence of steps and a
set of ceilings, and before each step it projects the totals if that step ran:

- `tool_calls` — cumulative tool calls the step would add
- `tokens` — cumulative tokens the step would add
- `seconds` — elapsed monotonic time measured by an injected clock
- `steps` — total steps including the one about to run

If any projection would exceed its ceiling, the step is not executed. The run
stops, and the report names the ceiling, the limit, the projected or observed
value, the remaining budget, the completed steps and the skipped steps.

Order of checks is fixed and documented: `steps`, then `tool_calls`, then
`tokens`, then `seconds`. When several would be exceeded, the first in that
order is reported; the projections for all of them are in the report.

The CLI reads a JSON plan (`limits` and `steps`), optionally with `--dry-run`,
executes each step's command without a shell, prints a JSON report, and exits
with a distinct code per outcome. It never claims success when it stopped early.

## What it explicitly does NOT do

- It does not retry. Retry policy is a separate concern (`retry-budget`).
- It does not set per-step deadlines, checkpoints or resume (`agent-run-guard`).
- It does not decide whether a result is complete or correct (`complete-outcome`).
- It does not know token usage by itself. Every step carries the caller's
  `tool_calls` and `tokens` cost; the tool cannot guess model usage.
- It does not run in parallel. One run, one sequence, one clock.
- It does not fix n8n, LangChain or any host application. It is a standalone
  enforcer a pipeline can wrap, plus a report that shows where the limit bound.

## Why the fix is honest

The complaints are about the mechanism of enforcement, not about a missing feature
in one vendor's codebase. Checking projected totals before the side effect is the
direct antidote to "invoked after the limit is reached"; an injected clock makes
the time ceiling testable without sleeping; and reporting the ceiling that bound
the run answers the recurring "which limit was it?" question. The tool makes no
claim about correctness of the work — only that the run stopped where the budget
said it should, and proved it in a report.

## Cost and dependencies

Python standard library only. No network, no service, no API key, no runtime
cost. The CLI executes local commands the operator puts in the plan file; it
does not call any external service.

## Limits of the design

Costs are integers supplied by the caller and are not verified against reality.
`max_seconds` uses monotonic time, so it measures wall clock, not CPU. A step
that ignores its cost declaration can exceed the budget; the guard can only
enforce what the step declares. This is stated rather than hidden.