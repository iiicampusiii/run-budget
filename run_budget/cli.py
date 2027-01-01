"""Command line interface for run-budget."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, List, Tuple

from .core import (
    EXIT_BREACH,
    EXIT_COMPLETED,
    EXIT_CONFIG,
    EXIT_FAILED,
    ConfigError,
    Limits,
    Step,
    run,
)


class CommandError(RuntimeError):
    pass


def _run_command(command: str) -> int:
    completed = subprocess.run(shlex.split(command), check=False)
    if completed.returncode != 0:
        raise CommandError(f"command failed with exit code {completed.returncode}: {command}")
    return completed.returncode


def _load_plan(path: str) -> Tuple[Any, List[Step]]:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read plan {path}: {exc.strerror or exc}") from exc
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"plan is not valid JSON: {exc}") from exc
    if not isinstance(plan, dict):
        raise ConfigError("plan must be a JSON object")
    raw_steps = plan.get("steps")
    if not isinstance(raw_steps, list):
        raise ConfigError("plan.steps must be a list")
    steps: List[Step] = []
    for index, item in enumerate(raw_steps):
        if not isinstance(item, dict):
            raise ConfigError(f"plan.steps[{index}] must be an object")
        name = item.get("name")
        command = item.get("command")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"plan.steps[{index}].name must be a non-empty string")
        if not isinstance(command, str) or not command.strip():
            raise ConfigError(f"plan.steps[{index}].command must be a non-empty string")
        try:
            tool_calls = int(item.get("tool_calls", 1))
            tokens = int(item.get("tokens", 0))
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"plan.steps[{index}] costs must be integers") from exc
        steps.append(
            Step(
                name=name,
                action=lambda command=command: _run_command(command),
                tool_calls=tool_calls,
                tokens=tokens,
            )
        )
    return plan.get("limits") or {}, steps


def _emit(payload: dict, pretty: bool) -> None:
    print(json.dumps(payload, indent=2 if pretty else None))


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(
        prog="run-budget",
        description="Enforce hard ceilings before each action in a plan.",
    )
    parser.add_argument("plan", help="path to a JSON plan file")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="check the plan against the budget without executing commands",
    )
    parser.add_argument("--pretty", action="store_true", help="indent the JSON report")
    args = parser.parse_args(argv)

    try:
        limits, steps = _load_plan(args.plan)
        report = run(steps, limits, execute=not args.dry_run)
    except ConfigError as exc:
        _emit({"status": "invalid_config", "error": str(exc), "exit_code": EXIT_CONFIG}, args.pretty)
        return EXIT_CONFIG
    except CommandError as exc:
        _emit({"status": "failed", "error": str(exc), "exit_code": EXIT_FAILED}, args.pretty)
        return EXIT_FAILED

    if args.dry_run and report.status == "completed":
        _emit(report.to_dict(), args.pretty)
        return EXIT_COMPLETED
    _emit(report.to_dict(), args.pretty)
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())