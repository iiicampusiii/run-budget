import json

import pytest

from run_budget import ConfigError, Limits, Step, run


class FakeClock:
    def __init__(self, elapsed=0.0):
        self.value = elapsed

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_step(name, clock, seconds=0.0, tool_calls=1, tokens=0, log=None):
    def action():
        if log is not None:
            log.append(name)
        clock.advance(seconds)
        return name

    return Step(name=name, action=action, tool_calls=tool_calls, tokens=tokens)


def test_completed_when_every_ceiling_is_respected():
    clock = FakeClock()
    log = []
    steps = [make_step(f"s{i}", clock, seconds=1, log=log) for i in range(3)]
    report = run(
        steps,
        Limits(max_tool_calls=10, max_tokens=1000, max_seconds=100, max_steps=5),
        clock=clock,
    )
    assert report.status == "completed"
    assert report.exit_code == 0
    assert report.executed is True
    assert report.completed_steps == ("s0", "s1", "s2")
    assert report.skipped_steps == ()
    assert report.stopped_at is None
    assert report.used["steps"] == 3
    assert report.used["tool_calls"] == 3
    assert report.used["tokens"] == 0
    assert log == ["s0", "s1", "s2"]


def test_tool_call_ceiling_stops_before_the_next_step():
    clock = FakeClock()
    log = []
    steps = [make_step("a", clock, log=log), make_step("b", clock, log=log), make_step("c", clock, log=log)]
    report = run(steps, Limits(max_tool_calls=2), clock=clock)
    assert report.status == "stopped"
    assert report.exit_code == 3
    assert report.completed_steps == ("a", "b")
    assert report.skipped_steps == ("c",)
    assert log == ["a", "b"]
    assert report.stopped_at["ceiling"] == "tool_calls"
    assert report.stopped_at["limit"] == 2
    assert report.stopped_at["would_be"] == 3
    assert report.stopped_at["index"] == 2


def test_token_ceiling_is_enforced_before_the_step():
    clock = FakeClock()
    log = []
    steps = [
        make_step("a", clock, tokens=600, log=log),
        make_step("b", clock, tokens=600, log=log),
    ]
    report = run(steps, Limits(max_tokens=1000), clock=clock)
    assert report.status == "stopped"
    assert report.completed_steps == ("a",)
    assert report.skipped_steps == ("b",)
    assert log == ["a"]
    assert report.stopped_at["ceiling"] == "tokens"
    assert report.stopped_at["would_be"] == 1200


def test_seconds_ceiling_uses_the_injected_clock():
    clock = FakeClock()
    log = []
    steps = [make_step(f"s{i}", clock, seconds=10, log=log) for i in range(4)]
    report = run(steps, Limits(max_seconds=25), clock=clock)
    assert report.status == "stopped"
    assert report.completed_steps == ("s0", "s1", "s2")
    assert report.skipped_steps == ("s3",)
    assert log == ["s0", "s1", "s2"]
    assert report.stopped_at["ceiling"] == "seconds"
    assert report.stopped_at["limit"] == 25
    assert report.stopped_at["observed"] == 30
    assert report.used["elapsed_seconds"] == 30


def test_step_ceiling_limits_total_steps():
    clock = FakeClock()
    steps = [make_step(f"s{i}", clock) for i in range(5)]
    report = run(steps, Limits(max_steps=3), clock=clock)
    assert report.status == "stopped"
    assert report.completed_steps == ("s0", "s1", "s2")
    assert report.skipped_steps == ("s3", "s4")
    assert report.stopped_at["ceiling"] == "steps"
    assert report.stopped_at["would_be"] == 4


def test_report_lists_every_skipped_step_after_the_breach():
    clock = FakeClock()
    steps = [make_step(f"s{i}", clock) for i in range(6)]
    report = run(steps, Limits(max_tool_calls=2), clock=clock)
    assert report.skipped_steps == ("s2", "s3", "s4", "s5")
    assert report.used["steps"] == 2


