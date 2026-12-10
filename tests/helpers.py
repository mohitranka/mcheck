"""Small models shared by several test modules."""

from mcheck import Model


def lost_update(n: int = 2) -> Model:
    """n processes each do x := x + 1 in two steps (read, then write)."""
    m = Model("lost update")
    m.var("x", 0)
    for i in range(n):
        p = m.process(f"P{i}", start="read", final=["done"], locals={"t": 0})
        p.action("read", "write", update=lambda g, l: l.__setitem__("t", g["x"]))
        p.action("write", "done", update=lambda g, l: g.__setitem__("x", l["t"] + 1))
    m.invariant("no_lost_update", lambda s: not (
        all(s.pc[f"P{i}"] == "done" for i in range(n)) and s.g["x"] != n))
    return m


def two_locks() -> Model:
    """Two processes take two locks in opposite order: classic deadlock."""
    m = Model("two locks")
    m.var("a", None)
    m.var("b", None)
    for name, first, second in (("P", "a", "b"), ("Q", "b", "a")):
        p = m.process(name, start="s0", final=["done"])
        p.action("s0", "s1", f"take_{first}", guard=lambda g, l, k=first: g[k] is None,
                 update=lambda g, l, k=first, n=name: g.__setitem__(k, n))
        p.action("s1", "s2", f"take_{second}", guard=lambda g, l, k=second: g[k] is None,
                 update=lambda g, l, k=second, n=name: g.__setitem__(k, n))
        p.action("s2", "done", "release",
                 update=lambda g, l: g.update(a=None, b=None))
    return m
