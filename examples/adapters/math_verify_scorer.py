"""math-verify (Apache-2.0) as it is used in its README: parse both sides, then verify."""

from math_verify import parse, verify


def score(completion: str, target: str) -> bool:
    return bool(verify(parse(f"${target}$"), parse(completion)))
