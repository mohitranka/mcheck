"""A slow, simple reference checker used to cross-check the explorer.

This module shares no exploration code with :mod:`mcheck.explorer` and does
not use :meth:`Model.successors`. It reads the model's declarations
(variables, processes, actions, invariants) and interprets them on its own
state encoding: sorted tuples of ``(name, value)`` pairs.

The search is a plain fixed point. ``R0`` is the set holding the initial
state, and ``R(k+1) = R(k) | post(R(k))`` where ``post`` is recomputed over
the whole set every round. The shortest counterexample length is the
smallest ``k`` for which ``R(k)`` contains a bad state. It is quadratic and
only meant for small models.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from .model import Model, State, View

# Encoded state: (globals, pcs, locals), each a sorted tuple of pairs.
Key = tuple


@dataclass
class BruteResult:
    ok: bool
    length: int | None  # shortest counterexample length, None if ok
    kinds: frozenset[str]  # violation kinds present at that length
    states: int  # reachable states found (all of them if ok)


def _encode(g: dict, pcs: dict, locs: dict) -> Key:
    return (
        tuple(sorted(g.items())),
        tuple(sorted(pcs.items())),
        tuple(sorted((p, tuple(sorted(d.items()))) for p, d in locs.items())),
    )


def _decode(key: Key) -> tuple[dict, dict, dict]:
    g, pcs, locs = key
    return dict(g), dict(pcs), {p: dict(d) for p, d in locs}


def _initial(model: Model) -> Key:
    return _encode(
        model.var_init,
        {p.name: p.start for p in model.processes},
        {p.name: dict(zip(p.local_names, p.local_init)) for p in model.processes},
    )


def _post(model: Model, key: Key) -> list[tuple[str, Key]]:
    """Successors of one encoded state as (action label, key) pairs."""
    g, pcs, locs = _decode(key)
    out = []
    for proc in model.processes:
        for act in proc.actions:  # linear scan on purpose, no index
            if act.src != pcs[proc.name]:
                continue
            loc = locs[proc.name]
            if act.guard is not None and not act.guard(MappingProxyType(g), MappingProxyType(loc)):
                continue
            g2, loc2 = dict(g), dict(loc)
            if act.update is not None:
                act.update(g2, loc2)
            pcs2 = dict(pcs)
            pcs2[proc.name] = act.dst
            locs2 = dict(locs)
            locs2[proc.name] = loc2
            out.append((act.label, _encode(g2, pcs2, locs2)))
    return out


def _bad_kinds(model: Model, key: Key, post: list) -> set[str]:
    g, pcs, locs = _decode(key)
    view = View(g, pcs, locs)
    kinds = set()
    if any(not inv.predicate(view) for inv in model.invariants):
        kinds.add("invariant")
    if not post and any(pcs[p.name] not in p.final for p in model.processes):
        kinds.add("deadlock")
    return kinds


def brute_force(model: Model, max_rounds: int = 100_000) -> BruteResult:
    """Return the verdict and the shortest counterexample length for ``model``."""
    model.freeze()
    reach: set[Key] = {_initial(model)}
    for k in range(max_rounds):
        kinds: set[str] = set()
        nxt = set(reach)
        for key in reach:
            post = _post(model, key)
            kinds |= _bad_kinds(model, key, post)
            nxt.update(s for _, s in post)
        if kinds:
            return BruteResult(False, k, frozenset(kinds), len(reach))
        if nxt == reach:
            return BruteResult(True, None, frozenset(), len(reach))
        reach = nxt
    raise RuntimeError(f"no fixed point after {max_rounds} rounds")


def _key_of(model: Model, state: State) -> Key:
    procs = model.processes
    return _encode(
        dict(zip(model.var_names, state.vars)),
        {p.name: state.pcs[p.index] for p in procs},
        {p.name: dict(zip(p.local_names, state.locals[p.index])) for p in procs},
    )


def replay_problems(model: Model, cex: Any) -> list[str]:
    """Check a counterexample from the explorer against this module's semantics.

    Returns a list of problems; an empty list means the trace is valid: every
    step is an enabled action leading to the recorded state, and the last
    state really breaks the reported property.
    """
    problems = []
    key = _key_of(model, cex.initial)
    if key != _initial(model):
        problems.append("trace does not start at the initial state")
    for i, step in enumerate(cex.steps, 1):
        want = _key_of(model, step.state)
        if (step.action.label, want) not in _post(model, key):
            problems.append(f"step {i} ({step.action.label}) is not a valid transition")
            return problems
        key = want
    kinds = _bad_kinds(model, key, _post(model, key))
    if cex.kind not in kinds:
        problems.append(f"last state does not show a {cex.kind}")
    elif cex.kind == "invariant":
        g, pcs, locs = _decode(key)
        inv = next(i for i in model.invariants if i.name == cex.property)
        if inv.predicate(View(g, pcs, locs)):
            problems.append(f"invariant {cex.property!r} holds in the last state")
    return problems
