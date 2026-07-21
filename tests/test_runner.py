import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_callback.cli import main
from codex_callback.runner import start_run
from codex_callback.state import read_manifest


def wait_for(predicate) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


class RunnerTests(unittest.TestCase):
    def test_start_run_logs_output_and_marks_completed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = start_run(Path(temporary), [sys.executable, "-c", "print('done')"], "launch-123", None)
            wait_for(lambda: read_manifest(paths)["status"] == "completed")
            self.assertEqual(paths.log_path.read_text(), "done\n")
            self.assertEqual(read_manifest(paths)["exit_code"], 0)

    def test_run_requires_launch_token(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as error:
                main(["run", "--", "echo", "nope"])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
