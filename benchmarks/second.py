"""A second correct scorer, for the ``boxed`` contract with the default policies only.

It was added after the search order had been changed because of the mutants of
reference.py, so that the change could be judged on defects it was not tuned on.
"""

from decimal import Decimal, InvalidOperation


def boxed(text: str) -> str | None:
    """The content of the last \\boxed{}, with balanced braces."""
    start = text.rfind("\\boxed{")
    if start < 0:
        return None
    depth = 0
    content = ""
    for char in text[start + 6 :]:
        if char == "}":
            depth = depth - 1
            if depth == 0:
                return content
        if depth > 0:
            content = content + char
        if char == "{":
            depth = depth + 1
    return None


def split(text: str) -> tuple[Decimal, Decimal] | None:
    """Numerator and denominator, from 3, 0.5, 3/4 or \\frac{3}{4}."""
    sign = 1
    if text.startswith("-"):
        sign, text = -1, text[1:]
    if text.startswith("\\frac{") and text.endswith("}"):
        text = text[6:-1].replace("}{", "/")
    top, slash, bottom = text.partition("/")
    try:
        return sign * Decimal(top), Decimal(bottom if slash else "1")
    except InvalidOperation:
        return None


def score(completion: str, target: str) -> bool:
    given = boxed(completion)
    if given is None:
        return False
    left = split(given)
    right = split(target)
    if left is None or right is None:
        return given == target
    return left[0] * right[1] == right[0] * left[1]
