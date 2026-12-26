# Runtime and API

```text
Browser or HTTP client → Flask → Service → Run thread → Python child processes
                                    ↓          ↓
                                 SQLite     Engine ← discrete-event simulator
                                               ↓
                                         Graph + ReadyQueue
```

## Ownership and recovery

A service lock serializes batch admission. A single coordinator owns all mutable scheduling state. It routes ready tasks through grouped queues and receives concurrent failure requests through a thread-safe queue. Only the coordinator mutates heaps, deques, worker leases and dependency counters. Browser reads use independent SQLite connections.

The local backend launches a fresh isolated-mode interpreter with a fixed script, workload name and integer size. Child processes can execute Python on separate cores. The coordinator polls roughly every 10 ms. Attempt intervals include startup, detection delay and any time spent saving records. Timeout means the coordinator has not observed completion before the cutoff. It kills and reaps outstanding children at timeout. An unsuccessful exit records failure, and a signal records loss. The next attempt uses a fresh process. Injecting an outage terminates any current attempt and excludes the logical worker for three seconds. A task may immediately retry elsewhere. A run can finish before an idle worker returns.

Tasks move from waiting to ready to running. Success releases outgoing edges. Timeout, loss and failure consume attempts. Exhaustion marks the task failed and traverses descendants iteratively to mark them blocked. Unrelated tasks continue. Finished means all tasks are terminal, including failures and blocked tasks.

The simulator advances to the earliest completion, timeout, release, outage or recovery. At ties it processes completions by worker index, applies outages and then dispatches. Supplied durations are external to policy decisions. A duration exactly equal to its timeout succeeds in simulation. There is no polling delay.

The database stores one JSON snapshot per run, updated about every 100 ms and on termination. It includes normalized inputs, task states, attempt intervals, worker assignments, integer results, capacity and metrics. Restart marks active snapshots interrupted. Their contents reflect the last checkpoint. There is no restart replay or exactly-once guarantee. Run only one service per database. Delete an unneeded database only while stopped.

## HTTP interface

Send JSON with Content-Type application/json. All worker indices in HTTP paths are zero-based. W03 corresponds to index 2.

| Method and path | Contract |
| --- | --- |
| GET /demo | Example tasks, policy names and worker profiles |
| POST /runs | Body contains tasks and optionally policy. Returns 202 and an id, or 409 while busy. |
| GET /runs | Latest 20 run IDs, policies and states |
| GET /runs/{id} | Full snapshot or 404 |
| POST /runs/{id}/workers/{index}/fail | Send an empty JSON object. Returns 202 when queued, or 409 for inactive runs. |
| POST /compare | Same task list. Runs every policy in virtual time. Delay uses units in milliseconds. Other jobs use estimates. No outages. |

Input errors return 400, oversized requests 413 and unsupported media types 415. Limit requests to 128 KiB and 1–100 tasks. Choose fcfs, sjf, edf, critical, steal or adaptive (default).

| Task field | Meaning and default |
| --- | --- |
| id | Required unique string of 1–32 ASCII letters, digits, underscores or hyphens |
| parents | Distinct parent IDs, initially empty |
| kind | delay (default), squares or fail |
| units | Integer 1–5000, default 100. Delay sleeps this many milliseconds. Squares sums the squares of integers from zero through 1000 × units − 1. Fail exits unsuccessfully. |
| arrival, deadline | Absolute seconds from run start, default 0 and 60. Maximum arrival 60. |
| estimate, timeout | Positive seconds, default 0.1 and 10. Maximum timeout 30 per attempt. |
| priority | Integer 0–10, default 0. Higher values favor adaptive selection. |
| cpu, memory | Positive integer CPU slots and GiB, default 1 each. At least one worker must fit both. |
| retries | Additional attempts from 0 to 3, default 1 |

All times are finite, nonnegative and bounded by 10 million seconds before tighter field limits. Dependencies impose ordering only. Results are recorded without feeding executable input to successors. The worker pool models capacity pairs (1, 2), (2, 4), (4, 8) and (2, 6). CPU slots and GiB are reservations. There is no host affinity, memory enforcement, authentication or network isolation. Keep the demo on loopback. No client-supplied command, script, import path or shell is accepted.
