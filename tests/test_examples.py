"""The example models: every planted bug is found with a shortest trace."""

import unittest
from pathlib import Path

from mcheck import brute_force, explore
from mcheck.bruteforce import replay_problems
from mcheck.cli import load_model

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name, **params):
    return load_model(EXAMPLES / name, params)


class ExampleTests(unittest.TestCase):
    def check_fails(self, model, kind, length, prop=None):
        res = explore(model)
        self.assertEqual(res.verdict, "fail")
        cex = res.counterexample
        self.assertEqual(cex.kind, kind)
        self.assertEqual(cex.length, length)
        if prop:
            self.assertEqual(cex.property, prop)
        self.assertEqual(replay_problems(model, cex), [])
        ref = brute_force(model)
        self.assertEqual(ref.length, length, "brute force disagrees on the shortest length")
        return cex

    def check_passes(self, model):
        res = explore(model)
        self.assertEqual(res.verdict, "pass")
        ref = brute_force(model)
        self.assertTrue(ref.ok)
        self.assertEqual(res.states, ref.states)

    def test_philosophers_naive_deadlocks_after_n_steps(self):
        for n in (2, 3, 4, 5):
            with self.subTest(n=n):
                cex = self.check_fails(load("philosophers.py", n=n), "deadlock", n)
                self.assertTrue(all(pc == "has_one" for pc in cex.final_state.pcs))

    def test_philosophers_ordered_passes(self):
        for n in (2, 3, 5):
            with self.subTest(n=n):
                self.check_passes(load("philosophers.py", n=n, variant="ordered"))

    def test_peterson(self):
        self.check_passes(load("peterson.py"))
        self.check_fails(load("peterson.py", variant="broken"), "invariant", 6, "mutual_exclusion")

    def test_bounded_queue_race(self):
        cex = self.check_fails(load("bounded_queue.py"), "deadlock", 7)
        self.assertEqual(cex.final_state.pcs[-1], "waiting", "the consumer is the one stuck")
        self.check_passes(load("bounded_queue.py", variant="locked"))
        self.check_passes(load("bounded_queue.py", n=3, capacity=2, variant="locked"))

    def test_two_phase_commit(self):
        self.check_passes(load("two_phase_commit.py"))
        self.check_passes(load("two_phase_commit.py", n=2))
        self.check_fails(load("two_phase_commit.py", variant="hasty"), "invariant", 3,
                         "no_commit_after_a_no")


if __name__ == "__main__":
    unittest.main()
