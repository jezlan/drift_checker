"""Pure comparison code: no database access, so it can be tested without a site."""

import difflib
import hashlib
import json

# Bookkeeping fields that change without the customization itself changing
IGNORED_FIELDS = {
	"name", "owner", "creation", "modified", "modified_by", "idx", "docstatus", "doctype",
	"parent", "parentfield", "parenttype", "module", "is_system_generated",
	"datetime_last_run", "amended_from", "__islocal", "__unsaved",
}  # fmt: skip

PERMISSION_FLAGS = (
	"select", "read", "write", "create", "delete", "submit", "cancel", "amend", "report",
	"export", "import", "share", "print", "email", "mask",
)  # fmt: skip


def normalise(doc: dict) -> dict:
	"""Drop bookkeeping fields and empty values, so that NULL, "" and 0 compare as equal.

	The string "0" is kept: it is a real value on a Property Setter (for example reqd = "0").
	"""
	out = {}
	for key, value in doc.items():
		if key in IGNORED_FIELDS or key.startswith("_"):
			continue
		if isinstance(value, list):
			value = [normalise(row) if isinstance(row, dict) else row for row in value]
		elif value is not None and not isinstance(value, str | int | float):
			value = str(value)
		if value is None or value == "" or value == [] or value == 0:
			continue
		if isinstance(value, str):
			value = value.replace("\r\n", "\n")
		out[key] = value
	return out


def group_permissions(rows: list[dict]) -> dict:
	"""Turn Custom DocPerm rows into one entry per DocType: {"Sales User (level 0)": "read, write"}."""
	grouped = {}
	for row in rows:
		label = f"{row.get('role')} (level {row.get('permlevel') or 0})"
		if row.get("if_owner"):
			label += " if owner"
		flags = ", ".join(flag for flag in PERMISSION_FLAGS if row.get(flag))
		grouped.setdefault(row["parent"], {})[label] = flags or "no access"
	return grouped


def compare(old: dict, new: dict) -> list[dict]:
	"""Compare two states shaped {doctype: {name: values}} and list every difference."""
	changes = []
	for doctype in sorted(set(old) | set(new)):
		before, after = old.get(doctype, {}), new.get(doctype, {})
		for name in sorted(set(before) | set(after)):
			if name not in before:
				change_type, fields = "Added", field_changes({}, after[name])
			elif name not in after:
				change_type, fields = "Deleted", field_changes(before[name], {})
			else:
				change_type, fields = "Changed", field_changes(before[name], after[name])
				if not fields:
					continue
			changes.append({"change_type": change_type, "doctype": doctype, "name": name, "fields": fields})
	return changes


def field_changes(before: dict, after: dict) -> list[dict]:
	changes = []
	for field in sorted(set(before) | set(after)):
		old, new = as_text(before.get(field)), as_text(after.get(field))
		if old == new:
			continue
		change = {"field": field, "old": old, "new": new}
		if "\n" in old or "\n" in new:
			lines = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2)
			change["diff"] = [line for line in lines if not line.startswith(("---", "+++"))]
		changes.append(change)
	return changes


def as_text(value) -> str:
	if value is None:
		return ""
	if isinstance(value, dict | list):
		return json.dumps(value, indent=1, sort_keys=True, default=str)
	return str(value)


def fingerprint(changes: list[dict]) -> str:
	return hashlib.sha256(json.dumps(changes, sort_keys=True).encode()).hexdigest()
