import csv
import json
import platform
import random
import resource
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from scheduler.engine import POOL
from scheduler.model import Task
from scheduler.policy import POLICIES
from scheduler.simulation import simulate

ROOT = Path(__file__).parent


def workload(n, shape, seed):
    rng = random.Random(seed)
    tasks = []
    durations = {}
    for i in range(n):
        parents = []
        if shape == "tree" and i:
            parents = [(i - 1) // 3]
        if shape == "mesh" and i >= 16:
            parents = rng.sample(range(i - 16, i), 2)
        kind = rng.choice(["delay", "squares"])
        estimate = rng.uniform(0.1, 1)
        arrival = rng.random() * n / 30
        cpu = rng.choice([1, 1, 2, 4])
        memory = rng.choice([1, 2, 4, 6])
        task = Task(
            str(i),
            tuple(map(str, parents)),
            kind,
            estimate=estimate,
            arrival=arrival,
            deadline=arrival + rng.uniform(0.02, 0.25) * n,
            priority=rng.randrange(4),
            cpu=cpu,
            memory=memory,
            retries=3,
        )
        durations[task.id] = (
            estimate * rng.uniform(0.6, 1.4) * (1.6 if kind == "squares" else 0.8)
        )
        tasks.append(task)
    return tasks, durations


def trial(size, shape, count, seed, policy):
    tasks, durations = workload(size, shape, seed)
    workers = (POOL * 2)[:count]
    start = perf_counter()
    engine, end = simulate(
        tasks, policy, workers, durations, [(size * 0.08, 2, size * 0.02)]
    )
    elapsed = perf_counter() - start
    assert len(engine.completed) == size
    metrics = engine.metrics(end)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        size=size,
        shape=shape,
        workers=count,
        seed=seed,
        policy=policy,
        **metrics,
        wall_ms=elapsed * 1000,
        peak_mib=peak / (1048576 if sys.platform == "darwin" else 1024),
        lost=len(engine.history) - size,
    )


def run():
    with (ROOT / "results.csv").open("w", newline="") as file:
        writer = None
        for size in (100, 1000, 10000):
            for shape in ("wide", "tree", "mesh"):
                for count in (4, 8):
                    for seed in (17, 42, 91):
                        for policy in POLICIES:
                            cmd = [
                                sys.executable,
                                "-m",
                                "benchmarks.run",
                                str(size),
                                shape,
                                str(count),
                                str(seed),
                                policy,
                            ]
                            row = json.loads(subprocess.check_output(cmd))
                            if writer is None:
                                writer = csv.DictWriter(
                                    file, fieldnames=row, lineterminator="\n"
                                )
                                writer.writeheader()
                            writer.writerow(row)
                            file.flush()
    print(platform.platform(), platform.python_version())


if __name__ == "__main__":
    if len(sys.argv) == 1:
        run()
    else:
        _, n, structure, w, s, p = sys.argv
        print(json.dumps(trial(int(n), structure, int(w), int(s), p)))
