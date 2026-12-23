# Engineering journal

Decisions, rejected approaches and mistakes, in the order in which they came up. December 2026.

## Is it new?

The first survey named one close project, `bench-floor-audit`, which looks only for undeserved points.
A second search before any code was written found two that the first had missed:

- The paper *Before the Model Learns the Bug: Fuzzing RLVR Verifiers* (arXiv 2606.01066) generates
  labelled completions, among them equivalent fractions and percentages, and reports false positives and
  false negatives.
- `sieve` reports false accepts and false rejects with confidence intervals, for variants that the user
  writes down.

So "it also finds right answers marked wrong" was no longer a claim of novelty, and neither was
"generated answers with a known label". The words for composing or shrinking do not appear in the paper,
and sieve reads its variants from a manifest. We concluded that combining, shrinking and the written argument for each verdict were new.

**That conclusion was wrong.** A reviewer found four more, and all of them were public before this project
began:

- `RewardAudit` (November 2026) builds outputs with a known score in both directions, finds the answer
  format, repeats findings and cuts them to the shortest accepted output. It is broader than gradequake and
  has been run on 185 checkers.
- `VerifierFuzz` (August 2026) mutates completions, compares with a reference verifier and minimises.
- `rewardfuzz` (November 2026) has labelled completions in both directions.
- *Where the Verifier Fails* (arXiv 2609.01354) applies metamorphic tests to verifiers, with verdicts certain by
  construction, and keeps forms that depend on the contract apart. That is the argument of
  [VERDICTS.md](VERDICTS.md), published earlier.

The second search did ask GitHub for "rlvr verifier fuzz", "verifier fuzzing rl" and "reward verifier audit". All
three returned nothing, and that was taken as an answer. An empty result for a phrase says little about
what exists.

After reading their code, two things remain that we did not see: random combinations of several
transformations, and shrinking over transformations, in both directions, so that the result names the changes. Checking the
verdict again while shortening is not a difference: RewardAudit and VerifierFuzz do that too. The
benchmark says that the first adds little. The README now states this.

## The verdict comes first

The obvious risk is a tool that reports its author's taste. Three decisions follow from it.

**A completion is assembled, never interpreted.** One value is asserted. The verdict compares that value
with the target. The code raises an error if a transformation that should change the answer did not.

**Correctness and acceptance are separate.** `**42**` states 42; whether to accept it depends on the
prompt. Debatable spellings carry a policy name and are off by default. The policy can depend on the
contract: a full stop is part of a sentence and not part of `#### 42`.

**An outside check.** `benchmarks/reference.py` reads completions without importing gradequake. It agrees
on every pair of transformations.

Two transformations moved to policy after looking at real results. math-verify accepted
`\boxed{1.0e0}` for the target 0. That looked like a false accept, until we noticed that in LaTeX `1.0e0`
can be a product with Euler's number, which is 0. `scientific` is now policy on both sides. The
thousands separator is policy on both sides because `1,250` is 1.25 in many countries.

## Shrinking parts, not characters

Delta debugging on the text was rejected: cutting `15` to `1` changes the answer, and the verdict of the
rest would have to be guessed. Shrinking here removes a transformation or picks a simpler target and
builds the completion again. The verdict is derived again each time. The price is that the noise
sentences are never shortened.

## Which formats to test

The first version tested all built-in formats and reported that a `####` scorer rejects `\boxed{42}`. That
is noise. Now plain answers are tried first and unreadable formats are skipped and listed. That hides a
scorer that ought to read a format and does not, so a format *and* a kind named by the user are
always tested. At first naming the format was enough, and the GSM8K scorer, which is for whole numbers,
was blamed for rejecting the option `B`.

## The benchmark changed the search

The first search tried every single transformation and then combinations. On mechanical mutants of the
reference scorer it did worse than drawing combinations at random: with 1,000 calls over 25 pairs of format
and kind, the budget was gone before the first combination. Random combinations found 17 mutants that
gradequake missed in every run.

A combination tests several changes with one call, and shrinking then says which one mattered. So the
search now alternates between combinations, single transformations and plain answers. Because this change
was made after looking at the mutants, a second correct scorer (`benchmarks/second.py`) was written
afterwards, and its mutants serve as a check on defects the search was not tuned on. The numbers are in
[BENCHMARK.md](BENCHMARK.md).

**That gain did not last.** Two transformations were added after a review. On the mutants of `reference.py`, the
number found with every seed fell from 148 to 133, while random combinations rose from 134 to 149. The 15 lost
mutants are all in the lines that read a thousands separator. Single transformations are tried in a fixed order,
`thousands-separator` is near the end of it, and with 1,000 calls over 25 pairs of format and kind the search
no longer gets there every time. So one transformation accounted for the whole lead. The search was not changed in
response: it would have been tuned on these mutants a second time. A different starting point for each pair is the
obvious next step and is listed in the roadmap.

