"""Skeletal Army ([4.2.5]) audit, 2026-12: the dead army's race travels into the grave and back out; skeletal
armies of an Undead King are always fanatical."""

from __future__ import annotations

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.battle_orchestrator import _build_battle_units
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import execute_cast
from ak_engine.turn.combat import Quality
from ak_engine.turn.strength import compute_effective_strength

from _helpers import ScriptedRandom

PLACE = HexCoord(3, 3)


def _necromancer_state(*, caster_race: Race = Race.HUMAN, alignment: Alignment = Alignment.EVIL) -> GameState:
    state = GameState()
    state.turn_number = 6
    state.add_kingdom(KingdomState(1, "Necrolia", caster_race, alignment, HexCoord(0, 0)))
    state.add_kingdom(KingdomState(2, "Orcia", Race.ORCISH, Alignment.EVIL, HexCoord(9, 9)))
    leader = LeaderState(1, 1, "Necromancer", PLACE, skills=SkillTable(raw_values=[0] * 30))
    leader.skills.raw_values[Ability.NECROMANCY.value * 2] = 2
    state.add_leader(leader)
    return state


def test_the_graveyard_remembers_the_race_of_the_dead_army():
    state = _necromancer_state()
    state.record_battle_death(PLACE, ArmyType.LEGION, Quality.VETERAN, kingdom_id=2)
    assert state.battle_graveyard[PLACE][0].race is Race.ORCISH  # the Orc kingdom's own race
    state.record_battle_death(PLACE, ArmyType.LEGION, Quality.VETERAN, kingdom_id=2, army_race=Race.DWARVEN)
    assert state.battle_graveyard[PLACE][1].race is Race.DWARVEN  # an army with its own race field


def test_raised_skeletons_keep_the_race_of_the_dead_army():
    state = _necromancer_state()
    state.record_battle_death(PLACE, ArmyType.LEGION, Quality.VETERAN, kingdom_id=2)
    state.turn_number = 6  # died on an earlier turn than today's
    state.battle_graveyard[PLACE][0].death_turn = 3

    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )

    raised = result.skeletal_army_raised
    assert len(raised) == 1
    assert raised[0].race is Race.ORCISH and raised[0].is_skeletal is True
    assert raised[0].quality is Quality.VETERAN


def test_a_human_leading_ex_orc_skeletons_is_short_of_druidism_but_not_with_level_one():
    state = _necromancer_state()
    state.record_battle_death(PLACE, ArmyType.LEGION, Quality.VETERAN, kingdom_id=2)
    state.battle_graveyard[PLACE][0].death_turn = 3
    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )
    army = result.skeletal_army_raised[0]

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([])
    )
    assert units[0].druidic_shortfall == 1  # Orcs need Druidism 1 for a Human leader

    state.leaders[1].skills.raw_values[Ability.DRUID.value * 2] = 1
    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([])
    )
    assert units[0].druidic_shortfall == 0


def test_a_defeated_skeletal_army_returns_one_rank_lower_and_keeps_its_race():
    state = _necromancer_state()
    state.record_battle_death(
        PLACE, ArmyType.LEGION, Quality.VETERAN, kingdom_id=1, was_skeletal=True, army_race=Race.ORCISH
    )
    entry = state.battle_graveyard[PLACE][0]
    assert entry.quality is Quality.AVERAGE and entry.race is Race.ORCISH
    entry.death_turn = 3

    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )
    assert result.skeletal_army_raised[0].quality is Quality.AVERAGE  # "sarà average e non veteran"
    assert result.skeletal_army_raised[0].race is Race.ORCISH


def _fanatic_strength(army_type: ArmyType) -> tuple[float, float]:
    return (
        compute_effective_strength(army_type, Race.HUMAN, Quality.AVERAGE, Terrain.PLAINS),
        compute_effective_strength(army_type, Race.HUMAN, Quality.AVERAGE, Terrain.PLAINS, is_fanatical=True),
    )


def _undead_kingdom_with_skeletons(commander_alignment: Alignment | None, *, commanded: bool = True):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Undeadia", Race.HUMAN, Alignment.UNDEAD, HexCoord(9, 9)))
    commander_id = None
    if commanded:
        state.add_leader(LeaderState(7, 1, "Commander", PLACE, alignment=commander_alignment))
        commander_id = 7
    army = ArmyState(
        101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=True, commanded_by=commander_id
    )
    state.add_army(army)
    return state, army


