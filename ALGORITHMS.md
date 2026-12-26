# Scheduling policies

A batch specifies a directed acyclic graph. Each edge points from a parent to a child. A task becomes ready after its arrival and the successful completion of every parent. Time is in seconds relative to the start of the batch. Deadlines are soft. Execution is nonpreemptive except for timeouts and failures.

## Admission and ranking

Kahn's algorithm removes zero-indegree nodes and visits each outgoing edge once. A residual node count indicates a cycle. In reverse topological order, we compute the estimated remaining path length

```text
L(i) = estimate(i) + max { L(j) | j is a child of i }.
```

The maximum over an empty set is zero. This calculation ignores capacity, release dates and contention. For a graph with V tasks and E edges, validation, topological ordering and path computation take O(V + E) time and space. Checking every task against W worker profiles adds O(VW) worst-case time.

The engine visits idle, online workers in index order. Each worker can run one task whose CPU and memory requests both fit. A worker skips incompatible tasks. A task can therefore start before a higher-ranked task requiring a different worker. Equal heap keys favor earlier insertion into the ready queue. Retries receive new insertion indices.

| Policy | Decision among eligible tasks | Limitation |
| --- | --- | --- |
| FCFS | Earliest ready insertion | Long tasks can hold a scarce worker. |
| SJF | Smallest estimated duration | Underestimates get preference. Long jobs may wait. |
| EDF | Earliest absolute deadline | Ignores the work needed to unlock successors. |
| Critical path | Largest L | Static ranks inherit duration errors. |
| Work stealing | Assign queue ownership round-robin on insertion. Pop the newest fitting local task, otherwise steal the oldest fitting remote task. | Logical ownership ignores worker speeds and data movement. Local work can delay older jobs. |
| Adaptive | Compare the leading candidates of resource and workload groups using the rule below. | Group screening can exclude the task with the lowest current score. Weights depend on the time scale. |

## Adaptive rule

For each workload kind, let b denote the estimated ratio of observed to predicted duration. Initially b = 1. A successful attempt of duration d with original estimate e updates b to 0.75b + 0.25 clip(d/e, 0.25, 4). Retries that end in failure provide no duration sample. The corrected estimate is p = be.

Each group contains one workload kind and one CPU and memory request pair. The group heap minimizes deadline − 2 × priority − L. For each feasible group head, let s = deadline − current time − p denote slack. Let q be the number of ready tasks divided by the number of online workers, including busy workers. Let u be the sum of the unused CPU and memory fractions if this worker accepts the task. The worker selects the lowest score

```text
min(5, s) − 2 × priority − 0.4 × L + min(2, q/5) × p + u.
```

Slack below five seconds increases urgency. Queue growth raises the cost of long predictions. A worker outage reduces the denominator of q and removes that worker from consideration. Recovery restores eligibility. The capacity term favors a closer fit. The numerical weights convert the dimensionless priority and unused fractions to seconds and are fixed heuristics. No learning persists across runs.

## Cost and verification

Let R be the current queue length and G the number of nonempty groups. FCFS, SJF, EDF and critical path group by resource pair. Adaptive also groups by kind. These five policies insert in O(log(R+1)) time for a nonempty queue and select in O(G + log(R+1)) time. Work stealing groups by owner and resource pair. Its deque insertion is amortized O(1) and selection costs O(G). All use O(R) ready storage. A dispatch pass can inspect W workers. Removing A due arrivals from the separate release heap costs O(A log(V+1)) before queue insertion. The simulation also scans worker events and sorts active worker indices per step. History grows with the number of attempts.

The test suite enumerates all 32 assignments of independent jobs of durations 3, 3, 2, 2 and 2 to two identical workers. Splitting them into (3, 3) and (2, 2, 2) attains 6. Critical path schedules the two threes first and finishes at 7. None of the policies carries an optimality guarantee.
