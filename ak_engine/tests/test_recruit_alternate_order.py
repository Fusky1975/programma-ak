"""A Recruit that cannot be carried out, as the original tells and handles it (ILLEG.X2, SAY.PAS _LRNoCo, rulebook [2.2])."""

from __future__ import annotations

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import describe_recruit, describe_turn_results
from ak_engine.turn.alternate_order import alternate_practice_ability
from ak_engine.turn.combat import Quality
from ak_engine.turn.plan_dispatch import PhaseDispatchResult, run_leader_plan
from ak_engine.turn.recruit_decode import ARMY_TYPE_BY_ORDINAL, RecruitRequest
from ak_engine.turn.recruit_execution import RecruitExecutionResult, RecruitedUnit, execute_recruit

from _helpers import ScriptedRandom

HERE = HexCoord(3, 2)
ORDINAL = {v: k for k, v in ARMY_TYPE_BY_ORDINAL.items()}


def _state(*, treasury: int = 100, owner: int | None = 1) -> GameState:
    state = GameState()
    state.board_width = 18
    state.add_kingdom(KingdomState(1, "Realm1", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0), treasury=treasury))
    state.add_kingdom(KingdomState(2, "Realm2", Race.HUMAN, Alignment.GOOD, HexCoord(9, 9)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=owner, name="Chirfa"))
    state.add_leader(LeaderState(2, 2, "Uga-Buga", HexCoord(9, 9), is_king=True))
    state.add_leader(LeaderState(1, 1, "Marlboro", HERE, skills=SkillTable(raw_values=[0] * 30)))
    return state


def _plan(*army_types: ArmyType) -> Leader:
    phase = PlanPhase("P0", ActionCode.RECRUIT, 255, [0, *(ORDINAL[t] for t in army_types), -1])
    return Leader(1, "Marlboro", ActionPlan(1, [PlanSegment(0, 0, (), {"P0": phase})]))


def test_a_recruit_that_recruits_nothing_is_followed_by_a_practice_the_computer_gives():
    state = _state(treasury=0)

    results = run_leader_plan(_plan(ArmyType.BOWMEN), state, 1, board_width=18, rng=random.Random(3))

    assert [r.action for r in results[:2]] == [ActionCode.RECRUIT, ActionCode.PRACTICE]
    assert results[1].alternate and results[1].error is None


def test_a_recruit_that_recruited_something_has_no_alternative_order():
    state = _state(treasury=100)

    results = run_leader_plan(_plan(ArmyType.BOWMEN), state, 1, board_width=18, rng=random.Random(3))

    assert [r.action for r in results] == [ActionCode.RECRUIT]


def test_the_alternative_practice_is_tactics_for_a_commander_and_the_most_promising_talent_for_the_rest():
    state = _state()
    raw = [0] * 30
    raw[Ability.SAGE.value * 2 + 1] = 7  # aptitude 7, skill 0: the most room to grow
    raw[Ability.THIEF.value * 2], raw[Ability.THIEF.value * 2 + 1] = 3, 4
    state.leaders[1].skills = SkillTable(raw_values=raw)
    assert alternate_practice_ability(state, 1, "P0") is Ability.SAGE

    state.add_army(ArmyState(50, 1, ArmyType.BOWMEN, Quality.AVERAGE, HERE, commanded_by=1))
    assert alternate_practice_ability(state, 1, "P0") is Ability.TACTICAL


def test_the_practice_that_replaces_a_refused_recruit_is_told_with_so():
    state = _state(treasury=0)
    results = run_leader_plan(_plan(ArmyType.BOWMEN), state, 1, board_width=18, rng=random.Random(3))

    lines = describe_turn_results(results, state, random.Random(1), ability_names={a: a.name.title() for a in Ability})

    assert any(line.startswith("So, Marlboro ") for line in lines), lines
    assert any("because there wasn't enough gold." in line for line in lines)


def test_the_refusals_use_the_original_words():
    state = _state(owner=2)
    state.add_leader(LeaderState(3, 1, "Other", HexCoord(7, 7)))
    province = state.provinces[HERE]
    result = RecruitExecutionResult(request=RecruitRequest(leader_id=None, army_types=[ArmyType.GARRISON]))
    result.territory_blocked.append(ArmyType.GARRISON)
    result.limit_blocked.append(ArmyType.BOWMEN)
    result.world_cap_blocked.append(ArmyType.LEGION)

    lines = describe_recruit(result, state, recruiter_name="Marlboro", province=province, rng=ScriptedRandom([]), recruiter_kingdom_id=1)

    assert lines == [
        "Marlboro could not recruit more Bowmen in Chirfa because the provincial maximum had already been recruited.",
        "Marlboro could not recruit Garrison in Chirfa because Realm1 does not own that province, and mercenaries weren't available.",
        "Marlboro could not recruit Legion in Chirfa because there were no men to spare from the fields and guilds (worldwide, 250 armies are in service)!",
    ]


def test_a_leader_who_is_not_there_is_told_the_way_the_original_does():
    state = _state()
    state.add_leader(LeaderState(3, 1, "Elsewhere", HexCoord(7, 7)))
    result = execute_recruit(state, 1, 1, RecruitRequest(leader_id=3, army_types=[ArmyType.BOWMEN]))

    lines = describe_recruit(result, state, recruiter_name="Marlboro", province=state.provinces[HERE], rng=ScriptedRandom([]), recruiter_kingdom_id=1)

    assert lines == ["Marlboro could not recruit armies for Elsewhere because they were in different provinces."]


