"""Evidence images: the engine's own landmarks, angles and phase drawn on decoded frames.

A developer tool for SPEC-003 evidence, not a product screen. The head of the detected person is
blurred before drawing; frames without one pose are not redacted, so commit only pose frames.
Needs the ``worker`` extra.
"""

import importlib
from pathlib import Path
from typing import Any

from app.modules.analysis.result import ClipAnalysis
from app.modules.pose.adapters.pyav_source import PyAVFrameSource
from app.modules.pose.landmarks import INDEX

LINKS = (
    ("left_shoulder", "right_shoulder"),
    ("left_hip", "right_hip"),
    *(
        (f"{side}_{a}", f"{side}_{b}")
        for side in ("left", "right")
        for a, b in (
            ("shoulder", "elbow"),
            ("elbow", "wrist"),
            ("shoulder", "hip"),
            ("hip", "knee"),
            ("knee", "ankle"),
            ("ankle", "heel"),
            ("heel", "foot_index"),
        )
    ),
)
_USABLE, _UNUSABLE, _TEXT = (60, 220, 60), (230, 60, 60), (255, 255, 255)


def redact_head(cv2: Any, image: Any, points: dict[int, tuple[int, int]]) -> None:
    """Blur a square around the face points, sized from the torso so it also covers a profile."""
    face = [points[i] for i in range(11) if i in points]
    middle: list[tuple[float, float]] = []
    for part in ("shoulder", "hip"):
        pair = [points[INDEX[n]] for n in (f"left_{part}", f"right_{part}") if INDEX[n] in points]
        if pair:
            middle.append(
                (sum(x for x, _ in pair) / len(pair), sum(y for _, y in pair) / len(pair))
            )
    if not face or len(middle) < 2:
        return
    torso = ((middle[0][0] - middle[1][0]) ** 2 + (middle[0][1] - middle[1][1]) ** 2) ** 0.5
    radius = max(8, int(torso * 0.45))
    x = sum(p[0] for p in face) // len(face)
    y = sum(p[1] for p in face) // len(face)
    height, width = image.shape[:2]
    top, bottom = max(0, y - radius), min(height, y + radius)
    left, right = max(0, x - radius), min(width, x + radius)
    if bottom > top and right > left:
        region = image[top:bottom, left:right]
        image[top:bottom, left:right] = cv2.GaussianBlur(region, (0, 0), radius / 2)


def pick_frames(analysis: ClipAnalysis, count: int) -> list[int]:
    """Phase boundaries first, then evenly spaced frames."""
    frames = analysis.pose.frames
    timed = [(f.pts_ms, i) for i, f in enumerate(frames) if f.pts_ms is not None]
    wanted: list[int] = []
    for phase in analysis.motion.phases:
        for moment in (phase.start_pts_ms, phase.end_pts_ms):
            if moment is None:
                continue
            nearest = min(timed, key=lambda item, at=moment: abs(item[0] - at))[1]
            wanted.append(nearest)
    step = max(1, len(frames) // max(1, count))
    wanted.extend(range(step // 2, len(frames), step))
    return sorted(set(wanted[: max(count, 1)]))


def draw(
    analysis: ClipAnalysis, path: Path, folder: Path, *, label: str, count: int = 8
) -> list[str]:
    cv2: Any = importlib.import_module("cv2")
    np: Any = importlib.import_module("numpy")
    chosen = set(pick_frames(analysis, count))
    series = {s.metric_id: s.values for s in analysis.motion.series}
    source = PyAVFrameSource(path)
    written: list[str] = []
    folder.mkdir(parents=True, exist_ok=True)
    try:
        for position, decoded in enumerate(source.frames()):
            if position not in chosen:
                continue
            frame = analysis.pose.frames[position]
            image = np.ascontiguousarray(decoded.image[:, :, ::-1])  # BGR for OpenCV
            height, width = image.shape[:2]
            thickness = max(1, width // 300)
            if frame.landmarks is not None:
                unusable = {i for ids in (frame.unusable or {}).values() for i in ids}
                points: dict[int, tuple[int, int]] = {}
                for index, row in enumerate(frame.landmarks):
                    if row[0] is not None and row[1] is not None:
                        points[index] = (int(row[0] * width), int(row[1] * height))
                redact_head(cv2, image, points)
                for a, b in LINKS:
                    ia, ib = INDEX[a], INDEX[b]
                    if ia in points and ib in points and not {ia, ib} & unusable:
                        cv2.line(image, points[ia], points[ib], _USABLE[::-1], thickness)
                for index, point in points.items():
                    colour = _UNUSABLE if index in unusable else _USABLE
                    cv2.circle(image, point, thickness + 1, colour[::-1], -1)
            phase = next(
                (
                    p.phase_id
                    for p in analysis.motion.phases
                    if p.start_pts_ms is not None
                    and p.end_pts_ms is not None
                    and frame.pts_ms is not None
                    and p.start_pts_ms <= frame.pts_ms < p.end_pts_ms
                ),
                "-",
            )
            lines = [
                label,
                f"t={frame.pts_ms} ms  {frame.status}  phase={phase}",
                "knee L {} R {}".format(
                    *(
                        "-" if series[m][position] is None else f"{series[m][position]:.0f}"
                        for m in ("left_knee_angle", "right_knee_angle")
                    )
                ),
                f"coverage {analysis.pose.coverage.pose_ratio}",
            ]
            scale = max(0.35, width / 1400)
            for row, text in enumerate(lines):
                at = (6, int((row + 1) * 34 * scale) + 4)
                cv2.putText(
                    image, text, at, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thickness + 2
                )
                cv2.putText(image, text, at, cv2.FONT_HERSHEY_SIMPLEX, scale, _TEXT, thickness)
            name = f"{analysis.pose.role}-{frame.pts_ms or position:06d}.jpg"
            cv2.imwrite(str(folder / name), image, [cv2.IMWRITE_JPEG_QUALITY, 85])
            written.append(name)
    finally:
        source.close()
    return written
