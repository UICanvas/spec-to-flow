from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .generator import FlawedGenerator, TemplateGenerator
from .loop import run
from .spec import extract_operations, load_spec
from .validator import validate


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="specgen")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate flows from an OpenAPI spec")
    g.add_argument("spec")
    g.add_argument("-o", "--output", default=None)
    g.add_argument("--max-iters", type=int, default=3)
    g.add_argument("--demo-flawed", action="store_true", help="use a deliberately buggy generator to show the repair loop")
    g.add_argument("--llm", action="store_true", help="use an OpenAI-compatible LLM (needs OPENAI_API_KEY)")

    v = sub.add_parser("validate", help="validate an existing flow XML against a spec")
    v.add_argument("spec")
    v.add_argument("xml")

    s = sub.add_parser("serve", help="start the local browser interface")
    s.add_argument("--port", type=int, default=8000)

    args = ap.parse_args(argv)
    if args.cmd == "serve":
        from .web import serve

        try:
            serve(args.port)
        except KeyboardInterrupt:
            print("\nStopping specgen server.", file=sys.stderr)
        except OSError as e:
            print(f"Could not start local server: {e}", file=sys.stderr)
            return 2
        return 0

    ops = extract_operations(load_spec(args.spec))

    if args.cmd == "validate":
        issues = validate(Path(args.xml).read_text(encoding="utf-8"), ops)
        for i in issues:
            print(i)
        print("OK" if not issues else f"{len(issues)} issue(s)")
        return 0 if not issues else 1

    if args.llm:
        if not os.getenv("OPENAI_API_KEY"):
            print("OPENAI_API_KEY not set", file=sys.stderr)
            return 2
        from .llm import LLMGenerator

        gen = LLMGenerator()
    else:
        gen = FlawedGenerator() if args.demo_flawed else TemplateGenerator()

    res = run(ops, gen, args.max_iters)
    print(f"{len(ops)} operations parsed")
    for n, found in enumerate(res.history, 1):
        print(f"iteration {n}: {len(found)} issue(s)")
        for i in found:
            print(f"  - {i}")
    print("RESULT:", "valid" if res.ok else "still has issues")
    if args.output:
        Path(args.output).write_text(res.xml, encoding="utf-8")
        print(f"written to {args.output}")
    else:
        print(res.xml)
    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
