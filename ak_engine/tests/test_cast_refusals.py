"""A spell that may not even be tried, or cannot reach its target, is told in the original's own words (ILLEG.X2) instead of
"bungled it" -- and costs no roll: Action Cast (the [CA] order) and the spells of an Encounter Plan."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_turn_results
from ak_engine.turn.turn_processor import TurnLeader, run_turn

WIDTH = 10
HERE = HexCoord(3, 3)
AWAY = HexCoord(7, 1)


def _skills(**levels: int) -> SkillTable:
    raw = [0] * 30
    for name, level in levels.items():
        raw[Ability[name].value * 2] = level
        raw[Ability[name].value * 2 + 1] = 5
    return SkillTable(raw)


def _world(**levels: int) -> GameState:
    state = GameState(board_width=WIDTH, board_height=10)
    state.turn_number = 3
    state.add_kingdom(KingdomState(1, "Cardolan", Race.HUMAN, Alignment.GOOD, HERE))
    state.add_kingdom(KingdomState(2, "Rhudaur", Race.HUMAN, Alignment.EVIL, AWAY))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Here"))
    state.add_province(ProvinceState(AWAY, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Away"))
    state.add_leader(LeaderState(1, 1, "Ann", HERE, skills=_skills(**levels), alignment=Alignment.GOOD))
    state.add_leader(LeaderState(2, 2, "Bob", AWAY, skills=_skills(), alignment=Alignment.EVIL))
    return state


def _play(state: GameState, *phases: PlanPhase, seed: int = 1) -> list[str]:
    plan = {f"P{index}": phase for index, phase in enumerate(phases)}
    leaders = [TurnLeader(Leader(1, "Ann", ActionPlan(1, [PlanSegment(0, 0, (), plan)])), 1)]
    with patch("ak_engine.turn.turn_processor.finalize_ordinary_valhalla_visit", return_value=None):
        results = run_turn(leaders, state, board_width=WIDTH, rng=random.Random(seed))
    return describe_turn_results(results, state, rng=random.Random(2), board_width=WIDTH)


def _cast(spell: Spell, target: int = 0, label: str = "P0") -> PlanPhase:
    return PlanPhase(label=label, action=ActionCode.CAST, obj=spell.value, extra=[target])


def _number(coord: HexCoord) -> int:
    return coord.y * WIDTH + coord.x


# -- the Action Cast ------------------------------------------------------------------------------------------------------------


def test_a_spell_without_any_skill_in_its_talent():
    lines = _play(_world(), _cast(Spell.EARTHQUAKE, _number(HERE)))
    assert "Ann could not cast a Earthquake spell because Ann had no skill in Element Magic." in lines  # "a ~", as SAY.PAS


def test_no_skill_is_told_before_anything_about_the_target_and_kill_enemy_does_not_go_berserk():
    state = _world()
    with patch("ak_engine.turn.cast_execution.resolve_melee_duel") as duel:
        lines = _play(state, _cast(Spell.KILL_ENEMY, 2))
    duel.assert_not_called()
    assert "Ann could not cast a Kill Enemy spell because Ann had no skill in Necromancy." in lines


def test_all_the_casts_of_the_turn_already_used():
    lines = _play(_world(ELEMENTAL=1), _cast(Spell.TORNADO, _number(HERE)), _cast(Spell.TORNADO, _number(HERE), "P1"))
    assert "Ann could not cast a Tornado spell because Ann had already cast his allowed number of Element Magic spells." in lines


def test_the_same_refusals_for_locate_object():
    lines = _play(_world(PSYCHIC=4), _cast(Spell.LOCATE_OBJECT, 1))
    assert "Ann could not cast Locate Object, a spell which was beyond his knowledge." in lines


def test_a_secret_spell_beyond_the_casters_knowledge():
    lines = _play(_world(NECROMANCY=4), _cast(Spell.SCAR_TERRAIN, _number(HERE)))
    assert "Ann could not cast Scar Terrain, a spell which was beyond his knowledge." in lines


@pytest.mark.parametrize(
    ("spell", "name", "talent"),
    [(Spell.ORATORY, "Oratory", "PSYCHIC"), (Spell.ILLUS_ARMIES, "Phantasmal Armies", "ILLUSION"),
     (Spell.MYSTIC_WINDS, "Mystic Winds", "ELEMENTAL")],
)
def test_a_character_in_another_province(spell, name, talent):
    lines = _play(_world(**{talent: 9}), _cast(spell, 2))
    assert f"Ann could not cast {name} on Bob because he was in another province." in lines


@pytest.mark.parametrize("spell", [Spell.ORATORY, Spell.ILLUS_ARMIES, Spell.MYSTIC_WINDS, Spell.CLAIRVOYANCE])
def test_a_dead_character(spell):
    state = _world(PSYCHIC=9, ILLUSION=9, ELEMENTAL=9)
    state.remove_leader(2)
    assert "Ann could not see Bob because he was dead." in _play(state, _cast(spell, 2))


def test_hide_feature_on_a_feature_of_another_province():
    state = _world(ILLUSION=4)
    state.add_feature(Feature(feature_id=1, coord=AWAY, kind=FeatureType.DUNGEON))
    lines = _play(state, _cast(Spell.HIDE_FEATURE, _number(AWAY)))
    assert "Ann could not cast Hide Feature on the Dungeon because the Dungeon is in another province." in lines


def test_gate_angel_for_an_alignment_already_visited_in_the_period():
    state = _world(WHITE=9)
    state.gate_angel_due_alignment, state.gate_angel_due_alignment_turn = Alignment.DRUID, 3
    state.gate_angel_cycle_visited = {Alignment.GOOD, Alignment.DRUID}
    lines = _play(state, _cast(Spell.GATE_ANGEL))
    assert (
        "Ann cast a Gate Angel spell, praying for a visitor from Valhalla. But the Gods could not answer his prayers, for a "
        "Kingdom of his alignment had already been visited in the current 5-turn period."
    ) in lines


def test_a_secret_spell_cast_by_giving_its_number_to_oneself_is_told():
    give = PlanPhase(label="P0", action=ActionCode.TRADE, obj=Spell.GATE_ANGEL.value, extra=[1])
    for seed in range(10):  # the cast roll may fail: either way a sentence is told
        state = _world(WHITE=9)
        state.gate_angel_due_alignment, state.gate_angel_due_alignment_turn = Alignment.GOOD, 3
        lines = _play(state, give, seed=seed)
        assert any("Gate Angel" in line for line in lines), seed


# -- the spells of an Encounter Plan ---------------------------------------------------------------------------------------------


def _challenge(state: GameState, *spells: Spell) -> list[str]:
    state.leaders[2].location = HERE
    tokens = [value for spell in spells for value in (Maneuver.CAST.value, spell.value)]
    phase = PlanPhase(label="P0", action=ActionCode.CHALLENGE, obj=2, extra=[0, *tokens, Maneuver.MELEE.value, -1])
    return _play(state, phase)


def test_a_combat_spell_needs_at_least_level_one():
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast") as roll:
        lines = _challenge(_world(), Spell.FIREBALL)
    roll.assert_not_called()
    assert "Ann could not cast a Fireball spell because Ann had no skill in Element Magic." in lines


@pytest.mark.parametrize(
    ("spells", "levels", "sentence"),
    [
        ((Spell.FIREBALL, Spell.FIREBALL), {"ELEMENTAL": 2},
         "Ann could not cast a Fireball spell because Ann had cast it before in the combat."),
        ((Spell.FIREBALL, Spell.ICE_SUSPEND), {"ELEMENTAL": 1},
         "Ann could not cast a Ice Suspension spell because Ann had already cast his allowed number of Element Magic spells."),
        ((Spell.LAVA_POOL,), {"ELEMENTAL": 4}, "Ann could not cast Lava Pool, a spell which was beyond his knowledge."),
    ],
)
def test_a_combat_spell_that_may_not_be_tried(spells, levels, sentence):
    with patch("ak_engine.turn.challenge_execution.resolve_personal_combat_spell_cast", return_value=False):
        assert sentence in _challenge(_world(**levels), *spells)


def test_the_same_in_a_search():
    state = _world()
    state.add_feature(Feature(feature_id=1, coord=HERE, kind=FeatureType.DUNGEON, discovered_by_kingdom={1: 3}))
    state.features[1].guardian_monster = Monster.TROLL
    tokens = [Maneuver.CAST.value, Spell.FIREBALL.value, Maneuver.FLEE.value]
    lines = _play(state, PlanPhase(label="P0", action=ActionCode.SEARCH, obj=1, extra=[0, *tokens, -1]))
    assert "Ann could not cast a Fireball spell because Ann had no skill in Element Magic." in lines
