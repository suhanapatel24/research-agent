"""python -m research "question" | python -m research --resume RUN_ID | --show RUN_ID"""
import argparse
import asyncio

from .agent import report_run, research
from .ledger import Ledger


def render(run_id: str, report: dict) -> str:
    lines = [f"Run {run_id}: {report['status']}", f"Question: {report['question']}", ""]
    for n, c in enumerate(report["claims"], 1):
        lines += [f"{n}. {c['claim']}", f'   "{c["quote"]}"', f"   {c['title']} - {c['url']}"]
    for name in ("limitations", "unresolved"):
        if report[name]:
            lines += ["", name.title() + ":"] + [f"- {x}" for x in report[name]]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="research")
    parser.add_argument("question", nargs="?")
    parser.add_argument("--resume", metavar="RUN_ID", help="write the report for a run that already has evidence")
    parser.add_argument("--show", metavar="RUN_ID", help="print the tool calls of a run")
    parser.add_argument("--db", default="research.db")
    args = parser.parse_args()
    ledger = Ledger(args.db)
    if args.show:
        for s in ledger.steps(args.show):
            print(s["n"], s["tool"], s["args"], "ok" if s["ok"] else "FAILED", s["observation"][:150])
    elif args.resume:
        print(render(args.resume, report_run(ledger, args.resume)))
    elif args.question:
        print(render(*asyncio.run(research(args.question, ledger))))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
