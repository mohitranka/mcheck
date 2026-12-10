"""Peterson's mutual exclusion algorithm for two processes.

Each process loops: announce interest (flag), give way (turn), wait until
the other is not interested or it is our turn, enter the critical section,
then leave.

variant="correct": flag is set before turn. Mutual exclusion holds.
variant="broken":  turn is set before flag. Both processes can then be in
                   the critical section together.
"""

from mcheck import Model


def build(variant: str = "correct") -> Model:
    if variant not in ("correct", "broken"):
        raise ValueError("variant must be 'correct' or 'broken'")
    m = Model("peterson", variant)
    m.var("flag0", False)
    m.var("flag1", False)
    m.var("turn", 0)

    for i in (0, 1):
        j = 1 - i
        p = m.process(f"P{i}", start="idle", final=["idle"])

        def set_flag(g, l, i=i):
            g[f"flag{i}"] = True

        def give_turn(g, l, j=j):
            g["turn"] = j

        if variant == "correct":
            p.action("idle", "flagged", "set_flag", update=set_flag)
            p.action("flagged", "waiting", "give_turn", update=give_turn)
        else:
            p.action("idle", "flagged", "give_turn", update=give_turn)
            p.action("flagged", "waiting", "set_flag", update=set_flag)
        p.action(
            "waiting", "critical", "enter",
            guard=lambda g, l, i=i, j=j: not g[f"flag{j}"] or g["turn"] == i,
        )
        p.action("critical", "idle", "leave", update=lambda g, l, i=i: g.__setitem__(f"flag{i}", False))

    m.invariant("mutual_exclusion", lambda s: not (s.pc["P0"] == "critical" and s.pc["P1"] == "critical"))
    return m
