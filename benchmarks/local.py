import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from scheduler.model import Task
from scheduler.policy import POLICIES
from scheduler.runtime import Service


def measure(service, policy):
    tasks = [
        Task(
            str(i),
            kind="squares",
            units=100 + 50 * (i % 4),
            estimate=0.01 * (1 + i % 4),
            deadline=0.5,
            cpu=1 + i % 2,
        )
        for i in range(24)
    ]
    start = monotonic()
    key = service.submit(tasks, policy)
    service.current.thread.join()
    elapsed = monotonic() - start
    run = service.records.get(key)
    assert run["metrics"]["completed"] == len(tasks)
    for attempt in run["attempts"]:
        n = tasks[int(attempt["task"])].units * 1000
        assert attempt["result"] == n * (n - 1) * (2 * n - 1) // 6
    return {"policy": policy, "end_to_end_s": elapsed, **run["metrics"]}


def main():
    with (
        TemporaryDirectory() as folder,
        Path(__file__).with_name("local.csv").open("w", newline="") as file,
    ):
        service = Service(Path(folder) / "runs.sqlite")
        writer = None
        for index in range(3):
            for policy in POLICIES[index:] + POLICIES[:index]:
                row = {"repeat": index + 1, **measure(service, policy)}
                if writer is None:
                    writer = csv.DictWriter(file, fieldnames=row, lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)


if __name__ == "__main__":
    main()
