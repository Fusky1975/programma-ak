"""A Hero charmed away: to the end of that phase he serves the old King, from the next one only the new King's orders count
(user ruling 2026-12-26)."""

import random

import pytest

import ak_engine.turn.cast_execution as cast_execution
import ak_engine.turn.turn_processor as turn_processor
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode, Spell
from ak_engine.models.game_state import KingdomState, LeaderState
from ak_engine.models.leader import Leader
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.turn_processor import TurnLeader, run_turn
from test_dismissed_hero import BOARD_WIDTH, ORIGIN, _state

ALL_PHASES = ("P0", "P1", "P2", "P3", "P4")


@pytest.fixture(autouse=True)
def _spells_always_succeed(monkeypatch):
    monkeypatch.setattr(cast_execution, "_roll_cast_success", lambda *a, **k: (True, None))
    monkeypatch.setattr("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0)


def _two_kingdoms():
    state = _state()
    state.add_kingdom(KingdomState(2, "Other", Race.HUMAN, Alignment.EVIL, ORIGIN, treasury=10))
    state.add_leader(LeaderState(2, 2, "Borka", ORIGIN, race=Race.HUMAN, is_king=True))
    state.add_leader(LeaderState(40, 2, "Vex", ORIGIN, race=Race.HUMAN))
    return state


def _practice(leader_id, ability, labels):
    return ActionPlan(leader_id, [PlanSegment(0, 0, (), {p: PlanPhase(p, ActionCode.PRACTICE, ability.value, [0]) for p in labels})])


def _charm_turn(state, charm_phase, *, nested=True, new_labels=ALL_PHASES):
    new = _practice(40, Ability.MARCH, new_labels) if nested else None
    charm = PlanPhase(charm_phase, ActionCode.CAST, Spell.CHARM.value, [40], nested_plan=new)
    turn_leaders = [
        TurnLeader(Leader(1, "Aldric", ActionPlan(1, [PlanSegment(0, 0, (), {charm_phase: charm})])), 1),
        TurnLeader(Leader(40, "Vex", _practice(40, Ability.TACTICAL, ALL_PHASES)), 2),
    ]
    return run_turn(turn_leaders, state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _vex_orders(results):
    return [(r.phase_label, r.result.ability) for r in results if r.leader_id == 40 and r.action is ActionCode.PRACTICE]


def _letter(results, state, kingdom_id):
    lines = compose_letter_report(
        results, state, kingdom_id, random.Random(3), board_width=BOARD_WIDTH, pascal_layout=True,
        ability_names={a: a.name.title() for a in Ability},
    )
    text = " ".join(" ".join(lines).split())
    return text[text.index("LETTER REPORTS"):].split("STATE OF THE NATION")[0]


@pytest.mark.parametrize("charm_phase", ALL_PHASES)
def test_the_old_orders_count_up_to_the_charm_phase_and_the_new_ones_after(charm_phase):
    state = _two_kingdoms()
    last_old = ALL_PHASES.index(charm_phase)

    results = _charm_turn(state, charm_phase)

    assert _vex_orders(results) == [
        (label, Ability.TACTICAL if index <= last_old else Ability.MARCH) for index, label in enumerate(ALL_PHASES)
    ]
    assert state.leaders[40].kingdom_id == 1


def test_each_king_reads_only_the_part_of_the_turn_the_hero_served_him():
    state = _two_kingdoms()
    results = _charm_turn(state, "P2")

    old_king, new_king = _letter(results, state, 2), _letter(results, state, 1)

    assert "Tactical" in old_king and "March" not in old_king
    assert "March" in new_king and "Tactical" not in new_king
    # the last thing the old King hears from him, after what he did for him in that phase
    assert old_king.index("I was magically charmed by Aldric.") > old_king.rindex("Tactical")
    assert "I was magically charmed" not in new_king


def test_a_charm_without_new_orders_still_ends_the_old_ones():
    state = _two_kingdoms()

    results = _charm_turn(state, "P1", nested=False)

    assert _vex_orders(results) == [("P0", Ability.TACTICAL), ("P1", Ability.TACTICAL)]
    assert "Tactical" in _letter(results, state, 2)


@pytest.mark.parametrize("charm_phase", ("P1", "P4"))
def test_a_standing_patrol_of_the_old_king_is_dropped(charm_phase, monkeypatch):
    state = _two_kingdoms()
    state.active_patrols[40] = object()
    monkeypatch.setattr(turn_processor, "_dispatch_active_patrols", lambda *a, **k: ([], set()))

    _charm_turn(state, charm_phase)

    assert 40 not in state.active_patrols


def test_an_own_hero_charmed_again_keeps_one_order_a_phase():
    state = _two_kingdoms()
    state.leaders[40].kingdom_id = 1
    charm = PlanPhase("P1", ActionCode.CAST, Spell.CHARM.value, [40], nested_plan=_practice(40, Ability.MARCH, ALL_PHASES))
    turn_leaders = [
        TurnLeader(Leader(1, "Aldric", ActionPlan(1, [PlanSegment(0, 0, (), {"P1": charm})])), 1),
        TurnLeader(Leader(40, "Vex", _practice(40, Ability.TACTICAL, ALL_PHASES)), 1),
    ]

    results = run_turn(turn_leaders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert [label for label, _ in _vex_orders(results)] == list(ALL_PHASES)


def test_a_hero_resurrected_by_another_kingdom_drops_his_old_orders():
    state = _two_kingdoms()
    state.dead_leaders[40] = state.leaders.pop(40)
    new = _practice(40, Ability.MARCH, ALL_PHASES)
    raise_him = PlanPhase("P1", ActionCode.CAST, Spell.RESURRECTION.value, [40], nested_plan=new)
    turn_leaders = [
        TurnLeader(Leader(1, "Aldric", ActionPlan(1, [PlanSegment(0, 0, (), {"P1": raise_him})])), 1),
        TurnLeader(Leader(40, "Vex", _practice(40, Ability.TACTICAL, ALL_PHASES)), 2),
    ]

    results = run_turn(turn_leaders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert state.leaders[40].kingdom_id == 1
    assert _vex_orders(results) == [("P2", Ability.MARCH), ("P3", Ability.MARCH), ("P4", Ability.MARCH)]


def test_a_hero_charmed_with_no_orders_of_his_own_still_tells_the_old_king():
    state = _two_kingdoms()
    charm = PlanPhase("P0", ActionCode.CAST, Spell.CHARM.value, [40])
    turn_leaders = [TurnLeader(Leader(1, "Aldric", ActionPlan(1, [PlanSegment(0, 0, (), {"P0": charm})])), 1)]

    results = run_turn(turn_leaders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert "From: Vex" in _letter(results, state, 2)
    assert "I was magically charmed by Aldric." in _letter(results, state, 2)
