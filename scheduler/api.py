import logging
import os
from dataclasses import asdict

from flask import Flask, request
from werkzeug.exceptions import HTTPException

from .engine import POOL
from .model import Task
from .policy import POLICIES
from .runtime import Service
from .simulation import simulate


def demo():
    tasks = []
    for index in range(16):
        layer, col = divmod(index, 4)
        name = ["Read", "Map", "Join", "Save"][layer]
        parents = [tasks[index - 4]["id"]] if layer else []
        if layer == 2:
            parents.append(tasks[4 + (col + 1) % 4]["id"])
        duration = [
            1400,
            2300,
            1700,
            2900,
            2000,
            1100,
            2600,
            1600,
            2400,
            1300,
            2100,
            1800,
            900,
            1700,
            1000,
            1300,
        ][index]
        tasks.append(
            {
                "id": f"{name}-{col + 1}",
                "parents": parents,
                "units": duration,
                "estimate": round(duration * 0.0009, 2),
                "cpu": [1, 2, 4, 1][col],
                "memory": [2, 3, 6, 1][col],
                "deadline": 3 + layer * 2 + col * 0.35,
                "priority": col % 3,
            }
        )
    return tasks


def parse(data):
    if not isinstance(data, dict) or set(data) - {"tasks", "policy"}:
        raise ValueError("Expected tasks and optional policy")
    items = data.get("tasks")
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise ValueError("Provide 1 to 100 tasks")
    try:
        tasks = [Task(**item) for item in items]
    except TypeError:
        raise ValueError("Invalid task fields") from None
    if any(t.arrival > 60 or t.timeout > 30 for t in tasks):
        raise ValueError("Arrival or timeout exceeds local limit")
    return tasks, data.get("policy", "adaptive")


def create_app(path="runs.sqlite"):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 131072
    service = Service(path)
    app.extensions["scheduler"] = service

    @app.errorhandler(HTTPException)
    def http_error(error):
        return {"error": error.description}, error.code

    @app.errorhandler(ValueError)
    def invalid(error):
        return {"error": str(error)}, 400

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/demo")
    def example():
        return {
            "tasks": demo(),
            "policies": POLICIES,
            "workers": [asdict(w) for w in POOL],
        }

    @app.post("/runs")
    def submit():
        try:
            key = service.submit(*parse(request.get_json()))
        except RuntimeError as error:
            return {"error": str(error)}, 409
        return {"id": key}, 202

    @app.get("/runs")
    def recent():
        return service.records.recent()

    @app.get("/runs/<key>")
    def detail(key):
        run = service.records.get(key)
        if run is None:
            return {"error": "Unknown run"}, 404
        for attempt in run["attempts"]:
            if attempt.get("result") is not None:
                attempt["result_decimal"] = str(attempt["result"])
        return run

    @app.post("/runs/<key>/workers/<int:i>/fail")
    def fail(key, i):
        if request.get_json() != {} or i >= len(POOL):
            raise ValueError("Expected a valid worker and an empty JSON object")
        with service.lock:
            current = service.current
            if not current or current.id != key or not current.request_outage(i):
                return {"error": "Run inactive"}, 409
        return {"offline_seconds": 3}, 202

    @app.post("/compare")
    def compare():
        data = request.get_json()
        if isinstance(data, dict) and set(data) == {"run_id"}:
            if not isinstance(data["run_id"], str):
                raise ValueError("Expected a run ID")
            run = service.records.get(data["run_id"])
            if run is None:
                return {"error": "Unknown run"}, 404
            data = {"tasks": run["tasks"]}
            for task in data["tasks"]:
                task.pop("state", None)
        tasks, _ = parse(data)
        durations = {
            t.id: t.units / 1000 if t.kind == "delay" else t.estimate for t in tasks
        }
        rows = []
        for policy in POLICIES:
            engine, end = simulate(tasks, policy, POOL, durations)
            rows.append(dict(policy=policy, **engine.metrics(end)))
        return rows

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    create_app().run(host=os.getenv("BIND", "127.0.0.1"), port=8080)
