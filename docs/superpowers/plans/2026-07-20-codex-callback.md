# Codex Callback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python CLI and Codex skill that resume the originating Codex CLI session exactly once when a detached experiment exits.

**Architecture:** The standard-library package stores each run beneath `.codex-callback/runs/`. `run` launches an experiment and watcher; `callback` atomically claims the run then calls `codex exec resume` with final artifact paths. The `exec` wrapper creates a launch token before starting Codex, captures its session ID from JSONL, and persists a launch-token-to-session mapping that experiment commands can resolve.

**Tech Stack:** Python 3.10+ standard library, `unittest`, `pyproject.toml`, Markdown.

## Global Constraints

- Python `>=3.10`; no runtime dependencies.
- Store logs and JSON state only under `.codex-callback/runs/`.
- Execute experiment commands as argument arrays; never use `shell=True`.
- Never pass Codex approval/sandbox bypass flags or use `resume --last`.
- Use an atomic lock so a completed run resumes its session at most once.

---

### Task 1: Package and manifest store

**Files:**
- Create: `pyproject.toml`
- Create: `src/codex_callback/__init__.py`
- Create: `src/codex_callback/state.py`
- Create: `tests/test_state.py`
- Modify: `README.md`

**Interfaces:** `RunPaths`; `create_run(cwd: Path, command: list[str], launch_id: str, name: str | None) -> RunPaths`; `read_manifest(paths: RunPaths) -> dict`; `write_manifest(paths: RunPaths, manifest: dict) -> None`.

- [ ] **Step 1: Write the failing test**

```python
def test_create_run_persists_argv_and_session(tmp_path: Path) -> None:
    paths = create_run(tmp_path, ["python", "train.py", "--epochs", "2"], "launch-123", "trial")
    manifest = read_manifest(paths)
    assert manifest["command"] == ["python", "train.py", "--epochs", "2"]
    assert manifest["launch_id"] == "launch-123"
    assert manifest["origin_session_id"] is None
```

- [ ] **Step 2: Verify failure**

Run: `python -m unittest tests.test_state -v`

Expected: FAIL because `codex_callback.state` does not exist.

- [ ] **Step 3: Implement the minimum store**

Create a UUID-named run directory. Persist schema version, CWD, argv, launch token, resolved origin session ID (initially null), timestamps, PID, status, exit code, and callback status. Use this implementation for all manifest writes:

```python
def write_manifest(paths: RunPaths, manifest: dict) -> None:
    temporary = paths.manifest_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(paths.manifest_path)
```

Add `[project.scripts]` mapping `codex-callback` to `codex_callback.cli:main`.

- [ ] **Step 4: Verify and commit**

Run: `python -m unittest tests.test_state -v`

Expected: PASS.

```sh
git add pyproject.toml src/codex_callback tests/test_state.py README.md
git commit -m "feat: add run manifest storage"
```

### Task 2: Detached runner and status CLI

**Files:**
- Create: `src/codex_callback/runner.py`
- Create: `src/codex_callback/cli.py`
- Create: `tests/test_runner.py`
- Modify: `README.md`

**Interfaces:** `start_run(cwd: Path, command: list[str], launch_id: str, name: str | None) -> RunPaths`; commands `run` and `status`.

- [ ] **Step 1: Write failing tests**

```python
def test_start_run_logs_output_and_marks_completed(tmp_path: Path) -> None:
    paths = start_run(tmp_path, [sys.executable, "-c", "print('done')"], "launch-123", None)
    wait_for(lambda: read_manifest(paths)["status"] == "completed")
    assert paths.log_path.read_text() == "done\n"
    assert read_manifest(paths)["exit_code"] == 0

def test_run_requires_launch_token() -> None:
    with patch.dict(os.environ, {}, clear=True):
        assert main(["run", "--", "echo", "nope"]) == 2
```

- [ ] **Step 2: Verify failure**

Run: `python -m unittest tests.test_runner -v`

Expected: FAIL because runner and CLI do not exist.

- [ ] **Step 3: Implement detached execution**

Use:

```python
with paths.log_path.open("wb") as log_file:
    process = subprocess.Popen(
        command, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
```

Persist PID and `running` before starting a non-daemon watcher. The watcher calls `wait()`, writes immutable `completed.json`, changes status to `completed` or `failed`, and calls Task 3's delivery function. `status RUN_ID` prints its manifest JSON; missing run IDs return 2.

- [ ] **Step 4: Verify and commit**

Run: `python -m unittest tests.test_runner -v`

Expected: PASS.

```sh
git add src/codex_callback/runner.py src/codex_callback/cli.py tests/test_runner.py README.md
git commit -m "feat: run detached experiments"
```

### Task 3: Exactly-once resume callback

**Files:**
- Create: `src/codex_callback/callback.py`
- Create: `tests/test_callback.py`
- Modify: `src/codex_callback/cli.py`

**Interfaces:** `deliver_callback(paths: RunPaths, codex_bin: str = "codex") -> bool`; command `callback RUN_ID`.

- [ ] **Step 1: Write failing tests**

