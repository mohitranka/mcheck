"""Model definition API.

A model is a set of shared variables plus a fixed list of processes. Each
process has a program counter (a string label) and optional local variables.
A process moves by taking one of its *actions*: an action is enabled when the
process is at the action's source label and the action's guard holds. Taking
an action runs its update atomically and moves the process to the target
label.

Example::

    m = Model("counter")
    m.var("x", 0)
    for name in ("A", "B"):
        p = m.process(name, start="read", final=["done"], locals={"t": 0})
        p.action("read", "write", update=lambda g, l: l.update(t=g["x"]))
        p.action("write", "done", update=lambda g, l: g.update(x=l["t"] + 1))
    m.invariant("x_small", lambda s: s.g["x"] <= 2)

Guards are called as ``guard(g, l)`` with read-only mappings of the shared and
local variables. Updates are called as ``update(g, l)`` with fresh dict copies
which they change in place. Variable values must be hashable (ints, strings,
tuples, frozensets, None, ...) because states are stored in hash sets.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping

Guard = Callable[[Mapping[str, Any], Mapping[str, Any]], bool]
Update = Callable[[dict, dict], None]
Predicate = Callable[["View"], bool]


class ModelError(Exception):
    """Raised for a badly built model or when model code fails during a check."""


@dataclass(frozen=True, slots=True)
class State:
    """An immutable, hashable global state.

    ``vars`` holds shared values in declaration order, ``pcs`` the label of
    each process, and ``locals`` one tuple of local values per process.
    """

    vars: tuple
    pcs: tuple
    locals: tuple


@dataclass(frozen=True, slots=True)
class Action:
    """A guarded atomic step of one process."""

    process: str
    name: str
    src: str
    dst: str
    guard: Guard | None = None
    update: Update | None = None

    @property
    def label(self) -> str:
        return f"{self.process}.{self.name}"


@dataclass(frozen=True, slots=True)
class View:
    """Read-only, name-based view of a state, passed to invariants.

    ``g`` maps shared variable names to values, ``pc`` maps process names to
    labels, and ``l`` maps process names to their local variables.
    """

    g: Mapping[str, Any]
    pc: Mapping[str, str]
    l: Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True, slots=True)
class Invariant:
    name: str
    predicate: Predicate


def _check_hashable(what: str, value: Any) -> None:
    try:
        hash(value)
    except TypeError:
        raise ModelError(
            f"{what} has unhashable value {value!r}; use tuples or frozensets"
        ) from None


class Process:
    """One process of a model. Create it with :meth:`Model.process`."""

    def __init__(
        self,
        model: "Model",
        index: int,
        name: str,
        start: str,
        final: Iterable[str],
        local_init: Mapping[str, Any],
    ) -> None:
        self.model = model
        self.index = index
        self.name = name
        self.start = start
        self.final = frozenset(final)
        self.local_names = tuple(local_init)
        self.local_init = tuple(local_init.values())
        for key, value in local_init.items():
            _check_hashable(f"local {name}.{key}", value)
        self._actions: list[Action] = []
        self._by_src: dict[str, tuple[Action, ...]] = {}

    @property
    def actions(self) -> tuple[Action, ...]:
        return tuple(self._actions)

    def action(
        self,
        src: str,
        dst: str,
        name: str | None = None,
        *,
        guard: Guard | None = None,
        update: Update | None = None,
    ) -> Action:
        """Add an action that moves this process from ``src`` to ``dst``.

        Several actions may share a source label; that is a nondeterministic
        choice. The default name is ``"src->dst"``.
        """
        self.model._check_open()
        name = name or f"{src}->{dst}"
        if any(a.name == name for a in self._actions):
            raise ModelError(f"process {self.name} already has an action named {name!r}")
        act = Action(self.name, name, src, dst, guard, update)
        self._actions.append(act)
        return act

    def labels(self) -> set[str]:
        """All program-counter labels mentioned by this process."""
        out = {self.start, *self.final}
        for a in self._actions:
            out.update((a.src, a.dst))
        return out

    def _index(self) -> None:
        by_src: dict[str, list[Action]] = {}
        for a in self._actions:
            by_src.setdefault(a.src, []).append(a)
        self._by_src = {k: tuple(v) for k, v in by_src.items()}


class Model:
    """A concurrent system: shared variables, processes, and invariants.

    A model is open for changes until it is first used to compute states;
    after that it is frozen and further changes raise :class:`ModelError`.
    """

    def __init__(self, name: str, description: str = "") -> None:
        self.name = name
        self.description = description
        self._var_names: list[str] = []
        self._var_init: list[Any] = []
        self._processes: list[Process] = []
        self._invariants: list[Invariant] = []
        self._frozen = False

    # -- building ---------------------------------------------------------

    def _check_open(self) -> None:
        if self._frozen:
            raise ModelError(f"model {self.name!r} is frozen; it was already used")

    def var(self, name: str, init: Any) -> None:
        """Declare a shared variable with its initial value."""
        self._check_open()
        if name in self._var_names:
            raise ModelError(f"variable {name!r} declared twice")
        _check_hashable(f"variable {name}", init)
        self._var_names.append(name)
        self._var_init.append(init)

    def process(
        self,
        name: str,
        start: str,
        final: Iterable[str] = (),
        locals: Mapping[str, Any] | None = None,
    ) -> Process:
        """Add a process starting at label ``start``.

        ``final`` lists the labels where the process may validly stop. A state
        with no enabled action is a deadlock unless every process is at one of
        its final labels.
        """
        self._check_open()
        if any(p.name == name for p in self._processes):
            raise ModelError(f"process {name!r} declared twice")
        if "." in name:
            raise ModelError(f"process name {name!r} must not contain '.'")
        proc = Process(self, len(self._processes), name, start, final, dict(locals or {}))
        self._processes.append(proc)
        return proc

    def invariant(self, name: str, predicate: Predicate) -> None:
        """Add a safety property that must hold in every reachable state."""
        self._check_open()
        if any(i.name == name for i in self._invariants):
            raise ModelError(f"invariant {name!r} declared twice")
        self._invariants.append(Invariant(name, predicate))

    def freeze(self) -> "Model":
        """Validate the model and stop further changes. Called automatically."""
        if self._frozen:
            return self
        if not self._processes:
            raise ModelError(f"model {self.name!r} has no processes")
        for p in self._processes:
            p._index()
        self._frozen = True
        return self

    # -- read access --------------------------------------------------------

    @property
    def var_names(self) -> tuple[str, ...]:
        return tuple(self._var_names)

    @property
    def var_init(self) -> dict[str, Any]:
        return dict(zip(self._var_names, self._var_init))

    @property
    def processes(self) -> tuple[Process, ...]:
        return tuple(self._processes)

    @property
    def invariants(self) -> tuple[Invariant, ...]:
        return tuple(self._invariants)

    # -- semantics ------------------------------------------------------------

    def initial_state(self) -> State:
        self.freeze()
        return State(
            tuple(self._var_init),
            tuple(p.start for p in self._processes),
            tuple(p.local_init for p in self._processes),
        )

    def successors(self, state: State) -> list[tuple[Action, State]]:
        """All (action, next state) pairs enabled in ``state``, in a fixed order."""
        self.freeze()
        out: list[tuple[Action, State]] = []
        g = dict(zip(self._var_names, state.vars))
        g_ro = MappingProxyType(g)
        for i, proc in enumerate(self._processes):
            acts = proc._by_src.get(state.pcs[i])
            if not acts:
                continue
            loc = dict(zip(proc.local_names, state.locals[i]))
            loc_ro = MappingProxyType(loc)
            for act in acts:
                if act.guard is not None:
                    try:
                        enabled = act.guard(g_ro, loc_ro)
                    except Exception as exc:
                        raise ModelError(f"guard of {act.label} failed: {exc!r}") from exc
                    if not enabled:
                        continue
                out.append((act, self._apply(state, i, act, g, loc)))
        return out

    def _apply(self, state: State, i: int, act: Action, g: dict, loc: dict) -> State:
        proc = self._processes[i]
        new_vars, new_loc = state.vars, state.locals[i]
        if act.update is not None:
            g2, loc2 = dict(g), dict(loc)
            try:
                act.update(g2, loc2)
            except Exception as exc:
                raise ModelError(f"update of {act.label} failed: {exc!r}") from exc
            if g2.keys() != g.keys():
                extra = sorted(set(g2) ^ set(g))
                raise ModelError(f"update of {act.label} added or removed shared variables {extra}")
            if loc2.keys() != loc.keys():
                extra = sorted(set(loc2) ^ set(loc))
                raise ModelError(f"update of {act.label} added or removed locals {extra}")
            new_vars = tuple(g2[n] for n in self._var_names)
            new_loc = tuple(loc2[n] for n in proc.local_names)
            try:
                hash((new_vars, new_loc))
            except TypeError:
                raise ModelError(
                    f"update of {act.label} stored an unhashable value; use tuples or frozensets"
                ) from None
        pcs = state.pcs[:i] + (act.dst,) + state.pcs[i + 1 :]
        locs = state.locals[:i] + (new_loc,) + state.locals[i + 1 :]
        return State(new_vars, pcs, locs)

    def view(self, state: State) -> View:
        return View(
            MappingProxyType(dict(zip(self._var_names, state.vars))),
            MappingProxyType({p.name: state.pcs[p.index] for p in self._processes}),
            MappingProxyType(
                {
                    p.name: MappingProxyType(dict(zip(p.local_names, state.locals[p.index])))
                    for p in self._processes
                }
            ),
        )

    def violated_invariant(self, state: State) -> str | None:
        """Name of the first invariant (in declaration order) that fails, or None."""
        if not self._invariants:
            return None
        view = self.view(state)
        for inv in self._invariants:
            try:
                holds = inv.predicate(view)
            except Exception as exc:
                raise ModelError(f"invariant {inv.name} failed: {exc!r}") from exc
            if not holds:
                return inv.name
        return None

    def all_final(self, state: State) -> bool:
        """True when every process is at one of its final labels."""
        return all(pc in p.final for p, pc in zip(self._processes, state.pcs))
