"""A report about the sea must read like the sea (PROSE.TXT ``/S``: "the left choice is used in a land
situation, the right choice is for a sea or underwater situation")."""

from __future__ import annotations

import random

import pytest

from ak_engine.report.turn_report import render_treasure_secured
from ak_engine.turn.battle_luck import (
    BLUCK2_TEMPLATE,
    BLUCK_TEMPLATE,
    CLUCK2_TEMPLATE,
    CLUCK_TEMPLATE,
    render_bluck_event,
    render_cluck_event,
)


def _differs_at_sea(render_one) -> bool:
    return any(render_one(random.Random(seed), False) != render_one(random.Random(seed), True) for seed in range(40))


@pytest.mark.parametrize("secondary, catalog", [(False, BLUCK_TEMPLATE), (True, BLUCK2_TEMPLATE)])
def test_every_bluck_template_with_a_sea_choice_reads_differently_at_sea(secondary, catalog):
    with_sea_choice = [index for index, text in catalog.items() if "/S" in text]
    assert with_sea_choice
    for index in with_sea_choice:
        assert _differs_at_sea(
            lambda rng, sea: render_bluck_event(index, "Aldric", "Borin", rng, secondary=secondary, is_sea=sea)
        ), (index, catalog[index])


@pytest.mark.parametrize("secondary, catalog", [(False, CLUCK_TEMPLATE), (True, CLUCK2_TEMPLATE)])
def test_every_cluck_template_with_a_sea_choice_reads_differently_at_sea(secondary, catalog):
    with_sea_choice = [index for index, text in catalog.items() if "/S" in text]
    assert with_sea_choice
    for index in with_sea_choice:
        assert _differs_at_sea(
            lambda rng, sea: render_cluck_event(index, "the 1st Fleet", rng, secondary=secondary, is_sea=sea)
        ), (index, catalog[index])


def test_a_sea_column_is_never_held_up_by_a_muddy_field():
    # CLUCK2 index 14: "...were held_up_by/Rdelayed_by a_muddy_field/Shaving_to_navigate_some_treacherous_waters."
    index = next(i for i, text in CLUCK2_TEMPLATE.items() if "muddy" in text)
    for seed in range(40):
        text = render_cluck_event(index, "the 1st Fleet", random.Random(seed), secondary=True, is_sea=True)
        assert "muddy field" not in text and "treacherous waters" in text


def test_treasure_is_secured_by_swimming_in_an_undersea_cavern():
    land = {render_treasure_secured("Garin", "Flaming Scimitar", random.Random(s)) for s in range(40)}
    sea = {render_treasure_secured("Garin", "Flaming Scimitar", random.Random(s), is_sea=True) for s in range(40)}
    assert any("walked over" in line for line in land)
    assert not any("walked over" in line for line in sea)
    assert any("swam over" in line for line in sea)


def test_provinces_table_prints_none_for_an_empty_recruit_slot_like_the_real_report():
    # Real SE3 rows: "Mare Actium           0 no race      Sea    26%       None       None" and
    # "Mercia                2   Whale      Sea    26%     League       None".
    from ak_engine.models.alignment import Alignment
    from ak_engine.models.army_type import ArmyType
    from ak_engine.models.game_state import GameState, KingdomState, ProvinceState
    from ak_engine.models.map import HexCoord, Terrain
    from ak_engine.models.race import Race
    from ak_engine.report.turn_report import describe_provinces_report

    state = GameState()
    state.add_kingdom(KingdomState(1, "Seaworth", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_province(
        ProvinceState(HexCoord(1, 0), Terrain.SEA, Race.NO_RACE, owner_kingdom_id=1, name="Mare Actium", tax=0, explored_percent=26)
    )
    state.add_province(
        ProvinceState(
            HexCoord(2, 0), Terrain.SEA, Race.WHALES, owner_kingdom_id=1, name="Mercia", tax=2, explored_percent=26,
            recruit_type_1=ArmyType.WHALES,
        )
    )
    rows = describe_provinces_report(state, 1)
    assert "Mercia                2   Whale      Sea    26%     League       None" in rows
    assert "Mare Actium           0 no race      Sea    26%       None       None" in rows
