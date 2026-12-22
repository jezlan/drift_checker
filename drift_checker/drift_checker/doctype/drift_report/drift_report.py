import frappe
from frappe.model.document import Document
from frappe.query_builder import Interval
from frappe.query_builder.functions import Now


class DriftReport(Document):
	def items_by_type(self):
		return sorted(self.get("items"), key=lambda row: (row.change_type, row.customization_type))

	@staticmethod
	def clear_old_logs(days=90):
		report, item = frappe.qb.DocType("Drift Report"), frappe.qb.DocType("Drift Item")
		old = frappe.qb.from_(report).select(report.name).where(report.creation < (Now() - Interval(days=days)))
		names = old.run(pluck=True)
		if names:
			frappe.db.delete(item, item.parent.isin(names))
			frappe.db.delete(report, report.name.isin(names))
