# Drift Checker

Finds customizations that were changed on a Frappe site but never made it into Git.
See [docs/PLAN.md](docs/PLAN.md) for the design and known limits.

## Install

Needs Frappe v16.

```bash
bench get-app https://github.com/jezlan/drift_checker.git
bench --site <site> install-app drift_checker
```

Installing takes a first snapshot of the site and uses it as the baseline.

## Use

- **In Desk:** open **Drift Report** and click **Run Check**.
- **Before deployment:** `bench --site <site> check-drift` or `... check-drift --against git`. Exits with 1 on drift.
- **Compare two sites:** open a Drift Snapshot on site A, download it, then import it from the snapshot list on site B.

## Tests

```bash
env/bin/python -m unittest drift_checker.tests.test_compare
```
