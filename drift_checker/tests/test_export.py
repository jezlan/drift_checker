import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from drift_checker.export import clean, write_json


class TestExport(unittest.TestCase):
	def test_clean_keeps_what_import_needs(self):
		doc = {"doctype": "Workflow", "name": "W", "owner": "a", "modified": "x", "states": [{"name": "r1", "state": "Open"}]}
		self.assertEqual(
			clean(doc), {"doctype": "Workflow", "name": "W", "modified": "x", "states": [{"state": "Open"}]}
		)

	def test_write_creates_folder_and_leaves_no_temporary_file(self):
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / "fixtures" / "custom_field.json"
			write_json(path, [{"label": "Città"}])
			self.assertEqual(json.loads(path.read_text()), [{"label": "Città"}])
			self.assertEqual([p.name for p in path.parent.iterdir()], ["custom_field.json"])

	def test_failed_write_keeps_the_old_file(self):
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / "a.json"
			path.write_text("[1]")
			with patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
				write_json(path, [2])
			self.assertEqual([(p.name, p.read_text()) for p in path.parent.iterdir()], [("a.json", "[1]")])


if __name__ == "__main__":
	unittest.main()
