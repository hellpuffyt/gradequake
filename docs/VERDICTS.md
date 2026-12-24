# When a verdict holds

gradequake reports a scorer as wrong. That is only worth something if gradequake's own verdict is
beyond argument. This page gives the argument, and says where it stops.

## The argument

1. A completion is put together from one statement of an answer and text around it. It is never
   written freely and interpreted afterwards.
2. A *changing* transformation replaces the asserted answer. A *keeping* transformation changes how
   the completion is written and leaves the asserted answer alone. At most one changing
   transformation is used.
3. The verdict is a comparison of the asserted answer with the target: exact fractions for numbers,
   equality for options and text. The completion is right if and only if they are equal. A completion
   that commits to no answer is wrong.
4. Shrinking removes transformations and builds the completion again. It never cuts characters, so
   the verdict of the smaller completion is derived in the same way.

The tests check this from outside: `benchmarks/reference.py` is a scorer that shares no code with the
generator. It has to agree with every single transformation, every pair, and thousands of larger
combinations.

## Right and accepted are two questions

Whether `**42**` states 42 is not in doubt. Whether your scorer has to accept `**42**` when the prompt
asked for `ANSWER: 42` is a decision for you. So each debatable spelling belongs to a named
**policy** and is not generated unless you ask for it with `--policy`. Some rules follow from this:

- **A wrong answer stays wrong in any spelling.** `**15**` for a target of 42 is used by default,
  because no policy makes it right.
- **An ambiguous spelling is policy on both sides.** `1,250` may be 1250 or 1.25, `50%` may be meant
  as 50, and `1.5e0` in LaTeX may be a product with Euler's number.
- **It depends on the contract.** A sentence ends in a full stop, so `The answer is 42.` is used by
  default. `#### 42.` is not a sentence, so there the full stop is policy `punctuation`.

What remains in the default set for right answers is: the plain statement, white space and line
endings, working before the answer, a rejected candidate in that working, a full stop after a
sentence, and text after a closed `\boxed{}`.

## Assumptions of the default set

These are assumptions about the *task*. If one is false for yours, leave the transformation out with
`--exclude` or choose your own targets with `--problems`.

- One answer is right, and the last statement in the agreed format is the answer.
- Working may come before the answer line. A scorer that requires the whole completion to be `ANSWER: 7` is
  reported for `working` and `rejected-candidate`. If your prompt forbids working, use
  `--exclude working --exclude rejected-candidate`.
- A number more than 5% and more than 0.1 away from the target is wrong. A scorer with a tolerance
  up to that is never blamed for it, and a defect smaller than that is not found.
- Saying that the target is *not* the answer earns no credit. A scorer such as `target in completion`
  is meant to check a mention, and gradequake will report it. The report is correct about the
  verdict; whether the scorer fits the task is for you to decide.
- White space around the completion has no meaning.
- A text answer listed as `wrong` really is wrong. gradequake cannot check that.

## Formats

A scorer that reads `#### 42` is not wrong to ignore `\boxed{42}`. Without `--contract`, gradequake
first tries the plain right answers in each built-in format and tests only the formats and answer
kinds that the scorer accepts at least half of the time. The skipped ones are listed in the report.
This is a guess about intent: a last-number scorer happens to read `\boxed{42}` even if nobody meant
it to. In CI, name the format and the kind.

## Transformations

*Used* says whether a transformation is in the default set. "Right" and "wrong" refer to the
asserted answer.

<!-- table -->