def test_skeletal_armies_of_an_undead_king_are_always_fanatical_without_rolling_dice():
    state, army = _undead_kingdom_with_skeletons(Alignment.UNDEAD)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([]),
        apply_fanaticism=True,
    )

    plain, fanatic = _fanatic_strength(ArmyType.LEGION)
    assert fanatic > plain
    assert units[0].effective_strength == fanatic
    assert units[0].skeletal_fanatic
    assert units[0].fanatic_alignment is None  # told by the "marched into battle with a fanatical fervor" line


def test_skeletons_of_an_undead_kingdom_led_by_a_non_undead_commander_are_not_automatically_fanatical():
    # User ruling 2026-12-10: Undead Kingdom AND Undead commander; an Evil commander does not trigger it.
    state, army = _undead_kingdom_with_skeletons(Alignment.EVIL)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([0.99]),
        apply_fanaticism=True,
    )

    plain, _ = _fanatic_strength(ArmyType.LEGION)
    assert units[0].effective_strength == plain
    assert not units[0].skeletal_fanatic


def test_uncommanded_skeletons_of_an_undead_kingdom_are_not_automatically_fanatical():
    state, army = _undead_kingdom_with_skeletons(None, commanded=False)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([0.99]),
        apply_fanaticism=True,
    )

    plain, _ = _fanatic_strength(ArmyType.LEGION)
    assert units[0].effective_strength == plain
    assert not units[0].skeletal_fanatic


def test_skeletons_led_by_an_undead_commander_of_a_non_undead_kingdom_are_not_automatically_fanatical():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Evilia", Race.HUMAN, Alignment.EVIL, HexCoord(9, 9)))
    state.add_leader(LeaderState(7, 1, "Commander", PLACE, alignment=Alignment.UNDEAD))
    army = ArmyState(101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=True, commanded_by=7)
    state.add_army(army)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([0.99]),
        apply_fanaticism=True,
    )

    plain, _ = _fanatic_strength(ArmyType.LEGION)
    assert units[0].effective_strength == plain
    assert not units[0].skeletal_fanatic


def test_an_ordinary_undead_army_is_not_always_fanatical():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Undeadia", Race.HUMAN, Alignment.UNDEAD, HexCoord(9, 9)))
    army = ArmyState(101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=False)
    state.add_army(army)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([0.99]),
        apply_fanaticism=True,
    )

    plain, _ = _fanatic_strength(ArmyType.LEGION)
    assert units[0].effective_strength == plain


def test_skeletons_of_a_non_undead_kingdom_are_not_automatically_fanatical():
    state = GameState()
    state.add_kingdom(KingdomState(1, "Evilia", Race.HUMAN, Alignment.EVIL, HexCoord(9, 9)))
    army = ArmyState(101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=True)
    state.add_army(army)

    units = _build_battle_units(
        [army], state, is_defender=False, terrain=Terrain.PLAINS, province_coord=PLACE, rng=ScriptedRandom([0.99]),
        apply_fanaticism=True,
    )

    plain, _ = _fanatic_strength(ArmyType.LEGION)
    assert units[0].effective_strength == plain


# -- Skeletons that lose their commander dig their own grave ([4.2.5], `_ADig`) --------------------------------------


def _state_with_commanded_skeletons(commander_alignment: Alignment | None = Alignment.UNDEAD):
    state = GameState()
    state.turn_number = 6
    state.add_kingdom(KingdomState(1, "Necrolia", Race.ORCISH, Alignment.UNDEAD, HexCoord(0, 0)))
    state.add_leader(LeaderState(7, 1, "Lich", PLACE, alignment=commander_alignment))
    skeletons = ArmyState(
        101, 1, ArmyType.LEGION, Quality.VETERAN, location=PLACE, is_skeletal=True, commanded_by=7, race=Race.ORCISH
    )
    living = ArmyState(102, 1, ArmyType.BOWMEN, Quality.AVERAGE, location=PLACE, commanded_by=7)
    state.add_army(skeletons)
    state.add_army(living)
    return state


def test_skeletons_dig_their_grave_when_their_commander_dies():
    state = _state_with_commanded_skeletons()

    state.remove_leader(7)
    buried = state.bury_orphaned_skeletal_armies()

    assert 101 not in state.armies
    assert 102 in state.armies and state.armies[102].commanded_by is None  # the living army goes to the garrison
    assert [(e.army_id, e.kingdom_id) for e in buried] == [(101, 1)]
    entry = state.battle_graveyard[PLACE][0]
    assert (entry.army_type, entry.quality, entry.race, entry.death_turn) == (
        ArmyType.LEGION, Quality.VETERAN, Race.ORCISH, -1
    )  # same rank (it was not killed in battle), same race, and it can be raised again at once


