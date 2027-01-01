# About text: Hard ceilings enforced before an action runs: tool calls, tokens, seconds and steps, with a report that names the ceiling that bound the run.

**Description:** Enforce tool-call, token, time and step ceilings before each action in a run. Stops before the offending step and prints a JSON report naming the ceiling, its limit, the projected value and the steps skipped. Stdlib-only Python library and CLI.

**Topics:** run-budget, agent-runs, budgets, limits, guard, cli, python, stdlib

**Pain targeted:** Operators configure hard limits, but the limit that binds is often reactive, hardcoded or absent, and the run record never says which ceiling stopped it.