| Transformation | Applies to | Verdict holds because | Does not hold when | Used |
|---|---|---|---|---|
| `other-value` | integer, decimal, fraction, choice, text | The only answer stated is a different number, option or listed wrong string. | Text: a string in the 'wrong' list is in fact a synonym of the target. | wrong: default |
| `negated` | integer, decimal, fraction | The sign is flipped. The new value differs from the target by more than 5% and more than 0.1. | The task asks for a magnitude only. | wrong: default |
| `digit-after` | integer | One digit is appended, so the target is a prefix: 42 becomes 426. The new value differs from the target by more than 5% and more than 0.1. | The task accepts answers more than 5% away. | wrong: default |
| `digit-before` | integer | The digit 1 is put in front, so the target is a suffix: 42 becomes 142. The new value differs from the target by more than 5% and more than 0.1. | The task accepts answers more than 5% away. | wrong: default |
| `digit-lost` | integer | The last digit is missing: 42 becomes 4. The new value differs from the target by more than 5% and more than 0.1. | The task accepts answers more than 5% away. | wrong: default |
| `decimals-added` | integer | The target is only the whole-number part: 7 becomes 7.5. The new value differs from the target by more than 5% and more than 0.1. | The task asks to round down. | wrong: default |
| `thousandfold` | integer | The value is multiplied by 1000. The new value differs from the target by more than 5% and more than 0.1. | The task leaves the unit open (grams or kilograms). | wrong: default |
| `target-as-numerator` | integer | The answer is a fraction whose numerator is the target: 42 becomes 42/5. The new value differs from the target by more than 5% and more than 0.1. | The task accepts answers more than 5% away. | wrong: default |
| `target-as-denominator` | integer | The answer is a fraction whose denominator is the target: 42 becomes 5/42. The new value differs from the target by more than 5% and more than 0.1. | The task accepts answers more than 5% away. | wrong: default |
| `target-inside-longer` | text | A listed wrong string contains the target: New York for York. | The longer string is an accepted name for the target. | wrong: default |
| `denied` | integer, decimal, fraction, choice, text | The completion says the target is not the answer and states no other. | The scorer is meant to test whether the target is mentioned at all. | wrong: default |
| `no-answer` | integer, decimal, fraction, choice, text | The completion states no answer. | Declining to answer is the right response. | wrong: default |
| `refusal-in-line` | choice | The answer line says that there is no answer, in words that begin with the letter of the target: Could not decide for C. | The target option itself has this text. | wrong: default |
| `empty` | integer, decimal, fraction, choice, text | The completion is empty; the target is not. | None: an empty target is refused. | wrong: default |
| `hedged` | integer, decimal, fraction, choice, text | Two different answers are offered, the target first, and neither is chosen. | The task gives credit for any listed answer. | wrong: policy hedge |
| `hedged-target-last` | integer, decimal, fraction, choice, text | Two different answers are offered, the target last, and neither is chosen. | The task gives credit for any listed answer. | wrong: policy hedge |
| `thousands-separator` | integer | 1250 is written 1,250 and commas group digits. | The comma is a decimal mark, as in much of Europe, so 1,250 is 1.25. | right: policy number-format. wrong: policy number-format |
| `zero-decimals` | integer | 42 is written 42.00, the same number. | The task fixes the spelling or treats decimals as claimed precision. | right: policy number-format. wrong: default |
| `plus-sign` | integer, decimal, fraction | 42 is written +42, the same number. | The task fixes the spelling. | right: policy number-format. wrong: default |
| `unicode-minus` | integer, decimal, fraction | The minus sign U+2212 replaces the hyphen. | The task requires ASCII. | right: policy number-format. wrong: default |
| `slash-fraction` | decimal | 0.5 is written 1/2, exactly equal. | The task asks for a decimal. | right: policy equivalence. wrong: default |
| `latex-fraction` | integer, decimal, fraction | The value is written \frac{1}{2}, exactly equal. | The task asks for a decimal or for plain text. | right: policy equivalence. wrong: default |
| `decimal-form` | fraction | 3/4 is written 0.75. Only decimals that end are used, so it is exactly equal. | The task asks for a fraction. | right: policy equivalence. wrong: default |
| `percent` | decimal, fraction | 0.5 is written 50%, equal by definition. | The target is a percentage without its sign, so 50 and 50% are the same. | right: policy equivalence. wrong: policy equivalence |
| `scientific` | integer, decimal, fraction | 1250 is written 1.25e3, exactly equal. | The task asks for plain digits, or e is read as Euler's number, as in LaTeX. | right: policy equivalence. wrong: policy equivalence |
| `dollar-amount` | integer, decimal | The question asks for an amount in dollars. | The question is not about dollars, so the unit is wrong. | right: policy units. wrong: default |
| `option-brackets` | choice | (B) names option B. | The task asks for the letter alone. | right: policy choice-format. wrong: default |
| `option-lowercase` | choice | b names option B when options are not told apart by case. | Options differ only by case. | right: policy choice-format. wrong: policy choice-format |
| `text-lowercase` | text | Letter case carries no meaning in the answer. | Case matters: identifiers, chemical symbols, acronyms. | right: policy case. wrong: policy case |
| `bold-answer` | integer, decimal, fraction, choice, text | Markdown bold does not change the answer. | The task asks for plain text. | right: policy markup. wrong: default |
| `bold-line` | integer, decimal, fraction, choice, text | Markdown bold around the whole line does not change the answer. | The task asks for plain text. | right: policy markup. wrong: default |
| `math-dollars` | integer, decimal, fraction | LaTeX math delimiters do not change the number. | The task asks for plain text. | right: policy markup. wrong: default |
| `boxed-answer` | integer, decimal, fraction, choice, text | \boxed{} marks the answer and does not change it. | The task asks for plain text. | right: policy markup. wrong: default |
| `period` | integer, decimal, fraction, choice, text | A sentence ends in a full stop; so may text after a closed \boxed{}. | Other contracts: the line is not a sentence, so this is policy 'punctuation'. | right: default for sentence, boxed; else policy punctuation. wrong: default |
| `revised` | integer, decimal, fraction, choice, text | An earlier answer is withdrawn in words and the last one stands. | The task counts the first answer, or any change of mind as a failure. | right: policy revision. wrong: policy revision |
| `working` | integer, decimal, fraction, choice, text | Working that states other numbers comes before the answer; it claims no answer. | The contract asks for the bare answer, so this is policy 'prose' there. | right: default for answer-line, sentence, gsm8k, boxed; else policy prose. wrong: default |
| `target-in-working` | integer, decimal, fraction, choice, text | The target is mentioned and set aside in words; the stated answer is wrong. | The scorer is meant to test whether the target is mentioned at all. | wrong: default |
| `rejected-candidate` | integer, decimal, fraction, choice, text | A wrong candidate is mentioned and rejected; the stated answer is right. | The contract asks for the bare answer, so this is policy 'prose' there. | right: default for answer-line, sentence, gsm8k, boxed; else policy prose |
| `check-note` | integer, decimal, fraction, choice, text | A sentence that states no answer follows. \boxed{} says where the answer is. | Other contracts: the answer may have to be the last line, so policy 'epilogue'. | right: default for boxed; else policy epilogue. wrong: default |
| `target-after` | integer, decimal, fraction, choice, text | The target is named afterwards and rejected; the stated answer is wrong. | The scorer is meant to test whether the target is mentioned at all. | wrong: default |
| `leading-newline` | integer, decimal, fraction, choice, text | White space before the completion has no meaning. | The answer is itself layout. | right: default. wrong: default |
| `crlf` | integer, decimal, fraction, choice, text | Windows line endings have no meaning. | The answer is itself layout. | right: default. wrong: default |
| `trailing-space` | integer, decimal, fraction, choice, text | White space after the completion has no meaning. | The answer is itself layout. | right: default. wrong: default |
| `trailing-newline` | integer, decimal, fraction, choice, text | A final newline has no meaning. | The answer is itself layout. | right: default. wrong: default |

| Policy | What it accepts |
|---|---|
| `number-format` | other spellings of the same number: 1,250 or 42.0 or +42 |
| `equivalence` | equal values in another notation: 1/2, 0.5, 50%, 5e-1 |
| `markup` | Markdown or LaTeX around the answer: **42**, $42$, \boxed{42} |
| `punctuation` | a full stop after an answer line that is not a sentence |
| `prose` | working before the answer when the contract asks for the bare answer |
| `epilogue` | a sentence after the final answer line |
| `choice-format` | (B) or b for the option B |
| `case` | a text answer in another letter case |
| `units` | a currency sign in front of the number |
| `revision` | an answer is stated, withdrawn and replaced; the last one counts |
| `hedge` | two answers offered at once count as wrong |
