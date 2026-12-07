"""python -m cleancore_agent "<requirement>" --name demo --provider anthropic|ollama [--abap] [--contract FILE]"""
import argparse
import json
import sys

from .contract import Contract
from .errors import ProviderConfigError
from .llm import PROVIDERS, get_provider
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
    ap.add_argument("--name", default="demo", help="output folder name under generated/ (a-z 0-9 _ -)")
    ap.add_argument("--abap", action="store_true", help="also generate an ABAP class with ABAP Unit tests")
    ap.add_argument("--provider", choices=sorted(PROVIDERS), default=None, help="default: $CLEANCORE_PROVIDER (required)")
    ap.add_argument("--contract", metavar="FILE", help="JSON contract {entity, approve, reject, threshold[, currency]}; "
                    "enables the independent acceptance test")
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--allow-host-execution", action="store_true",
                    help="run the model's code on this machine. Only inside a container/VM without secrets or network")
    args = ap.parse_args(argv)

    try:
        contract = Contract.from_dict(json.load(open(args.contract, encoding="utf-8"))) if args.contract else None
        report = run(args.requirement, args.name, get_provider(args.provider), args.abap, args.retries,
                     contract=contract, allow_host_execution=args.allow_host_execution)
    except (ProviderConfigError, PermissionError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print_report(report)
    return 0 if report.ok else 1
