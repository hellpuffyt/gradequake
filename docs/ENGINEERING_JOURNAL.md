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
and sieve reads its variants from a manifest. What remains is combining transformations, shrinking to a
minimal cause, and the written argument for each verdict. The README says exactly that.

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
  This is reported as an error now.

## Not done on purpose

- No LLM judge as a scorer or as a referee. A verdict that needs a model is not known by construction.
- No confidence intervals. The cases are not a sample of real completions, so a rate says nothing about
  a real log.
- No timeout for Python callables. Stopping a thread safely is not possible in Python. `--exec` has one.
- No configuration file and no list of accepted findings. `--exclude` is enough for now.
