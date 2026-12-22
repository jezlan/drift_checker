app_name = "drift_checker"
app_title = "Drift Checker"
app_publisher = "Muhamed Jezlan"
app_description = "Finds customizations changed on a Frappe site but missing from Git."
app_email = "jezlanukh@gmail.com"
app_license = "mit"

add_to_apps_screen = [
	{
		"name": "drift_checker",
		"logo": "/assets/drift_checker/images/logo.svg",
		"title": "Drift Checker",
		"route": "/desk/drift-report",
		"has_permission": "drift_checker.api.has_app_permission",
	}
]

after_install = "drift_checker.setup.after_install"

scheduler_events = {"daily_long": ["drift_checker.api.run_scheduled_check"]}

default_log_clearing_doctypes = {"Drift Report": 90}
