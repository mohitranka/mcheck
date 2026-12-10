"""Random small models for cross-checking the explorer against brute force.

Guards, updates, and invariants are drawn from a small menu of operations on
variables with values in ``range(domain)``, so every generated model has a
finite state space. Each model's ``description`` lists what was generated, so
a failing seed can be read and reproduced.
"""

from __future__ import annotations

import random

from .model import Model


def _guard(rng: random.Random, vars_: list[str], domain: int, has_local: bool):
    kind = rng.choice(["none", "none", "eq", "ne", "lt"] + (["leq"] if has_local else []))
    v, c = rng.choice(vars_), rng.randrange(domain)
    if kind == "eq":
        return f"{v} == {c}", lambda g, l, v=v, c=c: g[v] == c
    if kind == "ne":
        return f"{v} != {c}", lambda g, l, v=v, c=c: g[v] != c
    if kind == "lt":
        c = max(c, 1)
        return f"{v} < {c}", lambda g, l, v=v, c=c: g[v] < c
    if kind == "leq":
        return f"t == {v}", lambda g, l, v=v: l["t"] == g[v]
    return "true", None


def _update(rng: random.Random, vars_: list[str], domain: int, has_local: bool):
    kinds = ["none", "set", "inc", "copy"] + (["load", "store"] if has_local else [])
    kind = rng.choice(kinds)
    v, w, c = rng.choice(vars_), rng.choice(vars_), rng.randrange(domain)
    if kind == "set":
        return f"{v} := {c}", lambda g, l, v=v, c=c: g.__setitem__(v, c)
    if kind == "inc":
        return f"{v} := ({v} + 1) % {domain}", lambda g, l, v=v, d=domain: g.__setitem__(
            v, (g[v] + 1) % d
        )
    if kind == "copy":
        return f"{v} := {w}", lambda g, l, v=v, w=w: g.__setitem__(v, g[w])
    if kind == "load":
        return f"t := {v}", lambda g, l, v=v: l.__setitem__("t", g[v])
    if kind == "store":
        return f"{v} := t", lambda g, l, v=v: g.__setitem__(v, l["t"])
    return "skip", None


def random_model(
    rng: random.Random,
    *,
    max_procs: int = 3,
    max_vars: int = 3,
    domain: int = 3,
    max_labels: int = 4,
    max_actions: int = 3,
    max_invariants: int = 2,
) -> Model:
    """Build a random model using ``rng`` for every choice."""
    lines: list[str] = []
    vars_ = [f"v{i}" for i in range(rng.randint(1, max_vars))]
    model = Model("random")
    for v in vars_:
        init = rng.randrange(domain)
        model.var(v, init)
        lines.append(f"var {v} = {init}")

    proc_labels: dict[str, list[str]] = {}
    for p in range(rng.randint(1, max_procs)):
        name = f"P{p}"
        labels = [f"s{i}" for i in range(rng.randint(2, max_labels))]
        final = [lab for lab in labels if rng.random() < 0.3]
        has_local = rng.random() < 0.5
        proc = model.process(name, "s0", final, {"t": 0} if has_local else None)
        proc_labels[name] = labels
        lines.append(f"process {name} final={final} local_t={has_local}")
        # One action out of every label, then a few extra choices, so that
        # most models get past the first few steps.
        sources = labels + [rng.choice(labels) for _ in range(rng.randint(0, max_actions))]
        for a, src in enumerate(sources):
            dst = rng.choice(labels)
            gtext, guard = _guard(rng, vars_, domain, has_local)
            utext, update = _update(rng, vars_, domain, has_local)
            proc.action(src, dst, f"a{a}", guard=guard, update=update)
            lines.append(f"  a{a}: {src} -> {dst} when {gtext} do {utext}")

    for i in range(rng.randint(0, max_invariants)):
        names = list(proc_labels)
        if len(names) > 1 and rng.random() < 0.5:
            p, q = rng.sample(names, 2)
            sp, sq = rng.choice(proc_labels[p]), rng.choice(proc_labels[q])
            model.invariant(
                f"inv{i}",
                lambda s, p=p, q=q, sp=sp, sq=sq: not (s.pc[p] == sp and s.pc[q] == sq),
            )
            lines.append(f"invariant inv{i}: not ({p} at {sp} and {q} at {sq})")
        else:
            v, c = rng.choice(vars_), rng.randrange(domain)
            if c == model.var_init[v]:
                c = (c + 1) % domain  # mostly avoid failing in the initial state
            model.invariant(f"inv{i}", lambda s, v=v, c=c: s.g[v] != c)
            lines.append(f"invariant inv{i}: {v} != {c}")

    model.description = "\n".join(lines)
    return model
