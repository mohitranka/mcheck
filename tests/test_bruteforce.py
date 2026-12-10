import unittest
from dataclasses import replace

from mcheck import Model, brute_force, explore
from mcheck.bruteforce import replay_problems

from helpers import lost_update, two_locks


class BruteForceTests(unittest.TestCase):
    def test_agrees_on_hand_models(self):
        for m in (lost_update(2), lost_update(3), two_locks()):
            with self.subTest(m.name):
                res, ref = explore(m), brute_force(m)
                self.assertFalse(ref.ok)
                self.assertEqual(res.counterexample.length, ref.length)
                self.assertIn(res.counterexample.kind, ref.kinds)

    def test_pass_counts_every_state(self):
        m = Model("m")
        m.var("x", 0)
        m.process("P", "s0").action("s0", "s0", update=lambda g, l: g.__setitem__("x", (g["x"] + 1) % 4))
        ref = brute_force(m)
        self.assertTrue(ref.ok)
        self.assertEqual(ref.states, 4)
        self.assertEqual(explore(m).states, 4)

    def test_replay_accepts_real_trace(self):
        m = lost_update(2)
        self.assertEqual(replay_problems(m, explore(m).counterexample), [])

    def test_replay_rejects_tampered_trace(self):
        m = lost_update(2)
        cex = explore(m).counterexample
        dropped = replace(cex, steps=cex.steps[1:])
        self.assertTrue(replay_problems(m, dropped))
        wrong_kind = replace(cex, kind="deadlock")
        self.assertTrue(replay_problems(m, wrong_kind))
        truncated = replace(cex, steps=cex.steps[:-1])
        self.assertTrue(replay_problems(m, truncated))


if __name__ == "__main__":
    unittest.main()
