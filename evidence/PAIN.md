# PAIN — run-budget

## The complaint in one sentence

Operators configure hard limits — a timeout, a token budget, a tool-call count —
and the limit is either not enforced at all, enforced only after it is already too
late, or silently replaced by a hardcoded bound the operator never chose.

## Evidence (public issues, three distinct repositories, all open)

### 1. langchain-ai/langchain #35766 — "Make ToolCallLimitMiddleware proactive via before_model hook"
Open, 11 comments, opened 2026-03-11.
https://github.com/langchain-ai/langchain/issues/35766

> "The `ToolCallLimitMiddleware` is currently reactive, which means the limit logic is invoked after the limit is reached which has few downsides"

The reporter's first downside is that the model does not know the limit from the
beginning, so the run spends budget it should have stopped earlier.

### 2. langchain-ai/langchain #40444 — "Token budget middleware that checks in with the user instead of hard-stopping"
Open, 12 comments, opened 2026-09-14.
https://github.com/langchain-ai/langchain/issues/40444

> "A `TokenBudgetMiddleware` in `langchain.agents.middleware` that caps how many tokens a single agent turn (one invocation) and a whole thread may consume, and that hands control back to the user gracefully when the cap is hit instead of looping on or dying with a bare "limit exceeded" message."

The complaint is not that no limit exists; it is that the cap is hit late and the
run then loops or dies with a bare message instead of stopping where the budget
was already exhausted.

### 3. n8n-io/n8n #25360 — "Timeout setting does not work for Ollama node when it takes more than 5 minutes"
Open, 11 comments, opened 2026-02-05.
https://github.com/n8n-io/n8n/issues/25360

> "Whenever there is an Ollama node in the execution flow, if for some reason the request takes more than 5 minutes, it always fails regardless of the following settings on n8n env"

The reporter sets `N8N_AI_TIMEOUT=36000000`, `N8N_AI_TIMEOUT_MAX=36000000` and
`EXECUTIONS_TIMEOUT_MAX=36000000`, and the call still dies with the raw detail
"timeout of 300000ms exceeded". The configured ceiling is not the ceiling that binds.

### 4. n8n-io/n8n #33484 — "Sub-workflow execution hangs indefinitely at trigger, resultData.runData never populates"
Open, 4 comments, opened 2026-07-02.
https://github.com/n8n-io/n8n/issues/33484

> "One specific child workflow in the chain has hung indefinitely four separate times now"

> "I let one run for 20+ minutes with zero progress before cancelling, and another for over 2 hours"

Here there is no ceiling that binds at all: the run sits in `running` with an
empty `resultData.runData` for hours.

## What all four have in common

The number the operator configured is not the number that decides when the work
stops. Enforcement is reactive (after the limit), hardcoded (300000 ms), or
absent (indefinite hang). The run record does not say which ceiling bound it,
so the operator cannot tell a slow dependency from a missing limit.

## What this repository does about it

`run-budget` enforces four ceilings — tool calls, tokens, seconds, steps — **before**
each action, with the projected values, and stops with a report that names the
ceiling, its limit, the value that would have been used, and the steps skipped.
It is a standalone library and CLI: the operator's pipeline wraps its steps and
the guard decides. See `DESIGN.md` for scope and what it deliberately does not do.