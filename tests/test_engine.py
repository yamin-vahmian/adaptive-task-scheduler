from itertools import product

import pytest

from benchmarks.run import workload
from scheduler.engine import POOL, Engine
from scheduler.model import Graph, Task, Worker
from scheduler.policy import POLICIES
from scheduler.simulation import simulate

ONE = [Worker(1, 1)]


def test_diamond():
    graph = Graph(
        [
            Task("d", ("b", "c")),
            Task("b", ("a",), estimate=3),
            Task("c", ("a",)),
            Task("a"),
        ]
    )
    assert graph.order == ["a", "b", "c", "d"]
    assert graph.path["a"] == pytest.approx(3.2)


@pytest.mark.parametrize(
    "tasks",
    [
        [],
        [Task("a"), Task("a")],
        [Task("a", ("x",))],
        [Task("a", ("a",))],
        [Task("a", ("b",)), Task("b", ("a",))],
        [Task("a", cpu=2)],
    ],
)
def test_invalid(tasks):
    with pytest.raises(ValueError):
        Engine(tasks, "fcfs", ONE)


@pytest.mark.parametrize("policy,first", zip(POLICIES, ["a", "b", "c", "d", "d", "c"]))
def test_order(policy, first):
    tasks = [
        Task("a", estimate=2),
        Task("b", estimate=1),
        Task("c", priority=10, deadline=50, estimate=2),
        Task("d", estimate=4),
    ]
    assert Engine(tasks, policy, ONE).dispatch(0)[0][1].id == first


def test_bias_updates():
    engine = Engine([Task("a", estimate=1)], "adaptive", ONE)
    engine.dispatch(0)
    engine.finish(0, 2, "done")
    assert engine.ready.bias["delay"] == 1.25


def test_stealing():
    engine = Engine([Task("a"), Task("b"), Task("c")], "steal", ONE * 2)
    assert [t.id for i, t in engine.dispatch(0)] == ["c", "b"]
    engine.finish(1, 1, "done")
    assert engine.dispatch(1)[0][1].id == "a"


@pytest.mark.parametrize("policy", POLICIES)
def test_replay(policy):
    tasks, durations = workload(100, "mesh", 17)
    assert workload(100, "mesh", 17) == (tasks, durations)
    e, end = simulate(tasks, policy, POOL, durations, [(2, 2, 3)])
    replay, _ = simulate(tasks, policy, POOL, durations, [(2, 2, 3)])
    assert e.history == replay.history
    assert len(e.completed) == 100
    assert end == max(e.completed.values())
    last = {}
    for a in e.history:
        t = e.graph.tasks[a["task"]]
        i = a["worker"]
        assert POOL[i].fits(t)
        assert a["start"] >= max(last.get(i, 0), t.arrival)
        assert all(e.completed[p] <= a["start"] for p in t.parents)
        assert i != 2 or a["end"] <= 2 or a["start"] >= 5
        last[i] = a["end"]


def test_enumeration():
    times = [3, 3, 2, 2, 2]
    optimum = min(
        max(sum(t for t, w in zip(times, assignment) if w == i) for i in range(2))
        for assignment in product(range(2), repeat=len(times))
    )
    tasks = [Task(str(i), estimate=t) for i, t in enumerate(times)]
    _, end = simulate(tasks, "critical", ONE * 2, {t.id: t.estimate for t in tasks})
    assert optimum == 6
    assert end == 7


def test_lost_and_recovered():
    engine, end = simulate([Task("a")], "adaptive", ONE, {"a": 2}, [(1, 0, 3)])
    assert [a["state"] for a in engine.history] == ["lost", "done"]
    assert end == 6
    assert engine.metrics(end)["utilization"] == 0.5


def test_timeout_blocks_join():
    tasks = [
        Task("a", timeout=0.1),
        Task("b", ("a",)),
        Task("c", ("a", "b")),
        Task("d", arrival=5),
    ]
    e, end = simulate(tasks, "edf", ONE, {"a": 1, "d": 1})
    assert end == 6 and e.counts["a"] == 2
    assert e.status == {"a": "failed", "b": "blocked", "c": "blocked", "d": "done"}


def test_adaptation_changes_selection():
    tasks = [
        Task("training", kind="squares", estimate=1),
        Task("short", kind="squares", estimate=1, arrival=4),
        Task("long", estimate=1.5, arrival=4),
    ]
    engine = Engine(tasks, "adaptive", ONE)
    engine.dispatch(0)
    engine.finish(0, 4, "done")
    assert engine.dispatch(4)[0][1].id == "long"
    fresh = Engine(tasks[1:], "adaptive", ONE)
    assert fresh.dispatch(4)[0][1].id == "short"


def test_depth_without_recursion():
    tasks = [Task(str(i), (str(i - 1),) if i else ()) for i in range(2000)]
    assert Graph(tasks).path["0"] == pytest.approx(200)


@pytest.mark.parametrize("length,recovery", [(1, 10), (12, 13)])
def test_overlapping_outages(length, recovery):
    engine, end = simulate(
        [Task("a")], "fcfs", ONE, {"a": 1}, [(0, 0, 10), (1, 0, length)]
    )
    assert engine.history[0]["start"] == recovery
    assert end == recovery + 1
