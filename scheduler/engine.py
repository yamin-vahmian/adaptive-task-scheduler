from heapq import heapify, heappop
from time import perf_counter

from .model import Graph, Task, Worker
from .policy import ReadyQueue

POOL = [Worker(1, 2), Worker(2, 4), Worker(4, 8), Worker(2, 6)]


class Engine:
    def __init__(self, tasks: list[Task], policy: str, workers: list[Worker]):
        self.graph = Graph(tasks)
        if not workers or any(not any(w.fits(t) for w in workers) for t in tasks):
            raise ValueError("No feasible worker")
        self.workers = workers
        self.ready = ReadyQueue(self.graph, policy, workers)
        self.arrivals = [(t.arrival, i, t.id) for i, t in enumerate(tasks)]
        heapify(self.arrivals)
        self.remaining = {t.id: len(t.parents) for t in tasks}
        self.status = dict.fromkeys(self.remaining, "waiting")
        self.counts = dict.fromkeys(self.remaining, 0)
        self.running = {}
        self.history = []
        self.offline = {}
        self.completed = {}
        self.queued = {}
        self.overhead = 0.0
        self.terminal = 0

    def enqueue(self, k, now):
        if self.status[k] == "waiting" and not self.remaining[k]:
            self.ready.push(self.graph.tasks[k])
            self.status[k] = "ready"
            self.queued[k] = now

    def dispatch(self, now: float):
        start = perf_counter()
        while self.arrivals and self.arrivals[0][0] <= now:
            _, _, k = heappop(self.arrivals)
            self.enqueue(k, now)
        self.offline = {i: end for i, end in self.offline.items() if end > now}
        new = []
        for i in range(len(self.workers)):
            if not self.ready.size:
                break
            if i in self.running or i in self.offline:
                continue
            t = self.ready.take(i, now, len(self.workers) - len(self.offline))
            if t:
                self.status[t.id] = "running"
                self.counts[t.id] += 1
                attempt = {
                    "task": t.id,
                    "worker": i,
                    "start": now,
                    "wait": now - self.queued[t.id],
                    "state": "running",
                }
                self.running[i] = attempt
                self.history.append(attempt)
                new.append((i, t))
        self.overhead += perf_counter() - start
        return new

    def finish(self, i: int, now: float, state: str, result=None):
        attempt = self.running.pop(i)
        attempt.update(end=now, state=state, result=result)
        k = attempt["task"]
        t = self.graph.tasks[k]
        if state == "done":
            self.completed[k] = now
            self.terminal += 1
            self.status[k] = "done"
            self.ready.observe(t, now - attempt["start"])
            for child in self.graph.children[k]:
                self.remaining[child] -= 1
                if self.graph.tasks[child].arrival <= now:
                    self.enqueue(child, now)
        elif self.counts[k] <= t.retries:
            self.status[k] = "waiting"
            self.enqueue(k, now)
        else:
            self.status[k] = "failed"
            self.terminal += 1
            stack = self.graph.children[k].copy()
            while stack:
                node = stack.pop()
                if self.status[node] == "waiting":
                    self.status[node] = "blocked"
                    self.terminal += 1
                    stack.extend(self.graph.children[node])

    def outage(self, i, now, seconds):
        self.offline[i] = max(self.offline.get(i, now), now + seconds)
        if i in self.running:
            self.finish(i, now, "lost")

    @property
    def done(self):
        return self.terminal == len(self.status)

    def metrics(self, now):
        tasks = self.graph.tasks
        n = len(self.completed)
        duration = max(now, 1e-9)
        return {
            "makespan": now,
            "completed": n,
            "queued": self.ready.size,
            "mean_completion": sum(
                end - tasks[k].arrival for k, end in self.completed.items()
            )
            / max(n, 1),
            "throughput": n / duration,
            "miss_rate": sum(
                end > tasks[k].deadline for k, end in self.completed.items()
            )
            / max(n, 1),
            "queue_latency": sum(a["wait"] for a in self.history)
            / max(len(self.history), 1),
            "utilization": sum(
                (a.get("end", now) - a["start"]) * tasks[a["task"]].cpu
                for a in self.history
            )
            / (duration * sum(w.cpu for w in self.workers)),
            "dispatch_ms": self.overhead * 1000,
        }
