"""Durable run-state storage."""
from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RunPaths:
    run_id: str
    run_dir: Path
    manifest_path: Path
    log_path: Path
    completed_path: Path
    callback_log_path: Path


def _now() -> str:
    return datetime.now(UTC).isoformat()


def create_run(cwd: Path, command: list[str], launch_id: str, name: str | None) -> RunPaths:
    run_id = secrets.token_urlsafe(12)
    run_dir = cwd / ".codex-callback" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    paths = RunPaths(
        run_id, run_dir, run_dir / "manifest.json", run_dir / "experiment.log",
        run_dir / "completed.json", run_dir / "callback.log",
    )
    write_manifest(paths, {
        "schema_version": 1, "run_id": run_id, "name": name, "cwd": str(cwd),
        "command": command, "launch_id": launch_id, "origin_session_id": None,
        "created_at": _now(), "started_at": None, "completed_at": None,
        "pid": None, "status": "pending", "exit_code": None,
        "callback_status": "pending",
    })
    return paths


def read_manifest(paths: RunPaths) -> dict[str, Any]:
    return json.loads(paths.manifest_path.read_text())


def write_manifest(paths: RunPaths, manifest: dict[str, Any]) -> None:
    temporary = paths.manifest_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(paths.manifest_path)

