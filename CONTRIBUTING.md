# Contributing

Use the virtual environment in the [quick start](README.md). From the repository root run

```sh
python -m pytest -q
ruff check .
ruff format --check .
```

Run `node --test tests/dashboard.test.js` with Node.js 20 or later for the dashboard checks. They use only built-in modules.

For a scheduling change, include a small regression case with explicit inputs and expected order or timing. Check dependency and capacity invariants across policies. Keep workload arguments bounded and preserve the fixed subprocess entry point.

For experimental changes, include seeds, runtime configuration, raw measurements and the commands used. Separate host and virtual time. Explain changes to the committed CSV files. Keep local databases and machine-specific paths out of commits.

In a pull request, describe the behavior changed, its limitations and the checks you ran.
