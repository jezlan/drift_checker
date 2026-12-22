# Drift Checker: build plan

**Problem.** Custom fields, form changes, scripts, print formats, workflows and permissions can be edited
directly on a live Frappe site. Those edits are stored in the database, not in Git, so sites slowly become
different and a deployment can overwrite a live fix.

**Solution.** A Frappe app that records a site's customizations, compares them later, and shows what
changed, who changed it and when.

## Version 1 (built)

| Step | What it does | Where |
|---|---|---|
| 1. Collect | Reads 9 kinds of customization from the site | `collect.py` |
| 2. Snapshot | Saves them as a Drift Snapshot; one snapshot is the approved baseline | `api.py` |
| 3. Compare | Finds added, changed and deleted items, with line-by-line script diffs | `compare.py` |
| 4. Report | Drift Report shows each change with user and time | `doctype/drift_report` |
| 5. Alert | Checks daily and notifies a role once per new set of changes | `run_scheduled_check` |
| 6. Deployment gate | `bench --site <site> check-drift` exits with code 1 on drift | `commands.py` |

A site can be compared with its **baseline**, with **app files** (fixtures and exported customizations in
the installed apps), or with a **snapshot from another site**.

## Version 0.2: export to an app (built)

- Saves chosen changes from a Drift Report to an app's `fixtures`; permissions go to its `custom` folder,
  because Frappe replaces them from there instead of adding duplicates.
- Updates a record in place if the app already has it, and refuses if another app has it.
- Refuses a change that no longer matches the reviewed report.
- Off by default, and never writes to Frappe's own apps.

## Later (one pull request each)

1. Restore a single item to its baseline value.
2. Flag fixture files that are not committed to Git yet.
3. A weekly summary covering several client sites.

## Known limits

- "App files" means the files on disk. A fixture that is not committed yet still counts as tracked.
- The app files comparison skips records that app code generated. If a person edits one of those, only the
  baseline comparison finds it.
- The user and time are those of the *latest* edit. They are unknown for permission resets and for changes
  made straight in SQL.
- Upgrading an app can change customizations. Review the report after an upgrade, then accept a new baseline.
- Deleted customizations cannot be exported. Remove them from the app files by hand.
- If an app's `fixtures` hook has filters that leave a record out, a later `bench export-fixtures` removes it from
  the file again. Check the Git diff after running that command.
