import json

import pytest

from run_budget.cli import main


def write_plan(tmp_path, plan):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return str(path)


def test_dry_run_breach_does_not_execute(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    plan = write_plan(
        tmp_path,
        {
            "limits": {"max_tool_calls": 1},
            "steps": [
                {"name": "a", "command": "touch a.out", "tool_calls": 1},
                {"name": "b", "command": "touch b.out", "tool_calls": 1},
            ],
        },
    )
    assert main([plan, "--dry-run"]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "stopped"
    assert payload["executed"] is False
    assert payload["skipped_steps"] == ["b"]
    assert not (tmp_path / "a.out").exists()
    assert not (tmp_path / "b.out").exists()


def test_dry_run_within_budget_exits_zero(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    plan = write_plan(
        tmp_path,
        {
            "limits": {"max_tool_calls": 5},
            "steps": [{"name": "a", "command": "touch a.out", "tool_calls": 1}],
        },
    )
    assert main([plan, "--dry-run"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "completed"
    assert payload["executed"] is False
    assert not (tmp_path / "a.out").exists()


def test_execute_runs_commands_within_budget(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    plan = write_plan(
        tmp_path,
        {
            "limits": {"max_tool_calls": 5},
            "steps": [{"name": "a", "command": "touch ok.out", "tool_calls": 1}],
        },
    )
    assert main([plan]) == 0
    assert (tmp_path / "ok.out").exists()
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "completed"
    assert payload["executed"] is True


def test_execute_stops_before_the_command_that_breaches(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    plan = write_plan(
        tmp_path,
        {
            "limits": {"max_tool_calls": 1},
            "steps": [
                {"name": "a", "command": "touch first.out", "tool_calls": 1},
                {"name": "b", "command": "touch second.out", "tool_calls": 1},
            ],
        },
    )
    assert main([plan]) == 3
    assert (tmp_path / "first.out").exists()
    assert not (tmp_path / "second.out").exists()
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "stopped"
    assert payload["stopped_at"]["ceiling"] == "tool_calls"
    assert payload["skipped_steps"] == ["b"]


def test_invalid_limits_exit_2(tmp_path, capsys):
    plan = write_plan(tmp_path, {"limits": {"max_tool_calls": 0}, "steps": []})
    assert main([plan]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "invalid_config"
    assert payload["exit_code"] == 2


def test_missing_plan_exit_2(tmp_path, capsys):
    assert main([str(tmp_path / "nope.json")]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "invalid_config"


def test_malformed_plan_exit_2(tmp_path, capsys):
    path = tmp_path / "plan.json"
    path.write_text("{not json", encoding="utf-8")
    assert main([str(path)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "invalid_config"


def test_step_without_command_exit_2(tmp_path, capsys):
    plan = write_plan(tmp_path, {"steps": [{"name": "a"}]})
    assert main([plan]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "invalid_config"


def test_command_failure_exit_4(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    plan = write_plan(
        tmp_path,
        {
            "limits": {"max_tool_calls": 5},
            "steps": [{"name": "a", "command": "sh -c 'exit 3'", "tool_calls": 1}],
        },
    )
    assert main([plan]) == 4
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "failed"