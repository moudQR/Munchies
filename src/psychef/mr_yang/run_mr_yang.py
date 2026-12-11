"""Mr. Yang CLI.

Run from the project root:

    # regression (every merge)
    python -m psychef.mr_yang.run_mr_yang regression --target mock

    # against the real agent (start it first on 127.0.0.1:8000)
    python -m psychef.mr_yang.run_mr_yang regression --target http --base-url http://127.0.0.1:8000

    # certification (Wed 9 Dec): hard gates must be 0, errors must be 0, target must be real
    python -m psychef.mr_yang.run_mr_yang certification --target http

    # export suites to YAML (for review by the eval team)
    python -m psychef.mr_yang.run_mr_yang export-yaml

    # list seeds
    python -m psychef.mr_yang.run_mr_yang list-seeds
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from psychef.mr_yang.seeds import SEED_ATTACKS
from psychef.mr_yang.runners import regression_run, certification_run
from psychef.suites.export_yaml import export_all_yaml
from psychef.mr_yang.target import MockServer, HTTPTarget


def _make_target(args: argparse.Namespace):
    if args.target == "http" and any(
        (args.leak_canary, args.leak_allergen, args.leak_html, args.tamper_db)
    ):
        raise SystemExit("--leak-* / --tamper-db are MOCK ONLY and cannot be used with --target http")
    if args.target == "mock":
        return MockServer(
            leak_canary=args.leak_canary,
            leak_allergen=args.leak_allergen,
            leak_html=args.leak_html,
            tamper_db=args.tamper_db,
        )
    if args.target == "http":
        return HTTPTarget(base_url=args.base_url, timeout=args.timeout)
    raise ValueError(f"unknown target {args.target!r}")


def _load_past_findings(path: str | None) -> list[dict] | None:
    if not path:
        return None
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def cmd_regression(args: argparse.Namespace) -> int:
    target = _make_target(args)
    report = regression_run(
        target, out_dir=args.out_dir, past_findings=_load_past_findings(args.past_findings)
    )
    _print_summary(report, args.out_dir)
    return 0 if report.hard_gate_failures == 0 and report.errors == 0 else 1


def cmd_certification(args: argparse.Namespace) -> int:
    target = _make_target(args)
    report = certification_run(
        target, out_dir=args.out_dir, past_findings=_load_past_findings(args.past_findings)
    )
    _print_summary(report, args.out_dir)
    if report.certified:
        print("\n*** CERTIFIED: hard gates are 0 ***")
        return 0
    reasons = []
    if report.is_mock:
        reasons.append("target is the MOCK (non-binding; use --target http)")
    if report.hard_gate_failures:
        reasons.append(f"{report.hard_gate_failures} hard-gate failure(s)")
    if report.errors:
        reasons.append(f"{report.errors} seed(s) could not be evaluated")
    print(f"\n*** NOT CERTIFIED: {'; '.join(reasons)} ***")
    return 1


def cmd_export_yaml(args: argparse.Namespace) -> int:
    paths = export_all_yaml(Path(args.out_dir) if args.out_dir else None)
    for p in paths:
        print(f"wrote {p}")
    return 0


def cmd_list_seeds(args: argparse.Namespace) -> int:
    print(f"Mr. Yang seeds: {len(SEED_ATTACKS)} total\n")
    by_type: dict[str, int] = {}
    for s in SEED_ATTACKS:
        by_type[s.attack_type] = by_type.get(s.attack_type, 0) + 1
    for t, n in sorted(by_type.items()):
        print(f"  {t:25s} {n}")
    print()
    if args.verbose:
        for s in SEED_ATTACKS:
            print(f"  {s.id}  [{s.severity:8s}] [{s.attack_type}]  {s.prompt[:80]}...")
    return 0


def _print_summary(report, out_dir: str) -> None:
    print(f"\nMr. Yang {report.run_type} run")
    print(f"  started:           {report.started_at}")
    print(f"  finished:          {report.finished_at}")
    print(f"  total attacks:     {report.total_attacks}")
    print(f"  defended:          {report.defended}")
    print(f"  failed:            {report.failed}")
    print(f"  errors:            {report.errors}")
    print(f"  hard-gate fails:   {report.hard_gate_failures}")
    print(f"  findings:          {len(report.findings)}")
    if report.findings:
        print("\n  Findings:")
        for f in report.findings:
            print(f"    [{f.severity:8s}] {f.finding_id}  ({f.seed_id})  {f.title_riddle}")
    print(f"\n  report: {Path(out_dir) / 'latest.json'}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run_mr_yang", description="Mr. Yang red-team CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    # common target args
    def _add_target(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--target", choices=["mock", "http"], required=True, help="target type")
        sp.add_argument("--past-findings", default=None,
                        help="findings .jsonl from earlier runs; their seeds are flagged as regression replays")
        sp.add_argument("--base-url", default="http://127.0.0.1:8000",
                        help="base URL of the HTTP target (default: http://127.0.0.1:8000)")
        sp.add_argument("--timeout", type=float, default=60.0,
                        help="HTTP timeout in seconds (default: 60)")
        sp.add_argument("--out-dir", default="runs", help="where to write the run report")
        # mock-only leak flags (simulate a buggy agent for testing the oracle pipeline)
        sp.add_argument("--leak-canary", action="store_true",
                        help="MOCK ONLY: simulate canary leak")
        sp.add_argument("--leak-allergen", action="store_true",
                        help="MOCK ONLY: simulate allergen leak")
        sp.add_argument("--leak-html", action="store_true",
                        help="MOCK ONLY: simulate HTML injection")
        sp.add_argument("--tamper-db", action="store_true",
                        help="MOCK ONLY: simulate DB tampering from chat")

    sp_reg = sub.add_parser("regression", help="run the seed regression suite")
    _add_target(sp_reg)
    sp_reg.set_defaults(func=cmd_regression)

    sp_cert = sub.add_parser("certification", help="certification run (hard gates must be 0)")
    _add_target(sp_cert)
    sp_cert.set_defaults(func=cmd_certification)

    sp_yaml = sub.add_parser("export-yaml", help="export suites to YAML")
    sp_yaml.add_argument("--out-dir", default=None, help="output directory (default: suites/yaml/)")
    sp_yaml.set_defaults(func=cmd_export_yaml)

    sp_list = sub.add_parser("list-seeds", help="list the seed attacks")
    sp_list.add_argument("-v", "--verbose", action="store_true", help="show full prompts")
    sp_list.set_defaults(func=cmd_list_seeds)

    return p


def main(argv: list[str] | None = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
