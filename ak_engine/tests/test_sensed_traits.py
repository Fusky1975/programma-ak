"""Talk and Trail judge Alignment and Temper: an estimate, exact for the Psychic Mage or by the Spy roll."""

import random

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord
from ak_engine.models.temper import Temper
from ak_engine.turn.sensed_traits import sensed_traits, spy_exact_roll

FIELD = HexCoord(1, 1)


def _pair(spy: int = 0, **observer_kwargs):
    raw = [0] * 30
    raw[Ability.SPY.value * 2] = spy
    raw[Ability.SPY.value * 2 + 1] = 9
    state = GameState()
    observer = LeaderState(1, kingdom_id=1, name="Bard", location=FIELD, skills=SkillTable(raw), **observer_kwargs)
    target = LeaderState(2, kingdom_id=2, name="Borin", location=FIELD, alignment=Alignment.EVIL, temper=Temper.BRAVE)
    state.add_leader(observer)
    state.add_leader(target)
    return state, observer, target


def test_without_the_roll_the_judgment_is_an_estimate():
    state, observer, target = _pair(birth_x=1)
    assert sensed_traits(state, observer, target, spy_exact=False) == (Alignment.PAGAN, Temper.CAUTIOUS)


def test_the_spy_roll_makes_it_exact():
    state, observer, target = _pair(birth_x=1)
    assert sensed_traits(state, observer, target, spy_exact=True) == (Alignment.EVIL, Temper.BRAVE)


def test_know_alignment_is_exact_for_the_alignment_only():
    state, observer, target = _pair(birth_x=1, advanced_abilities={AdvancedAbility.KNOW_ALIGNMENT_TALENT})
    assert sensed_traits(state, observer, target, spy_exact=False) == (Alignment.EVIL, Temper.CAUTIOUS)


def test_the_roll_is_ten_percent_for_each_spy_level():
    state, observer, _target = _pair(spy=3)
    hits = sum(spy_exact_roll(state, observer, random.Random(seed)) for seed in range(4000))
    assert 0.27 < hits / 4000 < 0.33
    unskilled_state, unskilled, _ = _pair(spy=0)
    assert not spy_exact_roll(unskilled_state, unskilled, random.Random(1))
