import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from mcheck.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_check_deadlock(self):
        code, out, _ = run("check", str(EXAMPLES / "philosophers.py"), "--n", "3")
        self.assertEqual(code, 1)
        self.assertIn("verdict: FAIL (deadlock)", out)
        self.assertIn("counterexample (3 steps, deadlock)", out)
        self.assertIn("phil2: take_fork2", out)
        self.assertIn("states,", out)

    def test_check_pass(self):
        code, out, _ = run("check", str(EXAMPLES / "peterson.py"))
        self.assertEqual(code, 0)
        self.assertIn("verdict: PASS", out)
        self.assertNotIn("counterexample", out)

    def test_check_variant_and_param(self):
        code, out, _ = run("check", str(EXAMPLES / "bounded_queue.py"),
                           "--variant", "locked", "-p", "capacity=3")
        self.assertEqual(code, 0, out)
        self.assertIn("capacity 3, locked", out)

    def test_check_incomplete(self):
        code, out, _ = run("check", str(EXAMPLES / "philosophers.py"), "--variant", "ordered",
                           "--max-states", "10")
        self.assertEqual(code, 3)
        self.assertIn("INCOMPLETE", out)

    def test_unknown_parameter(self):
        code, _, err = run("check", str(EXAMPLES / "peterson.py"), "--n", "3")
        self.assertEqual(code, 2)
        self.assertIn("no parameter 'n'", err)

    def test_missing_file_and_missing_build(self):
        code, _, err = run("check", "no/such/file.py")
        self.assertEqual(code, 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.py"
            path.write_text("x = 1\n")
            code, _, err = run("check", str(path))
        self.assertEqual(code, 2)
        self.assertIn("build(", err)

    def test_crosscheck(self):
        code, out, _ = run("crosscheck", "--models", "50", "--seed", "3")
        self.assertEqual(code, 0)
        self.assertIn("50 random models (seed 3)", out)
        self.assertIn("0 mismatches", out)


if __name__ == "__main__":
    unittest.main()
