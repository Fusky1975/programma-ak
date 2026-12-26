"""Alignment rules checked on 2026-12-26: the King's potential in the two talents of his alignment, Brainwash never making
an Anti-Holy character, no starting points in the forbidden talent, one alignment for a King and his Kingdom."""

from __future__ import annotations

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import LeaderState
from ak_engine.models.map import HexCoord
from ak_engine.turn.challenge_execution import _apply_spy_brainwash_alignment_shift
from ak_engine.webapp.games import create_game, open_game
from ak_engine.worldgen.king_talent import build_king_skill_table

from test_webapp_app import _client, _game_with_world, _king_form_data


def _pair(table, ability):
    return table.raw_values[ability.value * 2], table.raw_values[ability.value * 2 + 1]


@pytest.mark.parametrize(
    ("alignment", "abilities"),
    [
        (Alignment.GOOD, (Ability.WHITE, Ability.SAGE)),
        (Alignment.DRUID, (Ability.PSYCHIC, Ability.DRUID)),
        (Alignment.NEUTRAL, (Ability.ILLUSION, Ability.SPY)),
        (Alignment.PAGAN, (Ability.ELEMENTAL, Ability.EXPLORER)),
        (Alignment.EVIL, (Ability.NECROMANCY, Ability.THIEF)),
    ],
)
def test_a_kings_potential_is_doubled_in_the_two_talents_of_his_alignment(alignment, abilities):
    table = build_king_skill_table({}, alignment)

    for ability in abilities:
        skill, potential = _pair(table, ability)
        assert potential == min(5, (skill + 2) * 2)
    assert _pair(table, Ability.MARCH) == (0, 2)


def test_a_good_king_has_the_potentials_of_the_real_save_file():
    # tests/fixtures/world/G3: the Good King reads White Magic (0, 4) and Sageness (1, 5).
    table = build_king_skill_table({}, Alignment.GOOD)

    assert _pair(table, Ability.WHITE) == (0, 4)
    assert _pair(table, Ability.SAGE) == (1, 5)


@pytest.mark.parametrize(
    ("spy", "before", "after"),
    [
        (Alignment.UNDEAD, Alignment.EVIL, Alignment.UNDEAD),
        (Alignment.EVIL, Alignment.UNDEAD, Alignment.EVIL),
    ],
)
def test_brainwash_never_makes_an_anti_holy_character(spy, before, after):
    challenger = LeaderState(1, kingdom_id=1, name="Spy", location=HexCoord(0, 0), alignment=spy)
    challenger.advanced_abilities.add(AdvancedAbility.SPY_BRAINWASH)
    target = LeaderState(2, kingdom_id=2, name="Hero", location=HexCoord(0, 0), alignment=before)

    _apply_spy_brainwash_alignment_shift(challenger, target)

    assert target.alignment is after


@pytest.mark.parametrize(("alignment", "ability"), [("DIVINE", "NECROMANCY"), ("UNDEAD", "WHITE")])
def test_a_new_king_cannot_put_points_in_his_forbidden_talent(tmp_path, alignment, ability):
    meta = create_game(tmp_path, "Campaign")
    client = _client(tmp_path)
    data = _king_form_data("Smaug", alignment=alignment)
    data["talent_SAGE"] = "0"
    data[f"talent_{ability}"] = "2"

    response = client.post(f"/games/{meta.slug}/players", data=data, follow_redirects=True)

    assert b"cannot put talent points in" in response.data
    assert b"Smaug" not in response.data


def test_editing_a_kingdom_or_its_king_keeps_one_alignment(tmp_path):
    client = _client(tmp_path)
    meta = _game_with_world(tmp_path, client)
    _, state = open_game(tmp_path, meta.slug)
    kingdom = state.kingdoms[1]
    king = state.leaders[1]

    client.post(
        f"/games/{meta.slug}/kingdoms/1",
        data={
            "name": kingdom.name,
            "race": kingdom.race.name,
            "alignment": "PAGAN",
            "treasury": str(kingdom.treasury),
            "account_number": str(kingdom.account_number),
        },
    )
    _, state = open_game(tmp_path, meta.slug)
    assert state.kingdoms[1].alignment is Alignment.PAGAN
    assert state.leaders[1].alignment is Alignment.PAGAN

    client.post(
        f"/games/{meta.slug}/leaders/1",
        data={
            "name": king.name,
            "race": king.race.name,
            "alignment": "EVIL",
            "location_x": str(king.location.x),
            "location_y": str(king.location.y),
        },
    )
    _, state = open_game(tmp_path, meta.slug)
    assert state.leaders[1].alignment is Alignment.EVIL
    assert state.kingdoms[1].alignment is Alignment.EVIL
