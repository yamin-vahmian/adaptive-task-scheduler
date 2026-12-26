# Adaptive Resource-Aware Task Scheduling Engine

[![CI](https://github.com/yamin-vahmian/adaptive-task-scheduler/actions/workflows/ci.yml/badge.svg)](https://github.com/yamin-vahmian/adaptive-task-scheduler/actions/workflows/ci.yml)

When only one worker can handle a large task, assigning it a small job can delay an entire dependency chain. This Python project lets you run a batch, interrupt a worker and inspect how six scheduling policies handle contention, changing estimates and soft deadlines.

The local service executes bounded workloads in separate Python processes. The discrete-event simulator uses the same scheduling decisions for larger experiments. CPU and memory requests control admission. They do not enforce operating-system limits.

![Run monitor after recovery, showing worker timelines, dependencies and a separate simulation comparison](docs/dashboard.png)

## Run locally

Use Python 3.11–3.13 with SQLite JSON support. From a terminal on macOS or Linux, run

```sh
git clone https://github.com/yamin-vahmian/adaptive-task-scheduler.git
cd adaptive-task-scheduler
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m scheduler.api
```

Open [localhost:8080](http://127.0.0.1:8080). Select a policy and click **Run demo**. During Map-3, click **Fail** beside W03. Only this worker fits Map-3. The timeline records the lost attempt in red and a retry after the three-second outage. The comparison table simulates the same tasks without outages. Use the run selector above the task records to revisit earlier batches.

![Live worker outage during the demo](docs/outage.png)

In PyCharm, open the cloned directory, select its virtual environment as the interpreter and create a Python run configuration. Choose **Module name**, enter `scheduler.api` and set the working directory to the project root. Run the configuration and open the same address.

For Docker, use a named volume to retain the SQLite file across containers.

```sh
docker build -t adaptive-scheduler .
docker run --rm -p 127.0.0.1:8080:8080 -v scheduler-data:/data adaptive-scheduler
```

## Submit a batch

In another terminal, run this example with a short CPU computation followed by a delay.

```sh
curl -s http://127.0.0.1:8080/runs -H 'Content-Type: application/json' -d '{
  "policy": "adaptive",
  "tasks": [
    {"id": "sum", "kind": "squares", "units": 200, "cpu": 2},
    {"id": "wait", "parents": ["sum"], "units": 250, "priority": 4, "deadline": 1}
  ]
}'
```

Refresh the dashboard or append the returned ID to `/runs/` for the full record. See [architecture and API](ARCHITECTURE.md) for limits and error responses.

## Design

- `scheduler/model.py` validates the DAG and computes remaining path lengths. `engine.py` releases ready tasks, assigns workers and propagates terminal failures.
- `scheduler/policy.py` implements FCFS, shortest job first, earliest deadline first, critical path, work stealing and adaptive scheduling. The adaptive policy updates duration estimates by workload kind and considers priority, slack, queue pressure and resource fit. [Decision rules and complexity](ALGORITHMS.md)
- `scheduler/runtime.py` manages subprocesses, outages and SQLite checkpoints. `api.py` serves the REST interface and the dashboard in `scheduler/static/`. `simulation.py` advances virtual time.
- `tests/` covers both backends and a small exhaustive reference. `benchmarks/` contains experiment drivers and raw data. `docs/` contains screenshots and figures.

## Reproduce the measurements

With the environment activated, run

```sh
python -m pytest -q
python -m benchmarks.run
python -m benchmarks.figures
python -m benchmarks.local
```

![Simulated makespan across policies and task counts](docs/makespan.svg)

In 18 matched 10,000-task scenarios, FCFS averaged 1,845.66 simulated seconds and missed 27.7% of deadlines. Adaptive averaged 2,226.51 seconds and missed 26.6%. EDF had the lowest mean miss rate at 25.7%. In a separate local experiment, the six policy means ranged from 0.243 to 0.258 wall-clock seconds for 24 CPU jobs. These small timing differences are sensitive to process startup and host load.

[Experiment design, hardware and results](BENCHMARKS.md) · [Simulation CSV](benchmarks/results.csv) · [Local measurements](benchmarks/local.csv)

## Scope

This is a single-host demonstration for trusted local use. It accepts one active batch of up to 100 tasks and supports predefined workloads only. Logical workers have one execution slot each. A failed coordinator leaves an interrupted snapshot. There is no distributed consensus, automatic restart replay or guarantee that a schedule minimizes completion time or deadline misses.

[Contributing](CONTRIBUTING.md) · [Citation](CITATION.cff) · [MIT license](LICENSE)
