import tempfile
import unittest
from pathlib import Path

from codex_callback.state import create_run, read_manifest


class StateTests(unittest.TestCase):
    def test_create_run_persists_argv_and_launch_token(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = create_run(
                Path(temporary),
                ["python", "train.py", "--epochs", "2"],
                "launch-123",
                "trial",
            )
            manifest = read_manifest(paths)

        self.assertEqual(manifest["command"], ["python", "train.py", "--epochs", "2"])
        self.assertEqual(manifest["launch_id"], "launch-123")
        self.assertIsNone(manifest["origin_session_id"])
        self.assertEqual(manifest["status"], "pending")
        self.assertTrue(paths.log_path.parent.name)


if __name__ == "__main__":
    unittest.main()

