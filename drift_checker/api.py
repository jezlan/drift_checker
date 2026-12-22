import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from drift_checker.collect import TRACKED, app_files_state, live_state, target_of, who_changed
from drift_checker.compare import compare, fingerprint
from drift_checker.export import export_items, exportable_apps, is_enabled

BASELINE, APP_FILES, SNAPSHOT = "Baseline", "App Files (Git)", "Snapshot"


def has_app_permission() -> bool:
	return "System Manager" in frappe.get_roles()


def create_snapshot(title: str, is_baseline: bool = False, state: dict | None = None, source_site: str | None = None):
	state = state if state is not None else live_state()
	return frappe.get_doc(
		{
			"doctype": "Drift Snapshot",
			"title": title,
			"is_baseline": int(is_baseline),
			"source_site": source_site or frappe.local.site,
			"taken_on": now_datetime(),
			"item_count": sum(len(items) for items in state.values()),
			"data": json.dumps(state, indent=1, sort_keys=True, default=str),
		}
	).insert(ignore_permissions=True)


def find_changes(compare_with: str, snapshot: str | None = None) -> tuple[list[dict], str | None]:
	if compare_with == APP_FILES:
		live = live_state(skip_system_generated=True)
		return compare(app_files_state(live), live), None

	if compare_with == BASELINE:
		snapshot = frappe.db.get_value("Drift Snapshot", {"is_baseline": 1})
		if not snapshot:
			frappe.throw(_("There is no baseline yet. Take a snapshot and mark it as the baseline."))
	elif compare_with != SNAPSHOT or not snapshot:
		frappe.throw(_("Choose what to compare this site with."))

	old = json.loads(frappe.db.get_value("Drift Snapshot", snapshot, "data"))
	return compare(old, live_state()), snapshot


def create_report(compare_with: str, snapshot: str | None = None):
	changes, snapshot = find_changes(compare_with, snapshot)
	report = frappe.new_doc("Drift Report")
	report.update(
		{
			"compared_with": compare_with,
			"snapshot": snapshot,
			"checked_on": now_datetime(),
			"status": "Drift Found" if changes else "Clean",
			"fingerprint": fingerprint(changes),
			"total_changes": len(changes),
		}
	)
	for change in changes:
		user, time = who_changed(change)
		report.append(
			"items",
			{
				"change_type": change["change_type"],
				"customization_type": change["doctype"],
				"customization": change["name"],
				"affects": target_of(change),
				"changed_by": user,
				"changed_on": time,
				"details": json.dumps(change["fields"]),
			},
		)
	for change_type in ("Added", "Changed", "Deleted"):
		report.set(change_type.lower(), sum(c["change_type"] == change_type for c in changes))
	return report.insert(ignore_permissions=True)


def run_scheduled_check():
	settings = frappe.get_single("Drift Checker Settings")
	if not settings.enable_daily_check:
		return
	compare_with = settings.daily_comparison or BASELINE
	previous = frappe.db.get_value(
		"Drift Report", {"compared_with": compare_with}, "fingerprint", order_by="creation desc"
	)
	report = create_report(compare_with)
	# Alert once per distinct set of changes, not every day until someone deals with it
	if report.status == "Drift Found" and report.fingerprint != previous:
		send_alert(report, settings.alert_role or "System Manager")
	return report


def send_alert(report, role: str):
	users = frappe.get_all("Has Role", {"role": role, "parenttype": "User"}, pluck="parent", distinct=True)
	users = frappe.get_all("User", {"name": ["in", users], "enabled": 1}, pluck="name")
	for user in users:
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"type": "Alert",
				"for_user": user,
				"document_type": "Drift Report",
				"document_name": report.name,
				"subject": _("{0} untracked customization changes found on {1}").format(
					report.total_changes, frappe.local.site
				),
			}
		).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def run_check(compare_with: str, snapshot: str | None = None) -> str:
	frappe.only_for("System Manager")
	return create_report(compare_with, snapshot).name


@frappe.whitelist(methods=["POST"])
def take_snapshot(title: str, is_baseline: int | str = 0) -> str:
	frappe.only_for("System Manager")
	return create_snapshot(title, bool(int(is_baseline))).name


@frappe.whitelist(methods=["POST"])
def accept_as_baseline(report: str) -> str:
	"""Approve the reviewed changes. Refuses if the site changed after the report was made."""
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Drift Report", report)
	if doc.compared_with != BASELINE:
		frappe.throw(_("Only a report compared with the baseline can be accepted."))
	changes, snapshot = find_changes(BASELINE)
	if snapshot != doc.snapshot or fingerprint(changes) != doc.fingerprint:
		frappe.throw(_("The site or the baseline changed after this report. Run a new check and review that."))
	return create_snapshot(_("Accepted from {0}").format(report), is_baseline=True).name


@frappe.whitelist(methods=["POST"])
def import_snapshot(content: str) -> str:
	"""Load a snapshot file downloaded from another site."""
	frappe.only_for("System Manager")
	try:
		data = json.loads(content)
		state = data["state"]
		valid = set(state) <= set(TRACKED) and all(
			isinstance(items, dict) and all(isinstance(values, dict) for values in items.values())
			for items in state.values()
		)
	except (ValueError, KeyError, TypeError, AttributeError):
		valid = False
	if not valid:
		frappe.throw(_("This is not a Drift Checker snapshot file."))
	site = str(data.get("site") or "unknown site")
	return create_snapshot(_("Imported from {0}").format(site), state=state, source_site=site).name


@frappe.whitelist()
def get_export_options() -> dict:
	frappe.only_for("System Manager")
	return {"enabled": is_enabled(), "apps": exportable_apps(), "site": frappe.local.site}


@frappe.whitelist(methods=["POST"])
def export_to_app(report: str, rows: str | list, app: str) -> dict:
	"""Save reviewed changes to an app's files. Refuses a change that is no longer as reviewed."""
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Drift Report", report)
	selected = set(frappe.parse_json(rows))
	items = [row for row in doc.get("items") if row.name in selected]
	if not items or len(items) != len(selected):
		frappe.throw(_("Choose at least one change from this report."))

	current = {(c["doctype"], c["name"]): c for c in find_changes(doc.compared_with, doc.snapshot)[0]}
	for row in items:
		if row.change_type == "Deleted":
			frappe.throw(_("A deleted customization cannot be exported. Remove it from the app files by hand."))
		change = current.get((row.customization_type, row.customization))
		if not change or json.dumps(change["fields"]) != row.details:
			frappe.throw(
				_("{0} is no longer as shown in this report. Run a new check first.").format(
					frappe.bold(frappe.utils.escape_html(row.customization))
				)
			)

	files = export_items([(row.customization_type, row.customization) for row in items], app)
	for row in items:
		row.db_set("exported_to", app)
	return {"files": files}
