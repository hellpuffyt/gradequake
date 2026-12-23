"""Search for wrong verdicts and shrink each one to a minimal cause."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from random import Random
from typing import TypeVar

from .model import CONTRACTS, KINDS, Case, Contract, Problem, UsageError
from .scorers import Scorer, ScorerError, call
from .transforms import DEFAULT_WRONG, POLICIES, TRANSFORMS, build

T = TypeVar("T")

FALSE_ACCEPT = "false-accept"
FALSE_REJECT = "false-reject"
ERROR = "error"

BUILTIN: tuple[Problem, ...] = (
    *(Problem.parse(t) for t in ("7", "42", "-5", "0", "1250")),
    *(Problem.parse(t) for t in ("0.5", "-2.25", "3/4", "-5/8")),
    *(Problem.parse(t) for t in "BADC"),
    Problem.parse("Paris", "text", ("Lyon", "Marseille")),
    Problem.parse("York", "text", ("Leeds", "New York")),
    Problem.parse("Niger", "text", ("Chad", "Nigeria")),
)


@dataclass(frozen=True)
class Example:
    """One minimal failing completion."""

    contract: str
    kind: str
    target: str
    completion: str
    reason: str
    detail: str
    flaky: bool


@dataclass
class Finding:
    """A minimal cause of a wrong verdict, with one example per contract and answer kind."""

    outcome: str
    cause: tuple[str, ...]
    policies: tuple[str, ...]
    examples: list[Example] = field(default_factory=list)


@dataclass
class Tally:
    cases: int = 0
    failures: int = 0


@dataclass
class Report:
    seed: int
    calls: int = 0
    first_failure: int | None = None  # scorer calls made when the first failure appeared
    right: Tally = field(default_factory=Tally)
    wrong: Tally = field(default_factory=Tally)
    errors: int = 0
    findings: list[Finding] = field(default_factory=list)
    supported: list[tuple[str, str]] = field(default_factory=list)
    unsupported: list[tuple[str, str]] = field(default_factory=list)
    transformations: dict[str, Tally] = field(default_factory=dict)

    def count(self, outcome: str) -> int:
        return sum(f.outcome == outcome for f in self.findings)


def random_problems(rng: Random) -> list[Problem]:
    """A few seeded numeric targets, so that a scorer is not only tried on fixed values."""
    whole = [str(int(10**digits * (1 + 9 * rng.random()))) for digits in (1, 2, 4)]
    tenths = int(100 + 900 * rng.random())
    return [Problem.parse(t) for t in (*whole, f"{tenths // 10}.{tenths % 10}")]


class Deck:
    """Names to draw from without repeating one while others are left."""

    def __init__(self, names: Iterable[str]) -> None:
        self.names = tuple(names)
        self.left: list[str] = []


class Quake:
    """One run against one scorer."""

    def __init__(
        self,
        scorer: Scorer,
        *,
        problems: Sequence[Problem] | None = None,
        contracts: Sequence[Contract] | None = None,
        kinds: Iterable[str] = (),
        policies: Iterable[str] = (),
        exclude: Iterable[str] = (),
        budget: int = 2000,
        seed: int = 0,
        threshold: float = 0.5,
    ) -> None:
        self.scorer = scorer
        self.rng = Random(seed)
        self.problems = list(problems or (*BUILTIN, *random_problems(self.rng)))
        self.contracts = contracts
        self.kinds = frozenset(kinds)
        for name in self.kinds - set(KINDS):
            raise UsageError(f"unknown kind {name!r}; use {', '.join(KINDS)}")
        if self.kinds:
            self.problems = [p for p in self.problems if p.kind in self.kinds]
            for name in self.kinds - {p.kind for p in self.problems}:
                raise UsageError(f"no problem of kind {name!r}")
        # Pairs that the caller spelled out are tested even if the scorer cannot read them.
        self.required = bool(contracts) and bool(kinds or problems)
        self.policies = frozenset(policies)
        self.exclude = frozenset(exclude)
        self.budget = budget
        self.threshold = threshold
        self.report = Report(seed)
        self._built: dict[tuple[object, ...], Case | None] = {}
        self._seen: dict[tuple[str, str], tuple[str, str]] = {}
        self._found: dict[tuple[str, tuple[str, ...]], Finding] = {}
        self._causes: dict[tuple[str, str], list[tuple[str, frozenset[str]]]] = {}
        for name in self.policies - POLICIES.keys():
            raise UsageError(f"unknown policy {name!r}; use {', '.join(POLICIES)} or all")
        for name in self.exclude - TRANSFORMS.keys():
            raise UsageError(f"unknown transformation {name!r}")
        if DEFAULT_WRONG in self.exclude:
            raise UsageError(f"{DEFAULT_WRONG} is the plain wrong answer and cannot be excluded")
        if budget < 1:
            raise UsageError("the budget must be at least 1")

    def run(self) -> Report:
        groups = self._calibrate()
        if not groups:
            errors = [detail for verdict, detail in self._seen.values() if verdict == ERROR]
            if errors and len(errors) == len(self._seen):
                raise UsageError(f"the scorer failed on every plain right answer: {errors[0]}")
            hint = f" The scorer also raised errors, first: {errors[0]}" if errors else ""
            raise UsageError(
                "the scorer accepted no plain right answer in the answer formats tried: "
                f"{', '.join(c.name for c in self.contracts or CONTRACTS.values())}. "
                f"Name the format it expects, for example --contract 'Final: {{}}'.{hint}"
            )
        searches = [self._search(contract, problems) for contract, problems in groups]
        while searches and self.report.calls < self.budget:
            for search in list(searches):
                case = next(search, None)
                if case is None:
                    searches.remove(search)
                elif self.report.calls < self.budget:
                    self._try(case)
        tried_both = self.report.right.cases and self.report.wrong.cases
        if searches and not self._found and not tried_both:
            raise UsageError(
                f"the budget of {self.budget} scorer calls ended before right and wrong answers "
                f"were tested; {self.report.calls} calls went into finding the formats the scorer "
                "reads. Raise --budget, or name the format and the kind"
            )
        self.report.findings = sorted(
            self._found.values(),
            key=lambda f: (f.outcome != ERROR, len(f.cause), f.outcome, f.cause),
        )
        return self.report

    # --- which contracts the scorer reads ----------------------------------------

    def _calibrate(self) -> list[tuple[Contract, list[Problem]]]:
        """Keep the contract and answer kind pairs for which plain right answers are accepted.

        A scorer that wants ``#### 42`` is not wrong to ignore ``\\boxed{42}``, and one for
        numbers is not wrong to ignore options.
        """
        kinds: dict[str, list[Problem]] = {}
        for problem in self.problems:
            kinds.setdefault(problem.kind, []).append(problem)
        groups = []
        for contract in self.contracts or CONTRACTS.values():
            for kind, problems in kinds.items():
                if self.required or self._reads(contract, problems):
                    self.report.supported.append((contract.name, kind))
                    groups.append((contract, problems))
                else:
                    self.report.unsupported.append((contract.name, kind))
        return groups

    def _reads(self, contract: Contract, problems: list[Problem]) -> bool:
        plain = [self._require(problem, contract) for problem in problems]
        return 2 * sum(self._outcome(case)[0] == "ok" for case in plain) >= len(plain)

    @staticmethod
    def _require(problem: Problem, contract: Contract) -> Case:
        case = build(problem, contract, ())
        assert case is not None
        return case

    # --- choosing cases ------------------------------------------------------------

    def _allowed(self, problem: Problem, contract: Contract, names: Iterable[str]) -> Case | None:
        chosen = frozenset(names)
        key = (problem, contract, chosen)
        if key not in self._built:  # the search asks for the same small sets again and again
            case = None if self.exclude & chosen else build(problem, contract, chosen)
            allowed = case is not None and self.policies.issuperset(case.policies)
            self._built[key] = case if allowed else None
        return self._built[key]

    def _search(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        """Alternate between combinations, which test several changes with one call, and
        single transformations and plain answers, which make sure that nothing is left out."""
        streams = [
            self._combinations(contract, problems),
            self._singles(contract, problems),
            self._plain(contract, problems),
        ]
        while streams:
            for stream in list(streams):
                case = next(stream, None)
                if case is None:
                    streams.remove(stream)
                else:
                    yield case

    def _plain(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        for problem in problems:
            yield self._require(problem, contract)

    def _singles(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        """Every transformation on its own: once on some target, then on the next target."""
        singles: list[tuple[str, ...]] = [(DEFAULT_WRONG,)]
        for name, transform in TRANSFORMS.items():
            if transform.slot == "value":
                singles.append((name,))
            else:
                singles += [(name,), (DEFAULT_WRONG, name)]
        singles = self._shuffled(singles)
        for shift in range(len(problems)):
            for position, names in enumerate(singles):
                start = (position + shift) % len(problems)
                for problem in (*problems[start:], *problems[:start]):
                    case = self._allowed(problem, contract, names)
                    if case and not self._known(case):
                        if not self._explained(case):
                            yield case
                        break

    def _combinations(self, contract: Contract, problems: list[Problem]) -> Iterator[Case]:
        """Random combinations that contain no cause found so far."""
        names = [n for n in TRANSFORMS if self._usable(n, contract, problems)]
        values = Deck(n for n in names if TRANSFORMS[n].slot == "value")
        changes = [n for n in names if TRANSFORMS[n].slot != "value"]
        # The targets that each change fits, for a right and for a wrong answer.
        sides = []
        for value in ((), (DEFAULT_WRONG,)):
            targets = {
                n: [p for p in problems if self._allowed(p, contract, (*value, n))] for n in changes
            }
            targets = {n: fitting for n, fitting in targets.items() if fitting}
            if targets:
                sides.append((value, targets, Deck(changes)))
        misses = 0
        while sides and misses < 500:
            case = self._combination(contract, values, *self._pick(sides))
            if case is None or self._explained(case) or self._known(case):
                misses += 1
                continue
            misses = 0
            yield case

    def _usable(self, name: str, contract: Contract, problems: list[Problem]) -> bool:
        """Whether the transformation can appear here at all, so that few draws are wasted."""
        partners = ((name,), (name, DEFAULT_WRONG), (name, "trailing-newline"))
        return any(self._allowed(p, contract, names) for p in problems for names in partners)

    def _combination(
        self,
        contract: Contract,
        values: Deck,
        value: tuple[str, ...],
        targets: dict[str, list[Problem]],
        deck: Deck,
    ) -> Case | None:
        """Two or three changes to a right or a wrong answer. The first change is chosen before
        the target, because some fit few targets: 1,250 needs one of 1000 or more."""
        problem = self._pick(next(iter(targets.values())))

        def fits(*names: str) -> bool:
            case = self._allowed(problem, contract, names)
            return case is not None and not self._explained(case)

        def leads(name: str) -> bool:
            nonlocal problem
            if name in targets:
                problem = self._pick(targets[name])
            return name in targets and fits(*value, name)

        lead = self._deal(deck, leads)
        if lead is None:
            return None  # every change is a known cause by itself
        names = [lead]
        for _ in range(1 + int(2 * self.rng.random())):
            more = self._deal(deck, lambda name: name not in names and fits(*value, *names, name))
            if more:
                names.append(more)
        if value:
            value = (self._deal(values, lambda name: fits(name, *names)) or DEFAULT_WRONG,)
        return self._allowed(problem, contract, (*value, *names))

    def _deal(self, deck: Deck, fits: Callable[[str], bool]) -> str | None:
        """The next name that fits. The deck is shuffled again only when none is left."""
        for _ in range(2):
            for name in deck.left:
                if fits(name):
                    deck.left.remove(name)
                    return name
            deck.left = self._shuffled(deck.names)
        return None

    def _shuffled(self, items: Iterable[T]) -> list[T]:
        return sorted(items, key=lambda _: self.rng.random())

    def _pick(self, items: Sequence[T]) -> T:
        return items[int(self.rng.random() * len(items))]

    def _known(self, case: Case) -> bool:
        return (case.completion, case.problem.target) in self._seen

    def _explained(self, case: Case) -> bool:
        """Contains a cause that was already found here, so another failure says nothing new."""
        names = frozenset(case.names)
        side = "right" if case.correct else "wrong"
        causes = self._causes.get((case.contract.name, case.problem.kind), [])
        return any(cause_side == side and cause <= names for cause_side, cause in causes)

    # --- running and shrinking -------------------------------------------------------

    def _outcome(self, case: Case, fresh: bool = False) -> tuple[str, str]:
        key = (case.completion, case.problem.target)
        if not fresh and key in self._seen:
            accepts, detail = self._seen[key]
        else:
            self.report.calls += 1
            try:
                verdict = call(self.scorer, *key, self.threshold)
                accepts, detail = ("yes", "accepted") if verdict else ("no", "rejected")
            except ScorerError as error:
                accepts, detail = ERROR, str(error)
            self._seen[key] = accepts, detail
        if accepts == ERROR:
            return ERROR, detail
        if (accepts == "yes") == case.correct:
            return "ok", detail
        return (FALSE_REJECT if case.correct else FALSE_ACCEPT), detail

    def _try(self, case: Case) -> None:
        outcome, _ = self._outcome(case)
        tally = self.report.right if case.correct else self.report.wrong
        tallies = [tally]
        for name in case.names:
            tallies.append(self.report.transformations.setdefault(name, Tally()))
        for item in tallies:
            item.cases += 1
            item.failures += outcome != "ok"
        if outcome == "ok":
            return
        if self.report.first_failure is None:
            self.report.first_failure = self.report.calls
        self.report.errors += outcome == ERROR
        self._record(self.shrink(case, outcome), outcome)

    def shrink(self, case: Case, outcome: str) -> Case:
        """Remove transformations and simplify the target while the outcome stays the same.

        Each candidate is built again from its parts, so its verdict is known again.
        The result is 1-minimal: removing any single transformation makes it pass.
        """
        shrunk = True
        while shrunk:
            shrunk = False
            for smaller in self._smaller(case):
                if self._outcome(smaller)[0] == outcome:
                    case, shrunk = smaller, True
                    break
        return case

    def _smaller(self, case: Case) -> Iterator[Case]:
        for name in reversed(case.names):
            rest = tuple(n for n in case.names if n != name)
            if TRANSFORMS[name].slot == "value":
                if name == DEFAULT_WRONG:
                    continue
                rest = (*rest, DEFAULT_WRONG)
            smaller = self._allowed(case.problem, case.contract, rest)
            if smaller and smaller.correct == case.correct:
                yield smaller
        for problem in self.problems:  # listed simplest first
            if problem == case.problem:
                break
            if problem.kind == case.problem.kind:
                smaller = self._allowed(problem, case.contract, case.names)
                if smaller:
                    yield smaller

    def _record(self, case: Case, outcome: str) -> None:
        cause = tuple(n for n in case.names if n != DEFAULT_WRONG) or case.names
        first = self._seen[(case.completion, case.problem.target)]
        _, detail = self._outcome(case, fresh=True)
        flaky = self._seen[(case.completion, case.problem.target)][0] != first[0]
        place = (case.contract.name, case.problem.kind)
        side = "right" if case.correct else "wrong"
        explained = frozenset(cause) - {DEFAULT_WRONG}
        if explained:
            self._causes.setdefault(place, []).append((side, explained))
        finding = self._found.setdefault((outcome, cause), Finding(outcome, cause, case.policies))
        target = case.problem.target
        for e in finding.examples:
            # A failure without any transformation is about the target itself, so keep each one.
            if (e.contract, e.kind) == place and (explained or e.target == target):
                return
        finding.policies = tuple(sorted({*finding.policies, *case.policies}))
        finding.examples.append(
            Example(*place, target, case.completion, case.reason, detail, flaky)
        )


def quake(scorer: Scorer, **options: object) -> Report:
    """Test a scorer ``(completion, target) -> bool | float``. Options as for ``Quake``."""
    return Quake(scorer, **options).run()  # type: ignore[arg-type]
