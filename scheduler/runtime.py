import json
import logging
import sqlite3
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from threading import Lock, Thread
from time import monotonic, sleep
from uuid import uuid4

from .engine import POOL, Engine

logger = logging.getLogger("scheduler")


class Records:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL)"
            )
            db.execute("""UPDATE runs SET data=json_set(data,'$.state','interrupted')
                WHERE json_extract(data,'$.state')='active'""")

    def save(self, snapshot):
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO runs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                (snapshot["id"], json.dumps(snapshot)),
            )

    def get(self, key=None):
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT data FROM runs ORDER BY rowid DESC LIMIT 1"
                if key is None
                else "SELECT data FROM runs WHERE id=?",
                () if key is None else (key,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def recent(self):
        with sqlite3.connect(self.path) as db:
            return [
                {"id": k, "policy": p, "state": s}
                for k, p, s in db.execute(
                    "SELECT id,json_extract(data,'$.policy'),json_extract(data,'$.state') FROM runs ORDER BY rowid DESC LIMIT 20"
                )
            ]


def stop(process):
    if process.poll() is None:
        process.kill()
    process.communicate()


class Run:
    def __init__(self, tasks, policy, records):
        self.id = uuid4().hex
        self.engine = Engine(tasks, policy, POOL)
        self.records = records
        self.command_lock = Lock()
        self.commands = []
        self.accepting = True
        self.processes = {}
        self.thread = Thread(target=self.execute, daemon=True)
        self.snapshot(0, "active")

    def snapshot(self, now, state):
        e = self.engine
        self.records.save(
            {
                "id": self.id,
                "state": state,
                "policy": e.ready.policy,
                "tasks": [
                    dict(**asdict(t), state=e.status[t.id])
                    for t in e.graph.tasks.values()
                ],
                "workers": [
                    dict(**asdict(w), offline=i in e.offline)
                    for i, w in enumerate(e.workers)
                ],
                "attempts": e.history,
                "metrics": e.metrics(now),
            }
        )

    def request_outage(self, worker):
        with self.command_lock:
            if not self.accepting:
                return False
            self.commands.append(worker)
            return True

    def poll(self, now):
        for i, p in list(self.processes.items()):
            a = self.engine.running[i]
            t = self.engine.graph.tasks[a["task"]]
            result = None
            if now - a["start"] >= t.timeout:
                stop(p)
                state = "timeout"
            elif p.poll() is None:
                continue
            else:
                output, _ = p.communicate()
                state = (
                    "done"
                    if p.returncode == 0
                    else "lost"
                    if p.returncode < 0
                    else "failed"
                )
                if state == "done":
                    result = int(output)
            del self.processes[i]
            self.engine.finish(i, now, state, result)
            logger.info(json.dumps(dict(run=self.id, **a)))
        self.apply_outages(now)

    def apply_outages(self, now, closing=False):
        with self.command_lock:
            commands, self.commands = self.commands, []
            for i in commands:
                if i in self.processes:
                    stop(self.processes.pop(i))
                self.engine.outage(i, now, 3)
                logger.info(
                    json.dumps({"run": self.id, "event": "outage", "worker": i})
                )
            if closing or self.engine.done:
                self.accepting = False

    def execute(self):
        start = monotonic()
        saved = -1
        try:
            while True:
                now = monotonic() - start
                self.poll(now)
                for i, t in self.engine.dispatch(now):
                    self.processes[i] = subprocess.Popen(
                        [
                            sys.executable,
                            "-I",
                            str(Path(__file__).with_name("job.py")),
                            t.kind,
                            str(t.units),
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                if self.engine.done:
                    self.snapshot(now, "finished")
                    return
                if now - saved > 0.1:
                    self.snapshot(now, "active")
                    saved = now
                sleep(0.01)
        except Exception:
            self.apply_outages(monotonic() - start, closing=True)
            logger.exception(json.dumps({"run": self.id, "event": "aborted"}))
            self.snapshot(monotonic() - start, "interrupted")
        finally:
            for p in self.processes.values():
                stop(p)


class Service:
    def __init__(self, path):
        self.records = Records(path)
        self.lock = Lock()
        self.current = None

    def submit(self, tasks, policy):
        with self.lock:
            if self.current and self.current.thread.is_alive():
                raise RuntimeError("Run in progress")
            self.current = Run(tasks, policy, self.records)
            self.current.thread.start()
            return self.current.id
