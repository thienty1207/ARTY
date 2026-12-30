"""The random scenes in which versions of the subject selection are compared."""

import pytest

from tests.support import select_scenes
from tests.support.select_scenes import DOUBLE, ME


@pytest.mark.parametrize("kind", select_scenes.KINDS)
def test_a_scene_starts_with_the_chosen_person_alone_and_can_be_made_again(kind: str) -> None:
    for seed in range(20):
        world = select_scenes.scene(kind, seed)
        assert world == select_scenes.scene(kind, seed)
        assert [who for who, _ in world.frames[0][1]] == [ME]
        assert any(who == DOUBLE for _, people in world.frames for who, _ in people)
