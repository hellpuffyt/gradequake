"""Rendering a report for people and for machines."""

from __future__ import annotations

import json
from dataclasses import asdict

from .engine import ERROR, FALSE_ACCEPT, FALSE_REJECT, Example, Finding, Report
from .model import CONTRACTS, KINDS, Draft, Problem
from .transforms import POLICIES, TRANSFORMS, Transform

SHOWN = 10
TITLES = {
    FALSE_ACCEPT: "FALSE ACCEPT  wrong answer marked right",
    FALSE_REJECT: "FALSE REJECT  right answer marked wrong",
    ERROR: "SCORER ERROR  no verdict",
}


def as_json(report: Report, scorer: str, version: str) -> str:
    data = {"schema": 1, "gradequake": version, "scorer": scorer, **asdict(report)}
    return json.dumps(data, indent=2, ensure_ascii=True)


def _groups(pairs: list[tuple[str, str]]) -> str:
    """Contracts that share the same answer kinds are listed together."""
    kinds: dict[str, list[str]] = {}
    for contract, kind in sorted(pairs, key=lambda p: KINDS.index(p[1])):
        kinds.setdefault(contract, []).append(kind)
    contracts: dict[tuple[str, ...], list[str]] = {}
    for contract, found in kinds.items():
        contracts.setdefault(tuple(found), []).append(contract)
    return "; ".join(f"{', '.join(c)} ({', '.join(k)})" for k, c in contracts.items())


def _finding(number: int, finding: Finding) -> list[str]:
    best = min(finding.examples, key=lambda e: len(e.completion))
    cause = " + ".join(finding.cause) or "none, the plain right answer fails"
    lines = [
        f"{number}. {TITLES[finding.outcome]}",
        f"   cause       {cause}",
        f"   target      {best.target!r}",
        f"   completion  {best.completion!r}",
        f"   verdict     {clean(best.reason)}",
        f"   scorer      {clean(best.detail)}{'  (changed on repeat)' if best.flaky else ''}",
    ]
    if finding.policies:
        lines.append(f"   policy      {', '.join(finding.policies)}")
    seen = _groups([(e.contract, e.kind) for e in _unique(finding.examples)])
    lines.append(f"   seen with   {seen}")
    return lines


def _unique(examples: list[Example]) -> list[Example]:
    return list({(e.contract, e.kind): e for e in examples}.values())


def clean(text: str, limit: int = 200) -> str:
    """Text from scorers and problem files is untrusted: one line, printable, bounded."""
    return "".join(c if c.isprintable() else " " for c in text)[:limit]


def as_text(report: Report, scorer: str) -> str:
    lines = [
        f"gradequake  {scorer}",
        f"formats read     {_groups(report.supported)}",
    ]
    if report.unsupported:
        lines.append(f"formats skipped  {_groups(report.unsupported)}")
    lines.append("")
    for number, finding in enumerate(report.findings[:SHOWN], 1):
        lines += [*_finding(number, finding), ""]
    if len(report.findings) > SHOWN:
        rest = report.findings[SHOWN:]
        lines += [
            f"{len(rest)} more, each needing {len(rest[0].cause)} or more changes: see --json",
            "",
        ]
    right, wrong = report.right, report.wrong
    lines += [
        f"{report.calls} scorer calls, seed {report.seed}",
        f"right answers  {right.cases:5} tried, {right.failures} failed, "
        f"{report.count(FALSE_REJECT)} distinct false rejects",
        f"wrong answers  {wrong.cases:5} tried, {wrong.failures} failed, "
        f"{report.count(FALSE_ACCEPT)} distinct false accepts",
    ]
    if report.errors:
        lines.append(f"scorer errors  {report.errors}, {report.count(ERROR)} distinct")
    if not report.findings:
        lines.append("No wrong verdict found. This does not prove that the scorer is right.")
    return "\n".join(lines)


def _policy(transform: Transform) -> str:
    sample = {"integer": "42", "decimal": "0.5", "fraction": "3/4", "choice": "B", "text": "York"}
    names: list[str] = []
    for side, policy in (("right", transform.right_policy), ("wrong", transform.wrong_policy)):
        if transform.only not in ("both", side):
            continue
        if transform.slot == "value" and side == "right":
            continue
        found = []
        for contract in CONTRACTS.values():
            kind = next(k for k in KINDS if k in transform.kinds)
            problem = Problem.parse(sample[kind], kind, ("Leeds",) if kind == "text" else ())
            found.append(policy(Draft(problem, contract, problem.value, problem.target)))
        named = {f for f in found if f}
        if not named:
            names.append(f"{side}: default")
        elif None not in found:
            names.append(f"{side}: policy {', '.join(sorted(named))}")
        else:
            free = [c for c, f in zip(CONTRACTS, found, strict=True) if f is None]
            free_text = ", ".join(free)
            names.append(f"{side}: default for {free_text}; else policy {', '.join(sorted(named))}")
    return ". ".join(names)


def catalogue() -> str:
    """The transformation table as Markdown. docs/VERDICTS.md contains this text."""
    lines = [
        "| Transformation | Applies to | Verdict holds because | Does not hold when | Used |",
        "|---|---|---|---|---|",
    ]
    for t in TRANSFORMS.values():
        cells = (f"`{t.name}`", ", ".join(t.kinds), t.holds, t.fails, _policy(t))
        lines.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    lines += ["", "| Policy | What it accepts |", "|---|---|"]
    lines += [f"| `{name}` | {text} |" for name, text in POLICIES.items()]
    return "\n".join(lines)
