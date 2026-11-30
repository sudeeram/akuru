from copy import deepcopy
from types import SimpleNamespace
import uuid

import pytest

from app.services.guided_rewards import identity, reward


@pytest.mark.parametrize(('score','maximum','expected'), [
    (None,4,(None,10)), (0,4,(0,10)), (1,4,(3,30)), (2,4,(5,50)), (3,4,(8,70)),
    (4,4,(10,90)), (2,3,(7,50)), (6,6,(10,130)), (99,100,(10,1990)),
])
def test_reward_rounding(score, maximum, expected):
    assert reward(score, maximum) == expected


def test_rating_identity_ignores_presentation_but_tracks_content_and_rubric():
    original = SimpleNamespace(question_id=uuid.uuid4(), part_label='a', snapshot={
        'sharedStem':'', 'part': dict(prompt='Use the table.\nHead\nValue\nA\n2', marks=2,
                                     markingPoints=[{'code':'P1','text':'Two'}], scoringRules={}),
    })
    revised = deepcopy(original)
    revised.snapshot['part']['prompt'] = 'Use the table.\n| Head | Value |\n| A | 2 |'
    assert identity(original) == identity(revised)
    revised.snapshot['part']['markingPoints'][0]['text'] = 'Three'
    assert identity(original) != identity(revised)
