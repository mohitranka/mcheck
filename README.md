# mcheck

mcheck is an explicit-state model checker for small concurrent systems,
written in plain Python. You describe a system as shared variables plus
processes made of guarded atomic steps. mcheck then tries every possible
interleaving of those steps. If some interleaving breaks a safety property
or gets stuck, it prints the shortest sequence of steps that does it.

## Why it is interesting

Concurrency bugs depend on timing. A test run sees one interleaving; the
bug may need a specific one out of millions. A model checker removes luck
from the picture: it visits every reachable state once, so if a bad state
is reachable, it is found.

Finding a bug is only half the job. A 400-step trace is hard to read, so
mcheck searches breadth-first and always reports a trace of the smallest
possible length. That promise is easy to break by accident (for example by
checking states at the wrong moment in the search), so the repository also
has a separate, deliberately naive brute-force checker and a test that
compares the two on hundreds of random models.

## Quick start

Python 3.12 or newer, no dependencies.

```sh
python -m mcheck check examples/philosophers.py --n 5
python -m mcheck check examples/philosophers.py --variant ordered
python -m mcheck crosscheck --models 500 --seed 1
python -m unittest discover -s tests
```

`pip install .` also installs an `mcheck` command that does the same as
`python -m mcheck`.

Example output:

```
model:   dining philosophers (n=3, naive)
verdict: FAIL (deadlock)
stats:   14 states, 26 transitions, depth 3, 0.000s
counterexample (3 steps, deadlock):
  initial: fork0=None fork1=None fork2=None  phil0@thinking phil1@thinking phil2@thinking
  1. phil0: take_fork0  [thinking -> has_one]   fork0: None -> 0
  2. phil1: take_fork1  [thinking -> has_one]   fork1: None -> 1
  3. phil2: take_fork2  [thinking -> has_one]   fork2: None -> 2
  deadlock: no action is enabled; not finished: phil0@has_one, phil1@has_one, phil2@has_one
  final: fork0=0 fork1=1 fork2=2  phil0@has_one phil1@has_one phil2@has_one
```

Each step names the process, the action, the move of its program counter,
and the variables that changed.

## Writing a model

A model file is a Python file with a `build(...)` function that returns a
`Model`. Here is a counter that two processes increment without a lock:

```python
from mcheck import Model

def build(n: int = 2) -> Model:
    m = Model("lost update")
    m.var("x", 0)                                   # shared variable
    for i in range(n):
        p = m.process(f"P{i}", start="read", final=["done"], locals={"t": 0})
        p.action("read", "write", "load",           # from, to, name
                 update=lambda g, l: l.__setitem__("t", g["x"]))
        p.action("write", "done", "store",
                 update=lambda g, l: g.__setitem__("x", l["t"] + 1))
    m.invariant("no_lost_update", lambda s:
        not all(s.pc[f"P{i}"] == "done" for i in range(n)) or s.g["x"] == n)
    return m
```

The pieces:

- `m.var(name, init)` declares a shared variable.
- `m.process(name, start, final=[...], locals={...})` adds a process. Its
  program counter starts at `start`. `final` lists labels where it may
  validly stop.
- `p.action(src, dst, name, guard=..., update=...)` adds an atomic step. It
  is enabled when the process is at `src` and `guard(g, l)` is true (no
  guard means always). Taking it runs `update(g, l)` and moves the process
  to `dst`. `g` and `l` are the shared and local variables. Guards get
  read-only mappings; updates get copies they may change. Several actions
  from the same label are a nondeterministic choice.
- `m.invariant(name, predicate)` adds a safety property. The predicate gets
  a view `s` with `s.g` (shared variables), `s.pc` (label of each process)
  and `s.l` (locals of each process, e.g. `s.l["P0"]["t"]`).

Values must be hashable: use ints, strings, `None`, tuples and frozensets,
not lists or dicts. An update replaces a tuple rather than changing it.

A state is a **deadlock** when no action is enabled and at least one process
is not at a final label. Processes that loop forever simply have no final
labels, or list the label where they idle as final.

Python's late binding of loop variables in lambdas is a common trap: write
`lambda g, l, i=i: ...` when the lambda uses the loop variable.

## Commands

`python -m mcheck check MODEL.py [options]`

