"""Compare frames dumped by the Android pose spike with the same frames decoded by PyAV.

    python -m app.tools.frame_parity --dumps DIR --clips DIR --apk TEST.apk \\
        --expect clip_0,clip_48 [--out r.json]

``--dumps`` holds, for each frame, ``<clip>_<n>.json`` (width, height, rotation, frame, matrix and
build, the SHA-256 of the test APK that wrote it),
``.i420`` (the decoder's cropped planes, unrotated) and ``.kotlin.argb`` / ``.libyuv.argb`` (the
converters' upright output, 32-bit big-endian ARGB).

The planes should be byte-identical to FFmpeg's, as H.264 decoding is bit-exact. The RGB pictures
are measured, not judged, against PyAV's (what the Python reference gives the model) and against the
exact BT.601/709 formula with nearest-sample chroma. Exit code 0: every expected frame
(``--expect``) of this build (``--apk``) was compared and its planes are identical; 1: a plane
differs, a frame is missing, or a dump holds another frame than its name says or comes from another
build; 3: nothing states which frames or which build to expect (UNVERIFIED). Needs the ``worker``
extra.
"""

import argparse
import hashlib
import importlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.tools.private_data import PrivateDataError, keep_private, refuse_agent

_WEIGHTS = {"BT601": (0.299, 0.114), "BT709": (0.2126, 0.0722)}  # (Kr, Kb)


def _decoded(av: Any, clip: Path, index: int) -> Any:
    with av.open(str(clip), options={"protocol_whitelist": "file"}) as container:
        for position, frame in enumerate(container.decode(video=0)):
            if position == index:
                return frame
    raise SystemExit(f"{clip.name} has no frame {index}")


def _planes(numpy: Any, frame: Any) -> list[Any]:
    """Y, U and V of a yuv420p frame without the line padding."""
    result: list[Any] = []
    for number, plane in enumerate(frame.planes):
        width = frame.width if number == 0 else (frame.width + 1) // 2
        height = frame.height if number == 0 else (frame.height + 1) // 2
        rows = numpy.frombuffer(plane, numpy.uint8).reshape(-1, plane.line_size)
        result.append(rows[:height, :width])
    return result


