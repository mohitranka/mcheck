"""Two-phase commit with one coordinator and ``n`` participants.

Phase 1: every participant votes yes or no (a free choice). A participant
that votes no may abort at once. Phase 2: the coordinator decides commit if
every vote is yes, otherwise abort, and participants that voted yes follow
the decision.

variant="correct": the coordinator waits for all votes.
variant="hasty":   the coordinator decides from the first vote it sees, so
                   it can commit while another participant has aborted.
"""

from mcheck import Model


def build(n: int = 3, variant: str = "correct") -> Model:
    if variant not in ("correct", "hasty"):
        raise ValueError("variant must be 'correct' or 'hasty'")
    m = Model("two-phase commit", f"{n} participants, {variant}")
    m.var("votes", (None,) * n)
    m.var("decision", None)

    for i in range(n):
        p = m.process(f"part{i}", start="working", final=["committed", "aborted"])

        def vote(value, i=i):
            def update(g, l):
                votes = list(g["votes"])
                votes[i] = value
                g["votes"] = tuple(votes)
            return update

        p.action("working", "prepared", "vote_yes", update=vote("yes"))
        p.action("working", "aborted", "vote_no", update=vote("no"))
        p.action("prepared", "committed", "commit", guard=lambda g, l: g["decision"] == "commit")
        p.action("prepared", "aborted", "abort", guard=lambda g, l: g["decision"] == "abort")

    coord = m.process("coord", start="collecting", final=["decided"])
    if variant == "correct":
        ready = lambda votes: None not in votes  # noqa: E731
        commit_ok = lambda votes: all(v == "yes" for v in votes)  # noqa: E731
    else:
        ready = lambda votes: any(v is not None for v in votes)  # noqa: E731
        commit_ok = lambda votes: next(v for v in votes if v is not None) == "yes"  # noqa: E731
    coord.action("collecting", "decided", "decide_commit",
                 guard=lambda g, l: ready(g["votes"]) and commit_ok(g["votes"]),
                 update=lambda g, l: g.__setitem__("decision", "commit"))
    coord.action("collecting", "decided", "decide_abort",
                 guard=lambda g, l: ready(g["votes"]) and not commit_ok(g["votes"]),
                 update=lambda g, l: g.__setitem__("decision", "abort"))

    parts = [f"part{i}" for i in range(n)]
    m.invariant("agreement", lambda s: not (
        any(s.pc[p] == "committed" for p in parts) and any(s.pc[p] == "aborted" for p in parts)))
    m.invariant("no_commit_after_a_no", lambda s: not (
        s.g["decision"] == "commit" and "no" in s.g["votes"]))
    return m
