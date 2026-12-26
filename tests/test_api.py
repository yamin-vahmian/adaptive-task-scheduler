import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import monotonic, sleep

import pytest

from scheduler.api import create_app
from scheduler.runtime import Records, Run


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path / "test.sqlite")


@pytest.mark.parametrize(
    "item",
    [
        {"kind": "shell"},
        {"command": "pwd"},
        {"units": True},
        {"estimate": 0},
        {"timeout": float("nan")},
        {"cpu": 5},
        {"arrival": 61},
        {"id": "<script>"},
        {"parents": ["a", "a"]},
        {"parents": ["bad"]},
        {"kind": []},
        {"retries": 4},
    ],
)
def test_validation(app, item):
    assert (
        app.test_client()
        .post("/runs", json={"tasks": [{"id": "a", **item}]})
        .status_code
        == 400
    )


def finish(app, key):
    thread = app.extensions["scheduler"].current.thread
    thread.join(8)
    assert not thread.is_alive()
    result = app.test_client().get("/runs/" + key).json
    assert result["state"] == "finished"
    return result


def test_concurrent_processes(app):
    client = app.test_client()
    tasks = [
        {"id": "a", "units": 300},
        {"id": "b", "units": 300},
        {"id": "c", "kind": "squares", "units": 1, "parents": ["a", "b"]},
    ]
    key = client.post("/runs", json={"tasks": tasks}).json["id"]
    assert client.post("/runs", json={"tasks": tasks}).status_code == 409
    run = finish(app, key)
    a, b, c = run["attempts"]
    assert max(a["start"], b["start"]) < min(a["end"], b["end"])
    assert c["start"] >= max(a["end"], b["end"])
    assert c["result"] == sum(i * i for i in range(1000))
    assert client.get("/runs").json[0]["id"] == key
    assert client.get("/runs/unknown").status_code == 404


def test_failure_injection(app):
    client = app.test_client()
    key = client.post(
        "/runs", json={"tasks": [{"id": "heavy", "cpu": 4, "units": 500}]}
    ).json["id"]
    path = "/runs/" + key
    limit = monotonic() + 2
    while not client.get(path).json["attempts"]:
        assert monotonic() < limit
        sleep(0.01)
    assert client.post(path + "/workers/2/fail", json={}).status_code == 202
    a, b = finish(app, key)["attempts"]
    assert a["state"] == "lost" and b["state"] == "done"
    assert b["start"] - a["end"] >= 3


def test_failed_job_and_timeout(app):
    key = (
        app.test_client()
        .post(
            "/runs",
            json={
                "tasks": [
                    {"id": "a", "kind": "fail"},
                    {"id": "b", "timeout": 0.02, "units": 500, "retries": 0},
                ]
            },
        )
        .json["id"]
    )
    run = finish(app, key)
    assert sorted(a["state"] for a in run["attempts"]) == [
        "failed",
        "failed",
        "timeout",
    ]


def test_restart(tmp_path):
    path = tmp_path / "data.sqlite"
    db = Records(path)
    db.save({"id": "x", "state": "active"})
    db.save({"id": "y", "state": "finished"})
    reopened = Records(path)
    assert reopened.get("x")["state"] == "interrupted"
    assert reopened.get("y")["state"] == "finished"


def test_compare(app):
    client = app.test_client()
    rows = client.post(
        "/compare", json={"tasks": client.get("/demo").json["tasks"]}
    ).json
    assert len(rows) == 6
    assert all(r["completed"] == 16 for r in rows)
    assert not client.get("/runs").json


def test_bad_requests(app):
    client = app.test_client()
    assert client.post("/runs", data="ls").status_code == 415
    assert client.post("/runs", json={"tasks": []}).status_code == 400
    assert (
        client.post(
            "/runs", json={"tasks": [{"id": "a"}], "policy": "other"}
        ).status_code
        == 400
    )
    assert client.post("/runs", json={"tasks": [{"id": "a"}] * 101}).status_code == 400
    assert client.post("/runs", json={"tasks": ["a" * 140000]}).status_code == 413


