"""A spy watching a province learns what happens there in that phase ([3.14], [4.3.3])."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_aspy, describe_general_intelligence_report
from ak_engine.turn.aspy_defend_decode import SpyProvinceRequest
from ak_engine.turn.aspy_execution import execute_aspy
from ak_engine.turn.combat import Quality
from ak_engine.turn.spy_watch import note_spy_watch
from ak_engine.turn.turn_processor import TurnLeader, run_turn
from ak_engine.models.army_type import ArmyType

from _helpers import ScriptedRandom

TARGET = HexCoord(5, 4)  # owned by kingdom 1
FAR = HexCoord(25, 12)  # kingdom 4's own province, nowhere near TARGET
OTHER = HexCoord(6, 4)


def _skills(spy: int) -> SkillTable:
    raw = [0] * 31
    raw[Ability.SPY.value * 2] = spy
    raw[Ability.SPY.value * 2 + 1] = 9
    return SkillTable(raw)


def _state(spy_level: int = 2) -> GameState:
    state = GameState()
    state.board_width = 30
    state.board_height = 15
    state.add_kingdom(KingdomState(1, "Owneria", Race.HUMAN, Alignment.GOOD, TARGET))
    state.add_kingdom(KingdomState(4, "Spyland", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_province(ProvinceState(TARGET, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Hotspot"))
    state.add_province(ProvinceState(OTHER, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Quiet"))
    state.add_province(ProvinceState(FAR, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=4))
    state.add_leader(LeaderState(40, 4, "Agent", TARGET, skills=_skills(spy_level)))
    return state


def _phase(label: str, action: ActionCode, obj: int = 0) -> PlanPhase:
    return PlanPhase(label=label, action=action, obj=obj, extra=[])


def _gir(state: GameState, kingdom_id: int) -> list[str]:
    return describe_general_intelligence_report(state, kingdom_id)


# -- the watch is recorded --


def test_a_spy_order_watches_the_province_in_that_phase():
    state = _state(spy_level=0)
    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))

    note_spy_watch(state, 40, _phase("P2", ActionCode.ASPY), report)

    assert state.spy_watches == [(4, TARGET, "P2")]


def test_an_explore_with_spy_skill_watches_but_without_it_does_not():
    state = _state(spy_level=1)
    note_spy_watch(state, 40, _phase("P1", ActionCode.EXPLORE), object())
    assert state.spy_watches == [(4, TARGET, "P1")]

    state = _state(spy_level=0)
    note_spy_watch(state, 40, _phase("P1", ActionCode.EXPLORE), object())
    assert state.spy_watches == []


def test_a_move_with_spy_skill_watches_the_province_it_arrives_in():
    class _Moved:
        moved = True
        new_location = OTHER

    state = _state(spy_level=1)
    note_spy_watch(state, 40, _phase("P3", ActionCode.LMOVE), _Moved())

    assert state.spy_watches == [(4, OTHER, "P3")]


def test_a_move_that_goes_nowhere_watches_nothing():
    class _Stayed:
        moved = False
        new_location = None

    state = _state(spy_level=3)
    note_spy_watch(state, 40, _phase("P3", ActionCode.LMOVE), _Stayed())

    assert state.spy_watches == []


def test_a_trail_that_caught_its_target_watches_where_the_target_is():
    class _Caught:
        spied_on = True

    state = _state(spy_level=0)
    state.add_leader(LeaderState(7, 1, "Quarry", OTHER))
    note_spy_watch(state, 40, _phase("P0", ActionCode.TRAIL, obj=7), _Caught())
    assert state.spy_watches == [(4, OTHER, "P0")]

    class _Missed:
        spied_on = False

    state = _state(spy_level=0)
    state.add_leader(LeaderState(7, 1, "Quarry", OTHER))
    note_spy_watch(state, 40, _phase("P0", ActionCode.TRAIL, obj=7), _Missed())
    assert state.spy_watches == []


def test_running_a_turn_records_the_watch():
    state = _state()
    plan = ActionPlan(40, [PlanSegment(0, 0, (), {"P1": _phase("P1", ActionCode.ASPY)})])

    run_turn([TurnLeader(Leader(40, "Agent", plan), 4)], state, rng=random.Random(1))

    assert (4, TARGET, "P1") in state.spy_watches


# -- the GENERAL INTELLIGENCE REPORT --


def test_a_far_kingdom_sees_nothing_without_a_watch():
    state = _state()
    state.record_world_event(TARGET, ["Hotspot was overrun."], phase="P1")

    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_the_watching_kingdom_sees_what_happened_there_in_the_watched_phase():
    state = _state()
    state.record_world_event(TARGET, ["Hotspot was overrun."], phase="P1")
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "Kingdom of Owneria (#1):", "Hotspot was overrun."]


def test_events_in_other_phases_or_provinces_stay_hidden():
    state = _state()
    state.record_world_event(TARGET, ["Early skirmish."], phase="P0")
    state.record_world_event(OTHER, ["Elsewhere."], phase="P1")
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_an_event_with_no_phase_is_never_seen_through_a_watch():
    state = _state()
    state.record_world_event(TARGET, ["Plague spread."])  # end-of-turn event: no phase
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_another_kingdoms_watch_does_not_help():
    state = _state()
    state.add_kingdom(KingdomState(5, "Elsewhere", Race.HUMAN, Alignment.GOOD, HexCoord(28, 1)))
    state.record_world_event(TARGET, ["Hotspot was overrun."], phase="P1")
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 5) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_watches_are_cleared_with_the_turns_other_report_scratch():
    state = _state()
    state.spy_watches.append((4, TARGET, "P1"))
    state.spy_force_reports.add((40, TARGET))

    state.reset_turn_report_scratch()

    assert state.spy_watches == [] and state.spy_force_reports == set()


# -- "From <spy>:" opens the news a spy brings (YAK.PAS Spread, RUMORS.PAS Set_Intel prov_spy) --


def test_the_spy_who_watched_is_named_before_the_season():
    state = _state()
    state.record_world_event(TARGET, ["Hotspot was overrun."], phase="P1", seasonal=True)
    state.spy_watches.append((4, TARGET, "P1"))
    state.spy_watch_sources.append((4, TARGET, "P1", 40, 1))

    assert _gir(state, 4)[2] == "From Agent:  In early summer, Hotspot was overrun."


def test_news_seen_without_a_spy_has_no_from():
    state = _state()
    state.record_world_event(TARGET, ["Hotspot was overrun."], phase="P1", seasonal=True)
    state.add_province(ProvinceState(HexCoord(26, 12), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=4))

    # the watch is there but nobody is on record behind it: no name to give
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 4)[2] == "In early summer, Hotspot was overrun."


def test_the_named_spy_is_the_last_one_to_more_than_double_the_level():
    state = _state()
    # leaders 40 (+1), 41 (+1), 42 (+3): level 1 (names 40), 2 (not more than double: stays 40), 5 (names 42)
    for leader_id, bonus in ((42, 3), (40, 1), (41, 1)):
        state.spy_watch_sources.append((4, TARGET, "P1", leader_id, bonus))
    assert state.spy_watch_leader(4, TARGET, "P1") == 42

    state.spy_watch_sources.clear()
    for leader_id, bonus in ((40, 1), (41, 1)):
        state.spy_watch_sources.append((4, TARGET, "P1", leader_id, bonus))
    assert state.spy_watch_leader(4, TARGET, "P1") == 40
    assert state.spy_watch_leader(4, TARGET, "P2") is None
    assert state.spy_watch_leader(5, TARGET, "P1") is None


def test_a_spy_order_adds_one_plus_the_skill_and_a_move_one_plus_half_of_it():
    state = _state(spy_level=2)
    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))
    note_spy_watch(state, 40, _phase("P2", ActionCode.ASPY), report)
    assert state.spy_watch_sources == [(4, TARGET, "P2", 40, 3)]

    state = _state(spy_level=3)

    class _Moved:
        moved = True
        new_location = OTHER

    note_spy_watch(state, 40, _phase("P3", ActionCode.LMOVE), _Moved())
    assert state.spy_watch_sources == [(4, OTHER, "P3", 40, 2)]


def test_the_sources_are_cleared_with_the_watches():
    state = _state()
    state.spy_watch_sources.append((4, TARGET, "P1", 40, 1))

    state.reset_turn_report_scratch()

    assert state.spy_watch_sources == []


# -- news below S_Army (SAY.PAS S_AA) reaches only the province's owner and the spies, by intel level --


def test_a_low_severity_event_is_not_told_to_a_mere_neighbour():
    state = _state()
    state.add_kingdom(KingdomState(5, "Neighbour", Race.HUMAN, Alignment.GOOD, HexCoord(26, 12)))
    state.add_province(ProvinceState(HexCoord(4, 4), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=5))  # next to TARGET
    state.record_world_event(TARGET, ["Quiet drill."], phase="P1", section_kingdom_ids=(4,), severity=6)

    assert _gir(state, 5) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_a_low_severity_event_is_told_to_the_owner_of_the_province():
    state = _state()
    state.add_kingdom(KingdomState(7, "Guest", Race.HUMAN, Alignment.GOOD, FAR))
    state.record_world_event(TARGET, ["Quiet drill."], phase="P1", section_kingdom_ids=(7,), severity=6)

    # Owneria (1) owns TARGET: its owner's intel level is 4, which hears S_AA whatever the draw
    assert _gir(state, 1) == ["GENERAL INTELLIGENCE REPORT", "Kingdom of Guest (#7):", "Quiet drill."]


def test_a_spy_with_a_high_enough_level_hears_a_low_severity_event():
    state = _state()
    state.record_world_event(TARGET, ["Quiet drill."], phase="P1", section_kingdom_ids=(1,), severity=6)
    state.spy_watches.append((4, TARGET, "P1"))
    state.spy_watch_sources.append((4, TARGET, "P1", 40, 4))  # level 4: threshold S_PCom + 0..2

    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "Kingdom of Owneria (#1):", "Quiet drill."]


def test_an_intel_level_of_zero_hears_nothing_below_the_diplomatic_tier():
    state = _state()
    assert state.intel_threshold(4, TARGET, "P1") == 10


def test_the_intel_levels_map_to_their_tiers():
    state = _state()
    thresholds = {}
    for bonus in (1, 2, 3, 4, 5):
        state.spy_watch_sources.clear()
        state.spy_watch_sources.append((4, TARGET, "P1", 40, bonus))
        thresholds[bonus] = state.intel_threshold(4, TARGET, "P1")
    assert 6 <= thresholds[1] <= 8 and 5 <= thresholds[2] <= 7 and 4 <= thresholds[3] <= 6
    assert 3 <= thresholds[4] <= 5 and 3 <= thresholds[5] <= 4
    state.add_province(ProvinceState(HexCoord(20, 5), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=4))
    assert state.intel_threshold(4, HexCoord(20, 5), "P1") in (3, 4, 5)  # the owner alone: level 4


def test_a_tactics_practice_is_recorded_as_s_aa_news_and_read_by_the_owner_and_a_spy():
    from ak_engine.models.army_type import ArmyType
    from ak_engine.report.turn_report import record_practice_drill_world_events
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult
    from ak_engine.turn.practice_execution import PracticeExecutionResult

    state = _state()
    state.add_kingdom(KingdomState(7, "Drillers", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_leader(LeaderState(70, 7, "Tlazolteotl", TARGET))
    state.add_army(ArmyState(9, 7, ArmyType.BOWMEN, Quality.GREEN, TARGET))
    results = [
        PhaseDispatchResult(
            leader_id=70, segment_index=0, phase_label="P4", action=ActionCode.PRACTICE,
            result=PracticeExecutionResult(ability=Ability.TACTICAL, trained_army_ids=(9,)), error=None,
        )
    ]

    record_practice_drill_world_events(state, results, random.Random(3))

    event = state.world_events[0]
    assert event.severity == 6 and event.section_kingdom_ids == (7,) and event.seasonal
    assert event.lines[0].startswith("Tlazolteotl (#70) ") and event.lines[0].endswith("the 9th Bowmen rose in quality.") or (
        event.lines[0].endswith("the 9th Bowmen improved in quality.")
    )
    owner = _gir(state, 1)  # Owneria owns TARGET: hears S_AA news there
    assert owner[1] == "Kingdom of Drillers (#7):" and owner[2].startswith("In early winter, Tlazolteotl (#70) ")
    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]  # a far kingdom with no spy there

    state.spy_watches.append((4, TARGET, "P4"))
    state.spy_watch_sources.append((4, TARGET, "P4", 40, 4))
    spied = _gir(state, 4)
    assert spied[2].startswith("From Agent:  In early winter, Tlazolteotl (#70) ")


def test_a_clairvoyant_hears_what_the_watched_character_does_and_the_caster_is_named():
    state = _state()
    state.add_kingdom(KingdomState(7, "Watched", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_leader(LeaderState(70, 7, "Target", HexCoord(20, 5)))
    state.leaders[70].clairvoyance_watchers.add(4)
    state.leaders[40].clairvoyance_cast_target = 70
    state.record_world_event(
        HexCoord(20, 5), ["Target flew into Nowhere."], phase="P2", seasonal=True, section_kingdom_ids=(7,), leader_id=70,
        severity=6,
    )

    lines = _gir(state, 4)

    assert lines[1:] == ["Kingdom of Watched (#7):", "From Agent:  In late summer, Target flew into Nowhere."]
    state.leaders[70].clairvoyance_watchers.clear()
    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_a_hero_who_commanded_in_a_battle_is_named_but_a_commanding_king_is_not():
    state = _state()
    state.add_kingdom(KingdomState(7, "Foes", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_leader(LeaderState(4, 4, "Spyking", FAR, is_king=True))
    state.record_world_event(
        TARGET, ["Battle paragraph."], phase="P1", seasonal=True, section_kingdom_ids=(7,), involved_kingdom_ids=(),
        leader_ids=(40,), present_leader_ids=(),
    )
    state.spy_watches.append((4, TARGET, "P1"))

    assert _gir(state, 4)[2] == "From Agent:  In early summer, Battle paragraph."
    state.world_events.clear()
    state.record_world_event(
        TARGET, ["Battle paragraph."], phase="P1", seasonal=True, section_kingdom_ids=(7,), leader_ids=(4,),
    )
    assert _gir(state, 4)[2] == "In early summer, Battle paragraph."  # seen through the watch, no hero to name
    state.world_events.clear()
    state.record_world_event(
        TARGET, ["Battle paragraph."], phase="P1", seasonal=True, section_kingdom_ids=(7,), present_leader_ids=(4,),
    )
    assert _gir(state, 4)[2] == "From Spyking:  In early summer, Battle paragraph."  # present but leading no armies


def test_a_disband_is_s_aa_news_filed_under_the_kingdom_that_did_it():
    from ak_engine.report.turn_report import record_low_severity_world_events
    from ak_engine.turn.army_list_decode import ArmyListRequest
    from ak_engine.turn.plan_dispatch import ArmyListExecutionResult, PhaseDispatchResult

    state = _state()
    state.add_kingdom(KingdomState(7, "Drillers", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_leader(LeaderState(70, 7, "Circe", TARGET))
    state.add_army(ArmyState(26, 7, ArmyType.BOWMEN, Quality.AVERAGE, TARGET))
    results = [
        PhaseDispatchResult(
            leader_id=70, segment_index=0, phase_label="P0", action=ActionCode.DISBAND,
            result=ArmyListExecutionResult(request=ArmyListRequest(None, [26]), succeeded=[26], skipped=[99],
                                           skipped_reasons={99: "no such army"}),
            error=None,
        )
    ]

    record_low_severity_world_events(state, results, random.Random(1))

    event = state.world_events[0]
    assert event.severity == 6 and event.section_kingdom_ids == (7,)
    assert event.lines == ["Circe (#70) disbanded the 26th Bowmen."]  # no refusal sentence for the one skipped
    assert _gir(state, 1)[1:3] == ["Kingdom of Drillers (#7):", "In spring, Circe (#70) disbanded the 26th Bowmen."]
    assert _gir(state, 4) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_a_trail_that_caught_up_is_s_adv_news():
    from ak_engine.report.turn_report import record_low_severity_world_events
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult
    from ak_engine.turn.trail_decode import TrailRequest
    from ak_engine.turn.trail_execution import TrailExecutionResult

    state = _state()
    state.add_kingdom(KingdomState(7, "Drillers", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_leader(LeaderState(70, 7, "Charious", TARGET))
    state.add_leader(LeaderState(71, 1, "Kahn", TARGET))
    results = [
        PhaseDispatchResult(
            leader_id=70, segment_index=0, phase_label="P0", action=ActionCode.TRAIL,
            result=TrailExecutionResult(spied_on=True, request=TrailRequest(71, 0)), error=None,
        )
    ]

    record_low_severity_world_events(state, results, random.Random(1))

    event = state.world_events[0]
    assert event.severity == 4
    assert event.lines == ["Charious (#70) caught up with Kahn (#71) in Hotspot."]


def test_an_ordinary_travel_is_s_adv_news_filed_under_the_traveller_and_not_told_to_a_neighbour():
    from ak_engine.report.turn_report import record_ordinary_move_world_events

    from types import SimpleNamespace

    state = _state()
    state.turn_number = 2  # the owner's draw for TARGET is 0: it hears down to S_PCom, S_Adv included
    state.add_kingdom(KingdomState(7, "Walkers", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_kingdom(KingdomState(5, "Neighbour", Race.HUMAN, Alignment.GOOD, HexCoord(26, 12)))
    state.add_province(ProvinceState(HexCoord(4, 4), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=5))  # next to TARGET
    state.add_leader(LeaderState(70, 7, "Samantha", HexCoord(4, 5)))
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult

    move = SimpleNamespace(moved=True, new_location=TARGET, moved_without_armies=True, conquered=False)
    results = [PhaseDispatchResult(leader_id=70, segment_index=0, phase_label="P2", action=ActionCode.LMOVE, result=move, error=None)]

    record_ordinary_move_world_events(state, results, random.Random(1))

    event = state.world_events[0]
    assert event.severity == 4 and event.section_kingdom_ids == (7,)
    # the owner of the province hears it, under the Kingdom of the traveller; a neighbour does not
    owner = _gir(state, 1)
    assert owner[1] == "Kingdom of Walkers (#7):" and owner[2].startswith("In late summer, Samantha (#70) ")
    assert _gir(state, 5) == ["GENERAL INTELLIGENCE REPORT", "None at present"]


def test_a_flight_is_filed_under_the_kingdom_of_the_one_who_flies_and_a_neighbour_still_hears_it():
    from types import SimpleNamespace

    from ak_engine.report.turn_report import record_move_world_events
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult

    state = _state()
    state.add_kingdom(KingdomState(7, "Fliers", Race.HUMAN, Alignment.GOOD, FAR))
    state.add_kingdom(KingdomState(5, "Neighbour", Race.HUMAN, Alignment.GOOD, HexCoord(26, 12)))
    state.add_province(ProvinceState(HexCoord(4, 4), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=5))  # next to TARGET
    state.add_leader(LeaderState(70, 7, "Tlazolteotl", TARGET))
    state.add_army(ArmyState(9, 7, ArmyType.DRAGON_WING, Quality.AVERAGE, TARGET, commanded_by=70))
    move = SimpleNamespace(moved=True, new_location=TARGET, wind_walking=False)
    results = [PhaseDispatchResult(leader_id=70, segment_index=0, phase_label="P1", action=ActionCode.LMOVE, result=move, error=None)]

    record_move_world_events(state, results, random.Random(1))

    assert state.world_events[0].section_kingdom_ids == (7,) and state.world_events[0].severity == 8
    for reader in (1, 5):  # the owner of the province and its neighbour: S_Army reaches both
        assert _gir(state, reader)[1] == "Kingdom of Fliers (#7):"


# -- the military/characters report is made once per turn --


def _state_with_company() -> GameState:
    state = _state()
    state.add_leader(LeaderState(7, 1, "Resident", TARGET))
    state.add_army(ArmyState(1, 1, ArmyType.GARRISON, Quality.AVERAGE, TARGET))
    return state


def test_the_first_spy_order_in_a_province_reports_forces_and_characters():
    state = _state_with_company()

    report = execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))

    assert report.forces_reported is True
    assert [c.name for c in report.spotted_characters] == ["Resident"]
    assert report.garrison_estimate


def test_a_second_spy_order_by_the_same_spy_in_the_same_province_leaves_that_part_out():
    state = _state_with_company()
    execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))

    again = execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(2))

    assert again.forces_reported is False
    assert again.spotted_characters == [] and again.garrison_estimate == ()
    assert again.owner_kingdom_id == 1  # the rest of the report is still made
    lines = describe_aspy(
        again, spy_name="Agent", province_name="Hotspot", owner_name="Owneria", surroundings=[],
        rng=ScriptedRandom([0.1] * 30, choice_indices=[0]),
    )
    assert not any("conspicuous" in line or "elements are present" in line or "is here" in line for line in lines)
    assert any("any further news is in the General Intelligence Report" in line for line in lines)


def test_another_spy_or_another_province_gets_its_own_forces_report():
    state = _state_with_company()
    state.add_leader(LeaderState(41, 4, "Second Agent", TARGET))
    execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))

    other_spy = execute_aspy(state, 41, SpyProvinceRequest(0, 0), rng=random.Random(1))
    assert other_spy.forces_reported is True

    state.leaders[40].location = OTHER
    elsewhere = execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))
    assert elsewhere.forces_reported is True


def test_the_double_agents_end_of_turn_report_is_not_a_repeat():
    state = _state_with_company()
    execute_aspy(state, 40, SpyProvinceRequest(0, 0), rng=random.Random(1))

    end_of_turn = execute_aspy(state, 40, SpyProvinceRequest(0, 0), once_per_turn=False, rng=random.Random(1))

    assert end_of_turn.forces_reported is True
