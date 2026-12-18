import json
from pathlib import Path
import unittest

from scripts.log_summary import report


class RecordedRollback(unittest.TestCase):
    root = Path("artifacts/rollback")

    def record(self, name):
        return json.loads((self.root / (name + ".json")).read_text(encoding="utf8"))

    def test_replay(self):
        for label, code in (("degraded", 2), ("recovered", 0)):
            original = self.record(label)
            records = (self.root / (label + ".jsonl")).read_text(encoding="utf8").splitlines()
            replay = report(records)
            self.assertEqual(replay["groups"], original["groups"])
            self.assertEqual(replay["code"], code)
            self.assertEqual(replay["groups"][0]["requests"], 20)

    def test_identity(self):
        before = self.record("before")
        after = self.record("after")
        failure = self.record("incident")
        preview = self.record("preview")
        self.assertEqual(before["deployment"], after["deployment"])
        self.assertEqual(before["deployment"]["volume"], failure["deployment"]["volume"])
        self.assertEqual(before["release"], after["release"])
        self.assertEqual(preview["release"], failure["release"])
        self.assertNotEqual(before["release"]["run_id"], failure["release"]["run_id"])
        self.assertNotEqual(before["deployment"]["image"], failure["deployment"]["image"])
        for record in (before, after, preview):
            self.assertEqual(record["smoke"]["version"], record["release"]["version"])
            self.assertIn("7920", "".join(record["smoke"]["answer"].split()))
        self.assertEqual(after["alias"], "champion")
