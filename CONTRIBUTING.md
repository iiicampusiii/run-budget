# Contributing

## Setup

No dependencies beyond Python 3.9+ and pytest for the suite.

```sh
python3 -m pytest -q tests
```

## Ground rules

- One behavior per test. A test must fail if the behavior it names breaks.
- Costs are integers the caller declares. Do not add guessing or network calls.
- The guard checks before a step, never inside it. Keep that property.
- Do not commit secrets, tokens, private paths or personal data. The pre-publish
  gate scans the tree and history.
- Commit messages are plain English. Author identity is configured by the
  publisher, not by contributors.

## Reporting a bug

Include the plan, the ceilings, the report JSON and the exit code. A reproducible
plan is the whole report.