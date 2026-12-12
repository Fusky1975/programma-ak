"""The race of an army is a fact of the army ([3.4]: a levied unit is "della stessa razza della popolazione")."""

from __future__ import annotations

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.army_race import derive_army_race, freeze_army_race, levied_army_race
from ak_engine.turn.combat import Quality

HERE = HexCoord(3, 3)


def _state() -> GameState:
    state = GameState()
    state.board_width = 30
    state.board_height = 15
    state.add_kingdom(KingdomState(1, "Humania", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_province(ProvinceState(HERE, Terrain.MTNS, Race.DWARVEN, owner_kingdom_id=None))
    return state


def test_a_recorded_race_wins_over_everything():
    state = _state()
    army = ArmyState(1, 1, ArmyType.AXEMEN, Quality.AVERAGE, HERE, race=Race.DWARVEN)
    assert derive_army_race(state, army) is Race.DWARVEN  # not its Human Kingdom's


def test_a_monstrous_type_has_its_own_race():
    state = _state()
    assert derive_army_race(state, ArmyState(1, 1, ArmyType.TROLLS, Quality.AVERAGE, HERE)) is Race.TROLLISH


def test_an_army_without_a_recorded_race_takes_its_kingdoms_then_its_provinces():
    state = _state()
    assert derive_army_race(state, ArmyState(1, 1, ArmyType.AXEMEN, Quality.AVERAGE, HERE)) is Race.HUMAN
    assert derive_army_race(state, ArmyState(2, None, ArmyType.AXEMEN, Quality.AVERAGE, HERE)) is Race.DWARVEN


def test_nothing_says_the_race_of_an_ownerless_army_in_an_unpopulated_province():
    state = _state()
    state.provinces[HERE].race = Race.NO_RACE
    assert derive_army_race(state, ArmyState(2, None, ArmyType.AXEMEN, Quality.AVERAGE, HERE)) is None


def test_freezing_keeps_the_race_after_the_army_changes_hands():
    state = _state()
    army = ArmyState(1, 1, ArmyType.AXEMEN, Quality.AVERAGE, HERE)  # a Human Kingdom's, race never recorded
    freeze_army_race(state, army)
    army.kingdom_id = None  # disbanded
    assert army.race is Race.HUMAN
    army.kingdom_id = 1
    assert derive_army_race(state, army) is Race.HUMAN


def test_a_monstrous_army_is_not_frozen():
    state = _state()
    army = ArmyState(1, 1, ArmyType.TROLLS, Quality.AVERAGE, HERE)
    freeze_army_race(state, army)
    assert army.race is None


def test_a_levied_unit_is_of_the_race_of_the_population():
    assert levied_army_race(ArmyType.AXEMEN, Race.DWARVEN) is Race.DWARVEN
    assert levied_army_race(ArmyType.TROLLS, Race.TROLLISH) is None  # a Troll is a Troll without being told
    assert levied_army_race(ArmyType.FLEET, Race.NO_RACE) is None  # no humanoid population


def test_a_disbanded_army_keeps_its_race_as_a_mercenary_band():
    from ak_engine.turn.expenses import _desert_army
    from ak_engine.models.game_state import MaintenanceResult

    state = _state()
    army = ArmyState(1, 1, ArmyType.AXEMEN, Quality.AVERAGE, HERE)
    state.add_army(army)
    _desert_army(state, army, MaintenanceResult(debited=0))
    assert army.kingdom_id is None and army.is_mercenary and army.race is Race.HUMAN


def test_the_native_armies_of_a_generated_world_have_the_race_of_their_province():
    from ak_engine.models.leader import Leader  # noqa: F401  (keeps the import graph the same as the worldgen tests)
    from ak_engine.worldgen.generate_new_game import generate_new_game
    from ak_engine.worldgen.pascal_random import PascalRandom

    import sys

    sys.path.insert(0, "tests")
    from test_generate_new_game import _setup

    game_state, kings = _setup()
    world = generate_new_game(PascalRandom(seed=1), game_state, kings, gamevers=1)
    natives = [a for a in world.armies.values() if a.kingdom_id is None and not a.is_mercenary]
    assert natives
    humanoid = {Race.HUMAN, Race.ELVEN, Race.DWARVEN, Race.ORCISH}
    checked = 0
    for army in natives:
        province = world.provinces[army.location]
        if province.race in humanoid and army.army_type.name not in {"DRAGON_WING", "EAGLE_WING", "WHALES", "MERMEN", "ENTS", "TROLLS", "WEREBEASTS"}:
            assert army.race is province.race
            checked += 1
    assert checked > 0