def test_buried_skeletons_can_be_raised_again_by_the_next_spell():
    state = _state_with_commanded_skeletons()
    state.leaders[7].skills = SkillTable(raw_values=[0] * 30)
    state.leaders[7].skills.raw_values[Ability.NECROMANCY.value * 2] = 1
    state.remove_leader(7)
    state.bury_orphaned_skeletal_armies()
    state.add_leader(LeaderState(8, 1, "New Necromancer", PLACE, skills=SkillTable(raw_values=[0] * 30)))
    state.leaders[8].skills.raw_values[Ability.NECROMANCY.value * 2] = 1

    result = execute_cast(
        state, 1, 8, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )

    assert [(a.army_type, a.quality, a.race) for a in result.skeletal_army_raised] == [
        (ArmyType.LEGION, Quality.VETERAN, Race.ORCISH)
    ]


def test_skeletons_dig_their_grave_when_their_commander_is_dismissed():
    from ak_engine.turn.leader_queries import release_armies_to_garrison

    state = _state_with_commanded_skeletons()

    release_armies_to_garrison(state, 7)
    state.bury_orphaned_skeletal_armies()

    assert 101 not in state.armies and 102 in state.armies
    assert len(state.battle_graveyard[PLACE]) == 1


def test_skeletons_taken_over_by_an_undead_leader_are_spared():
    state = _state_with_commanded_skeletons()
    state.add_leader(LeaderState(9, 1, "Other Lich", PLACE, alignment=Alignment.UNDEAD))

    state.remove_leader(7)
    state.armies[101].commanded_by = 9  # an Undead leader took them over before the grave was dug
    buried = state.bury_orphaned_skeletal_armies()

    assert buried == [] and 101 in state.armies


def test_the_initial_garrison_skeletons_of_an_undead_king_are_not_buried():
    # An Undead King starts with a Skeletal Army that nobody commands yet (King Home garrison): only *losing* a
    # commander buries them.
    state = GameState()
    state.add_kingdom(KingdomState(1, "Necrolia", Race.HUMAN, Alignment.UNDEAD, HexCoord(0, 0)))
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=True))

    assert state.bury_orphaned_skeletal_armies() == []
    assert 101 in state.armies


def test_the_grave_is_told_to_the_owning_kingdom_in_the_original_words():
    import random

    from ak_engine.report.turn_report import describe_skeletal_graves

    state = _state_with_commanded_skeletons()
    state.add_kingdom(KingdomState(2, "Bystandia", Race.HUMAN, Alignment.GOOD, HexCoord(9, 9)))
    state.remove_leader(7)
    state.bury_orphaned_skeletal_armies()

    lines = describe_skeletal_graves(state, 1, random.Random(1))

    assert len(lines) == 1
    assert lines[0].startswith("The 101st Skeletal Legion dug graves for themselves")
    assert describe_skeletal_graves(state, 2, random.Random(1)) == []


def test_leaving_skeletons_to_an_undead_hero_keeps_them_but_any_other_hero_buries_them():
    from ak_engine.turn.plan_dispatch import PlanPhase, dispatch_phase
    from ak_engine.models.enums import ActionCode

    for alignment, survives in ((Alignment.UNDEAD, True), (Alignment.EVIL, False)):
        state = _state_with_commanded_skeletons()
        state.add_leader(LeaderState(9, 1, "Hero", PLACE, alignment=alignment))
        phase = PlanPhase(label="P3", action=ActionCode.LEAVE, obj=0, extra=[9, 101, -1])

        result = dispatch_phase(phase, state, kingdom_id=1, leader_id=7, board_width=10)

        assert (101 in state.armies) is survives
        assert bool(result.skeletal_army_lost) is not survives


def test_run_turn_buries_skeletons_whose_commander_was_lost_and_the_notice_survives_to_the_report():
    import random

    from ak_engine.turn.turn_processor import run_turn

    state = _state_with_commanded_skeletons()
    state.remove_leader(7)  # e.g. killed in a duel earlier in the turn, outside any plan phase

    run_turn([], state, board_width=10, rng=random.Random(1))

    assert 101 not in state.armies
    assert [e.army_id for e in state.skeletal_grave_events] == [101]


