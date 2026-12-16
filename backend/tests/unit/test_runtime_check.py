"""The runtime-check engine behind the worker image gate (``app.tools.runtime_check``).

It must not turn a broken runtime into a green report. The failure that motivated it: MediaPipe
imported fine while ``mp.Image`` died on a missing ``libEGL.so.1``, and an import-only gate said OK.
"""

import json

from app.tools.runtime_check import Check, exit_code, run_checks


def _raises(error: Exception) -> object:
    raise error


def test_all_passing_checks_give_ok_and_keep_the_detail() -> None:
    report = run_checks([Check("a", lambda: {"version": "1.0"}), Check("b", lambda: "fine")])
    assert report["ok"] is True
    assert report["checks"]["a"] == {"status": "PASS", "detail": {"version": "1.0"}}
    assert report["checks"]["b"]["status"] == "PASS"
    assert report["summary"] == {"PASS": 2, "FAIL": 0, "INFO": 0}
    assert exit_code(report) == 0


def test_a_failing_required_check_makes_the_report_not_ok() -> None:
    report = run_checks(
        [Check("imports", lambda: "ok"), Check("native", lambda: _raises(OSError("libEGL.so.1")))]
    )
    assert report["ok"] is False
    assert report["checks"]["imports"]["status"] == "PASS"  # a passing import must not mask it
    failed = report["checks"]["native"]
    assert failed["status"] == "FAIL"
    assert failed.get("error", "").startswith("OSError: ")
    assert "libEGL.so.1" in failed.get("error", "")
    assert report["summary"] == {"PASS": 1, "FAIL": 1, "INFO": 0}
    assert exit_code(report) == 1


def test_an_optional_check_that_fails_is_information_not_a_failure() -> None:
    report = run_checks(
        [
            Check("core", lambda: "ok"),
            Check("audio", lambda: _raises(OSError("PortAudio library not found")), required=False),
        ]
    )
    assert report["ok"] is True
    assert report["checks"]["audio"]["status"] == "INFO"
    assert "PortAudio" in report["checks"]["audio"].get("error", "")
    assert exit_code(report) == 0


def test_every_check_runs_even_after_an_early_failure() -> None:
    report = run_checks(
        [
            Check("first", lambda: _raises(RuntimeError("boom"))),
            Check("second", lambda: "still ran"),
        ]
    )
    assert list(report["checks"]) == ["first", "second"]
    assert report["checks"]["second"]["status"] == "PASS"
    assert report["ok"] is False


def test_an_import_error_is_a_failure_and_names_the_module() -> None:
    def missing() -> object:
        import definitely_not_a_real_module  # type: ignore[import-not-found]  # noqa: F401

        return None

    report = run_checks([Check("import", missing)])
    assert report["checks"]["import"]["status"] == "FAIL"
    assert "ModuleNotFoundError" in report["checks"]["import"].get("error", "")


def test_a_very_long_error_is_truncated() -> None:
    report = run_checks([Check("noisy", lambda: _raises(ValueError("x" * 5000)))])
    assert len(report["checks"]["noisy"].get("error", "")) <= 300


def test_the_report_is_plain_json() -> None:
    report = run_checks([Check("a", lambda: {"n": 1}), Check("b", lambda: _raises(OSError("x")))])
    assert json.loads(json.dumps(report)) == report


def test_no_checks_is_not_a_pass() -> None:
    # An empty gate proves nothing; treating it as OK would be the same false positive again.
    report = run_checks([])
    assert report["ok"] is False
    assert exit_code(report) == 1
