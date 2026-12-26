"""The whole Gate Angel spell (secret spell of the "Gate Angel" Advanced Ability, White Magic): a Kingdom whose alignment has not
been visited yet in the period may call a hero of Valhalla, one Kingdom wins when several cast, Divine and Undead Kingdoms pray as Good
and Evil ones, the visitor arrives at the end of the turn -- and the words the report uses for the caster."""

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
from ak_engine.models.valhalla import VALHALLA_ROSTER, VALHALLA_VISITOR_LEADER_ID
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.cast_decode import CastRequest
from ak_engine.turn.cast_execution import GATE_ANGEL_ELIGIBLE_ALIGNMENTS, GATE_ANGEL_VISITED_REASON, execute_cast
from ak_engine.turn.turn_processor import TurnLeader, run_turn
from secret_spells import learn_secret_spells


def _world(alignments: dict[int, Alignment], *, visited: tuple[Alignment, ...] = ()) -> GameState:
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
    learn_secret_spells(state)
    state.gate_angel_cycle_visited = set(visited)
    return state


def _cast(state: GameState, kingdom_id: int):
    return execute_cast(
        state, kingdom_id, kingdom_id, CastRequest(Spell.GATE_ANGEL, 0), rng=random.Random(5)
    )


# -- who may call a hero -------------------------------------------------------------------------------------------------------


def test_every_alignment_not_visited_yet_may_cast_it():
    state = _world({1: Alignment.GOOD, 2: Alignment.EVIL, 3: Alignment.DRUID}, visited=(Alignment.DRUID,))
    learn_secret_spells(state)
    assert _cast(state, 1).applied is True
    assert _cast(state, 2).applied is True
    refused = _cast(state, 3)
    assert refused.applied is False and refused.reason == GATE_ANGEL_VISITED_REASON


@pytest.mark.parametrize(
    ("alignment", "counts_as"), [(Alignment.DIVINE, Alignment.GOOD), (Alignment.UNDEAD, Alignment.EVIL)]
)
def test_divine_and_undead_kingdoms_pray_as_good_and_evil_ones(alignment, counts_as):
    # AK.EXE and SAY.PAS Get_VFN (ruling of the user: follow the original).
    assert _cast(_world({1: alignment}), 1).applied is True
    refused = _cast(_world({1: alignment}, visited=(counts_as,)), 1)
    assert refused.applied is False and refused.reason == GATE_ANGEL_VISITED_REASON


def test_an_alignment_is_not_drawn_twice_in_the_same_cycle_and_the_cycle_restarts_on_the_fifth_turn():
    from ak_engine.turn.cast_execution import gate_angel_due_alignment

    state = _world({1: Alignment.GOOD})
    seen = []
    for turn in range(5):  # turns 0..4 of the cycle: five different alignments, the list cleared after the draw of turn 4
        state.turn_number = turn
        seen.append(gate_angel_due_alignment(state, random.Random(turn)))
    assert set(seen) == set(GATE_ANGEL_ELIGIBLE_ALIGNMENTS)
    assert state.gate_angel_cycle_visited == set()


# -- the visit ---------------------------------------------------------------------------------------------------------------


def _plan(kingdom_id: int) -> TurnLeader:
    phase = PlanPhase(label="P0", action=ActionCode.CAST, obj=Spell.GATE_ANGEL.value, extra=[])
    plan = ActionPlan(kingdom_id, [PlanSegment(0, 0, (), {"P0": phase})])
    return TurnLeader(Leader(kingdom_id, f"King{kingdom_id}", plan), kingdom_id)


def _play(alignments, casters, *, seeds=range(1, 60), want=None, visited=()):
    for seed in seeds:
        state = _world(alignments, visited=visited)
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


def test_a_lone_caster_receives_the_hero_at_the_end_of_the_turn():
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


@pytest.mark.parametrize(
    ("alignment", "roster"), [(Alignment.DIVINE, Alignment.GOOD), (Alignment.UNDEAD, Alignment.EVIL)]
)
def test_the_hero_of_a_divine_or_undead_king_comes_from_the_good_or_evil_roster_and_marks_no_alignment(alignment, roster):
    state, results, _casts = _play({1: alignment}, [1], want=lambda c: c[1].applied)

    visitor = state.leaders[VALHALLA_VISITOR_LEADER_ID]
    assert visitor.kingdom_id == 1 and visitor.name in {hero.name for hero in VALHALLA_ROSTER[roster]}
    assert state.gate_angel_cycle_visited == set()
    assert "was visited by a hero from Valhalla" in _letter(state, results, 1)


def test_the_visit_counts_for_the_alignment_of_the_kingdom_that_received_it():
    state, _results, _casts = _play({1: Alignment.GOOD}, [1], want=lambda c: c[1].applied)
    assert state.gate_angel_cycle_visited == {Alignment.GOOD}
    assert state.gate_angel_due_alignment is None  # no alignment is drawn in a turn in which somebody obtained the angel


def test_a_cast_of_an_alignment_already_visited_is_told_as_a_failure():
    state, results, casts = _play(
        {1: Alignment.GOOD, 3: Alignment.EVIL}, [3], visited=(Alignment.EVIL,),
        want=lambda c: c[3].reason == GATE_ANGEL_VISITED_REASON,
    )
    letter = _letter(state, results, 3)
    assert "had already been visited in the current 5-turn period" in letter
    assert "visited by a hero from Valhalla" not in letter
