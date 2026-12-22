import frappe
from frappe.model.document import Document


class DriftSnapshot(Document):
	def on_update(self):
		if self.is_baseline:
			# There is only ever one baseline
			frappe.db.set_value(
				"Drift Snapshot", {"is_baseline": 1, "name": ["!=", self.name]}, "is_baseline", 0
			)
