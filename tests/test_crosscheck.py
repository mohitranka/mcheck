import random
import time
import unittest

from mcheck import brute_force
from mcheck.crosscheck import crosscheck, model_seed
from mcheck.explorer import Counterexample, Result, Step
from mcheck.model import Model
from mcheck.randmodel import random_model


def depth_first(model: Model) -> Result:
    """A deliberately wrong explorer: depth-first, so traces are not shortest."""
    start = time.perf_counter()
    init = model.initial_state()
    seen = {init}
    stack = [(init, [])]
    transitions = 0
    while stack:
        state, path = stack.pop()
        broken = model.violated_invariant(state)
        succs = model.successors(state)
        kind = "invariant" if broken else ("deadlock" if not succs and not model.all_final(state) else None)
        if kind:
            cex = Counterexample(kind, broken, init, path)
            return Result(model.name, cex, True, len(seen), transitions, len(path), 0.0)
        for action, nxt in succs:
            transitions += 1
            if nxt not in seen:
                seen.add(nxt)
                stack.append((nxt, path + [Step(action, nxt)]))
    return Result(model.name, None, True, len(seen), transitions, 0, time.perf_counter() - start)


class CrossCheckTests(unittest.TestCase):
    def test_explorer_matches_brute_force_on_random_models(self):
        report = crosscheck(models=400, seed=7)
        details = "\n\n".join(f"{m.reason}\n{m.description}" for m in report.mismatches[:3])
        self.assertEqual(report.mismatches, [], details)
        self.assertEqual(report.checked, 400)
        # The generator should give a useful mix of both outcomes.
        self.assertGreater(report.passed, 50)
        self.assertGreater(report.failed, 50)

    def test_generator_is_deterministic(self):
        a = random_model(random.Random(model_seed(3, 11)))
        b = random_model(random.Random(model_seed(3, 11)))
        self.assertEqual(a.description, b.description)

    def test_generator_reaches_long_traces(self):
        lengths = [brute_force(random_model(random.Random(i))).length for i in range(400)]
        self.assertGreaterEqual(max(n for n in lengths if n is not None), 5)

    def test_crosscheck_catches_a_non_shortest_explorer(self):
        report = crosscheck(models=300, seed=1, explorer=depth_first)
        self.assertTrue(report.mismatches)
        self.assertTrue(any("trace length differs" in m.reason for m in report.mismatches))


if __name__ == "__main__":
    unittest.main()
