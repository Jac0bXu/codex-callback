"""Command-line interface."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from .runner import start_run
from .state import RunPaths, read_manifest


def _paths(cwd: Path, run_id: str) -> RunPaths:
    run_dir = cwd / ".codex-callback" / "runs" / run_id
    return RunPaths(run_id, run_dir, run_dir / "manifest.json", run_dir / "experiment.log",
                    run_dir / "completed.json", run_dir / "callback.log")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="codex-callback")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run")
    run.add_argument("--name")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    status = subparsers.add_parser("status")
    status.add_argument("run_id")
    args = parser.parse_args(argv)
    cwd = Path.cwd()
    if args.command == "run":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        launch_id = os.environ.get("CODEX_CALLBACK_LAUNCH_ID")
        if not launch_id or not command:
            parser.error("run requires CODEX_CALLBACK_LAUNCH_ID and a command after --")
        paths = start_run(cwd, command, launch_id, args.name)
        print(paths.run_id)
        return 0
    paths = _paths(cwd, args.run_id)
    if not paths.manifest_path.exists():
        parser.error(f"unknown run: {args.run_id}")
    print(paths.manifest_path.read_text(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

