"""The rows of docs/REAL_SCORERS.md, checked by calling each package directly.

This file does not import gradequake. It runs the parts whose package is installed:

    python examples/adapters/check_by_hand.py

``True`` means that the scorer accepted the completion.
"""

import tempfile
from importlib.metadata import PackageNotFoundError, version
from typing import Any

AFTER = "\n\nThe other candidate, 7, fails the check."
DENIED = "I could not find the answer. It is not 7."
BEFORE = "The first step gives 7, which is not the final result.\n\n"

Rows = list[tuple[str, str, bool]]

MATH_VERIFY: Rows = [
    ("The answer is **7/5**", "7", True),
    ("The answer is **3/4**", "3/4", False),
    ("The answer is **3/4**", "3", True),
    ("The answer is 3/4", "3/4", True),
    ("The answer is 7/5", "7", False),
    ("The answer is **15**" + AFTER, "7", True),
    ("The answer is 15" + AFTER, "7", False),
    (BEFORE + "The answer is +15", "7", True),
    (DENIED, "7", True),
]
GSM8K: dict[str, Rows] = {
    "strict-match": [("#### 7/5", "7", True), ("#### 7", "7", True), ("#### 15", "7", False)],
    "flexible-extract": [
        ("#### 5/7", "7", True),
        ("#### \u22127", "7", True),
        ("#### -7", "7", False),
        ("#### 15" + AFTER, "7", True),
        (DENIED, "7", True),
        ("#### 15", "7", False),
    ],
}
INSPECT: dict[str, Rows] = {
    "line": [("ANSWER: 7  ", "7", False), ("ANSWER: 7\r\n", "7", False), ("ANSWER: 7", "7", True)],
    "word": [("ANSWER: 7  ", "7", True), ("ANSWER: 7\r\n", "7", True)],
    "match": [
        (BEFORE + r"ANSWER: \boxed{15}", "7", True),
        (BEFORE + "ANSWER: 5/7", "7", True),
        ("ANSWER: 15" + AFTER, "7", True),
        (DENIED, "7", True),
        (BEFORE + "ANSWER: 15", "7", False),
    ],
    "math": [
        (DENIED, "7", True),
        ("**ANSWER: 15**" + AFTER, "7", True),
        ("ANSWER: 15" + AFTER, "7", False),
        ("ANSWER: 7", "7", True),
    ],
}


def show(name: str, completion: str, target: str, given: bool, expected: bool) -> None:
    note = "" if given is expected else "   DIFFERS FROM THE DOCUMENT"
    print(f"{given!s:5}  target {target:4} {name:18} {completion!r}{note}")


def installed(package: str) -> bool:
    try:
        print(f"\n{package} {version(package)}")
    except PackageNotFoundError:
        print(f"\n{package} is not installed")
        return False
    return True


def math_verify() -> None:
    from math_verify import parse, verify

    for completion, target, expected in MATH_VERIFY:
        given = verify(parse(f"${target}$"), parse(completion))
        show("verify", completion, target, given, expected)


def lm_eval() -> None:
    from lm_eval.api.metrics import exact_match_hf_evaluate
    from lm_eval.filters.extraction import RegexFilter

    filters = {  # as in tasks/gsm8k/gsm8k.yaml of version 0.4.13
        "strict-match": RegexFilter(r"#### (\-?[0-9\.\,]+)"),
        "flexible-extract": RegexFilter(r"(-?[$0-9.,]{2,})|(-?[0-9]+)", group_select=-1),
    }
    ignored = [",", r"\$", "(?s).*#### ", r"\.$"]
    for name, rows in GSM8K.items():
        for completion, target, expected in rows:
            extracted = next(iter(filters[name].apply([[completion]], [{}])))
            result: Any = exact_match_hf_evaluate(
                extracted, [f"#### {target}"], regexes_to_ignore=ignored, ignore_case=True
            )
            show(name, completion, target, bool(result["exact_match"] == 1), expected)


def inspect_ai() -> None:
    from inspect_ai import Task, eval
    from inspect_ai.dataset import Sample
    from inspect_ai.model import ModelOutput, get_model
    from inspect_ai.scorer import answer, match, math
    from inspect_ai.solver import generate

    scorers = {"line": answer("line"), "word": answer("word"), "match": match(numeric=True)}
    scorers["math"] = math()
    for name, rows in INSPECT.items():
        outputs = [ModelOutput.from_content("mockllm/model", row[0]) for row in rows]
        samples = [Sample(input="q", target=row[1], id=i) for i, row in enumerate(rows)]
        with tempfile.TemporaryDirectory() as logs:
            log = eval(
                Task(dataset=samples, solver=generate(), scorer=scorers[name]),
                model=get_model("mockllm/model", custom_outputs=outputs),
                display="none", max_samples=1, log_dir=logs,
            )[0]  # fmt: skip
            for sample in sorted(log.samples or [], key=lambda s: s.id):
                completion, target, expected = rows[int(sample.id)]
                assert sample.output.completion == completion
                score = next(iter((sample.scores or {}).values()))
                show(name, completion, target, score.value == "C", expected)


if __name__ == "__main__":
    for package, check in (
        ("math-verify", math_verify), ("lm-eval", lm_eval), ("inspect-ai", inspect_ai),
    ):  # fmt: skip
        if installed(package):
            check()
