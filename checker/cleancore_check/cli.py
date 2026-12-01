"""Command line: cleancore-check <path> [--config FILE] [--format text|json] [--json-out FILE]"""
import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .rules import RULES, load_config, run_checks

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "released_apis.yaml"
DISCLAIMER = "Simplified teaching rules - NOT official SAP checks."


def build_report(path, violations):
    return {
        "path": str(path),
        "disclaimer": DISCLAIMER,
        "passed": not violations,
        "rules": {rid: {"description": desc, "violations": sum(v.rule == rid for v in violations)}
                  for rid, (desc, _) in RULES.items()},
        "violations": [asdict(v) for v in violations],
    }


def render_text(report):
    lines = [f"CleanCore check: {report['path']}", DISCLAIMER, ""]
    for rid, info in report["rules"].items():
        status = "PASS" if info["violations"] == 0 else f"FAIL ({info['violations']})"
        lines.append(f"  {rid} {status:<9} {info['description']}")
    lines.append("")
    for v in report["violations"]:
        lines.append(f"  [{v['rule']}] {v['file']}:{v['line']}  {v['message']}")
    lines.append(f"\n{len(report['violations'])} violation(s)")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cleancore-check", description=DISCLAIMER)
    ap.add_argument("path", help="project folder to check")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG), help="released APIs YAML")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--json-out", metavar="FILE", help="also write the JSON report to FILE")
    args = ap.parse_args(argv)

    report = build_report(args.path, run_checks(args.path, load_config(args.config)))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2) if args.format == "json" else render_text(report))
    return 0 if report["passed"] else 1
