"""Dining philosophers.

``n`` philosophers sit at a round table with one fork between each pair.
Philosopher i needs fork i (left) and fork (i+1) % n (right) to eat.

variant="naive":   everyone picks up the left fork first. When all of them
                   hold their left fork, nobody can continue: a deadlock
                   after exactly n steps.
variant="ordered": everyone picks up the lower-numbered fork first, which
                   breaks the cycle of waiting. No deadlock.
"""

from mcheck import Model

FREE = None


def build(n: int = 5, variant: str = "naive") -> Model:
    if n < 2:
        raise ValueError("need at least 2 philosophers")
    if variant not in ("naive", "ordered"):
        raise ValueError("variant must be 'naive' or 'ordered'")
    m = Model("dining philosophers", f"n={n}, {variant}")
    for f in range(n):
        m.var(f"fork{f}", FREE)  # holder's number, or None when free

    for i in range(n):
        left, right = i, (i + 1) % n
        first, second = (left, right)
        if variant == "ordered":
            first, second = min(left, right), max(left, right)
        p = m.process(f"phil{i}", start="thinking")

        def free(fork):
            return lambda g, l: g[f"fork{fork}"] is FREE

        def take(fork, who=i):
            return lambda g, l: g.__setitem__(f"fork{fork}", who)

        def put_both(g, l, a=first, b=second):
            g[f"fork{a}"] = FREE
            g[f"fork{b}"] = FREE

        p.action("thinking", "has_one", f"take_fork{first}", guard=free(first), update=take(first))
        p.action("has_one", "eating", f"take_fork{second}", guard=free(second), update=take(second))
        p.action("eating", "thinking", "put_forks", update=put_both)

    def eaters_hold_forks(s):
        for i in range(n):
            if s.pc[f"phil{i}"] == "eating":
                if s.g[f"fork{i}"] != i or s.g[f"fork{(i + 1) % n}"] != i:
                    return False
        return True

    m.invariant("eaters_hold_both_forks", eaters_hold_forks)
    return m
