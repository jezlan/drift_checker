"""Write approved customizations into the files of an app, so they can be committed to Git."""

import json
import os
from pathlib import Path

import frappe
from frappe import _
from frappe.utils import get_bench_path
from frappe.utils.synchronization import filelock

from drift_checker.collect import read_json

CUSTOM_KEYS = {
	"Custom Field": "custom_fields",
	"Property Setter": "property_setters",
	"Custom DocPerm": "custom_perms",
}
# The same fields that Frappe leaves out of its own fixtures
RECORD_KEYS = ("modified_by", "creation", "owner", "idx", "lft", "rgt")
CHILD_KEYS = (*RECORD_KEYS, "docstatus", "doctype", "modified", "name", "parent", "parentfield", "parenttype")


def is_enabled() -> bool:
	"""App files are shared by every site on the bench, so a site's users cannot turn this on."""
	return bool(frappe.conf.developer_mode or frappe.conf.drift_checker_allow_export)


def exportable_apps() -> list[str]:
	"""Installed apps that belong to the team: not Frappe's own apps, and not this one."""
	apps = []
	for app in frappe.get_installed_apps():
		publisher = " ".join(frappe.get_hooks("app_publisher", app_name=app))
		if app != "drift_checker" and not publisher.startswith("Frappe Technologies"):
			apps.append(app)
	return apps


def export_items(items: list[tuple[str, str]], app: str) -> list[str]:
	"""Save (doctype, name) records to the app and return the changed files, relative to the bench."""
	if not is_enabled():
		frappe.throw(_("Exporting to app files is turned off on this site."))
	if app not in exportable_apps():
		frappe.throw(_("{0} is not an app you can export to.").format(app))

	with filelock("drift_checker_export", is_global=True):
		files = {}  # path -> new content; nothing is written until every item has been prepared
		for doctype, name in items:
			check_not_in_another_app(doctype, name, app)
			if doctype == "Custom DocPerm":
				add_permissions(files, app, name)
			else:
				add_record(files, app, doctype, name)
		try:
			for path, content in files.items():
				write_json(path, content)
		except OSError as e:
			frappe.throw(_("Could not write to the files of {0}: {1}").format(app, e))
	return [os.path.relpath(path, get_bench_path()) for path in files]


def add_record(files: dict, app: str, doctype: str, name: str):
	record = clean(frappe.get_doc(doctype, name).as_dict())
	path = find_record(app, doctype, name) or app_root(app) / "fixtures" / f"{frappe.scrub(doctype)}.json"
	content = files.setdefault(path, load(path, list))
	rows = content if isinstance(content, list) else content.setdefault(CUSTOM_KEYS[doctype], [])
	for i, row in enumerate(rows):
		if row.get("name") == name and row.get("doctype", doctype) == doctype:
			rows[i] = record
			return
	rows.append(record)


def add_permissions(files: dict, app: str, doctype: str):
	"""Permissions go to the "custom" folder: Frappe replaces them from there.

	Imported as fixtures they would be added to the rows a site already has.
	"""
	path = find_record(app, "Custom DocPerm", doctype)
	if path and path.parent.name == "fixtures":
		frappe.throw(
			_("The permissions of {0} are in {1}. Move them out of the fixtures first.").format(doctype, path.name)
		)
	if not path:
		filename = f"{frappe.scrub(doctype)}.json"
		found = sorted(app_root(app).glob(f"*/custom/{filename}"))
		module = frappe.local.app_modules[app][0]
		path = found[0] if found else app_root(app) / module / "custom" / filename

	content = files.setdefault(path, load(path, dict))
	if not content:
		content.update(
			{"custom_fields": [], "property_setters": [], "links": [], "doctype": doctype, "sync_on_migrate": 1}
		)
	if not content.get("sync_on_migrate"):
		frappe.throw(_("{0} is not synced on migrate, so these permissions would never be applied.").format(path.name))
	rows = frappe.get_all("Custom DocPerm", {"parent": doctype}, ["*"], order_by="role, permlevel, name")
	content["custom_perms"] = [clean(row) for row in rows]


def check_not_in_another_app(doctype: str, name: str, app: str):
	"""Two apps holding the same record would overwrite each other on every migrate."""
	for other in frappe.get_installed_apps():
		if other != app and find_record(other, doctype, name):
			frappe.throw(
				_("{0} is already kept in the files of {1}. Update it there instead.").format(
					frappe.bold(frappe.utils.escape_html(name)), other
				)
			)


def find_record(app: str, doctype: str, name: str) -> Path | None:
	"""Return the file that holds a record. The "custom" folder wins: migrate applies it last."""
	name_field = "parent" if doctype == "Custom DocPerm" else "name"
	if key := CUSTOM_KEYS.get(doctype):
		for path in sorted(app_root(app).glob("*/custom/*.json")):
			if any(row.get(name_field) == name for row in read_json(path, dict).get(key) or []):
				return path
	# Later files overwrite earlier ones on migrate, so the last match is the one that counts
	for path in sorted(app_root(app).glob("fixtures/*.json"), reverse=True):
		if any(r.get("doctype") == doctype and r.get(name_field) == name for r in read_json(path, list)):
			return path
	return None


def app_root(app: str) -> Path:
	return Path(frappe.get_app_path(app))


def load(path: Path, default: type):
	if not path.exists():
		return default()
	return read_json(path, dict if path.parent.name == "custom" else list)


def clean(doc: dict) -> dict:
	record = {key: value for key, value in doc.items() if key not in RECORD_KEYS}
	for key, value in record.items():
		if isinstance(value, list):
			record[key] = [{k: v for k, v in row.items() if k not in CHILD_KEYS} for row in value]
	return record


def write_json(path: Path, content):
	"""Write through a temporary file, so a failure never leaves half a file behind."""
	path.parent.mkdir(parents=True, exist_ok=True)
	temporary = path.with_name(f".{path.name}.tmp")
	try:
		temporary.write_text(frappe.as_json(content, ensure_ascii=False))
		json.loads(temporary.read_text())
		os.replace(temporary, path)
	finally:
		temporary.unlink(missing_ok=True)