The same benchmark had two faults of its own. Two planted scorers, for unit words and number words, were
correct under the default rules and are gone. And the first count of mutants included changes to
docstrings, which nothing can detect.

## Mistakes worth remembering

- **"Nobody has reported it."** A first draft said that no report existed about bold fractions in
  math-verify, after a keyword search with the GitHub client. Reading the full list of issues and pull
  requests turned up pull request #103 with the same cause. The document now links it.

- **A planted defect that was none.** "Period stripped before space" was missed by all methods. The
  scorer was right: Python reads `7.` as 7. The plant was corrected to compare text.
- **A baseline that never ended.** The random baseline drew from a finite set of cases, all of them known
  after a while. Known cases cost no scorer call, so the budget was never used up.
- **An order of slots.** The Windows line ending was applied before the final newline, so
  `ANSWER: 7\r\n` was only generated together with other text. The minimal cause was reported with an
  extra part. The real scorer `answer("line")` of inspect-ai brought it to light.
- **False rejects out of sight.** The text report shows ten findings. They were sorted by type, so with
  many false accepts no false reject was shown. They are sorted by size of the cause now.
- **Arabic digits.** `\d` matches digits of other scripts, so a target in Arabic digits was read as a number.
  Targets must use ASCII digits now.
- **A second reply line.** A command that printed two lines per case shifted all later replies by one.
  The first fix looked for a waiting line before each question. With a delay of 3 ms the extra line
  still arrived too late and caused false accepts. Now the run ends by closing the input and reading the rest,
  and any extra line voids the whole run.

- **Passing without testing.** With a small budget, finding the format used up all calls. The report said that
  nothing was found, with exit code 0, after no test at all. This is a usage error now.
- **Blaming the format for a crash.** A scorer with a missing import was reported as reading no known
  format. The first error is shown now.
- **Half a hedge.** `7 or 15` was generated and `15 or 7` was not, so a last-number scorer passed
  `--policy hedge`. Both orders are generated now.
- **Trusting return values.** A score of `10**400`, or an object whose `value` raises, crashed the run.
- **Excluding too much.** With nearly every transformation excluded, the search crashed because nothing was
  left to combine. It tests single changes now.

## Not done on purpose

- No LLM judge as a scorer or as a referee. A verdict that needs a model is not known by construction.
- No confidence intervals. The cases are not a sample of real completions, so a rate says nothing about
  a real log.
- No timeout for Python callables. Stopping a thread safely is not possible in Python. `--exec` has one.
- No configuration file and no list of accepted findings. `--exclude` is enough for now.

## Evidence

Output of the checks on 23 December 2026, after the last change to the code. Python 3.11:

```text
210 passed in 60.60s (0:01:00)

Name                           Stmts   Miss Branch BrPart  Cover
----------------------------------------------------------------
src/gradequake/__init__.py         6      0      0      0   100%
src/gradequake/__main__.py         2      2      0      0     0%
src/gradequake/cli.py            101      7     24      2    93%
src/gradequake/engine.py         260      0    106      1    99%
src/gradequake/model.py          118      0     48      0   100%
src/gradequake/report.py          79      3     30      2    95%
src/gradequake/scorers.py        157      4     44      1    98%
src/gradequake/transforms.py     251      2     80      2    99%
----------------------------------------------------------------
TOTAL                            974     18    332      8    98%

$ ruff check .
All checks passed!
$ mypy
Success: no issues found in 21 source files
$ gitleaks git --redact .
no leaks found
```

Python 3.14: `210 passed in 21.04s`

The first dependency check failed, on a development tool:

```text
Found 2 known vulnerabilities in 1 package
Name   Version ID              Fix Versions
pytest 8.4.2   PYSEC-2026-1845 9.0.3
```

pytest was raised to 9.2.0, and the other tools to their current versions. After that:
`No known vulnerabilities found`.

End of the benchmark output at commit `b8101af`, to be measured again before a release. The tables before it are in [BENCHMARK.md](BENCHMARK.md):

```text
Mechanical mutants of second.py

| Method | Found with every seed | Found with some seeds | Median calls to first |
|---|---|---|---|
| random values | 46 of 75 | 2 | 1.0 |
| single transformations | 49 of 75 | 0 | 1 |
| random combinations | 49 of 75 | 1 | 1 |
| gradequake | 49 of 75 | 0 | 2 |

Missed by gradequake: 26. With 20 times the budget: 0 found

Correct scorers: 0 findings in 100 runs of 5
Time: 264 s
```
