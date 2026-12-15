#!/bin/sh
# Probe: install ARTY's candidate dependency set on one CPython version in Linux
set -u
PYV=$(python -c 'import sys;print(".".join(map(str,sys.version_info[:3])))')
echo "=== CPython $PYV $(uname -m) glibc/os: $(. /etc/os-release; echo $PRETTY_NAME)"
pip install -q uv 2>&1 | tail -1
uv --version
uv venv -q /v
. /v/bin/activate
API="fastapi uvicorn pydantic pydantic-settings sqlalchemy[asyncio] asyncpg alembic psycopg[binary] celery redis structlog httpx"
VID="mediapipe av opencv-python-headless numpy scipy dtaidistance"
echo "--- A: API+Celery only"
uv pip install $API 2>&1 | tail -3; echo "exit=$?"
echo "--- B: video libs, resolved together with API set"
uv pip install $VID 2>&1 | tail -8; echo "exit=$?"
echo "--- installed key versions"
uv pip list 2>/dev/null | grep -Ei '^(fastapi|uvicorn|pydantic|sqlalchemy|asyncpg|alembic|psycopg|celery|redis|structlog|httpx|mediapipe|av|opencv|numpy|scipy|dtaidistance|protobuf|jax|matplotlib) ' 
echo "--- cv2 providers"
uv pip list 2>/dev/null | grep -i opencv
echo "--- import smoke"
python - <<'PY'
import importlib
for m in ["fastapi","celery","sqlalchemy","asyncpg","alembic","psycopg","redis","structlog","httpx","mediapipe","av","cv2","numpy","scipy","dtaidistance"]:
    try:
        mod=importlib.import_module(m); print("OK  ",m,getattr(mod,"__version__",""))
    except Exception as e:
        print("FAIL",m,type(e).__name__,str(e)[:160])
try:
    from dtaidistance import dtw
    print("dtw C ext:", dtw.try_import_c(verbose=False))
except Exception as e: print("dtw err",e)
PY