```python
def test_callback_resumes_origin_once(tmp_path: Path) -> None:
    paths = completed_run(tmp_path, launch_id="launch-123", session_id="thread-123", exit_code=1)
    with patch("codex_callback.callback.subprocess.run",
               return_value=subprocess.CompletedProcess([], 0)) as run:
        assert deliver_callback(paths)
        assert deliver_callback(paths)
    assert run.call_count == 1
    assert run.call_args.args[0][:4] == ["codex", "exec", "resume", "thread-123"]

def test_callback_failure_is_persisted(tmp_path: Path) -> None:
    paths = completed_run(tmp_path, launch_id="launch-123", session_id="thread-123", exit_code=1)
    with patch("codex_callback.callback.subprocess.run", side_effect=OSError("missing")):
        assert not deliver_callback(paths)
    assert read_manifest(paths)["callback_status"] == "failed"
```

- [ ] **Step 2: Verify failure**

Run: `python -m unittest tests.test_callback -v`

Expected: FAIL because `callback.py` does not exist.

- [ ] **Step 3: Implement claim and delivery**

Claim delivery with `(run_dir / "callback.lock").mkdir()`; a `FileExistsError` must be a no-op if already delivered. Invoke:

```python
subprocess.run(
    [codex_bin, "exec", "resume", session_id, prompt],
    cwd=manifest["cwd"], check=False, capture_output=True, text=True,
)
```

The prompt contains only run ID, final status, exit code, manifest path, and experiment-log path. Save output to `callback.log`. Persist `delivered` only for exit code 0; persist `failed` and remove the lock on failure so explicit manual retry works.

- [ ] **Step 4: Verify and commit**

Run: `python -m unittest tests.test_callback -v`

Expected: PASS.

```sh
git add src/codex_callback/callback.py src/codex_callback/cli.py tests/test_callback.py
git commit -m "feat: resume codex on completion"
```

### Task 4: Session-aware launcher and Codex skill

**Files:**
- Create: `src/codex_callback/session.py`
- Create: `skills/codex-callback/SKILL.md`
- Create: `skills/codex-callback/agents/openai.yaml`
- Create: `tests/test_session.py`
- Modify: `src/codex_callback/cli.py`
- Modify: `README.md`

**Interfaces:** `extract_session_id(line: str) -> str | None`; command `exec`.

- [ ] **Step 1: Write failing parser tests**

```python
def test_extract_session_id_from_started_event() -> None:
    assert extract_session_id('{"type":"thread.started","thread_id":"thread-123"}') == "thread-123"

def test_extract_session_id_ignores_other_events() -> None:
    assert extract_session_id('{"type":"item.completed"}') is None
```

- [ ] **Step 2: Verify failure**

Run: `python -m unittest tests.test_session -v`

Expected: FAIL because `session.py` does not exist.

- [ ] **Step 3: Implement wrapper and skill**

Before launching Codex, generate a launch token and set it as `CODEX_CALLBACK_LAUNCH_ID` in the child environment. Proxy `codex exec --json` stdout unchanged; parse JSON lines and record the first `thread_id` in `.codex-callback/sessions/<launch-token>.json`. `run` persists the inherited token, and the watcher resolves the mapping before callback delivery. If no ID is exposed, persist the unresolved state and return an actionable error; do not guess with `--last`.

Create skill frontmatter triggered by long-running experiments, simulations, benchmarks, and training. The body requires `codex-callback run -- <argv>`, requires the agent to end its turn after launch, and requires manifest/log inspection when resumed. Generate its `openai.yaml` using the installed skill creator.

- [ ] **Step 4: Verify and commit**

Run: `python -m unittest discover -s tests -v && python /home/ubuntu/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/codex-callback`

Expected: all tests and skill validation PASS.

```sh
git add src/codex_callback/session.py skills/codex-callback tests/test_session.py src/codex_callback/cli.py README.md
git commit -m "feat: add session launcher and skill"
```

### Task 5: End-to-end test and documentation

**Files:**
- Create: `.gitignore`
- Create: `tests/test_e2e.py`
- Modify: `README.md`

**Interfaces:** Runs the public `run` → watcher → `callback` path against a fake `codex` executable.

- [ ] **Step 1: Write failing regression test**

```python
def test_failure_resumes_saved_session(tmp_path: Path) -> None:
    result = invoke_cli(
        tmp_path, ["run", "--", sys.executable, "-c", "raise SystemExit(3)"],
        env={"CODEX_CALLBACK_LAUNCH_ID": "launch-123", "PATH": fake_codex_path},
    )
    paths = paths_from_run_id(tmp_path, result.stdout)
    wait_for(lambda: read_manifest(paths)["callback_status"] == "delivered")
    assert read_manifest(paths)["exit_code"] == 3
    assert "thread-123" in fake_codex_invocation(tmp_path)
```

- [ ] **Step 2: Verify failure**

Run: `python -m unittest tests.test_e2e -v`

Expected: FAIL until the full workflow is integrated.

- [ ] **Step 3: Finish project hygiene and user docs**

Ignore `.codex-callback/`, `.venv/`, `__pycache__/`, and `*.egg-info/`. Document installation, `codex-callback exec`, run/status/manual-callback workflows, no-polling behavior, local-CLI limitation, and no automatic retry/bypass behavior.

- [ ] **Step 4: Final verification and commit**

Run: `python -m unittest discover -s tests -v && git diff --check && git status --short`

Expected: tests PASS; no whitespace errors; only intended files are staged.

```sh
git add .gitignore tests/test_e2e.py README.md
git commit -m "test: cover callback workflow"
```
