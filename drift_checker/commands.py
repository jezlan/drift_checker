import sys

import click
import frappe
from frappe.commands import get_site, pass_context


@click.command("check-drift")
@click.option("--against", type=click.Choice(["baseline", "git"]), default="baseline", show_default=True)
@pass_context
def check_drift(context, against):
	"""List untracked customizations. Exits with code 1 if any are found."""
	from drift_checker.api import APP_FILES, BASELINE, create_report

	site = get_site(context)
	frappe.init(site)
	frappe.connect()
	try:
		report = create_report(APP_FILES if against == "git" else BASELINE)
		frappe.db.commit()
		for row in report.items_by_type():
			who = f"{row.changed_by or 'unknown'}, {str(row.changed_on or 'time unknown')[:16]}"
			click.echo(f"{row.change_type:<8} {row.customization_type:<16} {row.customization}  ({who})")
		click.secho(
			f"{site}: {report.total_changes} change(s) compared with {report.compared_with}. Saved as {report.name}",
			fg="red" if report.total_changes else "green",
		)
	finally:
		frappe.destroy()
	sys.exit(1 if report.total_changes else 0)


commands = [check_drift]
