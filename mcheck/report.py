"""Plain-text formatting of check results and counterexamples."""

from __future__ import annotations

from .explorer import DEADLOCK, Counterexample, Result
from .model import Model, State


def _cells(model: Model, state: State) -> dict[str, object]:
    """Flatten a state into ``name -> value`` cells for display and diffing."""
    cells: dict[str, object] = dict(zip(model.var_names, state.vars))
    for p in model.processes:
        cells[f"{p.name}@"] = state.pcs[p.index]
        for name, value in zip(p.local_names, state.locals[p.index]):
            cells[f"{p.name}.{name}"] = value
    return cells


def format_state(model: Model, state: State) -> str:
    """One-line summary of a whole state."""
    shared = " ".join(f"{n}={v!r}" for n, v in zip(model.var_names, state.vars))
    procs = []
    for p in model.processes:
        text = f"{p.name}@{state.pcs[p.index]}"
        locs = ",".join(f"{n}={v!r}" for n, v in zip(p.local_names, state.locals[p.index]))
        procs.append(f"{text}({locs})" if locs else text)
    return "  ".join(part for part in (shared, " ".join(procs)) if part)


def format_counterexample(model: Model, cex: Counterexample) -> str:
    """Readable trace: the full initial state, then what each step changed."""
    lines = [f"counterexample ({cex.length} step{'s' if cex.length != 1 else ''}, {cex.describe()}):"]
    lines.append(f"  initial: {format_state(model, cex.initial)}")
    prev = _cells(model, cex.initial)
    width = len(str(cex.length))
    for i, step in enumerate(cex.steps, 1):
        cur = _cells(model, step.state)
        changes = [
            f"{k}: {prev[k]!r} -> {cur[k]!r}"
            for k in cur
            if cur[k] != prev[k] and not k.endswith("@")
        ]
        a = step.action
        head = f"  {i:>{width}}. {a.process}: {a.name}  [{a.src} -> {a.dst}]"
        lines.append(head + (f"   {', '.join(changes)}" if changes else ""))
        prev = cur
    final = cex.final_state
    if cex.kind == DEADLOCK:
        stuck = ", ".join(
            f"{p.name}@{final.pcs[p.index]}"
            for p in model.processes
            if final.pcs[p.index] not in p.final
        )
        lines.append(f"  deadlock: no action is enabled; not finished: {stuck}")
    else:
        lines.append(f"  violated: {cex.property}")
    lines.append(f"  final: {format_state(model, final)}")
    return "\n".join(lines)


def format_result(model: Model, result: Result) -> str:
    title = model.name + (f" ({model.description})" if model.description else "")
    verdict = {
        "pass": "PASS (no invariant violation or deadlock)",
        "incomplete": "INCOMPLETE (state limit reached, no violation found so far)",
    }.get(result.verdict)
    if verdict is None:
        verdict = f"FAIL ({result.counterexample.describe()})"
    lines = [
        f"model:   {title}",
        f"verdict: {verdict}",
        (
            f"stats:   {result.states} states, {result.transitions} transitions, "
            f"depth {result.depth}, {result.seconds:.3f}s"
        ),
    ]
    if result.counterexample is not None:
        lines.append(format_counterexample(model, result.counterexample))
    return "\n".join(lines)
