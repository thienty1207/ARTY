"""Run the functional video-runtime gate and print one JSON report.

Run inside the worker image:  python -m app.tools.check_video_libs

Exit 0 only when every *required* check passes. Optional capabilities (FFmpeg command-line tools,
PortAudio) are reported as INFO and never fail the gate. Synthetic data only: no model download,
no network, no GPU, no real video (see ``app.tools.video_checks``).
"""

import json
import platform
import sys

from app.tools.runtime_check import exit_code, run_checks
from app.tools.video_checks import library_versions, video_checks


def main() -> int:
    report = run_checks(video_checks())
    output = {"python": platform.python_version(), "versions": library_versions(), **report}
    print(json.dumps(output))
    return exit_code(report)


if __name__ == "__main__":
    sys.exit(main())
