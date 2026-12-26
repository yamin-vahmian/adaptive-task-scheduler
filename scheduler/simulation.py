from collections import deque
from .engine import Engine


def simulate(tasks, policy, workers, durations, outages=()):
    engine = Engine(tasks, policy, workers)
    events = deque(sorted(outages))
    ends = {}
    now = 0.0
    while not engine.done:
        for i in sorted(list(ends)):
            end, state = ends[i]
            if end <= now:
                engine.finish(i, now, state)
                del ends[i]
        while events and events[0][0] <= now:
            _, i, length = events.popleft()
            engine.outage(i, now, length)
            ends.pop(i, None)
        for i, t in engine.dispatch(now):
            duration = durations[t.id]
            ends[i] = (
                now + min(t.timeout, duration),
                "timeout"
                if duration > t.timeout
                else "failed"
                if t.kind == "fail"
                else "done",
            )
        if engine.done:
            break
        times = [end for end, _ in ends.values()] + list(engine.offline.values())
        if engine.arrivals:
            times.append(engine.arrivals[0][0])
        if events:
            times.append(events[0][0])
        now = min(times)
    return engine, now
