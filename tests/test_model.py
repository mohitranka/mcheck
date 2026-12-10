import unittest

from mcheck import Model, ModelError


class BuildTests(unittest.TestCase):
    def test_duplicate_names_rejected(self):
        m = Model("m")
        m.var("x", 0)
        with self.assertRaises(ModelError):
            m.var("x", 1)
        p = m.process("P", "s0")
        with self.assertRaises(ModelError):
            m.process("P", "s0")
        p.action("s0", "s1", "go")
        with self.assertRaises(ModelError):
            p.action("s1", "s0", "go")
        m.invariant("i", lambda s: True)
        with self.assertRaises(ModelError):
            m.invariant("i", lambda s: True)

    def test_unhashable_initial_value_rejected(self):
        m = Model("m")
        with self.assertRaises(ModelError):
            m.var("x", [1, 2])
        with self.assertRaises(ModelError):
            m.process("P", "s0", locals={"t": {}})

    def test_model_without_processes_rejected(self):
        with self.assertRaises(ModelError):
            Model("empty").initial_state()

    def test_frozen_after_use(self):
        m = Model("m")
        p = m.process("P", "s0")
        m.initial_state()
        with self.assertRaises(ModelError):
            m.var("x", 0)
        with self.assertRaises(ModelError):
            p.action("s0", "s1")

    def test_default_action_name(self):
        m = Model("m")
        a = m.process("P", "s0").action("s0", "s1")
        self.assertEqual(a.label, "P.s0->s1")


class SemanticsTests(unittest.TestCase):
    def test_successors_follow_guards_and_updates(self):
        m = Model("m")
        m.var("x", 0)
        p = m.process("P", "s0", locals={"t": 5})
        p.action("s0", "s1", "inc", guard=lambda g, l: g["x"] == 0,
                 update=lambda g, l: g.__setitem__("x", g["x"] + l["t"]))
        p.action("s0", "s2", "blocked", guard=lambda g, l: g["x"] == 1)
        init = m.initial_state()
        succs = m.successors(init)
        self.assertEqual([a.name for a, _ in succs], ["inc"])
        nxt = succs[0][1]
        self.assertEqual(nxt.vars, (5,))
        self.assertEqual(nxt.pcs, ("s1",))
        self.assertEqual(init.vars, (0,), "the old state must not change")

    def test_nondeterministic_choice_gives_several_successors(self):
        m = Model("m")
        p = m.process("P", "s0")
        p.action("s0", "a")
        p.action("s0", "b")
        self.assertEqual({s.pcs for _, s in m.successors(m.initial_state())}, {("a",), ("b",)})

    def test_interleaving_of_processes(self):
        m = Model("m")
        for name in ("P", "Q"):
            m.process(name, "s0").action("s0", "s1")
        succs = m.successors(m.initial_state())
        self.assertEqual({s.pcs for _, s in succs}, {("s1", "s0"), ("s0", "s1")})

    def test_states_are_hashable_and_equal_by_value(self):
        m = Model("m")
        m.var("x", (1, 2))
        m.process("P", "s0").action("s0", "s0")
        init = m.initial_state()
        (_, again), = m.successors(init)
        self.assertEqual(init, again)
        self.assertEqual(len({init, again}), 1)

    def test_update_storing_unhashable_value_is_reported(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s1", "bad", update=lambda g, l: g.__setitem__("x", [1]))
        with self.assertRaisesRegex(ModelError, "P.bad"):
            m.successors(m.initial_state())

    def test_update_adding_variable_is_reported(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s1", "bad", update=lambda g, l: g.__setitem__("y", 1))
        with self.assertRaisesRegex(ModelError, "added or removed"):
            m.successors(m.initial_state())

    def test_guard_cannot_write_and_errors_are_wrapped(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s1", "bad", guard=lambda g, l: g.__setitem__("x", 1))
        with self.assertRaisesRegex(ModelError, "guard of P.bad"):
            m.successors(m.initial_state())

    def test_invariants_and_final_labels(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0", final=["s0"])
        m.invariant("ok", lambda s: True)
        m.invariant("x_positive", lambda s: s.g["x"] > 0)
        init = m.initial_state()
        self.assertEqual(m.violated_invariant(init), "x_positive")
        self.assertTrue(m.all_final(init))

    def test_view_gives_names(self):
        m = Model("m")
        m.var("x", 3)
        m.process("P", "s0", locals={"t": 7})
        v = m.view(m.initial_state())
        self.assertEqual((v.g["x"], v.pc["P"], v.l["P"]["t"]), (3, "s0", 7))


if __name__ == "__main__":
    unittest.main()
