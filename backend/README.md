# ARTY backend

The MVP uses one Python project for FastAPI and Celery, with separate processes and shared domain types. The S001 backend skeleton (FastAPI, Celery, Alembic, PostgreSQL, Redis, Compose) exists and runs; see "Run, test and troubleshoot (S001)" below. [SPEC-001](../docs/specs/SPEC-001-FOUNDATION.md) sets up Linux containers via Docker Compose on Windows, pins dependencies and documents the local commands.

## Python environment

[uv](https://docs.astral.sh/uv/) manages the Python interpreter, the local virtual environment and project dependencies. Uvicorn serves the FastAPI application. The owner pinned **CPython 3.14.11** (16/12/2026): `.python-version` and the Dockerfile build argument `PYTHON_VERSION` both say `3.14.11`, while `requires-python = ">=3.14,<3.15"` stays the compatibility range. Do not move to another patch version, or back to 3.12 or 3.13, without the owner. `python -m app.tools.check_python_version` and a unit test fail on any other interpreter; CI sets `UV_PYTHON=3.14.11` because `uv run --no-project` from the repository root does not read `.python-version`. Dependencies are declared in `pyproject.toml`. Commit [`uv.lock`](https://docs.astral.sh/uv/concepts/projects/layout/) alongside those files. Keep `.venv` local.

Use [`uv sync --locked`](https://docs.astral.sh/uv/concepts/projects/sync/) in CI so a stale lockfile is reported. Install video dependencies through a worker extra and keep development tools in a separate group. The API can enqueue a task by name without importing the video processing libraries.

## Database changes

SQLAlchemy defines how Python reads and writes PostgreSQL data. [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html) records how to move an existing database from one schema version to the next.

For example, S007 could introduce the `users` table and S009 could add an `analysis_jobs` table referencing those users. The second migration adds the new table and its constraints while preserving existing accounts. Each environment runs the pending migrations in order. Keep migration files in Git with the code that needs them.

Review every [generated migration](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) before applying it. Alembic may interpret a column rename as dropping a column and adding a new one. Confirm data preservation, deployment order and recovery before applying the change. Run migrations as a separate step outside API and worker startup.

Use Pyright strict, Ruff and pytest in CI. Start debugging with the response's `X-Request-ID` and the matching API log. From S009, use `job_id`, `stage` and `attempt` to locate a worker failure. See [ARCHITECTURE](../docs/ARCHITECTURE.md).

[ADR-021](../docs/DECISIONS.md#adr-021) assigns email verification, account recovery and revocable sessions to ARTY in FastAPI/PostgreSQL. S001 uses a fake session adapter. Real authentication starts in S007.

Flutter UI Preview uses fake backend/provider adapters and synthetic data by default. Do not point the preview at production services or credentials. Preview run and review requirements are in [UI-REVIEW](../docs/UI-REVIEW.md).

## Run, test and troubleshoot (S001)

Commands run from the repository root unless a folder is named. They were run on Windows 11 with Docker Desktop (Linux containers), `uv` 0.13.15 and CPython 3.14. Use `--` in PowerShell exactly as written.

| Goal | Command |
|---|---|
| Install the locked environment for host tools | `uv sync --locked` (in `backend/`) |
| Start the development stack (API, worker, PostgreSQL, Redis) | `docker compose up -d --build` |
| Stop it, keep the data | `docker compose stop` (start again with `docker compose start`) |
| Stop and remove containers, keep the data volumes | `docker compose down` |
| Check it | `curl -i http://127.0.0.1:8000/healthz` and `/readyz` (ports are published on `127.0.0.1` only) |
| Run the API on the host without Docker | `uv run uvicorn app.main:create_app --factory --no-access-log` (in `backend/`, needs PostgreSQL and Redis) |
| Run every backend quality gate in a disposable stack | `uv run --no-project python scripts/test_backend.py` |
| Run only some tests there | `uv run --no-project python scripts/test_backend.py -- tests/unit -k logging` |
| Unit and process tests on the host | `uv run pytest -m "not integration"` (in `backend/`) |
| Smoke the development Compose file in a throwaway project | `uv run --no-project python scripts/smoke_backend_stack.py` |
| Prove tests cannot touch development data | `uv run --no-project python scripts/verify_test_isolation.py` |
| Check the interpreter is the pinned CPython | `uv run python -m app.tools.check_python_version` (in `backend/`; exit 1 on another version) |
| Prove the video stack works in the worker image | `docker run --rm arty-test-worker:local python -m app.tools.check_video_libs` (the image is built by `scripts/test_backend.py`, which also runs this) |
| SPEC-003 experiments (worker extra) | `python -m app.tools.pose_spike`, `pose_parity`, `frame_parity --expect …`, `dataset check`; evaluations `python -m tests.support.reliability_eval`, `stabilization_eval`, `motion_cases` (shared Python/Dart cases) |
| Compare an image with `uv.lock` | `uv run --no-project python scripts/verify_image_lock.py arty-worker:latest --group worker` (groups: `api`, `worker`, `dev`) |
| Find shared libraries an image cannot resolve | `uv run --no-project python scripts/audit_native_libs.py arty-worker:latest --fail-on-missing` (a failed `ldd`, empty output or an unparsed line is an audit failure, not a clean result) |
| Prove an image holds the current source | `uv run --no-project python scripts/verify_image_source.py arty-worker:latest --target worker` (targets: `api`, `worker`, `dev`; lists changed, missing, unexpected and EOL-only files; an empty comparison fails). It first compares the image's `io.arty.image-target` label (set by `LABEL` in the final stage of each Dockerfile target; `arty-migrate` is the `api` target) with `--target`, because matching files cannot tell a smaller target from a superset image: a label for another target fails as `target mismatch`, no label as `missing target metadata`, differing files as `source mismatch`, Docker errors as `docker failure`; `verify_image_lock.py` reports `dependency mismatch`. An image built before the label existed fails until rebuilt. Rebuild with `docker compose build` when it reports a difference; a stale image otherwise passes the lock and library checks. |

`--no-access-log` matters when you start Uvicorn yourself: its own access log prints the raw request target, query string included. The app also disables that logger when it starts, so the flag is a second layer, not the only one.

### Video runtime in the worker image

`python -m app.tools.check_video_libs` is a functional gate, not an import check. It performs real operations on synthetic data (no model, network or GPU): `mp.Image` round trip, OpenCV colour/resize/PNG/JPEG, PyAV frame and codec round trips (MP4/MOV with H.264 and HEVC; each case checks the decoded codec **and** the container's `major_brand`: `isom` for MP4, `qt` for MOV, because the demuxer name `mov,mp4,m4a,3gp,3g2,mj2` is the same for both, 10-bit HEVC, variable frame rate, rotation metadata, invalid input), NumPy, SciPy and the `dtaidistance` C extension including the alignment path. It also asserts the user: the worker image declares `ARTY_EXPECTED_UID=10001` and the gate fails if it runs as another uid (the dev image runs as root and declares none, so the uid is only reported). Any required failure exits 1. The gate runs in the worker and dev images, never in the API image, which has no video libraries.

Things a later change must know:

* MediaPipe's `libmediapipe.so` links `libEGL.so.1` and `libGLESv2.so.2`. `import mediapipe` works without them and the first `mp.Image` fails, so the worker and dev images install `libegl1` and `libgles2` (stage `runtime-video` in the Dockerfile; +about 280 MB).
* The `ffmpeg` and `ffprobe` **executables are not installed**. PyAV bundles the FFmpeg libraries and covers decode, probing, timestamps and rotation metadata. Whether a command-line tool is needed (process isolation and resource limits for untrusted uploads) is a question for S008.
* PortAudio is not installed. `sounddevice` comes in through `mediapipe` for its audio tasks, which ARTY does not use, and importing MediaPipe's vision API does not load it. The gate reports it as INFO.
* `mediapipe` still declares `opencv-contrib-python`, which also provides `cv2`. The project excludes it (`[tool.uv] exclude-dependencies`) and uses `opencv-python-headless`; the gate fails if more or fewer than one distribution provides `cv2`.
* Not verified here: pose inference (needs a model, S003), performance, real camera clips, HDR.

### Tests never share data with development

`compose.yaml` is the development stack. Tests use `compose.test.yaml`, started only by `scripts/test_backend.py`: its own project (`arty-test-<random>`), network, PostgreSQL in `tmpfs`, Redis without persistence, its own Celery queue (`arty-test`), no named volume and no fixed host port. Every run creates a new random `ARTY_SANDBOX_TOKEN`, writes it into the new database (`ALTER DATABASE ... SET arty.sandbox_token`) and uses it as the Redis password, and removes only its own project afterwards.

Destructive steps (`alembic downgrade`, `alembic stamp` backwards, `--purge`, and the integration tests themselves) go through `app/core/safety.py`. A target is accepted only if **all** of these agree: `ARTY_ENVIRONMENT=test`; a sandbox token of at least 32 characters; the address is not the development default; the database name starts with `arty_test`; the database contains the marker equal to the token; for Redis, the password equals the token and persistence is off. A name or one variable is never enough. Upgrades (what the `migrate` service runs) stay allowed anywhere. A bare `pytest` on the host stops before the first test with exit code 2 if integration tests would run against anything else; use `-m "not integration"` or the script above.

### Finding a request in the logs

1. Every response carries `X-Request-ID`; error bodies repeat it as `error.request_id`.
2. `docker compose logs api worker | findstr <request_id>` (PowerShell) or `grep <request_id>` shows its lines as JSON. `request.completed` has `method`, `status`, `duration_ms`, `route` (the registered template such as `/users/{user_id}`, or `(unmatched)`), `module` and `error_code` when there was one. A crash adds `request.unhandled_exception` with the exception types and where they were raised (relative file, line, function).
3. Logs never contain query strings, concrete paths, headers, exception messages, notes, source lines, locals, task arguments or task results. For a Celery failure the line keeps `task_id`, `task_name` and `error_type`.

Limits: text that your own code puts into a log field or the `event` is only scrubbed by pattern (bearer tokens, URL query strings and passwords, absolute paths), which cannot catch every secret in free text. Keep sensitive values out of log calls. Output that bypasses logging (a process crash printed by the interpreter, `print`) is not filtered.
