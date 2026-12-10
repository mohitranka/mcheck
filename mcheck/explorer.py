"""Breadth-first state-space explorer.

The explorer visits every reachable state once, keeping a parent pointer for
each so it can rebuild the path to any state. States are checked when they
are taken off the queue. Because the queue hands out states in order of
distance from the initial state, the first violation found is at the
smallest possible distance, so its trace is a shortest counterexample.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from .model import Action, Model, State

INVARIANT = "invariant"
DEADLOCK = "deadlock"


@dataclass(frozen=True, slots=True)
class Step:
    """One transition in a trace: the action taken and the state it led to."""

    action: Action
    state: State


@dataclass
class Counterexample:
    """A path from the initial state to a state that breaks a property."""

    kind: str  # INVARIANT or DEADLOCK
    property: str | None  # invariant name, None for deadlock
    initial: State
    steps: list[Step] = field(default_factory=list)

    @property
    def length(self) -> int:
        return len(self.steps)

    @property
    def final_state(self) -> State:
        return self.steps[-1].state if self.steps else self.initial

    def describe(self) -> str:
        if self.kind == DEADLOCK:
            return "deadlock"
        return f"invariant {self.property!r} violated"


@dataclass
class Result:
    """Outcome of a check, with search statistics."""

    model: str
    counterexample: Counterexample | None
    complete: bool  # False if the search stopped at max_states
    states: int
    transitions: int
    depth: int  # largest distance from the initial state that was expanded
    seconds: float

    @property
    def ok(self) -> bool:
        """True only if the whole state space was searched and nothing failed."""
        return self.counterexample is None and self.complete

    @property
    def verdict(self) -> str:
        if self.counterexample is not None:
            return "fail"
        return "pass" if self.complete else "incomplete"


def explore(model: Model, max_states: int | None = None) -> Result:
    """Search ``model`` breadth-first and return the first (shortest) violation.

    ``max_states`` bounds the number of distinct states stored. If the bound
    is reached before the search finishes, the result is marked incomplete.
    """
    start = time.perf_counter()
    init = model.initial_state()
    parent: dict[State, tuple[State, Action] | None] = {init: None}
    depth_of: dict[State, int] = {init: 0}
    queue: deque[State] = deque([init])
    transitions = 0
    max_depth = 0
    complete = True

    def finish(cex: Counterexample | None) -> Result:
        return Result(
            model=model.name,
            counterexample=cex,
            complete=complete,
            states=len(parent),
            transitions=transitions,
            depth=max_depth,
            seconds=time.perf_counter() - start,
        )

    while queue:
        state = queue.popleft()
        max_depth = max(max_depth, depth_of[state])

        broken = model.violated_invariant(state)
        if broken is not None:
            return finish(_trace(parent, init, state, INVARIANT, broken))

        succs = model.successors(state)
        if not succs and not model.all_final(state):
            return finish(_trace(parent, init, state, DEADLOCK, None))

        d = depth_of[state] + 1
        for action, nxt in succs:
            transitions += 1
            if nxt in parent:
                continue
            if max_states is not None and len(parent) >= max_states:
                complete = False
                continue
            parent[nxt] = (state, action)
            depth_of[nxt] = d
            queue.append(nxt)

    return finish(None)


def _trace(
    parent: dict[State, tuple[State, Action] | None],
    init: State,
    target: State,
    kind: str,
    prop: str | None,
) -> Counterexample:
    steps: list[Step] = []
    state = target
    while (link := parent[state]) is not None:
        prev, action = link
        steps.append(Step(action, state))
        state = prev
    steps.reverse()
    return Counterexample(kind, prop, init, steps)