def _upright(numpy: Any, image: Any, rotation: int) -> Any:
    """Turn a decoded picture the way the Python reference does."""
    return numpy.rot90(image, k=-(rotation // 90)) if rotation else image


def _formula(numpy: Any, planes: list[Any], matrix: str) -> Any:
    """RGB by the defining equations, each chroma sample covering its 2x2 pixels."""
    standard, value_range = matrix.split("_")
    kr, kb = _WEIGHTS[standard]
    kg = 1 - kr - kb
    y, u, v = (plane.astype(numpy.float64) for plane in planes)
    rows = numpy.arange(y.shape[0]) // 2
    columns = numpy.arange(y.shape[1]) // 2
    full = value_range == "FULL"
    luma = y if full else (y - 16) * 255 / 219
    scale = 1 if full else 255 / 224
    cb = (u[rows][:, columns] - 128) * scale
    cr = (v[rows][:, columns] - 128) * scale
    red = luma + 2 * (1 - kr) * cr
    green = luma - 2 * kb * (1 - kb) / kg * cb - 2 * kr * (1 - kr) / kg * cr
    blue = luma + 2 * (1 - kb) * cb
    rgb = numpy.stack([red, green, blue], axis=-1)
    return numpy.clip(numpy.rint(rgb), 0, 255).astype(numpy.uint8)


def _errors(numpy: Any, image: Any, reference: Any) -> dict[str, Any]:
    difference = image.astype(numpy.int16) - reference.astype(numpy.int16)
    channels = difference.reshape(-1, 3)
    size = numpy.abs(channels)
    return {
        "mean": numpy.round(size.mean(axis=0), 4).tolist(),
        "signed_mean": numpy.round(channels.mean(axis=0), 4).tolist(),
        "largest": size.max(axis=0).tolist(),
        "percent_over_2": round(float((size > 2).mean()) * 100, 4),
    }


def compare(av: Any, numpy: Any, dump: Path, clips: Path) -> dict[str, Any]:
    facts = json.loads(dump.read_text(encoding="utf-8"))
    stem = dump.stem
    clip = clips / f"{stem.rsplit('_', 1)[0]}.mp4"
    frame = _decoded(av, clip, facts["frame"])
    width, height = facts["width"], facts["height"]
    chroma = ((height + 1) // 2, (width + 1) // 2)
    raw = numpy.frombuffer((dump.parent / f"{stem}.i420").read_bytes(), numpy.uint8)
    luma = width * height
    planes = [
        raw[:luma].reshape(height, width),
        raw[luma : luma + chroma[0] * chroma[1]].reshape(chroma),
        raw[luma + chroma[0] * chroma[1] :].reshape(chroma),
    ]
    mine = _planes(numpy, frame)
    identical = all(numpy.array_equal(a, b) for a, b in zip(planes, mine, strict=True))
    rotation = facts["rotation"]
    pyav = _upright(numpy, frame.to_ndarray(format="rgb24"), rotation)
    formula = _upright(numpy, _formula(numpy, planes, facts["matrix"]), rotation)
    report: dict[str, Any] = {
        "clip": clip.name,
        "frame": facts["frame"],
        "build": facts.get("build"),
        "matrix": facts["matrix"],
        "pixels": width * height,
        "planes_identical_to_ffmpeg": identical,
        "pyav_vs_formula": _errors(numpy, pyav, formula),
    }
    for name in ("kotlin", "libyuv"):
        data = numpy.frombuffer((dump.parent / f"{stem}.{name}.argb").read_bytes(), numpy.uint8)
        image = data.reshape(pyav.shape[0], pyav.shape[1], 4)[:, :, 1:]
        report[f"{name}_vs_formula"] = _errors(numpy, image, formula)
        report[f"{name}_vs_pyav"] = _errors(numpy, image, pyav)
    return report


def _wrong_frames(dumps: Sequence[Path]) -> list[str]:
    """Dumps whose name states another frame than their facts (P14-13)."""
    found: list[str] = []
    for dump in dumps:
        held = json.loads(dump.read_text(encoding="utf-8")).get("frame")
        if dump.stem.rpartition("_")[2] != str(held):
            found.append(f"{dump.stem} holds frame {held}")
    return found


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--dumps", type=Path, required=True)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--expect", default="", help="comma separated dump names, e.g. clip_0")
    parser.add_argument("--apk", type=Path, help="the test APK that must have written the dumps")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        refuse_agent(p for p in (args.dumps, args.clips, args.out, args.apk) if p)
        keep_private([args.dumps, args.clips], [args.out] if args.out else [])
    except PrivateDataError as error:
        raise SystemExit(f"refused: {error}") from None
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    dumps = sorted(args.dumps.glob("*.json"))
    if not dumps:
        raise SystemExit("no frame dumps found")
    if wrong := _wrong_frames(dumps):
        print(f"misnamed frame dumps: {', '.join(wrong)}", file=sys.stderr)
        return 1
    report = [compare(av, numpy, dump, args.clips) for dump in dumps]
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    if not all(entry["planes_identical_to_ffmpeg"] for entry in report):
        return 1
    expected = {name for name in args.expect.split(",") if name}
    if not expected:
        print("UNVERIFIED: no --expect, so missing frames cannot be noticed", file=sys.stderr)
        return 3
    missing = sorted(expected - {dump.stem for dump in dumps})
    if missing:
        print(f"missing frame dumps: {', '.join(missing)}", file=sys.stderr)
        return 1
    if args.apk is None:
        print(
            "UNVERIFIED: no --apk, so dumps of an earlier build cannot be noticed", file=sys.stderr
        )
        return 3
    build = hashlib.sha256(args.apk.read_bytes()).hexdigest()
    if any(entry["build"] != build for entry in report):
        print("frame dumps of another build, or of one that did not name itself", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
