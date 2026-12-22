import unittest

from drift_checker.compare import compare, fingerprint, group_permissions, normalise


class TestCompare(unittest.TestCase):
	def test_added_changed_deleted(self):
		old = {"Custom Field": {"a": {"label": "A"}, "b": {"label": "B"}, "same": {"label": "S"}}}
		new = {"Custom Field": {"b": {"label": "B2"}, "c": {"label": "C"}, "same": {"label": "S"}}}
		found = {(c["change_type"], c["name"]) for c in compare(old, new)}
		self.assertEqual(found, {("Deleted", "a"), ("Changed", "b"), ("Added", "c")})

	def test_empty_values_and_bookkeeping_are_not_drift(self):
		a = normalise({"label": "A", "hidden": 0, "options": None, "modified": "x", "module": "Core"})
		self.assertEqual(a, normalise({"label": "A", "options": "", "modified": "y"}))

	def test_string_zero_is_a_real_value(self):
		self.assertEqual(normalise({"value": "0"}), {"value": "0"})
		self.assertTrue(compare({"P": {"x": {"value": "1"}}}, {"P": {"x": {"value": "0"}}}))

	def test_windows_line_endings_are_not_drift(self):
		self.assertEqual(normalise({"script": "a\r\nb"}), normalise({"script": "a\nb"}))

	def test_script_diff_shows_only_changed_lines(self):
		change = compare({"S": {"x": {"script": "a\nb\nc"}}}, {"S": {"x": {"script": "a\nB\nc"}}})[0]
		diff = change["fields"][0]["diff"]
		self.assertIn("-b", diff)
		self.assertIn("+B", diff)
		self.assertNotIn("-a", diff)

	def test_child_rows_are_compared(self):
		old, new = ({"W": {"w": normalise({"states": [{"name": n, "state": s}]})}} for n, s in (("1", "Open"), ("2", "Closed")))
		self.assertEqual(len(compare(old, new)), 1)

	def test_permissions_are_grouped_by_doctype(self):
		rows = [{"parent": "Customer", "role": "Sales User", "read": 1, "write": 1}, {"parent": "Customer", "role": "Guest"}]
		self.assertEqual(
			group_permissions(rows),
			{"Customer": {"Sales User (level 0)": "read, write", "Guest (level 0)": "no access"}},
		)

	def test_fingerprint_is_stable(self):
		self.assertEqual(fingerprint([{"a": 1, "b": 2}]), fingerprint([{"b": 2, "a": 1}]))


if __name__ == "__main__":
	unittest.main()