def test_completed_report_has_zero_exit_code_and_full_usage():
    clock = FakeClock()
    steps = [make_step("a", clock, tool_calls=2, tokens=50), make_step("b", clock, tool_calls=1, tokens=70)]
    report = run(steps, Limits(max_tool_calls=10, max_tokens=1000), clock=clock)
    payload = json.loads(report.to_json())
    assert report.exit_code == 0
    assert payload["status"] == "completed"
    assert payload["executed"] is True
    assert payload["stopped_at"] is None
    assert payload["used"] == {
        "steps": 2,
        "tool_calls": 3,
        "tokens": 120,
        "elapsed_seconds": 0,
    }


def test_dry_run_does_not_execute():
    clock = FakeClock()
    log = []
    steps = [make_step("a", clock, log=log), make_step("b", clock, log=log)]
    report = run(steps, Limits(max_tool_calls=10), clock=clock, execute=False)
    assert report.status == "completed"
    assert report.executed is False
    assert log == []
    assert report.completed_steps == ("a", "b")


def test_dry_run_still_stops_on_breach():
    clock = FakeClock()
    log = []
    steps = [make_step("a", clock, log=log), make_step("b", clock, log=log)]
    report = run(steps, Limits(max_tool_calls=1), clock=clock, execute=False)
    assert report.status == "stopped"
    assert report.exit_code == 3
    assert report.executed is False
    assert log == []
    assert report.skipped_steps == ("b",)


def test_invalid_limit_zero_tool_calls():
    with pytest.raises(ConfigError):
        Limits(max_tool_calls=0)


def test_invalid_limit_negative_tokens():
    with pytest.raises(ConfigError):
        Limits(max_tokens=-1)


def test_invalid_limit_bool_seconds():
    with pytest.raises(ConfigError):
        Limits(max_seconds=True)


def test_invalid_limit_string_steps():
    with pytest.raises(ConfigError):
        Limits(max_steps="3")


def test_invalid_limit_fractional_tool_calls():
    with pytest.raises(ConfigError):
        Limits(max_tool_calls=2.5)


def test_unknown_limit_key_is_rejected():
    clock = FakeClock()
    with pytest.raises(ConfigError):
        run([make_step("a", clock)], {"max_retries": 2}, clock=clock)


def test_non_mapping_limits_are_rejected():
    clock = FakeClock()
    with pytest.raises(ConfigError):
        run([make_step("a", clock)], 5, clock=clock)


def test_negative_step_costs_are_rejected():
    clock = FakeClock()
    with pytest.raises(ConfigError):
        Step("a", lambda: None, tool_calls=-1)
    with pytest.raises(ConfigError):
        Step("b", lambda: None, tokens=True)
    with pytest.raises(ConfigError):
        Step("", lambda: None)
    with pytest.raises(ConfigError):
        Step("c", "not callable")


def test_zero_cost_steps_are_allowed():
    clock = FakeClock()
    steps = [Step("a", lambda: None, tool_calls=0, tokens=0)]
    report = run(steps, Limits(max_tool_calls=1, max_tokens=1), clock=clock)
    assert report.status == "completed"
    assert report.used["tool_calls"] == 0
    assert report.used["tokens"] == 0


def test_no_limits_runs_every_step():
    clock = FakeClock()
    log = []
    steps = [make_step(f"s{i}", clock, log=log) for i in range(4)]
    report = run(steps, None, clock=clock)
    assert report.status == "completed"
    assert report.executed is True
    assert report.completed_steps == ("s0", "s1", "s2", "s3")
    assert log == ["s0", "s1", "s2", "s3"]


def test_non_step_in_sequence_is_rejected_before_execution():
    clock = FakeClock()
    log = []
    with pytest.raises(ConfigError):
        run(["not a step"], Limits(), clock=clock)
    assert log == []


def test_a_single_step_is_never_cut_mid_action():
    clock = FakeClock()
    log = []
    steps = [make_step("a", clock, seconds=100, log=log)]
    report = run(steps, Limits(max_seconds=50), clock=clock)
    assert report.status == "completed"
    assert log == ["a"]
    assert report.used["elapsed_seconds"] == 100