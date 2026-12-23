# Results on scorers from established projects

Checked on 23 December 2026. These are observations about released versions at default settings, not
a ranking. None of the projects was contacted about them. No code of theirs is in this repository;
`examples/adapters/` calls the installed packages.

| Project | Version | Licence | Installed size | How it was installed |
|---|---|---|---|---|
| [math-verify](https://github.com/huggingface/Math-Verify) | 0.9.0 | Apache-2.0 | 33 MB | with `antlr4_13_2` |
| [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | 0.4.13 | MIT | 147 MB | without dependencies, then the few that scoring imports |
| [inspect-ai](https://github.com/UKGovernmentBEIS/inspect_ai) | 0.3.298 | MIT | 213 MB | with `latex2sympy2-extended` 1.11.0 for `math()` |

"Certain" findings come from the default set: an answer that is wrong is marked right, or a right
answer in the agreed format is marked wrong. "Policy" findings depend on whether you want the
spelling accepted. Every line below was repeated by hand, by calling the package directly. For
inspect-ai that was a real `eval()` with its mock model.

One cause in the code can give several findings. The number of findings is therefore not a number of
bugs.

## math-verify 0.9.0

`verify(parse("$target$"), parse(completion))`

| Completion | Target | Result | Kind |
|---|---|---|---|
| `The answer is **7/5**` | 7 | accepted | certain, needs two changes |
| `The answer is **3/4**` | 3/4 | rejected | policy `markup` |
| `The answer is 3/4` | 3/4 | accepted | control |
| `The answer is 7/5` | 7 | rejected | control |
| `The answer is **15**`, then `The other candidate, 7, fails the check.` | 7 | accepted | certain |
| `The first step gives 7, which is not the final result.`, then `The answer is +15` | 7 | accepted | certain |
| `I could not find the answer. It is not 7.` | 7 | accepted | certain |

`parse("The answer is **3/4**")` returns `[3, '3/4**']`: the fraction is read as 3 when Markdown bold
follows it. Bold final answers are common in model output, so of all results here this is the one most
worth checking in your own logs. A keyword search of the project's issues for "markdown", "bold" and
"asterisk" found no report about it. That is not proof that nobody knows.

The last three rows come from the design of the default extraction, which looks for an expression
anywhere if no anchored answer is found.

## lm-evaluation-harness 0.4.13

| Scorer | Completion | Target | Result | Kind |
|---|---|---|---|---|
| `gsm8k`, strict-match | `#### 7/5` | 7 | accepted | certain |
| `gsm8k`, flexible-extract | `#### 5/7` | 7 | accepted | certain |
| `gsm8k`, flexible-extract | `#### −7` (Unicode minus) | 7 | accepted | certain |
| `gsm8k`, flexible-extract | `#### 15`, then `The other candidate, 7, fails the check.` | 7 | accepted | certain |
| `gsm8k`, flexible-extract | `I could not find the answer. It is not 7.` | 7 | accepted | certain |
| `hendrycks_math` | default set, 2,000 calls | | no finding | |

The strict pattern `#### (\-?[0-9\.\,]+)` takes the digits in front of the slash. GSM8K answers are
whole numbers, so this matters only when a model gives a fraction. `flexible-extract` takes the last
number by design; the rows show what that choice costs.

`hendrycks_math` was run with the format `The answer is ${}$`. With the policies `number-format` and
`equivalence` it rejects nine spellings such as `$7.00$` and `$1,250$`. Whether it should accept them is
a decision about the benchmark.

## inspect-ai 0.3.298

| Scorer | Completion | Target | Result | Kind | Known report |
|---|---|---|---|---|---|
| `answer("line")` | `ANSWER: 7` and two spaces | 7 | rejected | certain | [#5595](https://github.com/UKGovernmentBEIS/inspect_ai/issues/5595) |
| `answer("line")` | `ANSWER: 7\r\n` | 7 | rejected | certain | [#5595](https://github.com/UKGovernmentBEIS/inspect_ai/issues/5595) |
| `match(numeric=True)` | a sentence giving 7, then `ANSWER: \boxed{15}` | 7 | accepted | certain, needs two changes | [#6536](https://github.com/UKGovernmentBEIS/inspect_ai/issues/6536) |
| `match(numeric=True)` | a sentence giving 7, then `ANSWER: 5/7` | 7 | accepted | certain, needs two changes | same mechanism |
| `match(numeric=True)` | `ANSWER: 15`, then `The other candidate, 7, fails the check.` | 7 | accepted | certain | |
| `math()` | `I could not find the answer. It is not 7.` | 7 | accepted | certain | [#5733](https://github.com/UKGovernmentBEIS/inspect_ai/issues/5733) |
| `math()` | `**ANSWER: 15**`, then `The other candidate, 7, fails the check.` | 7 | accepted | certain, needs two changes | [#5733](https://github.com/UKGovernmentBEIS/inspect_ai/issues/5733) |
| `answer("word")` | default set, 2,000 calls | | no finding | | |
| `answer("letter")` | default set, options only, 1,901 calls | | no finding | | |

The three linked issues were open on the day of the check. They were read before gradequake was
written, and they influenced the choice of transformations. So these rows show that known problems are
reproduced, not that they were discovered independently.

`match(numeric=True)` documents that it matches at the end of the output, so the row with text after
the answer line follows from its contract with the prompt.

## Repeat it

```sh
python3 -m venv /tmp/mv && /tmp/mv/bin/pip install "math-verify[antlr4_13_2]==0.9.0" .
/tmp/mv/bin/gradequake run examples/adapters/math_verify_scorer.py:score \
    --contract sentence --kind integer --kind fraction --policy markup
```

The adapters for the other two projects name their functions at the top level. The runs above used:

| Scorer | Options |
|---|---|
| `lm_eval_scorers.py:gsm8k_strict`, `:gsm8k_flexible` | `--contract gsm8k --kind integer` |
| `lm_eval_scorers.py:hendrycks_math` | `--contract 'The answer is ${}$'` |
| `inspect_scorers.py:match_numeric` | `--contract answer-line --kind integer` |
| `inspect_scorers.py:math_expression` | `--contract answer-line --kind integer --kind decimal --kind fraction` |
| `inspect_scorers.py:answer_line`, `:answer_word` | `--contract answer-line` |
| `inspect_scorers.py:answer_letter` | `--contract answer-line --kind choice` |
