# Benchmark

**Question:** how many scorer defects does gradequake find, how many scorer calls does it need, and does
combining transformations help?

```sh
uv run python benchmarks/run.py --seeds 5 --json benchmarks/results.json
```

The numbers below are from 24 December 2026, on an Apple M5 with 16 GB of memory, macOS 27.0.1 and Python
3.11.4, with seeds 0 to 4 and at most 1,000 scorer calls per run. That is half of the default budget. The counts
do not depend on the speed of the machine. To keep each job short, the mutants were run in slices with the functions
of `run.py`, and the slices were joined in `benchmarks/results.json`. The command above was not run in one go.

| Part | Commit |
|---|---|
| Planted defects, both sets of mutants, and the missed mutants again with 20,000 calls | `d1d42de` |
| Correct scorers (false alarms) | `ddf0dd2`, with the same `src/` as `d1d42de` |

## Methods compared

| Method | What it does |
|---|---|
| random values | The baseline: a random answer in the right format. Half of the numeric answers are the target. The verdict is known because the answer is compared with the target |
| single transformations | Plain answers and each transformation on its own, in random order, each on a target that it fits. Until commit `1abe87a` the order was fixed and a target that did not fit was a lost turn; this baseline then found 127 mutants of `reference.py` instead of 148 |
| random combinations | Zero to four transformations drawn at random, with no memory |
| gradequake | The same random draws, but cases with a cause already found are left out |

All methods get the same formats, answer kinds, targets and policies. A defect counts as found when the
method sees a wrong verdict. The original scorers give none, so a wrong verdict can only come from the
defect. Shrinking is not part of the comparison.

## Defects to find

**26 planted defects** (`benchmarks/planted.py`): small scorers with one mistake each. The kinds come from
issue reports, from the paper on fuzzing verifiers, and from common programming slips; each one names its
source. The author of the transformations also chose these defects, so they favour gradequake. Whether each
would be found was written down before the run.

**259 mechanical mutants** (`benchmarks/mutants.py`): nobody chose these. A program changes one syntax node
of a correct scorer: it reverses a comparison, changes a number by one, drops a string method call or
deletes one character of a string. Some mutants behave exactly like the original and cannot be found.

- 178 mutants of `reference.py`, run with all formats and policies. Search orders were tried and
  chosen on these, so they are not an independent test.
- 81 mutants of `second.py`, a different scorer written after that change, with the `boxed` format and no
  policies. These are the held-out set. They were
  measured more than once; see [below](#runs-on-the-held-out-set).

## Results

"Found" means found with all five seeds. The number in brackets was found with some seeds. "Calls" is the
median number of scorer calls until the first wrong verdict, over the defects that the method found with
all seeds; the methods find different sets, so compare calls with care.

| Method | Planted (26) | Calls | Mutants of `reference.py` (178) | Calls | Held-out mutants (81) | Calls |
|---|---|---|---|---|---|---|
| random values | 9 (+1) | 27 | 80 (+3) | 1 | 51 (+2) | 1 |
| single transformations | 21 | 10 | 148 (+2) | 7 | 54 | 2 |
| random combinations | 23 | 10 | 149 (+1) | 10 | 54 (+1) | 1 |
| gradequake | 23 | 10 | 149 (+1) | 10 | 54 (+1) | 1 |

**False alarms:** none in 100 runs on 5 correct scorers (20 seeds each, 2,000 calls).

## The search does not beat random

Until the first failure, gradequake and random combinations are the same method, so their rows are equal by
construction, for every mutant and seed. **The row of gradequake is not independent evidence.** This was not the plan. Two other searches were compared with random combinations:

| Search | Mutants of `reference.py` | Calls | Held-out mutants | Calls |
|---|---|---|---|---|
| random combinations | 149 (+1) | 10 | 54 (+1) | 1 |
| combinations, singles and plain answers in turn (commit `1abe87a`) | 133 (+17) of 177 | 6 | 49 of 75 | 2 |
| every change once before any repeats, target chosen to fit (commit `e9cfa7a`) | 149 (+1) | 6 | 54 | 2 |

- The first lost 15 mutants in the lines that read a thousands separator. That change needs a target of at
  least 1,000, came late in a fixed order, and was often not reached.
- The second repaired this and needed fewer calls on the first set. It found no more, and on the held-out set
  it found one mutant fewer and needed more calls. That does not justify the extra code, so it was removed.
- Plain random draws do well for a simple reason. Each answer format gets one turn per round. A repeated case
  is free, so a format with few different cases leaves its share of the budget to the others.

The 177 and 75 in the second row are an older count. Mutants with the same description had overwritten each
other in the table; each one now has its own name, and identical programs are counted once.

With 500 calls instead of 1,000, a prototype of the second search was slightly ahead: 149 (+1) mutants of
`reference.py` against 146 (+4) for random combinations, with seeds 100 to 102. **This is not confirmed:** it was
measured only on the mutants used for tuning, and never on the held-out set.

### Runs on the held-out set

The held-out set was run more than once, so it is not unseen:

| Search | Code | gradequake found |
|---|---|---|
| Combinations, singles and plain answers in turn | `b8101af`, and again at `1abe87a` | 49 of 75, both times |
| Every change once before any repeats | `e9cfa7a` | 54 of 81 |
| Random draws that skip cases already tried | never committed | 54 (+1) of 81 |
| Random draws, the current default | `ddf0dd2`, and again at `d1d42de` | 54 (+1) of 81, both times |

No search was tuned on these numbers. They counted in one decision, and its rule was fixed before the run: a
search that does not beat random is removed. The variant that skips cases was dropped because of its result on the
mutants of `reference.py`, 134 (+16).

## What this shows, and what not

- Knowing the ways in which answers are written matters most: 9 planted defects with random values, 21 with
  single transformations.
- Combinations add little: 2 planted defects of 26, 1 mutant of 178 and none of 81 with every seed. The two are
  "period stripped before space" and "keeps carriage return", which show only when two changes meet. The results
  on real scorers contain several such cases (see [REAL_SCORERS.md](REAL_SCORERS.md)).
- What gradequake has beyond random draws is shrinking to a minimal cause and leaving out known causes. This
  benchmark stops at the first failure and measures neither.

## What gradequake misses

Of the planted defects:

- **Tolerance of 1%.** Wrong values are more than 5% away from the target on purpose, because a smaller
  tolerance can be a decision of the benchmark.
- **Comparison as floating point.** Whole numbers above 2^53 can collide. No target is that large, unless
  you supply one, and the wrong values are not that close.
- **Only 2,000 characters are read.** The completions are short.

The prediction was wrong once: the scorer with a tolerance of 10% was expected to be missed. It is found,
because 7.5 is more than 5% away from 7.

Of the mutants, 28 and 26 were missed with every seed, and a budget of 20,000 calls found none of them. So
they are out of reach, not unlucky. Reading them shows three groups:

- Mutants without any effect. In a regular expression `\}` and `}` mean the same, and Python reads `+42`
  without help.
- Code that the run does not require. In `second.py`, most survivors are in the reading of `\frac{3}{4}`,
  which matters for right answers only with the policy `equivalence`, and that was off.
- Real gaps. The limit of three words for a text answer in `reference.py` can be changed to two or four
  unnoticed, because no built-in text target has three words.