def _pick_up(state, leader_id: int, army_id: int):
    from ak_engine.models.enums import ActionCode
    from ak_engine.turn.plan_dispatch import PlanPhase, dispatch_phase

    phase = PlanPhase(label="P3", action=ActionCode.PICK_UP, obj=0, extra=[255, army_id, -1])
    return dispatch_phase(phase, state, kingdom_id=1, leader_id=leader_id, board_width=10)


def _uncommanded_skeletons_state(picker_alignment: Alignment | None):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Necrolia", Race.HUMAN, Alignment.UNDEAD, HexCoord(0, 0)))
    state.add_leader(LeaderState(9, 1, "Picker", PLACE, alignment=picker_alignment))
    state.add_army(ArmyState(101, 1, ArmyType.LEGION, Quality.AVERAGE, location=PLACE, is_skeletal=True))
    return state


def test_an_undead_leader_can_pick_up_uncommanded_skeletons():
    state = _uncommanded_skeletons_state(Alignment.UNDEAD)

    result = _pick_up(state, 9, 101)

    assert result.succeeded == [101] and state.armies[101].commanded_by == 9


def test_a_non_undead_leader_picking_up_uncommanded_skeletons_buries_them_and_the_report_says_so():
    import random

    from ak_engine.report.turn_report import describe_pick_up

    state = _uncommanded_skeletons_state(Alignment.EVIL)

    result = _pick_up(state, 9, 101)

    assert result.succeeded == [] and result.skeletal_army_lost == [(101, ArmyType.LEGION)]
    assert 101 not in state.armies and len(state.battle_graveyard[PLACE]) == 1
    lines = describe_pick_up(
        result, state, leader_name="Picker", province=ProvinceState(PLACE, Terrain.PLAINS, Race.HUMAN), rng=random.Random(1)
    )
    assert any("dug graves for themselves" in line for line in lines)


def test_a_leader_with_enhanced_skeletal_units_can_pick_up_skeletons_whatever_his_alignment():
    from ak_engine.models.advanced_ability import AdvancedAbility

    state = _uncommanded_skeletons_state(Alignment.EVIL)
    state.leaders[9].advanced_abilities.add(AdvancedAbility.ENHANCED_SKELETAL_UNITS)

    result = _pick_up(state, 9, 101)

    assert result.succeeded == [101] and 101 in state.armies


def test_a_raised_army_keeps_the_number_of_the_dead_army_and_the_pivot_decides_who_rises_first():
    # AK.EXE 0xFC06: the dead army's own record comes back to life ("the 250th Bowmen" -> "the 250th Skeletal Bowmen"), and the
    # scan of the army table starts at a random slot, taking the dead armies of the province in order of number from there.
    def graves() -> GameState:
        state = _necromancer_state()
        for army_id in (50, 150, 250):
            state.record_battle_death(PLACE, ArmyType.LEGION, Quality.AVERAGE, kingdom_id=2, army_id=army_id)
            state.battle_graveyard[PLACE][-1].death_turn = 3
        return state

    state = graves()  # level 2, pivot at slot 0: the two lowest numbers
    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )
    assert [a.army_id for a in result.skeletal_army_raised] == [50, 150]

    state = graves()  # pivot at slot 200 (0.6 * 350 = 210): 250 first, then the scan wraps round to 50
    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.6, 0.5, 0.5])
    )
    assert [a.army_id for a in result.skeletal_army_raised] == [250, 50]
    assert [e.army_id for e in state.battle_graveyard[PLACE]] == [150]  # the one left in the grave


def test_a_dead_army_whose_number_is_in_use_again_is_raised_under_a_new_number():
    state = _necromancer_state()
    state.add_army(ArmyState(50, 2, ArmyType.BOWMEN, Quality.AVERAGE, HexCoord(9, 9)))
    state.record_battle_death(PLACE, ArmyType.LEGION, Quality.AVERAGE, kingdom_id=2, army_id=50)
    state.battle_graveyard[PLACE][0].death_turn = 3

    result = execute_cast(
        state, 1, 1, CastRequest(spell=Spell.SKELETAL_ARMY, target=0), rng=ScriptedRandom([0.01, 0.0, 0.5, 0.5])
    )

    assert [a.army_id for a in result.skeletal_army_raised] == [51]
