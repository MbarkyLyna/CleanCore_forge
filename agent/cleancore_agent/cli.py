"""python -m cleancore_agent "<requirement>" --name demo --abap [--provider mock|ollama]"""
import argparse

from .llm import get_provider
from .pipeline import run


def print_report(report):
    for i, steps in enumerate(report.attempts):
        print(f"\nattempt {i + 1}" + (" (first try)" if i == 0 else f" (retry {i})"))
        for s in steps:
            extra = f"  findings={s.findings}" if s.findings else ""
            print(f"  {'PASS' if s.ok else 'FAIL'}  {s.name}{extra}")
            if not s.ok and s.output:
                print("        " + s.output.replace("\n", "\n        ")[:600])
    print(f"\nresult: {'OK' if report.ok else 'FAILED'}  retries used: {report.retries_used}  "
          f"time: {report.seconds:.1f}s  provider: {report.provider}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cleancore-agent", description=__doc__)
    ap.add_argument("requirement", help="business requirement in natural language")
    ap.add_argument("--name", default="demo", help="output folder name under generated/")
    ap.add_argument("--abap", action="store_true", help="also generate an ABAP class with ABAP Unit tests")
    ap.add_argument("--provider", choices=["mock", "ollama"], default=None, help="default: $CLEANCORE_PROVIDER or mock")
    ap.add_argument("--retries", type=int, default=3)
    args = ap.parse_args(argv)

    report = run(args.requirement, args.name, get_provider(args.provider), args.abap, args.retries)
    print_report(report)
    return 0 if report.ok else 1
