"""Read customizations from the live database and from the files of the installed apps."""

import json
from pathlib import Path

import frappe
from frappe.email.doctype.notification.notification import get_notification_templates

from drift_checker.compare import group_permissions, normalise

# doctype -> filters that leave out records shipped as standard by an app
TRACKED = {
	"Custom Field": {},
	"Property Setter": {},
	"Client Script": {},
	"Server Script": {},
	"Print Format": {"standard": "No"},
	"Report": {"is_standard": "No"},
	"Notification": {"is_standard": 0},
	"Workflow": {},
	"Custom DocPerm": {},
}
# These mark records made by app code (not by a person) with is_system_generated
SYSTEM_FLAGGED = ("Custom Field", "Property Setter")
# These can ship inside an app's module folder and still not be flagged as standard
SHIPPED_IN_MODULES = ("Print Format", "Report", "Notification")
# The field that says which DocType a customization affects
TARGET_FIELD = {
	"Custom Field": "dt",
	"Property Setter": "doc_type",
	"Client Script": "dt",
	"Server Script": "reference_doctype",
	"Print Format": "doc_type",
	"Report": "ref_doctype",
	"Notification": "document_type",
	"Workflow": "document_type",
}


def live_state(skip_system_generated: bool = False) -> dict:
	state = {}
	for doctype, filters in TRACKED.items():
		filters = dict(filters)
		if skip_system_generated and doctype in SYSTEM_FLAGGED:
			filters["is_system_generated"] = 0

		if doctype == "Custom DocPerm":
			state[doctype] = group_permissions(frappe.get_all(doctype, fields=["*"]))
		elif frappe.get_meta(doctype).get_table_fields():
			names = frappe.get_all(doctype, filters=filters, pluck="name")
			state[doctype] = {name: normalise(frappe.get_doc(doctype, name).as_dict()) for name in names}
		else:
			rows = frappe.get_all(doctype, filters=filters, fields=["*"])
			state[doctype] = {row.name: normalise(row) for row in rows}
	return state


def app_files_state(live: dict) -> dict:
	"""Customizations stored in app files: fixtures and "Export Customizations" output.

	`live` is the state being checked. It is used to leave out files that need no comparison.
	"""
	state = {doctype: {} for doctype in TRACKED}
	permissions = []

	def add(doc):
		doctype = doc.get("doctype")
		if doctype == "Custom DocPerm":
			permissions.append(doc)
		elif doctype in TRACKED and doc.get("name"):
			state[doctype][doc["name"]] = fill_defaults(doc, live[doctype].get(doc["name"], {}))

	for app in frappe.get_installed_apps():
		root = Path(frappe.get_app_path(app))
		for path in sorted(root.glob("fixtures/*.json")):
			for doc in read_json(path, list):
				add(doc)

		for path in sorted(root.glob("*/custom/*.json")):
			data = read_json(path, dict)
			for key, doctype in (
				("custom_fields", "Custom Field"),
				("property_setters", "Property Setter"),
				("custom_perms", "Custom DocPerm"),
			):
				for doc in data.get(key) or []:
					add({**doc, "doctype": doctype})

		# Only used to recognise a live record as shipped; an unused file is not a deletion
		for doctype in SHIPPED_IN_MODULES:
			for path in sorted(root.glob(f"*/{frappe.scrub(doctype)}/*/*.json")):
				doc = read_json(path, dict)
				if doc.get("name") in live[doctype] and doc["name"] not in state[doctype]:
					add({**doc, "doctype": doctype})

	# Frappe creates these notifications at install from templates of their own format
	templates_dir = frappe.get_module_path("Email", "doctype", "notification", "templates")
	for doc in get_notification_templates(templates_dir):
		if doc.get("name") in live["Notification"] and doc["name"] not in state["Notification"]:
			add({**doc, "doctype": "Notification"})

	state["Custom DocPerm"] = group_permissions(permissions)

	# A record on the site that app code generated is not missing, even though `live` skips it
	for doctype in SYSTEM_FLAGGED:
		generated = frappe.get_all(doctype, filters={"is_system_generated": 1}, pluck="name")
		for name in set(generated) - set(live[doctype]):
			state[doctype].pop(name, None)
	return state


def fill_defaults(doc: dict, live: dict) -> dict:
	"""Normalise a record from a file, allowing for fields the file leaves out.

	Depending on how it was imported, such a field is empty or has its default on the site.
	Neither is drift, so a live value equal to the default is copied over.
	"""
	values = normalise(doc)
	for df in frappe.get_meta(doc["doctype"]).fields:
		if df.default and df.fieldname not in doc and str(live.get(df.fieldname)) == df.default:
			values[df.fieldname] = live[df.fieldname]
	return values


def read_json(path: Path, expected: type):
	try:
		data = json.loads(path.read_text())
	except ValueError:
		frappe.throw(f"Drift Checker could not read {path}: it is not valid JSON")
	if expected is list and isinstance(data, dict):
		data = [data]
	return data if isinstance(data, expected) else expected()


def who_changed(change: dict) -> tuple:
	"""Return (user, time) of the latest change, or (None, None) if Frappe kept no record."""
	doctype, name = change["doctype"], change["name"]
	if change["change_type"] == "Deleted":
		filters = {"deleted_doctype": doctype, "deleted_name": name}
		if doctype == "Custom DocPerm":
			return None, None
		row = frappe.get_all("Deleted Document", filters, ["owner", "creation"], order_by="creation desc", limit=1)
		return (row[0].owner, row[0].creation) if row else (None, None)

	filters = {"parent": name} if doctype == "Custom DocPerm" else {"name": name}
	row = frappe.get_all(doctype, filters, ["modified_by", "modified"], order_by="modified desc", limit=1)
	return (row[0].modified_by, row[0].modified) if row else (None, None)


def target_of(change: dict) -> str | None:
	if change["doctype"] == "Custom DocPerm":
		return change["name"]
	field = TARGET_FIELD[change["doctype"]]
	for entry in change["fields"]:
		if entry["field"] == field:
			return entry["new"] or entry["old"]
	return frappe.db.get_value(change["doctype"], change["name"], field)
