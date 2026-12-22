"""The evidence ledger: what was asked, every tool call, the pages read and the report."""
import json
import sqlite3
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, question TEXT, status TEXT,
    started REAL, seconds REAL, report TEXT, tokens INTEGER);
CREATE TABLE IF NOT EXISTS steps (run_id TEXT, n INTEGER, tool TEXT, args TEXT, ok INTEGER, observation TEXT);
CREATE TABLE IF NOT EXISTS evidence (run_id TEXT, source_id TEXT, title TEXT, url TEXT, text TEXT,
    PRIMARY KEY (run_id, source_id));
"""


class Ledger:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def start(self, question: str) -> str:
        run_id = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO runs VALUES (?,?,?,?,NULL,NULL,0)",
                            (run_id, question, "gathering", time.time()))
        return run_id

    def step(self, run_id: str, tool: str, args: str, raw: str) -> None:
        """Record a tool result. Successful page reads also become evidence."""
        try:
            data = json.loads(raw)
            ok, result = bool(data["ok"]), data.get("result")
        except (ValueError, KeyError, TypeError):
            ok, result = False, None
        with self.db:
            n = self.db.execute("SELECT COUNT(*) FROM steps WHERE run_id=?", (run_id,)).fetchone()[0] + 1
            self.db.execute("INSERT INTO steps VALUES (?,?,?,?,?,?)", (run_id, n, tool, args, ok, raw[:4000]))
            if ok and tool == "fetch_page":
                self.db.execute("INSERT OR REPLACE INTO evidence VALUES (?,?,?,?,?)",
                                (run_id, result["id"], result["title"], result["url"], result["text"]))

    def set_status(self, run_id: str, status: str) -> None:
        with self.db:
            self.db.execute("UPDATE runs SET status=? WHERE id=?", (status, run_id))

    def finish(self, run_id: str, report: dict, tokens: int) -> None:
        with self.db:
            self.db.execute("UPDATE runs SET status=?, seconds=?-started, report=?, tokens=? WHERE id=?",
                            (report["status"], time.time(), json.dumps(report), tokens, run_id))

    def run(self, run_id: str):
        row = self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(f"no run {run_id}")
        return row

    def steps(self, run_id: str) -> list:
        return self.db.execute("SELECT * FROM steps WHERE run_id=? ORDER BY n", (run_id,)).fetchall()

    def evidence(self, run_id: str) -> list:
        return self.db.execute("SELECT * FROM evidence WHERE run_id=? ORDER BY source_id", (run_id,)).fetchall()
