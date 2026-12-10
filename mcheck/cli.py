"""Command-line interface: ``python -m mcheck check|crosscheck``."""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import sys
from pathlib import Path
from typing import Any, Sequence

from .crosscheck import crosscheck
from .explorer import explore
from .model import Model, ModelError
from .report import format_result


class UsageError(Exception):
    pass


def _parse_value(text: str) -> Any:
    for conv in (int, float):
        try:
            return conv(text)
        except ValueError:
            pass
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    return text


def load_model(path: str | Path, params: dict[str, Any]) -> Model:
    """Import a model file and call its ``build(**params)`` function."""
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"no such model file: {path}")
    spec = importlib.util.spec_from_file_location(f"mcheck_model_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    build = getattr(module, "build", None)
    if not callable(build):
        raise UsageError(f"{path} must define a build(...) function that returns a Model")
    accepted = inspect.signature(build).parameters
    takes_kwargs = any(p.kind is p.VAR_KEYWORD for p in accepted.values())
    for key in params:
        if key not in accepted and not takes_kwargs:
            names = ", ".join(accepted) or "none"
            raise UsageError(f"{path.name}: build() has no parameter {key!r} (parameters: {names})")
    model = build(**params)
    if not isinstance(model, Model):
        raise UsageError(f"{path.name}: build() returned {type(model).__name__}, not a Model")
    return model


def _cmd_check(args: argparse.Namespace) -> int:
    params: dict[str, Any] = {}
    if args.n is not None:
        params["n"] = args.n
    if args.variant is not None:
        params["variant"] = args.variant
    for item in args.param:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise UsageError(f"--param expects KEY=VALUE, got {item!r}")
        params[key] = _parse_value(value)
    model = load_model(args.model, params)
    result = explore(model, max_states=args.max_states)
    print(format_result(model, result))
    return {"pass": 0, "fail": 1}.get(result.verdict, 3)


def _cmd_crosscheck(args: argparse.Namespace) -> int:
    report = crosscheck(models=args.models, seed=args.seed)
    print(
        f"crosscheck: {report.checked} random models (seed {args.seed}), "
        f"{report.passed} pass, {report.failed} fail, "
        f"{len(report.mismatches)} mismatches, {report.seconds:.2f}s"
    )
    for m in report.mismatches[: args.show]:
        print(f"\nmodel #{m.index} (model seed {m.seed}): {m.reason}")
        print("  " + m.description.replace("\n", "\n  "))
    return 1 if report.mismatches else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mcheck",
        description="Explicit-state model checker for small concurrent models.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="check a model file")
    check.add_argument("model", help="Python file defining build(...) -> Model")
    check.add_argument("--n", type=int, help="size parameter passed to build(n=...)")
    check.add_argument("--variant", help="variant name passed to build(variant=...)")
    check.add_argument(
        "--param", "-p", action="append", default=[], metavar="KEY=VALUE",
        help="extra build() argument; may be repeated",
    )
    check.add_argument("--max-states", type=int, help="stop after storing this many states")
    check.set_defaults(func=_cmd_check)

    cross = sub.add_parser("crosscheck", help="compare explorer and brute force on random models")
    cross.add_argument("--models", type=int, default=500, help="number of models (default 500)")
    cross.add_argument("--seed", type=int, default=0, help="run seed (default 0)")
    cross.add_argument("--show", type=int, default=5, help="mismatches to print (default 5)")
    cross.set_defaults(func=_cmd_crosscheck)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Exit codes: 0 pass, 1 violation or mismatch, 2 usage or model error, 3 incomplete."""
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (UsageError, ModelError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
