"""Find where an evaluation scorer is itself wrong."""

from .engine import ERROR, FALSE_ACCEPT, FALSE_REJECT, Example, Finding, Quake, Report, quake
from .model import CONTRACTS, Case, Contract, Problem, UsageError, parse_contract
from .scorers import CommandScorer, ScorerError
from .transforms import POLICIES, TRANSFORMS, build

__version__ = "0.1.0"

__all__ = [
    "CONTRACTS",
    "ERROR",
    "FALSE_ACCEPT",
    "FALSE_REJECT",
    "POLICIES",
    "TRANSFORMS",
    "Case",
    "CommandScorer",
    "Contract",
    "Example",
    "Finding",
    "Problem",
    "Quake",
    "Report",
    "ScorerError",
    "UsageError",
    "build",
    "parse_contract",
    "quake",
]
