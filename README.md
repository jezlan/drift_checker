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

## Export to an app

In a Drift Report, click **Export to App** to save the changes you choose to the files of your own custom app.
Drift Checker does not commit: review the files and commit them yourself.

Export is off by default, because app files are shared by every site on the bench. To allow it for a site:

```bash
bench --site <site> set-config drift_checker_allow_export 1
```

## Tests

```bash
cd sites && ../env/bin/python -m unittest drift_checker.tests.test_compare drift_checker.tests.test_export
```