def test_mercenaries_hired_after_the_people_could_not_field_the_type_are_told_in_the_real_order():
    state = _state()
    state.add_army(ArmyState(183, 1, ArmyType.WARG_RIDERS, Quality.AVERAGE, HERE, is_mercenary=False))  # becomes the hired one below
    state.armies[183].kingdom_id = 1
    result = RecruitExecutionResult(
        request=RecruitRequest(leader_id=None, army_types=[ArmyType.WARG_RIDERS]),
        recruited=[RecruitedUnit(army_id=183, army_type=ArmyType.WARG_RIDERS, gold_paid=3, hired=True)],
        levy_refused_then_hired=[ArmyType.WARG_RIDERS],
    )

    lines = describe_recruit(result, state, recruiter_name="Marlboro", province=state.provinces[HERE], rng=ScriptedRandom([0.1] * 8, choice_indices=[1]), recruiter_kingdom_id=1)

    assert lines[0] == "Marlboro could find no soldiers in Chirfa for the requested Warg Riders troops."
    assert lines[1].startswith("Marlboro recruited a") and "183rd Warg Riders" in lines[1]


# -- the same alternative order after a Move that cannot be carried out, and the promotion sentence --


def _move_plan(target: HexCoord) -> Leader:
    from ak_engine.turn.hex_numbering import encode_hex_number

    phase = PlanPhase("P0", ActionCode.LMOVE, encode_hex_number(target, 18), [0])
    return Leader(1, "Marlboro", ActionPlan(1, [PlanSegment(0, 0, (), {"P0": phase})]))


def test_a_move_the_army_cannot_make_for_want_of_transport_becomes_a_practice():
    state = _state()
    far = HexCoord(4, 2)
    state.add_province(ProvinceState(far, Terrain.SEA, Race.HUMAN, owner_kingdom_id=None, name="the Wide Sea"))
    state.add_army(ArmyState(50, 1, ArmyType.BOWMEN, Quality.AVERAGE, HERE, commanded_by=1, movement_points=3))

    results = run_leader_plan(_move_plan(far), state, 1, board_width=18, rng=random.Random(2))

    assert results[0].action is ActionCode.LMOVE and results[0].error is not None
    assert results[1].action is ActionCode.PRACTICE and results[1].alternate in ("So,", "Instead,")
    lines = describe_turn_results(results, state, random.Random(1), ability_names={a: a.name.title() for a in Ability})
    assert any(line.startswith(("So, Marlboro", "Instead, Marlboro")) for line in lines), lines


def test_a_move_further_than_the_army_could_move_becomes_a_practice():
    # user report 2026-12-22: the army had spent its movement -- the real reports always follow it with a Practice
    state = _state()
    near = HexCoord(3, 3)
    state.add_province(ProvinceState(near, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Nearby"))
    state.add_army(ArmyState(50, 1, ArmyType.BOWMEN, Quality.AVERAGE, HERE, commanded_by=1, movement_points=0))

    results = run_leader_plan(_move_plan(near), state, 1, board_width=18, rng=random.Random(2))

    assert results[0].action is ActionCode.LMOVE and results[0].error is not None
    assert results[1].action is ActionCode.PRACTICE and results[1].alternate in ("So,", "Instead,")
    text = " ".join(describe_turn_results(results, state, random.Random(1), ability_names={a: a.name.title() for a in Ability}))
    assert "further than" in text and ("So, Marlboro" in text or "Instead, Marlboro" in text), text


def test_a_legal_move_has_no_alternative_order():
    state = _state()
    near = HexCoord(3, 3)
    state.add_province(ProvinceState(near, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Nearby"))

    results = run_leader_plan(_move_plan(near), state, 1, board_width=18, rng=random.Random(2))

    assert all(not r.alternate for r in results)


def test_paid_green_levies_gain_a_rank_and_the_report_says_so():
    from ak_engine.models.game_state import MaintenanceResult
    from ak_engine.report.turn_report import describe_army_promotions

    state = _state()
    state.add_army(ArmyState(187, 1, ArmyType.BOWMEN, Quality.AVERAGE, HERE))
    state.add_army(ArmyState(188, 1, ArmyType.GARRISON, Quality.AVERAGE, HERE))
    state.add_army(ArmyState(189, 1, ArmyType.LEGION, Quality.GREEN, HERE))
    result = MaintenanceResult(debited=0)
    result.promoted_armies = {
        187: (int(Quality.GREEN), int(Quality.AVERAGE)),
        188: (int(Quality.GREEN), int(Quality.AVERAGE)),
        189: (int(Quality.DEPLETED), int(Quality.GREEN)),
    }

    assert describe_army_promotions(result, state) == [
        "The 187th Bowmen, the 188th Garrison and the 189th Legion trained well and improved in quality."
    ]


def test_the_end_of_turn_records_who_was_promoted():
    from ak_engine.turn.expenses import apply_turn_maintenance

    state = _state(treasury=50)
    state.add_army(ArmyState(187, 1, ArmyType.BOWMEN, Quality.GREEN, HERE))

    outcome = apply_turn_maintenance(state, random.Random(1))

    assert outcome[1].promoted_armies == {187: (int(Quality.GREEN), int(Quality.AVERAGE))}
    assert state.armies[187].quality is Quality.AVERAGE
