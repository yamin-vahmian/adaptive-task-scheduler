from collections import defaultdict, deque
from heapq import heappop, heappush
from itertools import count

from .model import Graph, Task, Worker

POLICIES = ("fcfs", "sjf", "edf", "critical", "steal", "adaptive")


class ReadyQueue:
    def __init__(self, graph: Graph, policy: str, workers: list[Worker]):
        if policy not in POLICIES:
            raise ValueError("Unknown policy")
        self.policy = policy
        self.graph = graph
        self.workers = workers
        self.groups = {}
        self.sequence = count()
        self.size = 0
        self.bias = defaultdict(lambda: 1.0)

    def push(self, t: Task):
        index = next(self.sequence)
        group = (t.cpu, t.memory)
        if self.policy == "steal":
            owner = index % len(self.workers)
            self.groups.setdefault(group + (owner,), deque()).append((index, t))
        else:
            key = {
                "fcfs": 0,
                "sjf": t.estimate,
                "edf": t.deadline,
                "critical": -self.graph.path[t.id],
                "adaptive": t.deadline - 2 * t.priority - self.graph.path[t.id],
            }[self.policy]
            if self.policy == "adaptive":
                group += (t.kind,)
            heappush(self.groups.setdefault(group, []), (key, index, t))
        self.size += 1

    def observe(self, t: Task, duration: float):
        if self.policy == "adaptive":
            self.bias[t.kind] = 0.75 * self.bias[t.kind] + 0.25 * min(
                4, max(0.25, duration / t.estimate)
            )

    def score(self, t: Task, worker: Worker, now: float, available: int):
        prediction = self.bias[t.kind] * t.estimate
        slack = t.deadline - now - prediction
        pressure = self.size / available
        waste = 2 - t.cpu / worker.cpu - t.memory / worker.memory
        return (
            min(5, slack)
            - 2 * t.priority
            - 0.4 * self.graph.path[t.id]
            + min(2, pressure / 5) * prediction
            + waste
        )

    def take(self, w: int, now: float, available: int):
        worker = self.workers[w]
        best = None
        selected = None
        for group, q in self.groups.items():
            if not worker.fits(q[0][-1]):
                continue
            if self.policy == "steal":
                local = group[-1] == w
                index = q[-1 if local else 0][0]
                score = (0, -index) if local else (1, index)
            else:
                key, index, t = q[0]
                if self.policy == "adaptive":
                    key = self.score(t, worker, now, available)
                score = (key, index)
            if best is None or score < best:
                best = score
                selected = group
        if selected is None:
            return None
        q = self.groups[selected]
        if self.policy == "steal":
            item = q.pop() if selected[-1] == w else q.popleft()
        else:
            item = heappop(q)
        if not q:
            del self.groups[selected]
        self.size -= 1
        return item[-1]
