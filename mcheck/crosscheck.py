"""Compare the explorer with the brute-force checker on random models."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Callable

from .bruteforce import brute_force, replay_problems
from .explorer import Result, explore
from .model import Model
from .randmodel import random_model


@dataclass
class Mismatch:
    index: int
    seed: int
    reason: str
    description: str


@dataclass
class CrossReport:
    checked: int = 0
    passed: int = 0  # models with no violation
    failed: int = 0  # models with a violation (agreed by both checkers)
    mismatches: list[Mismatch] = field(default_factory=list)
    seconds: float = 0.0


def model_seed(seed: int, index: int) -> int:
    """Seed for model number ``index`` of a run started with ``seed``."""
    return seed * 1_000_003 + index


def compare(model: Model, explorer: Callable[[Model], Result] = explore) -> tuple[bool, list[str]]:
    """Check ``model`` with both checkers.

    Returns the brute-force verdict (True for pass) and a list of the ways the
    explorer disagrees with it; an empty list means they agree. ``explorer``
    can be swapped out to test the cross-check itself.
    """
    res = explorer(model)
    ref = brute_force(model)
    if res.ok != ref.ok:
        ref_verdict = "pass" if ref.ok else "fail"
        return ref.ok, [f"verdict differs: explorer {res.verdict}, brute force {ref_verdict}"]
    if ref.ok:
        if res.states != ref.states:
            return True, [f"state count differs: explorer {res.states}, brute force {ref.states}"]
        return True, []
    cex = res.counterexample
    problems = []
    if cex.length != ref.length:
        problems.append(f"trace length differs: explorer {cex.length}, brute force {ref.length}")
    if cex.kind not in ref.kinds:
        problems.append(f"explorer reports {cex.kind}, brute force found {sorted(ref.kinds)}")
    problems += replay_problems(model, cex)
    return False, problems


def crosscheck(
    models: int = 500,
    seed: int = 0,
    explorer: Callable[[Model], Result] = explore,
    **gen_options,
) -> CrossReport:
    """Generate ``models`` random models from ``seed`` and compare both checkers."""
    report = CrossReport()
    start = time.perf_counter()
    for i in range(models):
        s = model_seed(seed, i)
        model = random_model(random.Random(s), **gen_options)
        ok, problems = compare(model, explorer)
        report.checked += 1
        if problems:
            report.mismatches.append(Mismatch(i, s, "; ".join(problems), model.description))
        elif ok:
            report.passed += 1
        else:
            report.failed += 1
    report.seconds = time.perf_counter() - start
    return report
