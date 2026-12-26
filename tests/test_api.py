from time import monotonic, sleep

import pytest

from scheduler.api import create_app
from scheduler.runtime import Records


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
