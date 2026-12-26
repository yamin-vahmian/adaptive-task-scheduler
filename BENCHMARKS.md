# Experimental evaluation

## Reproduction

From the project root in the activated environment, run the following commands on macOS or Linux. Each command overwrites its corresponding output. Run the first command to completion before plotting.

```sh
python -m benchmarks.run
python -m benchmarks.figures
python -m benchmarks.local
```

The checked-in measurements used CPython 3.9.6 on macOS 27.0.1, Apple M4 Pro, arm64, 12 logical CPUs and 24 GiB RAM. Host times and memory depend on the machine, Python version and background load. Use the same Python version for exact pseudorandom replay. No third-party plotting or simulation package is required.

## Simulation design

[All 324 rows](benchmarks/results.csv) cover three sizes, three graphs, two pool sizes, three seeds (17, 42, 91) and six policies. Each policy receives the same generated instance for each combination. A fresh interpreter executes each trial. Four workers use the [local profiles](ARCHITECTURE.md). Eight workers repeat those profiles twice.

- Wide has no edges. Tree gives task i > 0 the parent floor((i − 1)/3). Mesh gives each task after the first 16 two distinct parents sampled from the preceding 16.
- For N tasks, releases are uniform on [0, N/30]. Absolute deadlines add a uniform offset from 0.02N to 0.25N. Priorities range from 0 through 3.
- CPU requests are sampled from (1, 1, 2, 4) and memory from (1, 2, 4, 6) GiB. Four-slot tasks contend for one worker per four-worker pool.
- Estimates are uniform from 0.1 to 1 second. Durations multiply estimates by a uniform factor from 0.6 to 1.4 and by 0.8 for delay or 1.6 for squares. Both classes are equally likely. These are synthetic service times.
- Worker index 2 goes offline at 0.08N for 0.02N seconds. A running job loses its work and restarts from zero. Each job allows three retries. All 1,198,800 simulated tasks completed. The 324 outages interrupted 312 attempts. In the other 12 trials the worker was idle at the outage.

## Metrics

Makespan is elapsed time from zero through the last terminal transition. Mean completion measures successful finish minus arrival. Throughput counts successes per elapsed second. Miss rate is the fraction of successes finishing strictly after the deadline. Queue latency measures mean ready-to-start delay across attempts, including retries. CPU utilization divides reserved CPU-slot seconds, including lost work, by installed slots times elapsed time, including outages. Completed and queued are final counts. Lost counts extra attempts in these single-outage trials.

Dispatch milliseconds measure host time inside Engine.dispatch, including release handling, selection and assignment. This excludes completion processing and graph setup. Wall milliseconds cover simulation from engine construction through termination, excluding workload generation and metric aggregation. Peak MiB is process peak resident set size including interpreter, imports, generated inputs and engine. These three fields are measured on the host. All other times in the simulation CSV use virtual seconds.

![Mean makespan in three workload sizes](docs/makespan.svg)

![Deadline miss rates in three workload sizes](docs/miss_rate.svg)

Each bar averages 18 trials equally. At 100 tasks, critical path had the shortest mean makespan (20.00 s). FCFS led at 1,000 (188.53 s) and 10,000 (1,845.66 s). EDF had the lowest mean deadline miss rate at every size. At 10,000 tasks adaptive reduced misses relative to FCFS but took longer and used more dispatch time. SJF yielded the shortest mean completion time and queue delay at this size.

### Means for 10,000 tasks

| Policy | Span (s) | Completion (s) | Tasks/s | Wait (s) | Miss (%) | CPU (%) | Dispatch (ms) | Peak (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FCFS |1845.66|824.77|6.31|243.93|27.7|62.8|45.07|28.39|
| SJF |2040.57|811.37|5.56|128.94|28.1|55.7|46.40|28.39|
| EDF |2067.86|904.74|5.53|180.67|25.7|55.3|46.64|28.28|
| Critical path |1885.97|901.99|5.97|375.22|31.3|59.9|48.54|28.31|
| Work stealing |2259.24|928.08|4.87|226.96|32.7|48.6|96.11|28.39|
| Adaptive |2226.51|899.07|4.86|192.42|26.6|49.1|83.33|28.32|

For the 10,000-task wide workloads, we summed the time four-slot workers spent on tasks requesting fewer than four slots and divided by the number of four-slot workers in each trial. Across six trials per policy, this averaged 533.31 simulated seconds under adaptive scheduling and 22.13 under FCFS. Only these workers could run four-slot tasks. Competition for their time helps explain the longer adaptive makespan. Adaptive reduced deadline misses on wide graphs, but missed more deadlines than FCFS on tree and mesh graphs at this size.

## Local processes

[All 18 measurements](benchmarks/local.csv) use the real service and temporary SQLite storage. Each policy runs 24 independent sum-of-squares jobs three times. The order rotates one position per repetition. Inputs cycle through 100,000, 150,000, 200,000 and 250,000 integers. CPU requests alternate one and two. Deadlines are 0.5 s. The benchmark verifies each integer result against the closed-form sum. End-to-end time includes submission, final persistence and joining the coordinator. Makespan uses the coordinator clock.

| Policy | Mean end-to-end (s) | Mean makespan (s) |
|---|---:|---:|
| FCFS |0.2512|0.2491|
| SJF |0.2580|0.2559|
| EDF |0.2525|0.2498|
| Critical path |0.2468|0.2439|
| Work stealing |0.2538|0.2516|
| Adaptive |0.2431|0.2407|

No local job missed its deadline. Startup and polling contribute materially to these short runs. Three repeats cannot establish a reliable speed ranking. The simulation pools mix graph structures and worker counts. Inspect paired CSV rows before applying an aggregate result to a particular workload. The experiments do not model network transfer, correlated host slowdown, heterogeneous processing speeds or multiple simultaneous outages.
