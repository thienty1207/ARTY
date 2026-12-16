"""Hands the "MOV HEVC" video check other real encodings and prints what the gate says.

Run inside a worker or dev image (no network, synthetic data, nothing written):
    docker run -i --rm --network none <image> python - < mutation_codec_container.py
Before the fix every row said PASS (a false positive); after it every wrong row must say FAIL.
"""

import json

from app.tools import video_checks as vc
from app.tools.runtime_check import Check, exit_code, run_checks

real_encode = vars(vc)["_encode"]
rows = []
for label, (container, encoder) in {
    "correct: MOV HEVC": ("mov", "libx265"),
    "wrong codec: MOV H.264": ("mov", "libx264"),
    "wrong container: MP4 HEVC": ("mp4", "libx265"),
    "wrong codec and container: MP4 H.264": ("mp4", "libx264"),
}.items():
    vc._encode = lambda _c, _e, _real=real_encode, _use=(container, encoder), **o: _real(*_use, **o)
    report = run_checks([Check("pyav_mov_hevc", lambda: vc._codec_roundtrip("mov", "libx265"))])
    check = report["checks"]["pyav_mov_hevc"]
    rows.append({"produced": label, "verdict": check["status"], "gate_exit_code": exit_code(report),
                 "error": check.get("error")})
print(json.dumps(rows, indent=1))
