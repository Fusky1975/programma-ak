"""The whole Gate Angel spell (secret spell of the "Gate Angel" Advanced Ability, White Magic): only the Kingdom of the alignment
that is due this turn may call a hero of Valhalla, one caster wins when several cast, Divine and Undead Kingdoms never receive a
visit, the visitor arrives at the end of the turn -- and the words the report uses for the caster."""

from __future__ import annotations

import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode, Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import GATE_ANGEL_ELIGIBLE_ALIGNMENTS, execute_cast
from ak_engine.turn.turn_processor import TurnLeader, run_turn


def _world(alignments: dict[int, Alignment], *, due: Alignment | None = Alignment.GOOD) -> GameState:
    state = GameState(board_width=10, board_height=10)
    state.turn_number = 3
    homes = {1: HexCoord(2, 2), 2: HexCoord(6, 6), 3: HexCoord(8, 2), 4: HexCoord(2, 8)}
    for kingdom_id, alignment in alignments.items():
        home = homes[kingdom_id]
        state.add_kingdom(KingdomState(kingdom_id, f"Land{kingdom_id}", Race.HUMAN, alignment, home, treasury=1000))
        state.add_province(ProvinceState(home, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=kingdom_id, name=f"Home{kingdom_id}"))
        raw = [0] * 30
        raw[Ability.WHITE.value * 2] = 9
        state.add_leader(LeaderState(kingdom_id, kingdom_id, f"King{kingdom_id}", home, is_king=True, skills=SkillTable(raw_values=raw)))
    state.gate_angel_due_alignment = due
    state.gate_angel_due_alignment_turn = 3 if due is not None else None
    return state


def _cast(state: GameState, kingdom_id: int):
    return execute_cast(
        state, kingdom_id, kingdom_id, CastRequest(Spell.GATE_ANGEL, 0), rng=random.Random(5)
    )


# -- who may call a hero -------------------------------------------------------------------------------------------------------


def test_only_the_alignment_that_is_due_this_turn_may_cast_it():
    state = _world({1: Alignment.GOOD, 2: Alignment.EVIL})
    assert _cast(state, 1).applied is True
    refused = _cast(state, 2)
    assert refused.applied is False and refused.reason == "not this alignment's turn for a Valhalla visit"


@pytest.mark.parametrize("alignment", [Alignment.DIVINE, Alignment.UNDEAD])
def test_divine_and_undead_kingdoms_never_receive_a_visit(alignment):
    # Ruling of the user (VALHALLA text, 2026-12): "I re Non-Morti e Divini ... non ricevono visite dal Vahlalla".
    assert alignment not in GATE_ANGEL_ELIGIBLE_ALIGNMENTS
    for due in GATE_ANGEL_ELIGIBLE_ALIGNMENTS:
        state = _world({1: alignment}, due=due)
        assert _cast(state, 1).applied is False


def test_an_alignment_is_not_due_twice_in_the_same_cycle_and_the_cycle_restarts_on_the_fifth_turn():
    from ak_engine.turn.cast_execution import gate_angel_due_alignment

    state = _world({1: Alignment.GOOD}, due=None)
    seen = []
    for turn in range(4):  # turns 0..3 of the cycle: four different alignments, none repeated
        state.turn_number = turn
        seen.append(gate_angel_due_alignment(state, random.Random(turn)))
    assert len(set(seen)) == 4 and set(seen) <= set(GATE_ANGEL_ELIGIBLE_ALIGNMENTS)

    state.turn_number = 4  # gameturn MOD 5 = 4: AKGEN clears the cycle, all five alignments are eligible again
    gate_angel_due_alignment(state, random.Random(4))
    assert len(state.gate_angel_cycle_visited) == 1


# -- the visit ---------------------------------------------------------------------------------------------------------------


def _plan(kingdom_id: int) -> TurnLeader:
    phase = PlanPhase(label="P0", action=ActionCode.CAST, obj=Spell.GATE_ANGEL.value, extra=[])
    plan = ActionPlan(kingdom_id, [PlanSegment(0, 0, (), {"P0": phase})])
    return TurnLeader(Leader(kingdom_id, f"King{kingdom_id}", plan), kingdom_id)


def _play(alignments, casters, *, seeds=range(1, 60), want=None):
    for seed in seeds:
        state = _world(alignments)
        results = run_turn([_plan(k) for k in casters], state, board_width=10, rng=random.Random(seed))
        casts = {e.leader_id: e.result for e in results if e.action is ActionCode.CAST}
        if want is None or want(casts):
            return state, results, casts
    pytest.fail("no seed produced the wanted outcome")


def _letter(state, results, kingdom_id) -> str:
    text = compose_letter_report(
        results, state, kingdom_id, random.Random(1), ability_names=ABILITY_NAME, board_width=10, pascal_layout=True
    )
    return " ".join(" ".join(text).split())


def test_a_lone_caster_of_the_due_alignment_receives_the_hero_at_the_end_of_the_turn():
    state, results, casts = _play({1: Alignment.GOOD}, [1], want=lambda c: c[1].applied)

    assert state.last_gate_angel_kingdom == 1
    visitor = state.leaders[VALHALLA_VISITOR_LEADER_ID]
    assert visitor.kingdom_id == 1 and visitor.location == state.leaders[1].location  # at the King's side
    assert "was visited by a hero from Valhalla" in _letter(state, results, 1)


def test_the_caster_reads_the_note_of_the_original():
    state, results, _casts = _play({1: Alignment.GOOD}, [1], want=lambda c: c[1].applied)
    assert "King1 cast a Gate Angel spell, praying for a visitor from Valhalla." in _letter(state, results, 1)


def test_when_two_kingdoms_cast_one_gets_the_hero_and_the_other_is_told_why_not():
    state, results, casts = _play(
        {1: Alignment.GOOD, 2: Alignment.GOOD}, [1, 2], want=lambda c: c[1].applied and c[2].applied
    )
    winner = state.last_gate_angel_kingdom
    loser = 2 if winner == 1 else 1

    assert VALHALLA_VISITOR_LEADER_ID in state.leaders and state.leaders[VALHALLA_VISITOR_LEADER_ID].kingdom_id == winner
    assert "was visited by a hero from Valhalla" in _letter(state, results, winner)
    letter = _letter(state, results, loser)
    assert ("another Kingdom had already had its prayers answered" in letter) != ("the Gods broke their promise" in letter)
    assert "But the Gods" not in _letter(state, results, winner)


def test_a_cast_of_the_wrong_alignment_is_told_as_a_failure():
    state, results, casts = _play({1: Alignment.GOOD, 3: Alignment.EVIL}, [3])
    assert casts[3].applied is False
    assert "Gate Angel" in _letter(state, results, 3) and "visited by a hero from Valhalla" not in _letter(state, results, 3)
