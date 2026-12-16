"""``ldd`` output must be interpreted strictly: a failed ldd is a problem, never a clean result."""

from app.tools.ldd_report import interpret_ldd

RESOLVED = """\tlinux-vdso.so.1 (0x00007ffc3a1f2000)
\tlibm.so.6 => /lib/x86_64-linux-gnu/libm.so.6 (0x00007f0e5a2b0000)
\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x00007f0e5a0cf000)
\t/lib64/ld-linux-x86-64.so.2 (0x00007f0e5a3d8000)
"""


def test_a_fully_resolved_binary_is_clean() -> None:
    result = interpret_ldd(0, RESOLVED, "")
    assert result == {"missing": [], "problem": None, "static": False}


def test_missing_libraries_are_named() -> None:
    out = RESOLVED + "\tlibEGL.so.1 => not found\n\tlibGLESv2.so.2 => not found\n"
    result = interpret_ldd(0, out, "")
    assert result["missing"] == ["libEGL.so.1", "libGLESv2.so.2"]
    assert result["problem"] is None


def test_a_static_binary_is_not_an_error() -> None:
    for out, err in (("\tnot a dynamic executable\n", ""), ("", "not a dynamic executable\n")):
        assert interpret_ldd(1, out, err) == {"missing": [], "problem": None, "static": True}
    assert interpret_ldd(0, "\tstatically linked\n", "")["problem"] is None


def test_a_failed_ldd_is_a_problem_even_without_a_not_found_line() -> None:
    """The old check only looked for 'not found' in stdout, so this passed as clean."""
    result = interpret_ldd(1, "", "ldd: ./libx.so: Permission denied")
    assert result["problem"] is not None
    assert "exit 1" in str(result["problem"])


def test_a_crashing_ldd_is_a_problem() -> None:
    assert interpret_ldd(139, "", "")["problem"] is not None


def test_unexpected_output_is_a_problem_not_silently_ignored() -> None:
    result = interpret_ldd(0, RESOLVED + "\tsomething odd happened here\n", "")
    assert result["problem"] is not None
    assert "unparsed" in str(result["problem"])


def test_empty_output_from_a_successful_ldd_is_a_problem() -> None:
    assert interpret_ldd(0, "", "")["problem"] is not None


def test_a_missing_library_is_still_reported_next_to_an_unparsed_line() -> None:
    result = interpret_ldd(0, "\tlibx.so => not found\n\tgarbage line\n", "")
    assert result["missing"] == ["libx.so"]
    assert result["problem"] is not None
