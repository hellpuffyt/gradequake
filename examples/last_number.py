"""A small scorer of the kind many evaluations start with: compare the last number."""

import re


def score(completion: str, target: str) -> bool:
    numbers = re.findall(r"-?\d+(?:\.\d+)?", completion)
    return bool(numbers) and float(numbers[-1]) == float(target)
