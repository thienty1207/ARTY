"""ARTY local worker smoke test. Run with Python 3.11+ and Docker Desktop.
Usage: python arty_worker_smoke.py [local-image]
No mounts, model downloads, or external network. Tests use synthetic data.
An output status of FAIL affects the exit code. INFO is diagnostic only.
"""
import json
import subprocess
import sys


def run_checks():
    import io
    import importlib.metadata as md
    import os
    import platform
    import shutil
    from fractions import Fraction

    results = {}

    def check(name, fn, optional=False):
        try:
            detail = fn()
            results[name] = {"status": "PASS", "detail": detail}
        except Exception as exc:
            results[name] = {
                "status": "INFO" if optional else "FAIL",
                "error": f"{type(exc).__name__}: {exc}"[:220],
            }

    def python_version():
        if platform.python_version() != "3.14.11":
            raise ValueError("Expected CPython 3.14.11")
        return platform.python_version()

    def image():
        import cv2
        import numpy as np
        import av

        data = np.arange(32 * 64 * 3, dtype=np.uint8).reshape(32, 64, 3)
        gray = cv2.cvtColor(data, cv2.COLOR_RGB2GRAY)
        assert cv2.resize(gray, (8, 4)).shape == (4, 8)
        ok, png = cv2.imencode(".png", data)
        assert ok and np.array_equal(cv2.imdecode(png, cv2.IMREAD_COLOR), data)
        assert cv2.imencode(".jpg", data)[0]
        vf = av.VideoFrame.from_ndarray(data, format="rgb24")
        assert np.array_equal(vf.to_ndarray(format="rgb24"), data)
        assert np.isclose(np.linalg.norm([3.0, 4.0]), 5.0)
        providers = md.packages_distributions().get("cv2", [])
        assert providers == ["opencv-python-headless"], providers
        return {"cv2": cv2.__version__, "numpy": np.__version__, "av": av.__version__}

    def pose_image():
        import mediapipe as mp
        import numpy as np
        from mediapipe.tasks.python.vision import PoseLandmarker

        data = np.arange(64 * 64 * 3, dtype=np.uint8).reshape(64, 64, 3)
        frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=data)
        assert (frame.width, frame.height) == (64, 64)
        assert np.array_equal(frame.numpy_view(), data)
        return [mp.__version__, PoseLandmarker.__name__, "image round trip only"]

    def math_check():
        import numpy as np
        from scipy.spatial.distance import euclidean
        from scipy.signal import savgol_filter

        assert euclidean([0, 0], [3, 4]) == 5
        assert np.allclose(savgol_filter(np.arange(7.0), 5, 2), np.arange(7.0))
        return md.version("scipy")

    def alignment():
        import numpy as np
        from dtaidistance import dtw, dtw_ndim

        a = np.array([0.0, 1.0, 2.0, 3.0])
        b = np.array([0.0, 1.0, 1.0, 2.0, 3.0])
        assert dtw.distance_fast(a, a) == 0
        assert dtw.distance_fast(a, np.array([0.0, 1.0, 2.0, 4.0])) == 1
        path = dtw.warping_path_fast(a, b, window=2)
        assert path == [(0, 0), (1, 1), (1, 2), (2, 3), (3, 4)], path
        assert dtw_ndim.distance_fast(np.stack([a, a], 1), np.stack([b, b], 1)) == 0
        return {"version": md.version("dtaidistance"), "native_path": path}

    def video(fmt, enc, ten_bit=False):
        import av
        import numpy as np

        target = io.BytesIO()
        ticks = [0, 33, 84, 124, 170]
        pix = "yuv420p10le" if ten_bit else "yuv420p"
        with av.open(target, mode="w", format=fmt) as out:
            stream = out.add_stream(enc, rate=25)
            codec = stream.codec_context
            codec.width, codec.height = 96, 64
            codec.pix_fmt = pix
            codec.time_base = Fraction(1, 1000)
            codec.thread_count = 1
            opts = {"preset": "ultrafast"}
            if enc == "libx265":
                opts["x265-params"] = "log-level=error:pools=none:frame-threads=1"
            codec.options = opts
            stream.set_display_rotation(90)
            for i, tick in enumerate(ticks):
                array = np.full((64, 96, 3), i * 40, np.uint8)
                frame = av.VideoFrame.from_ndarray(array, format="rgb24")
                frame.pts, frame.time_base = tick, Fraction(1, 1000)
                out.mux(stream.encode(frame))
            out.mux(stream.encode())
        target.seek(0)
        with av.open(target, "r") as media:
            frames = list(media.decode(video=0))
            times = [round(x.pts * x.time_base * 1000) for x in frames]
            assert times == ticks, times
            assert frames[0].rotation == 90, frames[0].rotation
            assert frames[0].format.name == pix, frames[0].format.name
            for i, frame in enumerate(frames):
                assert abs(float(frame.to_ndarray(format="rgb24").mean()) - i * 40) < 5
            return {"timestamps_ms": times, "rotation_metadata": 90, "pix_fmt": pix}

    def invalid():
        import av

        try:
            av.open(io.BytesIO(b"ARTY synthetic invalid video"))
        except av.error.InvalidDataError:
            return "rejected"
        raise ValueError("Invalid video was accepted")

    def audio():
        import sounddevice as sd

        return sd.get_portaudio_version()

    check("python", python_version)
    check("image", image)
    check("scipy", math_check)
    check("dtw", alignment)
    for container in ("mp4", "mov"):
        for encoder in ("libx264", "libx265"):
            check(f"{container}_{encoder}", lambda: video(container, encoder))
    check("mov_hevc_10bit", lambda: video("mov", "libx265", True))
    check("bad_input", invalid)
    check("mediapipe", pose_image)
    check("optional_audio", audio, optional=True)
    report = {
        "python": platform.python_version(),
        "uid": os.getuid(),
        "commands": {cmd: bool(shutil.which(cmd)) for cmd in ("ffmpeg", "ffprobe")},
        "checks": results,
    }
    print(json.dumps(report, indent=2))
    return int(any(item["status"] == "FAIL" for item in results.values()))


if __name__ == "__main__":
    import inspect

    image = sys.argv[1] if len(sys.argv) > 1 else "arty-test-worker:local"
    source = "import json\n" + inspect.getsource(run_checks) + "\nraise SystemExit(run_checks())\n"
    cmd = [
        "docker", "run", "--rm", "-i", "--pull", "never", "--network", "none", "--read-only",
        "--tmpfs", "/tmp:rw,size=128m", "--env", "MPLCONFIGDIR=/tmp/mpl",
        "--env", "OPENBLAS_NUM_THREADS=1", "--env", "OMP_NUM_THREADS=1",
        "--memory", "1g", "--cpus", "2", "--entrypoint", "python", image, "-B", "-",
    ]
    result = subprocess.run(cmd, input=source, text=True, check=False)
    sys.exit(result.returncode)
