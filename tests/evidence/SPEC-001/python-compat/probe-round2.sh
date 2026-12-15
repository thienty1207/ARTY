#!/bin/sh
set -u
cp -r /src /tmp/p && cd /tmp/p
rm -f uv.lock
pip install -q uv==0.13.15 2>&1 | tail -1
PYV=${PYV:-3.14}
if [ "$PYV" = "3.12" ]; then sed -i 's/requires-python = .*/requires-python = ">=3.12,<3.13"/; s/pythonVersion = .*/pythonVersion = "3.12"/; s/py314/py312/' pyproject.toml; echo 3.12 > .python-version; fi
echo "=== lock + sync on $(python -V)"
uv lock 2>&1 | tail -5
uv sync --locked --extra worker --python $(which python) 2>&1 | tail -3
uv pip list 2>/dev/null | grep -Ei 'opencv|mediapipe|^av |numpy|scipy|dtaidistance|sounddevice|matplotlib|jax|protobuf'
echo "--- cv2 providers (dist names providing cv2)"
.venv/bin/python - <<'PY'
import importlib.metadata as m
prov=[d.metadata['Name'] for d in m.distributions() if any(str(f).startswith('cv2/') for f in (d.files or []))]
print(prov)
PY
echo "--- import smoke"
apt-get update -qq >/dev/null 2>&1; 
.venv/bin/python - <<'PY'
import importlib
for mname in ["fastapi","celery","sqlalchemy","asyncpg","alembic","psycopg","redis","structlog","httpx","cv2","av","numpy","scipy","dtaidistance","mediapipe"]:
    try:
        mod=importlib.import_module(mname); print("OK  ",mname,getattr(mod,"__version__",""))
    except Exception as e:
        print("FAIL",mname,type(e).__name__,str(e)[:200])
try:
    from mediapipe.tasks.python import vision
    print("OK   mediapipe.tasks.python.vision.PoseLandmarker:", hasattr(vision,"PoseLandmarker"))
except Exception as e: print("FAIL mediapipe.tasks vision",type(e).__name__,str(e)[:200])
PY
echo "--- uv.lock copy-out"
cp uv.lock /out/uv.lock.$PYV 2>/dev/null; ls -la /out
