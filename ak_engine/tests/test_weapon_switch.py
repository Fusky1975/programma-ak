"""Use Item on a weapon inside an Encounter Plan ([5.1]): chooses the weapon the fight begins with, or changes it
later, without spending a round."""

from __future__ import annotations

import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Maneuver
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import describe_challenge, describe_search
from ak_engine.turn.challenge_execution import execute_challenge
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.encounter import Combatant, wield_weapon
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search
from ak_engine.turn.sep_decode import plan_intent

HERE = HexCoord(4, 4)


def _state() -> tuple[GameState, int, int]:
    state = GameState()
    state.turn_number = 5
    state.add_kingdom(KingdomState(1, "K1", Race.HUMAN, Alignment.GOOD, HERE))
    state.add_kingdom(KingdomState(2, "K2", Race.HUMAN, Alignment.EVIL, HexCoord(9, 9)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "Gvidon", HERE))
    state.add_leader(LeaderState(2, 2, "Borak", HERE))
    sword = state.add_item(Treasure.WEAPON_5, owner_leader_id=1).item_id
    scimitar = state.add_item(Treasure.LEADERSHIP_ORCISH, owner_leader_id=1).item_id
    return state, sword, scimitar


def _use(item_id: int) -> SearchTactic:
    return SearchTactic(Maneuver.USE_MI, item_id)


MELEE = SearchTactic(Maneuver.MELEE)


def _duel(state, tactics, seed=1):
    result = execute_challenge(state, 1, ChallengeRequest(2, 0, tactics), rng=random.Random(seed))
    lines = describe_challenge(
        result, challenger_leader_id=1, challenger_name="Gvidon", target_name="Borak", province_name="Hotspot",
        rng=random.Random(seed), state=state,
    )
    return result, lines


def test_without_an_order_the_lowest_numbered_weapon_is_in_hand():
    state, _sword, _scimitar = _state()

    result, _lines = _duel(state, [MELEE])

    assert result.wielded_weapons[0] is Treasure.WEAPON_5


def test_an_order_at_the_head_of_the_plan_chooses_the_weapon():
    state, _sword, scimitar = _state()

    result, lines = _duel(state, [_use(scimitar), MELEE])

    assert result.wielded_weapons[0] is Treasure.LEADERSHIP_ORCISH
    assert sum("Scimitar of Orc Mastery" in line for line in lines) == 1
    assert not any("Invisible Sword" in line for line in lines)


def test_a_later_order_changes_weapon_without_costing_a_round():
    state, sword, scimitar = _state()

    result, lines = _duel(state, [_use(scimitar), MELEE, _use(sword), MELEE])

    wields = [marker for marker in result.round_markers if marker[0] == "wield"]
    assert [(marker[1], marker[2]) for marker in wields] == [("a", Treasure.WEAPON_5)]
    assert sum(marker[0] == "round" for marker in result.round_markers) <= 3  # the two ME and the fight that goes on
    text = " ".join(lines)
    assert 0 <= text.index("Scimitar of Orc Mastery") < text.index("Invisible Sword")


def test_the_weapon_changes_in_a_search_too():
    state, sword, scimitar = _state()
    state.features[7] = Feature(7, HERE, FeatureType.CRYPT, guardian_monster=Monster.TROLL)
    state.features[7].discovered_by_kingdom[1] = 3

    result = execute_search(state, 1, SearchRequest(7, 0, [_use(scimitar), MELEE, _use(sword)]), rng=random.Random(2))
    lines = describe_search(result, state=state, character_name="Gvidon", feature_name="Crypt", rng=random.Random(2), leader_id=1)

    assert result.wielded_weapon is Treasure.LEADERSHIP_ORCISH
    assert any("Scimitar of Orc Mastery" in line for line in lines)


def test_putting_the_invisible_sword_away_takes_its_effects_with_it():
    combatant = Combatant("A", equipped_weapon=Treasure.WEAPON_5, is_invisible=True, defensive_hit_multiplier=0.5)
    combatant.offensive_hit_multiplier, combatant.melee_damage_dealt_bonus = 1.10, 2

    wield_weapon(combatant, Treasure.LEADERSHIP_ORCISH)

    assert combatant.offensive_hit_multiplier == pytest.approx(1.20)
    assert combatant.melee_damage_dealt_bonus == 2
    assert combatant.defensive_hit_multiplier == pytest.approx(1.0)
    assert combatant.is_invisible is False


def test_an_invisibility_spell_stays_when_the_sword_is_put_away():
    combatant = Combatant(
        "A", equipped_weapon=Treasure.WEAPON_5, is_invisible=True, defensive_hit_multiplier=0.5,
        invisibility_spell_multiplier=0.5,
    )

    wield_weapon(combatant, Treasure.WEAPON_2)

    assert combatant.is_invisible is True and combatant.defensive_hit_multiplier == pytest.approx(0.5)


def test_the_holy_sword_taken_up_in_mid_fight_counts_against_the_undead():
    holder = Combatant("A")
    wield_weapon(holder, Treasure.WEAPON_1, opponent=Combatant("B", is_undead_or_anti_holy=True), setup_done=True)

    assert holder.offensive_hit_multiplier == pytest.approx(1.40)
    assert holder.melee_damage_dealt_bonus == 5


def test_choosing_a_weapon_is_not_an_aggressive_act_by_itself():
    state, sword, _scimitar = _state()

    assert plan_intent([_use(sword), SearchTactic(Maneuver.FLEE)], state) is Maneuver.FLEE
