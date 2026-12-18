import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.common import inputs, read, save
from pipeline.evaluate import evaluate
from eval.runner import PROMPTS


class PipelineTest(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("pipeline.evaluate.LocalLLM", side_effect=AssertionError):
                for version, expected in (("v1", 54), ("v2", 72)):
                    evaluate(root, inputs(version))
                    self.assertEqual(
                        read(root / "evaluated.json")["summary"]["successes"], expected
                    )
                    self.assertFalse((root / "published.json").exists())

    def test_bad_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            save(root / "S01-1.json", dict(version="v2", id="S01", attempt=1))
            with self.assertRaisesRegex(ValueError, "Invalid cached attempt"):
                evaluate(root, inputs("v2.1"))
            self.assertNotIn("v2.1", PROMPTS)

    def test_gate_without_approval(self):
        try:
            import mlflow
        except ImportError:
            self.skipTest("MLflow only available in the release environment")
        from pipeline.publish import publish

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                publish(root, {})
            save(root / "validated.json", {"passed": False})
            with self.assertRaisesRegex(ValueError, "Blocked"):
                publish(root, {})
            self.assertFalse((root / "published.json").exists())
