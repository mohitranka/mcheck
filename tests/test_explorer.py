import unittest

from mcheck import Model, explore
from mcheck.explorer import DEADLOCK, INVARIANT

from helpers import lost_update, two_locks


class ExplorerTests(unittest.TestCase):
    def test_lost_update_found_with_shortest_trace(self):
        res = explore(lost_update(2))
        self.assertEqual(res.verdict, "fail")
        cex = res.counterexample
        self.assertEqual((cex.kind, cex.property), (INVARIANT, "no_lost_update"))
        # Both reads must come before both writes: 4 steps is the minimum.
        self.assertEqual(cex.length, 4)
        self.assertEqual([s.action.name for s in cex.steps[:2]], ["read->write"] * 2)
        self.assertEqual(cex.final_state.vars, (1,))

    def test_trace_is_a_real_path(self):
        m = lost_update(3)
        cex = explore(m).counterexample
        state = cex.initial
        for step in cex.steps:
            self.assertIn((step.action, step.state), m.successors(state))
            state = step.state

    def test_deadlock_found(self):
        res = explore(two_locks())
        cex = res.counterexample
        self.assertEqual(cex.kind, DEADLOCK)
        self.assertEqual(cex.length, 2)
        self.assertEqual(cex.final_state.pcs, ("s1", "s1"))

    def test_termination_in_final_labels_is_not_deadlock(self):
        m = Model("m")
        m.process("P", "s0", final=["end"]).action("s0", "end")
        res = explore(m)
        self.assertTrue(res.ok)
        self.assertEqual((res.states, res.transitions), (2, 1))

    def test_stuck_outside_final_labels_is_deadlock(self):
        m = Model("m")
        m.process("P", "s0", final=["end"]).action("s0", "stuck")
        cex = explore(m).counterexample
        self.assertEqual((cex.kind, cex.length), (DEADLOCK, 1))

    def test_violation_in_initial_state(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s0")
        m.invariant("x_is_one", lambda s: s.g["x"] == 1)
        cex = explore(m).counterexample
        self.assertEqual(cex.length, 0)
        self.assertEqual(cex.final_state, cex.initial)

    def test_shortest_path_preferred_over_first_declared(self):
        # The first action leads to the bad state the long way round.
        m = Model("m")
        m.var("x", 0)
        p = m.process("P", "s0")
        p.action("s0", "a1", "long")
        p.action("a1", "a2")
        p.action("a2", "bad")
        p.action("s0", "bad", "short")
        p.action("bad", "bad")
        m.invariant("not_bad", lambda s: s.pc["P"] != "bad")
        cex = explore(m).counterexample
        self.assertEqual([s.action.name for s in cex.steps], ["short"])

    def test_deadlock_at_lower_depth_beats_invariant_deeper(self):
        # "a" is expanded before "dead" (declaration order), and its successor
        # breaks the invariant. The deadlock at depth 1 must still win.
        m = Model("m")
        p = m.process("P", "s0")
        p.action("s0", "a")
        p.action("s0", "dead")
        p.action("a", "bad")
        p.action("bad", "bad")
        m.invariant("not_bad", lambda s: s.pc["P"] != "bad")
        cex = explore(m).counterexample
        self.assertEqual((cex.kind, cex.length), (DEADLOCK, 1))

    def test_max_states_gives_incomplete(self):
        m = Model("counter")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s0", update=lambda g, l: g.__setitem__("x", g["x"] + 1))
        res = explore(m, max_states=50)
        self.assertEqual(res.verdict, "incomplete")
        self.assertFalse(res.ok)
        self.assertEqual(res.states, 50)

    def test_stats(self):
        res = explore(lost_update(2))
        self.assertGreater(res.states, 1)
        self.assertGreaterEqual(res.transitions, res.states - 1)
        self.assertGreaterEqual(res.seconds, 0)
        self.assertEqual(res.depth, 4)


if __name__ == "__main__":
    unittest.main()
