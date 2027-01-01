"""Hard ceilings enforced before an action runs.

The guard projects the totals if a step ran and refuses the step when any
projection would exceed its ceiling. It never reports success after a stop.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Sequence

__all__ = [
    "EXIT_BREACH",
    "EXIT_COMPLETED",
    "EXIT_CONFIG",
    "EXIT_FAILED",
    "ConfigError",
    "Limits",
    "Report",
    "Step",
    "run",
]

EXIT_COMPLETED = 0
EXIT_CONFIG = 2
EXIT_BREACH = 3
EXIT_FAILED = 4


class ConfigError(ValueError):
    """Raised when a limit, a step cost or a plan is not usable."""


_LIMIT_KEYS = ("max_tool_calls", "max_tokens", "max_seconds", "max_steps")


def _positive_number(value: Any, name: str) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{name} must be a positive number or null, got {value!r}")
    if value <= 0:
        raise ConfigError(f"{name} must be greater than zero, got {value!r}")
    return value


def _counter(value: Any, name: str) -> Optional[int]:
    value = _positive_number(value, name)
    if value is None:
        return None
    if float(value) != int(value):
        raise ConfigError(f"{name} must be a whole number, got {value!r}")
    return int(value)


def _duration(value: Any, name: str) -> Optional[float]:
    value = _positive_number(value, name)
    return None if value is None else float(value)


@dataclass(frozen=True)
class Limits:
    """Ceilings for one run. None means the ceiling is not set."""

    max_tool_calls: Optional[int] = None
    max_tokens: Optional[int] = None
    max_seconds: Optional[float] = None
    max_steps: Optional[int] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_tool_calls", _counter(self.max_tool_calls, "max_tool_calls"))
        object.__setattr__(self, "max_tokens", _counter(self.max_tokens, "max_tokens"))
        object.__setattr__(self, "max_steps", _counter(self.max_steps, "max_steps"))
        object.__setattr__(self, "max_seconds", _duration(self.max_seconds, "max_seconds"))


@dataclass(frozen=True)
class Step:
    """One unit of work plus the cost it declares.

    ``tool_calls`` and ``tokens`` are non-negative integers supplied by the
    caller. The guard enforces what is declared; it cannot measure it.
    """

    name: str
    action: Callable[[], Any]
    tool_calls: int = 1
    tokens: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ConfigError("step name must be a non-empty string")
        if not callable(self.action):
            raise ConfigError(f"step {self.name!r} action must be callable")
        for attr in ("tool_calls", "tokens"):
            value = getattr(self, attr)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ConfigError(
                    f"step {self.name!r} {attr} must be a non-negative integer, got {value!r}"
                )


def _coerce_limits(limits: Any) -> Limits:
    if isinstance(limits, Limits):
        return limits
    if limits is None:
        return Limits()
    if not isinstance(limits, Mapping):
        raise ConfigError(f"limits must be a Limits instance or a mapping, got {type(limits).__name__}")
    unknown = sorted(set(limits) - set(_LIMIT_KEYS))
    if unknown:
        raise ConfigError(f"unknown limit keys: {unknown}")
    return Limits(**{key: limits.get(key) for key in _LIMIT_KEYS})


def _remaining(
    limits: Limits,
    projected_tool: int,
    projected_tokens: int,
    projected_steps: int,
    elapsed: float,
) -> dict:
    return {
        "tool_calls": None if limits.max_tool_calls is None else limits.max_tool_calls - projected_tool,
        "tokens": None if limits.max_tokens is None else limits.max_tokens - projected_tokens,
        "steps": None if limits.max_steps is None else limits.max_steps - projected_steps,
        "seconds": None
        if limits.max_seconds is None
        else round(limits.max_seconds - elapsed, 6),
    }


def _stop(
    ceiling: str,
    limit: Any,
    index: int,
    step_name: str,
    remaining: dict,
    would_be: Optional[int] = None,
    observed: Optional[float] = None,
) -> dict:
    entry = {
        "index": index,
        "step": step_name,
        "ceiling": ceiling,
        "limit": limit,
        "remaining": remaining,
    }
    if would_be is not None:
        entry["would_be"] = would_be
    if observed is not None:
        entry["observed"] = observed
    return entry


def _check(
    limits: Limits,
    index: int,
    step: Step,
    used_tool: int,
    used_tokens: int,
    used_steps: int,
    elapsed: float,
) -> Optional[dict]:
    projected_tool = used_tool + step.tool_calls
    projected_tokens = used_tokens + step.tokens
    projected_steps = used_steps + 1

    if limits.max_steps is not None and projected_steps > limits.max_steps:
        return _stop(
            "steps",
            limits.max_steps,
            index,
            step.name,
            _remaining(limits, projected_tool, projected_tokens, projected_steps, elapsed),
            would_be=projected_steps,
        )
    if limits.max_tool_calls is not None and projected_tool > limits.max_tool_calls:
        return _stop(
            "tool_calls",
            limits.max_tool_calls,
            index,
            step.name,
            _remaining(limits, projected_tool, projected_tokens, projected_steps, elapsed),
            would_be=projected_tool,
        )
    if limits.max_tokens is not None and projected_tokens > limits.max_tokens:
        return _stop(
            "tokens",
            limits.max_tokens,
            index,
            step.name,
            _remaining(limits, projected_tool, projected_tokens, projected_steps, elapsed),
            would_be=projected_tokens,
        )
    if limits.max_seconds is not None and elapsed >= limits.max_seconds:
        return _stop(
            "seconds",
            limits.max_seconds,
            index,
            step.name,
            _remaining(limits, projected_tool, projected_tokens, projected_steps, elapsed),
            observed=round(elapsed, 6),
        )
    return None


@dataclass(frozen=True)
class Report:
    """Outcome of a run. ``status`` is never ``completed`` after a stop."""

    status: str
    exit_code: int
    limits: dict
    used: dict
    stopped_at: Optional[dict]
    completed_steps: tuple
    skipped_steps: tuple
    executed: bool

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "executed": self.executed,
            "limits": self.limits,
            "used": self.used,
            "stopped_at": self.stopped_at,
            "completed_steps": list(self.completed_steps),
            "skipped_steps": list(self.skipped_steps),
        }

    def to_json(self, indent: Optional[int] = None) -> str:
        return json.dumps(self.to_dict(), indent=indent)


def run(
    steps: Sequence[Step],
    limits: Any,
    clock: Callable[[], float] = time.monotonic,
    execute: bool = True,
) -> Report:
    """Run steps under hard ceilings, checking before every step.

    ``execute=False`` performs a dry run: the same checks and the same report,
    but no action is called and ``executed`` is false.
    """
    step_list = tuple(steps)
    lim = _coerce_limits(limits)
    for step in step_list:
        if not isinstance(step, Step):
            raise ConfigError(f"steps must be Step instances, got {type(step).__name__}")

    start = clock()
    used_tool = 0
    used_tokens = 0
    used_steps = 0
    completed: list = []
    skipped: list = []
    stopped_at: Optional[dict] = None

    for index, step in enumerate(step_list):
        elapsed = clock() - start
        stopped = _check(lim, index, step, used_tool, used_tokens, used_steps, elapsed)
        if stopped is not None:
            stopped_at = stopped
            skipped.extend(step.name for step in step_list[index:])
            break
        if execute:
            step.action()
        used_tool += step.tool_calls
        used_tokens += step.tokens
        used_steps += 1
        completed.append(step.name)

    elapsed = clock() - start
    status = "completed" if stopped_at is None else "stopped"
    return Report(
        status=status,
        exit_code=EXIT_COMPLETED if stopped_at is None else EXIT_BREACH,
        limits={
            "max_tool_calls": lim.max_tool_calls,
            "max_tokens": lim.max_tokens,
            "max_seconds": lim.max_seconds,
            "max_steps": lim.max_steps,
        },
        used={
            "steps": used_steps,
            "tool_calls": used_tool,
            "tokens": used_tokens,
            "elapsed_seconds": round(elapsed, 6),
        },
        stopped_at=stopped_at,
        completed_steps=tuple(completed),
        skipped_steps=tuple(skipped),
        executed=bool(execute),
    )