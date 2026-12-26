import re
from collections import deque
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Worker:
    cpu: int
    memory: int

    def fits(self, task):
        return self.cpu >= task.cpu and self.memory >= task.memory


@dataclass(frozen=True)
class Task:
    id: str
    parents: tuple[str, ...] = ()
    kind: str = "delay"
    units: int = 100
    estimate: float = 0.1
    arrival: float = 0
    deadline: float = 60
    priority: int = 0
    cpu: int = 1
    memory: int = 1
    retries: int = 1
    timeout: float = 10

    def __post_init__(self):
        if not isinstance(self.id, str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,32}", self.id
        ):
            raise ValueError("Invalid task ID")
        if self.kind not in ("delay", "squares", "fail"):
            raise ValueError("Unknown workload")
        if (
            not isinstance(self.parents, (tuple, list))
            or not all(isinstance(p, str) for p in self.parents)
            or len(set(self.parents)) != len(self.parents)
        ):
            raise ValueError("Expected distinct parent IDs")
        object.__setattr__(self, "parents", tuple(self.parents))
        for value, low, high in [
            (self.units, 1, 5000),
            (self.priority, 0, 10),
            (self.cpu, 1, 64),
            (self.memory, 1, 256),
            (self.retries, 0, 3),
        ]:
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Invalid integer task parameter")
        for value in [self.estimate, self.arrival, self.deadline, self.timeout]:
            if (
                type(value) not in (float, int)
                or not 0 <= value <= 1e7
                or not isfinite(value)
            ):
                raise ValueError("Invalid task time")
        if min(self.estimate, self.timeout) <= 0:
            raise ValueError("Estimate and timeout must be positive")


class Graph:
    def __init__(self, tasks: list[Task]):
        self.tasks = {t.id: t for t in tasks}
        if not tasks or len(tasks) != len(self.tasks):
            raise ValueError("Provide tasks with unique IDs")
        self.children = {k: [] for k in self.tasks}
        degree = {t.id: len(t.parents) for t in tasks}
        for task in tasks:
            for parent in task.parents:
                if parent not in self.tasks:
                    raise ValueError("Missing parent")
                self.children[parent].append(task.id)
        roots = deque(k for k, d in degree.items() if not d)
        self.order = []
        while roots:
            node = roots.popleft()
            self.order.append(node)
            for child in self.children[node]:
                degree[child] -= 1
                if not degree[child]:
                    roots.append(child)
        if len(self.order) != len(tasks):
            raise ValueError("Dependency cycle")
        self.path = {}
        for k in reversed(self.order):
            self.path[k] = self.tasks[k].estimate + max(
                (self.path[c] for c in self.children[k]), default=0
            )
