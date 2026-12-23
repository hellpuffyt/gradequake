"""Scoring steps of three lm-evaluation-harness (MIT) tasks, read from the installed package.

The regular expressions and options come from the task's own YAML file, so nothing is
copied here. Loading the package's ``datasets`` dependency is avoided, because scoring
does not use it.
"""

import importlib.util
import re
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import lm_eval
import yaml

if importlib.util.find_spec("datasets") is None:
    stub = types.ModuleType("datasets")
    stub.Dataset = object  # type: ignore[attr-defined]
    sys.modules["datasets"] = stub

from lm_eval.api.metrics import exact_match_hf_evaluate
from lm_eval.filters.extraction import RegexFilter

TASKS = Path(lm_eval.__file__).parent / "tasks"


def _gsm8k(filter_name: str) -> Callable[[str, str], bool]:
    text = (TASKS / "gsm8k" / "gsm8k.yaml").read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    steps = next(f for f in config["filter_list"] if f["name"] == filter_name)["filter"]
    options = {k: v for k, v in steps[0].items() if k != "function"}
    extract = RegexFilter(**options)
    metric = config["metric_list"][0]
    names = ("regexes_to_ignore", "ignore_case", "ignore_punctuation")
    settings = {name: metric[name] for name in names}
    stops = config["generation_kwargs"]["until"]

    def score(completion: str, target: str) -> bool:
        completion = re.split("|".join(map(re.escape, stops)), completion)[0]
        given = next(iter(extract.apply([[completion]], [{}])))[0]
        result = exact_match_hf_evaluate([given], [f"Working.\n#### {target}"], **settings)
        return bool(result["exact_match"] == 1)

    return score


def _utils(task: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"{task}_utils", TASKS / task / "utils.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gsm8k_strict = _gsm8k("strict-match")
gsm8k_flexible = _gsm8k("flexible-extract")
_hendrycks = _utils("hendrycks_math")


def hendrycks_math(completion: str, target: str) -> bool:
    doc = {"solution": rf"Working. The answer is $\boxed{{{target}}}$."}
    return bool(_hendrycks.process_results(doc, [completion])["exact_match"])
