"""Detached experiment execution."""
from __future__ import annotations

import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path

from .state import RunPaths, create_run, read_manifest, write_manifest


def _now() -> str:
    return datetime.now(UTC).isoformat()


def start_run(cwd: Path, command: list[str], launch_id: str, name: str | None) -> RunPaths:
    paths = create_run(cwd, command, launch_id, name)
    with paths.log_path.open("wb") as log_file:
        process = subprocess.Popen(
            command, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    manifest = read_manifest(paths)
    manifest.update({"pid": process.pid, "status": "running", "started_at": _now()})
    write_manifest(paths, manifest)
    threading.Thread(target=_watch, args=(paths, process), daemon=True).start()
    return paths


def _watch(paths: RunPaths, process: subprocess.Popen[bytes]) -> None:
    exit_code = process.wait()
    manifest = read_manifest(paths)
    manifest.update({
        "exit_code": exit_code, "completed_at": _now(),
        "status": "completed" if exit_code == 0 else "failed",
    })
    write_manifest(paths, manifest)
    paths.completed_path.write_text(
        '{"run_id": "' + paths.run_id + '", "exit_code": ' + str(exit_code) + "}\n"
    )