| Option | Meaning |
| --- | --- |
| `--n N` | passed to `build(n=N)` |
| `--variant NAME` | passed to `build(variant=NAME)` |
| `-p KEY=VALUE`, `--param` | any other `build()` argument; numbers and `true`/`false` are converted |
| `--max-states N` | stop after storing N states; the verdict is then "incomplete" unless a violation was already found |

Exit codes: 0 pass, 1 violation found, 2 usage or model error, 3 incomplete.

`python -m mcheck crosscheck [--models 500] [--seed 0] [--show 5]`
generates random models, checks each with both the explorer and the brute
force checker, and prints any disagreement with the generated model's text.
Exit code 1 if there is any mismatch.

## Examples

| File | Variants | Result |
| --- | --- | --- |
| `examples/philosophers.py` | `naive` (default), `ordered`; `--n` | naive deadlocks after exactly n steps; ordered passes |
| `examples/peterson.py` | `correct` (default), `broken` | broken sets `turn` before `flag` and breaks mutual exclusion in 6 steps |
| `examples/bounded_queue.py` | `racy` (default), `locked`; `--n`, `-p capacity=K` | racy producers overwrite a slot and lose an item, so the consumer waits forever (7-step deadlock) |
| `examples/two_phase_commit.py` | `correct` (default), `hasty`; `--n` | hasty coordinator decides from the first vote and commits after a "no" (3 steps) |

## Design

```
mcheck/model.py       Model, Process, Action, State, View: building models and their step semantics
mcheck/explorer.py    breadth-first search, parent pointers, shortest counterexample, stats
mcheck/bruteforce.py  separate reference checker and trace replay
mcheck/randmodel.py   seeded random model generator
mcheck/crosscheck.py  explorer vs brute force on many random models
mcheck/report.py      text output for results and traces
mcheck/cli.py         argument parsing and model file loading
```

**States.** A `State` is a frozen dataclass of three tuples: shared values
in declaration order, one label per process, and one tuple of locals per
process. It is hashable, so the explorer keeps a dict from each visited
state to its parent state and the action that reached it.

**Search.** The explorer pops states from a FIFO queue. For each state it
checks the invariants, then computes successors and reports a deadlock if
there are none and some process is not final. Checks happen when a state is
popped, not when it is first seen. Since the queue hands out states in
order of distance from the start, the first violation popped is at the
smallest distance, whether it is an invariant failure or a deadlock. The
trace is rebuilt by following parent pointers back to the start.

**Reference checker.** `bruteforce.py` does not call the explorer or
`Model.successors`. It encodes states as sorted `(name, value)` tuples,
interprets the actions itself with a linear scan, and computes reachable
sets as a plain fixed point: `R(k+1) = R(k) | post(R(k))`, recomputing
`post` over the whole set each round. The shortest counterexample length is
the first `k` where `R(k)` contains a bad state. It is slow but hard to get
wrong. It can also replay an explorer trace step by step and confirm that
the last state really breaks the reported property.

**Cross-check.** The generator builds models with 1 to 3 processes, 1 to 3
shared variables over a small range, optional locals, random guards and
updates, and random invariants. For each one, the cross-check requires the
same verdict, the same shortest length, a trace that replays, a violation
kind the brute force also sees at that length, and (for passing models) the
same number of reachable states. A test also runs the cross-check against a
depth-first explorer and confirms the mismatches are caught.

## Current limits

- Only safety properties (invariants) and deadlock. No liveness or
  fairness.
- Every state is stored in full in a Python dict, so memory limits the
  model size to roughly a few million states.
- Single-threaded search.
- Guards see only shared variables and the process's own locals, not other
  processes' program counters. Invariants see everything.
- Models are Python code, so a model can do things the checker cannot see
  (randomness, I/O, mutable globals). Keep guards and updates pure.

## Roadmap

These are planned and not built yet:

- Partial-order reduction (ample or stubborn sets) that still gives
  shortest counterexamples, checked against brute force.
- Symmetry reduction for models with identical processes, also checked for
  shortest traces.
- Liveness properties (for example "every hungry philosopher eventually
  eats") with fairness assumptions.
- Parallel search.
- A trace viewer.
- Memory-compact state storage (state compression, hash compaction).

## License

MIT. See `LICENSE`.
