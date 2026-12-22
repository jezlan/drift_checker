import frappe

from drift_checker.api import create_snapshot


def after_install():
	"""Record the site as it is now, so the first check has something to compare with."""
	settings = frappe.get_single("Drift Checker Settings")
	settings.enable_daily_check = 1
	settings.daily_comparison = "Baseline"
	settings.alert_role = "System Manager"
	settings.save(ignore_permissions=True)

	if not frappe.db.exists("Drift Snapshot", {"is_baseline": 1}):
		create_snapshot("Baseline taken at install", is_baseline=True)
