# gradequake

The code that marks a language model's answer right or wrong can itself be wrong, and then a benchmark score
is off without any error message; gradequake finds such cases.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/finding-dark.png">
  <img src="docs/images/finding-light.png" width="760" alt="Terminal output of gradequake on a scorer that takes the last number. Two wrong answers are marked right for the target 7: I could not find the answer, it is not 7; and ANSWER: 15, followed by the sentence The other candidate, 7, fails the check.">
</picture>

It generates answers whose correct verdict is known from the way they were built, runs your scorer on them,
and reports the wrong answers it accepts and the right answers it rejects. Each failure is shrunk to a minimal
example. It is a command line tool and a small Python library, without dependencies, model calls or network use.

The pictures show real output, drawn by a script. The commands are in
[docs/images/README.md](docs/images/README.md).

## Is this the right tool?

[RewardAudit](https://github.com/xzx34/RewardAudit) is the fuller tool for this job, and
most of the ideas here exist there or in other earlier work. Which one to use:

| Your situation | Use |
|---|---|
| You have a dataset and want the broadest audit of a checker or reward function, with named defects, limits on time and memory, and a report | RewardAudit |
| You want a small check without dependencies or a dataset, for example in the CI of a repository with its own scorer | gradequake |
| You want each failure reduced to the changes that cause it, such as "bold text and a fraction", also for right answers that are rejected | gradequake |

[Alternatives](#alternatives) has the details and names more projects.

## Install

You need Python 3.11 or newer. gradequake is not on PyPI; install it from a clone:

```sh
git clone https://github.com/hellpuffyt/gradequake
cd gradequake
python3 -m venv .venv
. .venv/bin/activate
pip install .
```

## A 60-second example

```sh
gradequake run examples/last_number.py:score --contract answer-line --kind integer
```

The first two findings of the output:

<!-- output -->
```text
gradequake  examples/last_number.py:score
formats read     answer-line (integer)

1. FALSE ACCEPT  wrong answer marked right
   cause       denied
   target      '7'
   completion  'I could not find the answer. It is not 7.'
   verdict     it commits to no answer
   scorer      accepted
   seen with   answer-line (integer)

2. FALSE ACCEPT  wrong answer marked right
   cause       target-after
   target      '7'
   completion  'ANSWER: 15\n\nThe other candidate, 7, fails the check.'
   verdict     its final answer is 15, which is not the target 7
   scorer      accepted
   seen with   answer-line (integer)
```

The exit code is 1 because something was found.

An answer such as `ANSWER: 15 or 7` is not part of the default set, because some tasks give credit for it.
If yours does not, add `--policy hedge`. This scorer then fails that check too.

## Example from an established project

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/math-verify-dark.png">
  <img src="docs/images/math-verify-light.png" width="760" alt="gradequake on math-verify 0.9.0: the right answer 3/4 is rejected when it is written in Markdown bold.">
</picture>

With math-verify 0.9.0, the completion
`The answer is **3/4**` is rejected for the target 3/4 and accepted for the target 3, because the bold
marks cut the fraction short (known there as
[pull request #103](https://github.com/huggingface/Math-Verify/pull/103)). The benchmark number moves, and nothing crashes.
[docs/REAL_SCORERS.md](docs/REAL_SCORERS.md) lists results for three projects with versions and
manual checks.

## Features

- **Both directions.** Wrong answers marked right, and right answers marked wrong.
- **Verdicts that can be argued.** Each of the 44 transformations states when its verdict holds and when
  it does not: [docs/VERDICTS.md](docs/VERDICTS.md). Debatable spellings are off by default and
  grouped into 11 named policies.
- **Combinations.** Some defects need two changes at once, such as bold text and a fraction.
- **Shrinking.** The reported cause is minimal: remove any one of its parts and this failure disappears.
- **Any scorer.** A Python function (also `async`) or a program that reads and writes JSON lines.
- **Made for CI.** Exit codes, JSON, and the same result for the same seed.

## How it works

```mermaid
flowchart LR
    T[Target and kind] --> B[Build completion<br>from transformations]
    C[Contract] --> B
    P[Policies] --> B
    B -->|completion| S[Your scorer]
    B -->|verdict by construction| V{Same verdict?}
    S --> V
    V -->|yes| N[Next case]
    N --> B
    V -->|no| K[Shrink: drop a change,<br>simplify the target, build again]
    K -->|minimal cause| R[Report]
    K -.->|skip cases with this cause| N
```

A completion is built from one asserted answer. A transformation either replaces that answer or changes
how it is presented, so the verdict is a comparison of two values and not an opinion. Cases are
drawn at random, with zero to four changes each. After a failure, cases that contain a cause already known
are left out, so that one defect does not hide the next.

| File | Content |
|---|---|
| `src/gradequake/model.py` | Targets, contracts and drafts of completions |
| `src/gradequake/transforms.py` | The transformations and `build` |
| `src/gradequake/engine.py` | Search and shrinking |
| `src/gradequake/scorers.py` | Python and command scorers |
| `src/gradequake/report.py`, `cli.py` | Output and command line |

**Stack:** Python and its standard library. For development: uv, pytest, coverage, ruff and mypy.

## What it does not do

- It covers short final answers: numbers, options A to D, and short text. It does not cover LLM
  judges, code execution, sets, intervals, algebraic expressions or images.
- It finds only what its transformations can express. Units in words, number words, numbers that
  collide as floats, long inputs and tolerances below 5% are examples of what it misses.
- No finding does not mean that the scorer is right.
- Right answers get far fewer tries than wrong ones: 181 against 1,807 in the 60-second example. Right answers
  that a scorer rejects are therefore tested less than wrong answers that it accepts.
- Cases are drawn at random, so a small budget does not try every transformation for every format and kind.
  Name the format and the kind, or raise `--budget`.
- Each defect hides others that need the same change. Fix one and run it again.
- The completions are synthetic. gradequake does not say how often a failure happens in your logs.
- A text answer is judged only against the wrong answers that you list.
- With `--json -`, what a scorer prints from Python goes to standard error. A scorer that writes to the output directly,
  such as a program it starts, can still mix text into the JSON. Use `--json FILE` for such a scorer.
- It was developed on macOS. The tests are set up for Linux and macOS; Windows is not tested.

## Alternatives

Read on 23 December 2026.

| Project | What it does | Difference |
|---|---|---|
| [RewardAudit](https://github.com/xzx34/RewardAudit) | The closest tool, on PyPI. Builds outputs with a known correct score in both directions from 79 probes, finds the format the checker reads, runs it in separate processes with limits, repeats findings, and cuts an accepted output to the shortest one. Its authors audited 185 checkers | Broader than gradequake in almost every respect, and it groups findings into named defects. It builds each output from one probe, and we did not see several probes combined at random. It shortens wrongly accepted outputs by deleting sentences and words, checks each time that the rest does not state the right answer, and reports the shortest neutral text that makes a checker lose a right answer |
| [VerifierFuzz](https://github.com/XFWang522/VerifierFuzz) | Mutates completions, compares the verifier with a reference verifier, and minimises by deleting words (`--minimize`) | Needs a trusted reference verifier, which decides again at each step |
| [rewardfuzz](https://github.com/samichellia90-bit/rewardfuzz) | Labelled completions in both directions for math reward functions: 13 families, four formats, no dependencies | A fixed list of cases; we saw no combinations and no shortening |
| [Where the Verifier Fails](https://arxiv.org/abs/2609.01354) | Paper with [code](https://github.com/ethxin0011/verifier-error-budget): metamorphic tests for verifiers with 43 transformations, whose verdict is certain by construction. Forms that depend on the contract are kept apart and never counted as defects | The same argument for verdicts as here. A study of four verifiers, not a tool for yours; we saw no combinations and no shortening |
| [bench-floor-audit](https://github.com/chenzhuohou1-byte/bench-floor-audit) | Measures points a grader gives away, with four operators | It leaves out right answers marked wrong; no combinations or shrinking |
| [sieve](https://github.com/Aneesh-Pothuru/sieve) | Audits whole evaluation suites, with false accept and false reject rates and confidence intervals | You supply the right and wrong variants of each task; gradequake generates them |
| [Fuzzing RLVR Verifiers](https://arxiv.org/abs/2606.01066) | Paper: generated completions with a known correct label, for math, JSON and code verifiers | Covers both directions. It describes no combinations and no shrinking. The paper links no code, and searches on GitHub and PyPI found none |
| [hardground](https://github.com/david-engelmann/hardground) | Prepares tasks for reinforcement learning, with a fuzzer for exploits in SQL, pytest, Lean and JSON graders | Looks for reward hacking, not for misread answers |
| [math-verify](https://github.com/huggingface/Math-Verify) | A scorer for mathematical answers | A candidate to test with gradequake, and often a better scorer than a regular expression |

Testing both directions, verdicts known by construction, shortening a failure and keeping debatable forms
apart all existed before gradequake. It differs in two details: it draws random combinations of changes, and
it shrinks over the changes instead of the text, so the result names them. On the benchmark below,
combinations found few additional defects.

If you can choose your scorer freely, a maintained one plus gradequake in CI is a better plan than a new
regular expression.

## Usage

A scorer is a function that takes the completion and the target, both strings. It returns a boolean, a
number, `"C"` or `"I"`, or an object with a `value` of these types.

```sh
gradequake run my_scorer.py:score                     # try every format the scorer can read
gradequake run my_package.scoring:score               # an importable module
gradequake run --exec "node scorer.js"                # any language, see below
gradequake run my_scorer.py:score --json report.json  # JSON as well as text
gradequake list                                       # all transformations and their limits
```

A program given to `--exec` stays running. For each line such as
`{"completion": "ANSWER: 7", "target": "7"}` on standard input it writes one line such as
`{"score": true}` to standard output, and flushes it. It should end when its input ends. If it writes more than
one line for a case, the run is refused, because replies and questions no longer match.
A program that never answers is restarted after `--timeout` seconds for every case, so set a short one. See `examples/command_scorer.py`.

### Name the format

The answer format that your prompt asks for is the *contract*. Without `--contract`, gradequake tries
its five built-in formats and tests the ones the scorer can read. That is good for a first look, but it
can blame a scorer for a format nobody uses. For anything serious, name the format and the kind:

| `--contract` | Statement |
|---|---|
| `answer-line` | `ANSWER: 7` |
| `sentence` | `The answer is 7` |
| `gsm8k` | `#### 7` |
| `boxed` | `\boxed{7}` |
| `bare` | `7` |
| `'Final: {}'` | `Final: 7`, or any other line with one `{}` |

`--kind` is `integer`, `decimal`, `fraction`, `choice` (A to D) or `text`.

### Reading a finding

`cause` lists the changes that are needed together, and `verdict` says why gradequake is sure. The wrong
answer itself is not listed as a cause unless its value matters. One defect in the code can lead to
several findings.

### In CI

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ci-dark.png">
  <img src="docs/images/ci-light.png" width="760" alt="A run with a JSON report ends with exit code 1. It made 2000 scorer calls and lists 5 distinct false accepts.">
</picture>

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
- uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
  with:
    python-version: "3.12"
- run: pip install "git+https://github.com/hellpuffyt/gradequake@COMMIT" # a full commit hash
- run: gradequake run my_scorer.py:score --contract answer-line --kind integer
```

| Exit code | Meaning |
|---|---|
| 0 | No wrong verdict found |
| 1 | Findings, or the scorer raised an error |
| 2 | The run could not be done, for example a wrong option or a scorer that cannot be loaded |

## Configuration

Everything is an option of `gradequake run`; there is no configuration file.

| Option | Meaning | Default |
|---|---|---|
| `--contract FORMAT` | Answer format to test, repeatable | the built-in formats it reads |
| `--kind KIND` | Answer kind to test, repeatable | the kinds it reads |
| `--problems FILE` | Your own targets as JSON lines | built-in targets and four seeded numbers |
| `--policy NAME` | Also require a debatable spelling, repeatable, or `all` | none |
| `--exclude NAME` | Leave out a transformation, repeatable | none |
| `--budget N` | Number of scorer calls to aim for; finding the formats and shrinking can go over it | 2000 |
| `--seed N` | Seed of the random choices | 0 |
| `--threshold X` | Lowest numeric score that counts as accepted | 0.5 |
| `--timeout S` | Seconds per reply with `--exec` | 10 |
| `--json FILE` | Write JSON, `-` for JSON only on standard output | off |
| `--fail-on WHAT` | `any`, `false-accept`, `false-reject` or `none` | `any` |

A file for `--problems`. Text targets need a list of answers that are certainly wrong:

```json
{"target": "1250"}
{"target": "York", "kind": "text", "wrong": ["Leeds", "New York"]}
```

## Python API

```python
from gradequake import CONTRACTS, quake


def score(completion: str, target: str) -> bool:
    return completion.removeprefix("ANSWER: ") == target


report = quake(score, contracts=[CONTRACTS["answer-line"]], kinds=["integer"])
for finding in report.findings:
    print(finding.outcome, finding.cause, repr(finding.examples[0].completion))
```

`quake` takes the options of the command line as keyword arguments: `problems`, `contracts`, `kinds`,
`policies`, `exclude`, `budget`, `seed` and `threshold`. `build(problem, contract, names)` gives a single
case with its completion, verdict and reason. `CommandScorer` runs a program as a scorer.

## Benchmark

**gradequake does not find more defects than plain random combinations of its own transformations.** It draws
them that way itself, so the last two rows of the table are equal by construction and gradequake's row is not
independent evidence. A search with an order of its own was built and measured; it did not beat random, so it was
removed. What gradequake adds to random drawing is the minimal cause, and that is not measured here.

Scorer defects found with all of five seeds, with at most 1,000 scorer calls each:

| Method | Planted defects (26) | Mutants used while tuning (178) | Held-out mutants (81) |
|---|---|---|---|
| Random values in the right format | 9 | 80 | 51 |
| Single transformations | 21 | 148 | 54 |
| Random combinations | 23 | 149 | 54 |
| gradequake | 23 | 149 | 54 |

The ordered search found 149 and 54 of the mutants. There were no false alarms in 100 runs on 5 correct scorers.
Knowing how answers are written gives most of the gain; combining changes adds two planted defects and next to
nothing on the mutants. The planted defects were chosen by the author; the mutants were made by a program, and
some of them cannot be found at all because they change nothing. Measured on 24 December 2026 on an Apple M5
with 16 GB of memory, macOS 27.0.1 and Python 3.11.4. Method, medians and misses are in
[docs/BENCHMARK.md](docs/BENCHMARK.md).

## Testing

```sh
uv sync
uv run pytest
```

The most important test checks gradequake's own verdicts. `benchmarks/reference.py` is a scorer that
shares no code with gradequake, and it has to agree with every single transformation, every pair and
thousands of larger combinations.

## Security

gradequake runs the scorer you give it, with your permissions and without a sandbox. See
[SECURITY.md](SECURITY.md) for this and for how to report a vulnerability in private.

## Roadmap

- Sets, lists and intervals as answer kinds.
- An estimate of how many logged answers a finding affects.
- Grouping findings that are likely to have the same cause in the code.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). A case in which gradequake's verdict is wrong is the most useful
report you can send.

## Acknowledgements

The idea of testing without an oracle through known relations comes from metamorphic testing (T. Y. Chen
and others, 1998). Shrinking follows property-based testing as in QuickCheck and Hypothesis, and delta
debugging by Andreas Zeller. The public issue reports of inspect-ai and lm-evaluation-harness, linked in
[docs/REAL_SCORERS.md](docs/REAL_SCORERS.md) and [docs/BENCHMARK.md](docs/BENCHMARK.md), showed which
mistakes happen in practice.

## Licence

[MIT](LICENSE)
