"""Compare four ways of testing scorers. See docs/BENCHMARK.md.

python benchmarks/run.py [--seeds 5] [--budget 1000] [--json FILE]
"""

import argparse
import contextlib
import json
import statistics
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

from mutants import REFERENCE, SECOND, mutants
from planted import CORRECT, PLANTED, Planted

from gradequake import CONTRACTS, POLICIES, TRANSFORMS, Contract, Problem, Quake
from gradequake.engine import BUILTIN
from gradequake.model import KINDS, Case, Draft
from gradequake.transforms import DEFAULT_WRONG

Scorer = Callable[[str, str], Any]


class Undirected(Quake):
    """A random search that ends when 5,000 draws in a row brought nothing new."""

    draws = 0
    calls_then = -1

    def _stale(self) -> bool:
        if self.report.calls != self.calls_then:
            self.draws, self.calls_then = 0, self.report.calls
        self.draws += 1
        return self.draws > 5000


class RandomValues(Undirected):
    """Plain random testing: a random answer in the right format, compared with the target."""

    def _search(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        for problem in iter(lambda: self._pick(problems), None):
            if problem.kind == "choice":
                given = self._pick("ABCD")
            elif problem.kind == "text":
                given = self._pick((problem.target, *problem.wrong))
            elif self.rng.random() < 0.5:
                given = problem.target
            else:
                size = 10 ** (1 + int(4 * self.rng.random()))
                given = str(int(size * (2 * self.rng.random() - 1)))
            if problem.kind in ("choice", "text"):
                correct = given == problem.target
            else:
                correct = Problem.parse(given).value == problem.value
            text = Draft(problem, contract, problem.value, given).render()
            yield Case(problem, contract, (), text, correct, "", ())
            if self._stale():
                return

    def shrink(self, case: Case, outcome: str) -> Case:
        return case


class Singles(Quake):
    """Every transformation on its own, on every target that it fits."""

    def _search(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        singles: list[tuple[str, ...]] = [(DEFAULT_WRONG,)]
        for name, transform in TRANSFORMS.items():
            if transform.slot == "value":
                singles.append((name,))
            else:
                singles += [(name,), (DEFAULT_WRONG, name)]
        singles = sorted(singles, key=lambda _: self.rng.random())
        for shift in range(len(problems)):
            for position, names in enumerate(singles):
                start = (position + shift) % len(problems)
                for problem in (*problems[start:], *problems[:start]):
                    case = self._allowed(problem, contract, names)
                    if case and not self._known(case):
                        if not self._explained(case):
                            yield case
                        break


class RandomCombinations(Undirected):
    """Zero to four transformations drawn uniformly, with no order and no memory."""

    def _search(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        names = list(TRANSFORMS)
        while not self._stale():
            chosen = {self._pick(names) for _ in range(int(5 * self.rng.random()))}
            case = self._allowed(self._pick(problems), contract, chosen)
            if case:
                yield case


METHODS: dict[str, type[Quake]] = {
    "random values": RandomValues,
    "single transformations": Singles,
    "random combinations": RandomCombinations,
    "gradequake": Quake,
}


class FirstFailure(Exception):
    pass


def first_failure(method: type[Quake], scorer: Scorer, **options: Any) -> int | None:
    """Scorer calls until the first wrong verdict, or None within the budget."""

    class FirstOnly(method):  # type: ignore[misc, valid-type]
        def _record(self, case: Case, outcome: str) -> None:
            raise FirstFailure

    run = FirstOnly(scorer, **options)
    with contextlib.suppress(FirstFailure):
        run.run()
    failure: int | None = run.report.first_failure
    return failure


def problems_for(item: Planted) -> list[Problem]:
    texts = {p.target: p for p in BUILTIN if p.kind == "text"}
    return [texts.get(t) or Problem.parse(t) for t in item.targets]


def options_for(item: Planted) -> dict[str, Any]:
    return {
        "problems": problems_for(item),
        "contracts": [CONTRACTS[item.contract]],
        "policies": item.policies,
    }


def summary(results: dict[str, list[int | None]], seeds: int) -> dict[str, Any]:
    """Found means found with every seed; the median is over the found runs."""
    found = [name for name, calls in results.items() if None not in calls]
    sometimes = [n for n, calls in results.items() if None in calls and calls != [None] * seeds]
    calls = [c for name in found for c in results[name] if c is not None]
    return {
        "total": len(results),
        "found": len(found),
        "sometimes": sometimes,
        "median_calls": statistics.median(calls) if calls else None,
        "missed": [n for n, c in results.items() if c == [None] * seeds],
    }


def table(title: str, rows: dict[str, dict[str, Any]]) -> None:
    print(f"\n{title}\n")
    print("| Method | Found with every seed | Found with some seeds | Median calls to first |")
    print("|---|---|---|---|")
    for method, row in rows.items():
        found = f"{row['found']} of {row['total']}"
        print(f"| {method} | {found} | {len(row['sometimes'])} | {row['median_calls']} |")


PARTS = ("planted", "reference", "second", "correct")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--budget", type=int, default=1000)
    parser.add_argument("--part", choices=PARTS, help="run one part and update --json with it")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    seeds = range(args.seeds)
    started = time.perf_counter()
    parts = [args.part] if args.part else PARTS
    output: dict[str, Any] = {}
    if args.part and args.json and args.json.exists():
        output = json.loads(args.json.read_text(encoding="utf-8"))
    output |= {"seeds": args.seeds, "budget": args.budget}

    rows: dict[str, dict[str, Any]] = {}
    details: dict[str, dict[str, list[int | None]]] = {}
    if "planted" in parts:
        for method, cls in METHODS.items():
            details[method] = {
                item.name: [
                    first_failure(cls, item.score, seed=s, budget=args.budget, **options_for(item))
                    for s in seeds
                ]
                for item in PLANTED
            }
            rows[method] = summary(details[method], args.seeds)
        output["planted"], output["planted_calls"] = rows, details
        table("Planted defects", rows)
        expected = {i.name for i in PLANTED if i.expect == "missed"}
        missed = set(rows["gradequake"]["missed"])
        print(f"\ngradequake missed: {', '.join(rows['gradequake']['missed'])}")
        print(f"predicted differently: {', '.join(sorted(missed ^ expected)) or 'none'}")

    everything = {"contracts": list(CONTRACTS.values()), "kinds": KINDS, "policies": POLICIES}
    for part, source, options in (
        ("reference", REFERENCE, everything),
        ("second", SECOND, {"contracts": [CONTRACTS["boxed"]], "kinds": KINDS}),
    ):
        if part not in parts:
            continue
        rows = {}
        programs = list(mutants(source))
        common = {**options, "budget": args.budget}
        for method, cls in METHODS.items():
            calls = {
                name: [first_failure(cls, scorer, seed=s, **common) for s in seeds]
                for name, scorer in programs
            }
            rows[method] = summary(calls, args.seeds)
        output[f"mutants of {source.name}"] = rows
        table(f"Mechanical mutants of {source.name}", rows)
        survivors = {n: f for n, f in programs if n in rows["gradequake"]["missed"]}
        rare = {**options, "budget": 20 * args.budget}
        late = [n for n, f in survivors.items() if first_failure(Quake, f, seed=0, **rare)]
        output[f"mutants of {source.name}"]["found with 20 times the budget"] = late
        print(
            f"\nMissed by gradequake: {len(survivors)}. With 20 times the budget: {len(late)} found"
        )

    if "correct" in parts:
        alarms = 0
        for item in CORRECT:
            for s in range(20):
                report = Quake(item.score, seed=s, **options_for(item)).run()
                alarms += len(report.findings)
        output["false_alarms"] = {
            "scorers": len(CORRECT),
            "runs": 20 * len(CORRECT),
            "found": alarms,
        }
        print(f"\nCorrect scorers: {alarms} findings in {20 * len(CORRECT)} runs of {len(CORRECT)}")
    print(f"Time: {time.perf_counter() - started:.0f} s")
    if args.json:
        args.json.write_text(json.dumps(output, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
