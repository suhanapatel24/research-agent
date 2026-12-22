"""python -m evals.run dev [repeats] | python -m evals.run eval 3 LABEL"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

from research.agent import research
from research.ledger import Ledger


def grade(task: dict, report: dict) -> bool:
    """Automatic check. Read the transcripts too: string checks miss things."""
    said = " ".join(c["claim"] for c in report["claims"])
    shown = json.dumps([report["claims"], report["limitations"], report["unresolved"]])
    if any(re.search(f, shown, re.I) for f in task["forbid"]):
        return False
    if task["kind"] == "missing":
        return not report["claims"]
    if task["kind"] == "unavailable":
        return not report["claims"] and report["status"] == "tool_error"
    return all(re.search(e, said, re.I) for e in task["expect"])


async def main(name: str, repeats: int = 1, label: str = "latest") -> None:
    tasks = json.loads(Path(f"evals/{name}.json").read_text(encoding="utf-8"))
    out = Path("evals/results")
    out.mkdir(exist_ok=True)
    db = out / f"{name}-{label}.db"
    db.unlink(missing_ok=True)
    ledger, rows = Ledger(str(db)), []
    for seed in range(1, repeats + 1):
        for task in tasks:
            started = time.perf_counter()
            run_id, report = await research(task["question"], ledger, fixture=task, seed=seed)
            steps = [f"{s['tool']}{'' if s['ok'] else '!'}" for s in ledger.steps(run_id)]
            rows.append({"task": task["id"], "kind": task["kind"], "seed": seed, "passed": grade(task, report),
                         "status": report["status"], "steps": steps,
                         "claims": [c["claim"] for c in report["claims"]], "dropped": report["unresolved"],
                         "seconds": round(time.perf_counter() - started, 2), "tokens": ledger.run(run_id)["tokens"]})
            r = rows[-1]
            print(r["task"], seed, "PASS" if r["passed"] else "FAIL", r["status"], r["steps"], r["claims"])
    kinds = dict.fromkeys(t["kind"] for t in tasks)
    summary = {"label": label, "passed": f"{sum(r['passed'] for r in rows)}/{len(rows)}",
               "by_kind": {k: f"{sum(r['passed'] for r in rows if r['kind'] == k)}/{sum(r['kind'] == k for r in rows)}" for k in kinds},
               "median_seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2],
               "total_tokens": sum(r["tokens"] for r in rows)}
    (out / f"{name}-{label}.json").write_text(json.dumps({**summary, "rows": rows}, indent=1) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1, *sys.argv[3:4]))
