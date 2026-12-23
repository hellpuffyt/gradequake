"""End to end: the installed program, run as a separate process."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from gradequake.cli import main

ROOT = Path(__file__).parent.parent
LAST_NUMBER = "examples/last_number.py:score"
GOOD = "benchmarks/reference.py:score"


def run(*args, **env):
    return subprocess.run(
        [sys.executable, "-m", "gradequake", *args],
        cwd=ROOT, capture_output=True, text=True, env={**os.environ, **env}, check=False,
    )  # fmt: skip


def test_findings_give_exit_code_1():
    result = run("run", LAST_NUMBER, "--contract", "answer-line")
    assert result.returncode == 1
    assert "FALSE ACCEPT" in result.stdout
    assert "target-after" in result.stdout
    assert result.stderr == ""


def test_no_findings_give_exit_code_0():
    result = run("run", GOOD, "--policy", "all")
    assert result.returncode == 0
    assert "does not prove" in result.stdout


def test_json_is_complete_and_the_same_in_every_process():
    outputs = [
        run("run", LAST_NUMBER, "--json", "-", "--seed", "4", PYTHONHASHSEED=seed).stdout
        for seed in ("1", "2")
    ]
    assert outputs[0] == outputs[1]
    data = json.loads(outputs[0])
    assert data["schema"] == 1 and data["seed"] == 4
    example = data["findings"][0]["examples"][0]
    assert {"contract", "kind", "target", "completion", "reason", "detail", "flaky"} == set(example)


def test_json_file_and_text_together(tmp_path):
    path = tmp_path / "report.json"
    result = run("run", LAST_NUMBER, "--json", str(path))
    assert "FALSE ACCEPT" in result.stdout
    assert json.loads(path.read_text())["findings"]


def test_json_path_is_checked_before_the_run(tmp_path, capsys):
    scorer = tmp_path / "called.py"
    scorer.write_text(
        "from pathlib import Path\n"
        "def f(c, t):\n    Path(__file__).with_name('ran').touch()\n    return t in c\n"
    )
    assert main(["run", f"{scorer}:f", "--json", str(tmp_path / "none" / "r.json")]) == 2
    assert main(["run", f"{scorer}:f", "--json", str(tmp_path)]) == 2
    assert not (tmp_path / "ran").exists()


def test_budget_that_tests_nothing_gives_exit_code_2(capsys):
    assert main(["run", str(ROOT / GOOD), "--budget", "100"]) == 2
    assert "budget" in capsys.readouterr().err


def test_command_scorer_end_to_end():
    result = run("run", "--exec", f"{sys.executable} examples/command_scorer.py", "--budget", "300")
    assert result.returncode == 1
    assert "FALSE ACCEPT" in result.stdout


def test_fail_on(capsys):
    args = ["run", str(ROOT / LAST_NUMBER), "--contract", "answer-line"]
    assert main([*args, "--fail-on", "false-reject"]) == 0
    assert main([*args, "--fail-on", "false-accept"]) == 1
    assert main([*args, "--fail-on", "none"]) == 0


def test_printing_scorer_does_not_corrupt_json(tmp_path, capsys):
    scorer = tmp_path / "noisy.py"
    scorer.write_text("def f(c, t):\n    print('noise')\n    return t in c\n")
    assert main(["run", f"{scorer}:f", "--json", "-", "--budget", "200"]) == 1
    json.loads(capsys.readouterr().out)


def test_scorer_messages_cannot_control_the_terminal(tmp_path, capsys):
    scorer = tmp_path / "escape.py"
    scorer.write_text(
        "def f(c, t):\n    if not c: raise ValueError('\\x1b[2J\\n' * 200)\n    return c == t\n"
    )
    assert main(["run", f"{scorer}:f", "--budget", "300"]) == 1
    assert "\x1b" not in capsys.readouterr().out


def test_problems_file(tmp_path, capsys):
    path = tmp_path / "p.jsonl"
    path.write_text(
        '{"target": "York", "kind": "text", "wrong": ["New York"]}\n\n{"target":"12"}\n'
    )
    assert main(["run", str(ROOT / GOOD), "--problems", str(path), "--contract", "bare"]) == 0
    assert "integer, text" in capsys.readouterr().out


@pytest.mark.parametrize(
    "content",
    ["", "{", "[]", '{"target": 42}', '{"target": "York"}', '{"target": "1", "x": 1}',
     '{"target": "York", "kind": "text", "wrong": "Leeds"}'],
)  # fmt: skip
def test_bad_problems_file(tmp_path, capsys, content):
    path = tmp_path / "p.jsonl"
    path.write_text(content)
    assert main(["run", str(ROOT / GOOD), "--problems", str(path)]) == 2
    assert "p.jsonl" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [[], ["a:b", "--exec", "x"], ["nope:f"], [GOOD, "--policy", "x"], [GOOD, "--contract", "x"],
     [GOOD, "--problems", "none.jsonl"], [GOOD, "--budget", "0"],
     [GOOD, "--json", "/no/such/dir/x"], ["--exec", "/no/such/program"]],
)  # fmt: skip
def test_usage_errors_give_exit_code_2(args, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["run", *args]) == 2
    assert capsys.readouterr().err.startswith("gradequake: ")


def test_list(capsys):
    assert main(["list"]) == 0
    assert "`target-in-working`" in capsys.readouterr().out


def test_output_in_the_readme_is_current():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    shown = readme.split("<!-- output -->\n```text\n")[1].split("\n```")[0]
    result = run("run", LAST_NUMBER, "--contract", "answer-line", "--kind", "integer")
    assert result.stdout.startswith(shown + "\n"), "run: python scripts/update_docs.py"
    assert "2. FALSE ACCEPT" in shown


def test_python_example_in_the_readme_runs(capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    exec(readme.split("```python\n")[1].split("```")[0], {})
    assert "false-reject ('trailing-space',)" in capsys.readouterr().out
