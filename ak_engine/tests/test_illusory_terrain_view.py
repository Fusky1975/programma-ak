"""What a Kingdom sees of a neighbouring province under an Illusory Terrain: the false terrain, and with the Enhanced
ability an invented race and army type (AK.EXE 0x2081B, 0x3B1D5, 0x3B392; SANote 54)."""

import random

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import _to_first_person, describe_cast, describe_revealed_neighbors
from ak_engine.turn.cast_execution import CastRequest, execute_cast
from ak_engine.turn.illusory_terrain import ProvinceIllusion, false_people, illusions_seen
from ak_engine.turn.move_execution import MoveExecutionResult, execute_move
from ak_engine.turn.movement import Direction, neighbor_in_direction_wrapped

from test_cast_execution import CASTER_ID, LOCATION, _target, build_state
from test_move_execution import DEFENDER_HOME, ORIGIN, TARGET, base_state

HERE = HexCoord(13, 4)


def _neighbor_state(*, enhanced: bool, fake: Terrain = Terrain.FOREST):
    """Kingdom 2 looks from HERE at Kingdom 1's plain to the northeast, which wears an illusion."""

    state = GameState(board_width=18, board_height=9)
    state.add_kingdom(KingdomState(1, "K1", Race.HUMAN, Alignment.GOOD, HERE))
    state.add_kingdom(KingdomState(2, "K2", Race.HUMAN, Alignment.EVIL, HexCoord(1, 1)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, name="Silvania"))
    there = neighbor_in_direction_wrapped(HERE, Direction.NE, 18, 9)
    province = ProvinceState(
        there, Terrain.PLAINS, Race.HUMAN, name="Alba", tax=1, owner_kingdom_id=1,
        recruit_type_1=ArmyType.LT_CAVALRY, recruit_type_2=ArmyType.CHARIOTS,
    )
    province.illusory_terrain = fake
    province.illusory_terrain_enhanced = enhanced
    province.illusory_terrain_by_kingdom_id = 1
    state.add_province(province)
    return state, province


def _told(state, province, kingdom_id=2) -> str:
    result = MoveExecutionResult(
        moved=True, battle_report=None, exploration=None, movement_points_spent=1, new_location=HERE,
        revealed_provinces=(province.coord,),
        revealed_illusions=illusions_seen(state, kingdom_id, (province.coord,)),
    )
    return " ".join(describe_revealed_neighbors(result, state, character_name="Gvidon", rng=random.Random(2)))


def test_the_invented_race_comes_from_the_name_and_the_column():
    province = ProvinceState(HexCoord(13, 4), Terrain.PLAINS, Race.HUMAN, name="Alba")
    province.illusory_terrain = Terrain.FOREST

    # ord("A") = 65, 13 & 3 = 1: (65 + 1 + 1) mod 5 = 2.
    assert false_people(province) == (Race.DWARVEN, ArmyType.AXEMEN)
    province.illusory_terrain = Terrain.SEA
    assert false_people(province) == (Race.NO_RACE, None)


def test_a_neighbor_is_told_the_false_terrain_with_the_real_people():
    state, province = _neighbor_state(enhanced=False)

    text = _told(state, province)

    assert "Forest" in text and "Plain" not in text
    assert "Human" in text and "Light Cavalry and Chariots" in text


def test_the_enhanced_illusion_invents_the_race_and_the_army_too():
    state, province = _neighbor_state(enhanced=True)

    text = _told(state, province)

    assert "Forest" in text
    # ord("A") = 65, column 14 AND 3 = 2: (65 + 2 + 1) mod 5 = 3.
    assert "Orc" in text and "Phalanx" in text
    assert "Human" not in text and "Cavalry" not in text and "Chariots" not in text


def test_a_false_sea_has_no_people():
    state, province = _neighbor_state(enhanced=True, fake=Terrain.SEA)

    text = _told(state, province)

    assert "Sea" in text and "no races" in text
    assert "warriors" not in text and "army of" not in text and "Human" not in text


def test_someone_inside_the_province_is_not_fooled():
    state, province = _neighbor_state(enhanced=True)
    state.add_leader(LeaderState(2, 2, "Borak", province.coord))

    text = _told(state, province)

    assert "Plain" in text and "Human" in text and "Forest" not in text


def test_the_ultraviolet_lenses_show_the_truth_and_say_so():
    state, province = _neighbor_state(enhanced=True)
    state.kingdoms[2].discoveries.add(Discovery.ULTRAVIOLET_LENSES)

    text = _told(state, province)

    assert "Human" in text and "Light Cavalry" in text and "Orc" not in text
    assert (
        "The terrain of Alba appeared to be Forest, but Gvidon's Ultraviolet Lenses revealed the actual terrain." in text
    )


def test_the_crystal_of_true_seeing_does_the_same():
    state, province = _neighbor_state(enhanced=False)
    state.add_leader(LeaderState(2, 2, "Borak", HERE))
    state.add_item(Treasure.AMULET_ANTI_ILLUSION, owner_leader_id=2)

    assert "Gvidon's Crystal of True Seeing revealed the actual terrain." in _told(state, province)


def test_the_picture_is_the_one_of_the_moment_of_looking():
    state, province = _neighbor_state(enhanced=False)
    seen = illusions_seen(state, 2, (province.coord,))
    province.illusory_terrain = None  # dissolved at the end of the turn, before the reports are written

    assert seen == {province.coord: ProvinceIllusion(Terrain.FOREST)}


def _cast_illusion(*, enhanced: bool):
    state = build_state()
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, name="Alba"))
    if enhanced:
        state.leaders[CASTER_ID].advanced_abilities.add(AdvancedAbility.ENHANCED_ILLUSORY_TERRAIN)
    request = CastRequest(spell=Spell.ILLUS_TERRAIN, target=_target(LOCATION), terrain=Terrain.FOREST)
    result = execute_cast(state, kingdom_id=1, leader_id=CASTER_ID, request=request)
    assert result.applied
    return describe_cast(
        result, caster_name="Caster", rng=random.Random(1), province_name="Alba", terrain_name="Forest",
        real_terrain_name="Plain",
    )


def test_the_enhanced_caster_is_told_what_the_others_will_see():
    text = _cast_illusion(enhanced=True)

    # ord("A") = 65, x = 3: (65 + 3 + 1) mod 5 = 4.
    assert "Illusory powers, the provincial race appeared as serpentine and the army type, Dragons." in text
    assert "By Caster's " in text
    assert "By my " in _to_first_person(text[text.index("By Caster's"):], "Caster")


def test_without_the_ability_nothing_is_added():
    assert "provincial race" not in _cast_illusion(enhanced=False)


def test_a_move_keeps_the_false_picture_of_the_neighbor_it_revealed():
    state = base_state()
    state.add_leader(LeaderState(1, 1, "Scout", ORIGIN))
    state.provinces[ORIGIN].explored_percent_by_kingdom[1] = 100
    state.provinces[DEFENDER_HOME].illusory_terrain = Terrain.MTNS
    state.provinces[DEFENDER_HOME].illusory_terrain_by_kingdom_id = state.provinces[DEFENDER_HOME].owner_kingdom_id

    result = execute_move(state, kingdom_id=1, army_ids=[101], target=TARGET, leader_id=1, explorer_skill=1)

    assert result.revealed_illusions == {DEFENDER_HOME: ProvinceIllusion(Terrain.MTNS)}
    text = " ".join(describe_revealed_neighbors(result, state, character_name="Scout", rng=random.Random(1)))
    assert "Mountain" in text