@pytest.mark.parametrize("units", [4999, 5000])
def test_exact_result(app, units):
    client = app.test_client()
    key = client.post(
        "/runs", json={"tasks": [{"id": "a", "kind": "squares", "units": units}]}
    ).json["id"]
    attempt = finish(app, key)["attempts"][0]
    n = units * 1000
    expected = n * (n - 1) * (2 * n - 1) // 6
    assert attempt["result"] == expected
    assert attempt["result_decimal"] == str(expected)


@pytest.mark.parametrize("state", ["active", "finished"])
def test_legacy_result_without_migration(app, state):
    records = app.extensions["scheduler"].records
    value = 41641659171333666500
    snapshot = {"id": "old", "state": state, "attempts": [{"result": value}, {}]}
    records.save(snapshot)
    attempts = app.test_client().get("/runs/old").json["attempts"]
    assert attempts == [{"result": value, "result_decimal": str(value)}, {}]
    assert records.get("old") == snapshot


def test_accepted_outage_drained_on_last_poll(app, monkeypatch):
    ready, release = Event(), Event()
    apply_outages = Run.apply_outages

    def pause(self, now, closing=False):
        if self.engine.done:
            ready.set()
            assert release.wait(5)
        apply_outages(self, now, closing)

    monkeypatch.setattr(Run, "apply_outages", pause)
    client = app.test_client()
    key = client.post("/runs", json={"tasks": [{"id": "a", "units": 1}]}).json["id"]
    try:
        assert ready.wait(5)
        assert client.post(f"/runs/{key}/workers/0/fail", json={}).status_code == 202
    finally:
        release.set()
    assert finish(app, key)["workers"][0]["offline"]


def test_final_snapshot_rejects_outage(app, monkeypatch):
    saving, release = Event(), Event()
    snapshot = Run.snapshot

    def pause(self, now, state):
        if state == "finished":
            saving.set()
            assert release.wait(5)
        snapshot(self, now, state)

    monkeypatch.setattr(Run, "snapshot", pause)
    client = app.test_client()
    key = client.post("/runs", json={"tasks": [{"id": "a", "units": 1}]}).json["id"]
    try:
        assert saving.wait(5)
        assert client.post(f"/runs/{key}/workers/0/fail", json={}).status_code == 409
    finally:
        release.set()
    assert not finish(app, key)["workers"][0]["offline"]


def test_simultaneous_admission(app, monkeypatch):
    start, release = Barrier(8), Event()
    execute = Run.execute

    def pause(self):
        assert release.wait(5)
        execute(self)

    def submit():
        with app.test_client() as client:
            start.wait(5)
            return client.post("/runs", json={"tasks": [{"id": "a", "units": 1}]})

    monkeypatch.setattr(Run, "execute", pause)
    try:
        with ThreadPoolExecutor(8) as pool:
            submissions = [pool.submit(submit) for _ in range(8)]
            responses = [f.result() for f in submissions]
    finally:
        release.set()
    assert sorted(r.status_code for r in responses) == [202] + [409] * 7
    key = next(r.json["id"] for r in responses if r.status_code == 202)
    finish(app, key)


def test_compare_dense_run(app):
    client = app.test_client()
    tasks = []
    for i in range(100):
        tasks.append(
            {"id": str(i).zfill(22), "units": 1, "parents": [t["id"] for t in tasks]}
        )
    body = json.dumps({"tasks": tasks}, separators=(",", ":"))
    response = client.post("/runs", data=body, content_type="application/json")
    assert response.status_code == 202
    key = response.json["id"]
    stored = finish(app, key)["tasks"]
    for task in stored:
        del task["state"]
    expanded = json.dumps({"tasks": stored}, separators=(",", ":"))
    assert (
        client.post(
            "/compare", data=expanded, content_type="application/json"
        ).status_code
        == 413
    )
    rows = client.post("/compare", json={"run_id": key}).json
    assert len(rows) == 6 and all(row["completed"] == 100 for row in rows)
    assert client.post("/compare", json={"run_id": "missing"}).status_code == 404
    assert client.post("/compare", json={"run_id": None}).status_code == 400
    assert client.post("/compare", json={"run_id": key, "tasks": []}).status_code == 400
