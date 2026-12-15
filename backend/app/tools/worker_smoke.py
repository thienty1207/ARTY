"""Prove API -> Redis -> worker -> PostgreSQL with one synthetic task.

Run (with the stack up):  python -m app.tools.worker_smoke
Exit code 0 only when the worker finished the run within the timeout.
"""

import json
import sys
import time
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import make_sync_engine
from app.modules.foundation.smoke import create_smoke_run, get_smoke_run
from app.workers.celery_app import SMOKE_TASK_NAME, celery_app


def run(timeout_seconds: float = 30.0) -> dict[str, object]:
    engine = make_sync_engine(get_settings())
    try:
        with Session(engine) as session, session.begin():
            run_id = create_smoke_run(session)
        # Enqueue by task name with the ID only, as the API would.
        celery_app.send_task(SMOKE_TASK_NAME, args=[str(run_id)])

        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            with Session(engine) as session:
                row = get_smoke_run(session, uuid.UUID(str(run_id)))
                if row is not None and row.finished_at is not None:
                    return {
                        "ok": True,
                        "smoke_run_id": str(run_id),
                        "worker_name": row.worker_name,
                        "latency_ms": round(
                            (row.finished_at - row.created_at).total_seconds() * 1000
                        ),
                    }
            time.sleep(0.25)
        return {"ok": False, "smoke_run_id": str(run_id), "reason": "timeout"}
    finally:
        engine.dispose()


if __name__ == "__main__":
    result = run()
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
