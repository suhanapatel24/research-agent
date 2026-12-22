"""Five topics one after another, then all at once: python -m evals.parallel"""
import asyncio
import json
import tempfile
import time
from pathlib import Path

from research.agent import research
from research.ledger import Ledger

from .run import grade

TOPICS = ["o1", "o2", "o3", "c2", "i3"]


async def main() -> None:
    tasks = {t["id"]: t for t in json.loads(Path("evals/eval.json").read_text(encoding="utf-8"))}
    ledger = Ledger(str(Path(tempfile.mkdtemp()) / "parallel.db"))

    async def one(task):
        _, report = await research(task["question"], ledger, fixture=task)
        return grade(task, report)

    await one(tasks["o1"])  # load the model before timing
    results = {}
    started = time.perf_counter()
    passed = [await one(tasks[i]) for i in TOPICS]
    results["sequential"] = {"seconds": round(time.perf_counter() - started, 1), "passed": f"{sum(passed)}/5"}
    started = time.perf_counter()
    passed = await asyncio.gather(*(one(tasks[i]) for i in TOPICS))
    results["parallel"] = {"seconds": round(time.perf_counter() - started, 1), "passed": f"{sum(passed)}/5"}
    Path("evals/results/parallel.json").write_text(json.dumps(results, indent=1) + "\n")
    print(json.dumps(results))


if __name__ == "__main__":
    asyncio.run(main())
