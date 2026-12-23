import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

from app.modules.pose.landmarks import INDEX  # noqa: E402
from app.tools.pose_overlay import redact_head  # noqa: E402


def _points(face: tuple[int, int]) -> dict[int, tuple[int, int]]:
    points = {i: face for i in range(11)}
    for part, y in (("shoulder", 90), ("hip", 190)):
        for side, x in (("left", 100), ("right", 110)):
            points[INDEX[f"{side}_{part}"]] = (x, y)
    return points


def test_the_head_of_an_evidence_image_is_blurred_and_nothing_else() -> None:
    noise = np.random.default_rng(3).integers(0, 255, (300, 300, 3), dtype=np.uint8)
    image = noise.copy()
    redact_head(cv2, image, _points((105, 50)))
    head = (slice(20, 80), slice(75, 135))
    assert image[head].std() < noise[head].std() / 3  # detail is gone
    outside = np.ones(image.shape[:2], dtype=bool)
    outside[5:96, 60:151] = False  # radius 45 around the face
    assert (image[outside] == noise[outside]).all()


def test_nothing_is_blurred_without_a_torso_to_size_the_head_from() -> None:
    noise = np.random.default_rng(3).integers(0, 255, (300, 300, 3), dtype=np.uint8)
    image = noise.copy()
    redact_head(cv2, image, {i: (105, 50) for i in range(11)})
    assert (image == noise).all()
