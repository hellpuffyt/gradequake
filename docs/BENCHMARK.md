# Benchmark

**Question:** how many scorer defects does gradequake find, how many scorer calls does it need, and does
combining transformations help?

```sh
uv run python benchmarks/run.py --seeds 5 --json benchmarks/results.json
```

The numbers below are from 23 December 2026, on an Apple M5 with 16 GB of memory, macOS 27.0.1 and Python
3.11.4, with seeds 0 to 4 and at most 1,000 scorer calls per run. That is half of the default budget. The counts
do not depend on the speed of the machine.

**The columns for the held-out mutants are older.** They were measured at commit `b8101af`, before the
transformations `refusal-in-line` and `hedged-target-last` were added, and are being measured again.
`benchmarks/results.json` is also from that commit until all parts are complete. `--part` runs one part.

## Methods compared

| Method | What it does |
|---|---|
| random values | The baseline: a random answer in the right format. Half of the numeric answers are the target. The verdict is known because the answer is compared with the target |
| single transformations | Plain answers and each transformation on its own, on every target |
| random combinations | Zero to four transformations drawn at random, with no memory |
| gradequake | Combinations, single transformations and plain answers in turn, avoiding known causes |

All methods get the same formats, answer kinds, targets and policies. A defect counts as found when the
method sees a wrong verdict. The original scorers give none, so a wrong verdict can only come from the
defect. Shrinking is not part of the comparison.

## Defects to find

**26 planted defects** (`benchmarks/planted.py`): small scorers with one mistake each. The kinds come from
issue reports, from the paper on fuzzing verifiers, and from common programming slips; each one names its
source. The author of the transformations also chose these defects, so they favour gradequake. Whether each
would be found was written down before the run.

**252 mechanical mutants** (`benchmarks/mutants.py`): nobody chose these. A program changes one syntax node
of a correct scorer: it reverses a comparison, changes a number by one, drops a string method call or
deletes one character of a string. Some mutants behave exactly like the original and cannot be found.

- 177 mutants of `reference.py`, run with all formats and policies. The search order of gradequake was
  changed after looking at these, so they are not an independent test.
- 75 mutants of `second.py`, a different scorer written after that change, with the `boxed` format and no
  policies. These are the held-out set.

## Results

"Found" means found with all five seeds. The number in brackets was found with some seeds. "Calls" is the
median number of scorer calls until the first wrong verdict, over the defects that the method found with
all seeds; the methods find different sets, so compare calls with care.

| Method | Planted (26) | Calls | Mutants of `reference.py` (177) | Calls | Held-out mutants (75) | Calls |
|---|---|---|---|---|---|---|
| random values | 9 (+1) | 27 | 80 (+3) | 1 | 46 (+2) | 1 |
| single transformations | 21 | 11 | 127 | 6 | 49 | 1 |
| random combinations | 23 | 10 | 149 (+1) | 10 | 49 (+1) | 1 |
| gradequake | 23 | 8 | 133 (+17) | 6 | 49 | 2 |

**False alarms:** none in 100 runs on 5 correct scorers (20 seeds each, 2,000 calls).

## What this shows, and what not

- Knowing the ways in which answers are written matters most: 9 planted defects with random values, 21 with
  single transformations.
- Combinations add little in number: 2 planted defects of 26 and 6 mutants of 177 for gradequake. The two are "period
  stripped before space" and "keeps carriage return", which show only when two changes meet. In exchange,
  the results on real scorers contain several such cases (see [REAL_SCORERS.md](REAL_SCORERS.md)).
- On the held-out mutants, combinations add nothing over single transformations. One mutant was
  found by random combinations with some seeds and never by gradequake.
- **Random combinations are more reliable than gradequake's search on the first set of mutants:** 149 against 133
  with every seed. At commit `b8101af` it was the other way round, 134 against 148. The 15 mutants that made the
  difference are all in the lines that read a thousands separator. That transformation is late in a fixed order,
  and with 1,000 calls over 25 pairs of format and kind it is not always reached. The advantage that gradequake
  keeps is the minimal cause, which is not measured here.

## What gradequake misses

Of the planted defects:

- **Tolerance of 1%.** Wrong values are at least 5% away from the target on purpose, because a smaller
  tolerance can be a decision of the benchmark.
- **Comparison as floating point.** Whole numbers above 2^53 can collide. No target is that large, unless
  you supply one, and the wrong values are not that close.
- **Only 2,000 characters are read.** The completions are short.

The prediction was wrong once: the scorer with a tolerance of 10% was expected to be missed. It is found,
because 7.5 is more than 5% away from 7.

Of the mutants, 27 and 26 were missed with every seed, and a budget of 20,000 calls found none of them. So
they are out of reach, not unlucky. Reading them shows three groups:

- Mutants without any effect. In a regular expression `\}` and `}` mean the same, and Python reads `+42`
  without help.
- Code that the run does not require. In `second.py`, most survivors are in the reading of `\frac{3}{4}`,
  which matters for right answers only with the policy `equivalence`, and that was off.
- Real gaps. The limit of three words for a text answer in `reference.py` can be changed to two or four
  unnoticed, because no built-in text target has three words.
