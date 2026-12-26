"""A Hero who goes back to being independent loses the orders of the later phases, stays where he was dismissed, and at
the end of the turn may move on like every independent Hero (user ruling 2026-12-23)."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.leader import Leader
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.models.sex import Sex
from ak_engine.models.treasure import Treasure
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.report.turn_report import (
    _to_first_person,
    compose_letter_report,
    describe_turn_results,
    record_low_severity_world_events,
)
from ak_engine.turn.hire_fire_decode import FireRequest
from ak_engine.turn.plan_dispatch import FireExecutionResult, PhaseDispatchResult
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import BOARD_WIDTH, ORIGIN, _lmove_phase, _skills_with

FAR = HexCoord(5, 1)


def _state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(1, "Testia", Race.HUMAN, Alignment.NEUTRAL, ORIGIN, treasury=100))
    for x in range(BOARD_WIDTH):
        for y in range(3):
            state.add_province(ProvinceState(HexCoord(x, y), Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "Aldric", ORIGIN, is_king=True))
    state.add_leader(LeaderState(32, 1, "Borin", ORIGIN, race=Race.HUMAN))
    return state


def _turn_leader(leader_id: int, name: str, *phases: PlanPhase) -> TurnLeader:
    plan = ActionPlan(leader_id, [PlanSegment(0, 1, (), {phase.label: phase for phase in phases})])
    return TurnLeader(Leader(leader_id, name, plan), 1)


def _fire(label: str) -> PlanPhase:
    return PlanPhase(label, ActionCode.FIRE, 32, [0])


def _run(state, king_phase, *hero_phases, wander=0.0):
    orders = [_turn_leader(1, "Aldric", king_phase), _turn_leader(32, "Borin", *hero_phases)]
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", wander):
        return run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))


def _carried_out(results, label_from: str):
    return [(r.phase_label, r.action) for r in results if r.leader_id == 32 and r.phase_label >= label_from]


def test_the_orders_of_the_later_phases_are_cancelled_and_he_stays_where_he_is():
    state = _state()

    results = _run(state, _fire("P0"), _lmove_phase("P1", HexCoord(2, 1)), PlanPhase("P2", ActionCode.EXPLORE, 0, [0]))

    assert state.leaders[32].kingdom_id is None
    assert _carried_out(results, "P1") == []
    assert state.leaders[32].location == ORIGIN


def test_a_patrol_ends_with_the_job():
    state = _state()

    _run(state, _fire("P1"), PlanPhase("P0", ActionCode.PURSUE, 32, [0]))

    assert 32 not in state.active_patrols


def test_at_the_end_of_the_turn_he_may_move_on_like_any_independent_hero():
    state = _state()

    _run(state, _fire("P0"), wander=1.0)

    assert state.leaders[32].location != ORIGIN


def _ranked(state: GameState, leader_id: int, march: int) -> None:
    state.leaders[leader_id].skills = _skills_with(Ability.MARCH, march, march)  # Initiative 3 * March


@pytest.mark.parametrize("king, hero, carried_out", ((4, 1, False), (1, 4, True)))
def test_dismissed_by_the_king_he_loses_the_order_of_the_phase_only_if_the_king_acts_first(king, hero, carried_out):
    state = _state()
    _ranked(state, 1, king)
    _ranked(state, 32, hero)

    _run(state, _fire("P3"), _lmove_phase("P3", HexCoord(2, 1)))

    assert state.leaders[32].kingdom_id is None
    assert state.leaders[32].location == (HexCoord(2, 1) if carried_out else ORIGIN)


@pytest.mark.parametrize("king, hero, steps", ((4, 1, 1), (1, 4, 2)))
def test_the_step_of_a_march_is_an_order_of_the_phase_too(king, hero, steps):
    state = _state()
    _ranked(state, 1, king)
    _ranked(state, 32, hero)

    _run(state, _fire("P1"), _lmove_phase("P0", FAR))

    assert state.leaders[32].location == HexCoord(ORIGIN.x + steps, ORIGIN.y)


def test_a_hero_who_dismisses_himself_loses_only_the_later_orders():
    state = _state()
    orders = [
        _turn_leader(32, "Borin", _fire("P1"), _lmove_phase("P0", HexCoord(2, 1)), _lmove_phase("P2", HexCoord(3, 1)))
    ]

    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert _carried_out(results, "P0") == [("P0", ActionCode.LMOVE), ("P1", ActionCode.FIRE)]
    assert state.leaders[32].location == HexCoord(2, 1)


@pytest.mark.parametrize(
    "order",
    (PlanPhase("P1", ActionCode.PURSUE, 32, [0]), PlanPhase("P1", ActionCode.DEFEND, 12, [0])),
    ids=("patrol", "defend"),
)
def test_a_patrol_or_a_defend_of_that_phase_is_not_set_up_when_the_king_acts_first(order):
    state = _state()
    _ranked(state, 1, 4)

    results = _run(state, _fire("P1"), order)

    assert _carried_out(results, "P0") == []
    assert 32 not in state.active_patrols


def test_his_companion_of_a_joint_practice_practices_alone():
    state = _state()
    _ranked(state, 1, 4)
    state.add_leader(LeaderState(40, 1, "Cedric", ORIGIN))
    practice = PlanPhase("P1", ActionCode.PRACTICE, Ability.TACTICAL.value, [0])
    orders = [_turn_leader(1, "Aldric", _fire("P1")), _turn_leader(32, "Borin", practice), _turn_leader(40, "Cedric", practice)]

    results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert [r.leader_id for r in results if r.action is ActionCode.PRACTICE] == [40]


# -- What the reports tell of a dismissal (audit of the Fire order) ----------------------------------------------------


def _report(results, state, kingdom_id: int) -> str:
    lines = compose_letter_report(results, state, kingdom_id, random.Random(3), board_width=BOARD_WIDTH, pascal_layout=True)
    return " ".join(" ".join(lines).split())


def _with_neighbour(state: GameState) -> None:
    state.add_kingdom(KingdomState(2, "Otheria", Race.HUMAN, Alignment.NEUTRAL, FAR, treasury=100))
    state.add_leader(LeaderState(40, 2, "Vex", FAR, is_king=True))


@pytest.mark.parametrize("self_fire", (False, True))
def test_the_letter_of_a_dismissed_hero_still_reaches_the_king_he_served(self_fire):
    state = _state()
    _with_neighbour(state)
    explore = PlanPhase("P0", ActionCode.EXPLORE, 0, [0])
    if self_fire:
        orders = [_turn_leader(32, "Borin", explore, _fire("P1"))]
    else:
        orders = [_turn_leader(1, "Aldric", _fire("P1")), _turn_leader(32, "Borin", explore)]
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(1))

    assert [r.served_kingdom_id for r in results if r.leader_id == 32] == [1] * (2 if self_fire else 1)
    report = _report(results, state, 1)
    assert "From: " in report and "Borin" in report.split("From: ", 1)[1]
    assert "explor" in report
    assert "explor" not in _report(results, state, 2)


@pytest.mark.parametrize("seed", range(10))
def test_a_hero_who_dismisses_himself_writes_it_in_his_own_words(seed):
    """Real reports (SE3__T6.K8): "I informed me that I was no longer an useful asset to the King, and relieved me of my
    duties." """

    state = _state()
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn([_turn_leader(32, "Borin", _fire("P0"))], state, board_width=BOARD_WIDTH, rng=random.Random(1))
    (line,) = describe_turn_results(results, state, random.Random(seed))

    mine = _to_first_person(line, "Borin")

    assert "Borin" not in mine and mine.startswith("I ")
    assert "that me" not in mine and "his " not in mine
    if "useful" in mine:
        assert "to the King" in mine


def test_a_dismissed_hero_hired_by_another_king_does_not_take_his_old_actions_with_him():
    state = _state()
    _with_neighbour(state)
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn(
            [_turn_leader(1, "Aldric", _fire("P1")), _turn_leader(32, "Borin", PlanPhase("P0", ActionCode.EXPLORE, 0, [0]))],
            state, board_width=BOARD_WIDTH, rng=random.Random(1),
        )
    state.leaders[32].kingdom_id = 2

    assert "exploration level" in _report(results, state, 1)
    assert "exploration level" not in _report(results, state, 2)


@pytest.mark.parametrize("hero_id", (32, 1))
def test_the_dismissal_is_news_of_the_kingdom_he_served(hero_id):
    """SAY.PAS ``_LFire`` (S_Adv): "Fingol relieved Fingol of his duties and released Fingol into private life." stands
    under the employer's heading in other Kingdoms' GENERAL INTELLIGENCE REPORTs (SE3__T8.K1)."""

    state = _state()
    results = _run(state, _fire("P0")) if hero_id == 1 else None
    if results is None:
        with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
            results = run_turn([_turn_leader(32, "Borin", _fire("P0"))], state, board_width=BOARD_WIDTH, rng=random.Random(1))

    record_low_severity_world_events(state, results, random.Random(2))

    (event,) = [e for e in state.world_events if "Borin" in " ".join(e.lines)]
    assert event.section_kingdom_ids == (1,)
    assert "Borin's" not in " ".join(event.lines)


@pytest.mark.parametrize("sex, possessive", ((Sex.MALE, "his"), (Sex.FEMALE, "her"), (Sex.NON_BINARY, "their")))
def test_the_sentence_uses_a_pronoun_for_what_is_the_heros_own(sex, possessive):
    state = _state()
    state.leaders[32].sex = sex
    results = _run(state, _fire("P0"))

    for seed in range(12):
        (line,) = describe_turn_results(results, state, random.Random(seed))
        assert "Borin's" not in line
        assert possessive in line.split() or "private life" in line or "elsewhere" in line


def test_the_grandfather_of_assassins_reads_of_the_assassination_not_of_a_refused_fire():
    state = _state()
    _with_neighbour(state)
    result = FireExecutionResult(FireRequest(40), fired=False, reason="not this Kingdom's Hero", guild_assassination_queued=True)

    lines = describe_turn_results(
        [PhaseDispatchResult(32, 0, "P0", ActionCode.FIRE, result, None)], state, random.Random(1)
    )

    assert lines == ["Borin ordered the assassination of Vex."]


def test_a_dismissed_valhalla_visitor_goes_back_at_once_and_leaves_his_captures_to_the_king():
    state = _state()
    state.turn_number = 3
    state.add_leader(
        LeaderState(VALHALLA_VISITOR_LEADER_ID, 1, "Guest", ORIGIN, valhalla_active_turn=3, valhalla_allowed_phase_count=2)
    )
    captured = state.add_item(Treasure.ABILITY_TACTICAL, VALHALLA_VISITOR_LEADER_ID)

    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        run_turn(
            [_turn_leader(1, "Aldric", PlanPhase("P0", ActionCode.FIRE, VALHALLA_VISITOR_LEADER_ID, [0]))],
            state, board_width=BOARD_WIDTH, rng=random.Random(2),
        )

    assert state.valhalla_departed.name == "Guest" and state.valhalla_departed.kingdom_id == 1
    assert state.items[captured.item_id].owner_leader_id == 1


@pytest.mark.parametrize("gold, words", [(0, "would not sell her services for less than"), (50, "")])
def test_a_hire_offer_is_news_for_the_other_kingdoms(gold, words):
    state = _state()
    state.add_leader(LeaderState(60, None, "Brunhilda", ORIGIN, race=Race.HUMAN, sex=Sex.FEMALE))
    hire = PlanPhase("P1", ActionCode.HIRE, 60, [gold])

    results = _run(state, hire)
    record_low_severity_world_events(state, results, random.Random(2))

    news = [e for e in state.world_events if "Brunhilda (#60)" in " ".join(e.lines)]
    assert [e.section_kingdom_ids for e in news] == [(1,)]
    text = " ".join(news[0].lines)
    assert "Aldric (#1)" in text and words in text and "Brunhilda's" not in text


def test_a_hero_dismissed_and_hired_by_another_king_in_the_next_phase():
    state = _state()
    state.add_kingdom(KingdomState(2, "Other", Race.HUMAN, Alignment.NEUTRAL, ORIGIN, treasury=100))
    state.add_leader(LeaderState(2, 2, "Borka", ORIGIN, race=Race.HUMAN, is_king=True))
    state.add_kingdom(KingdomState(3, "Third", Race.HUMAN, Alignment.NEUTRAL, ORIGIN, treasury=100))
    state.add_leader(LeaderState(3, 3, "Cedric", ORIGIN, race=Race.HUMAN, is_king=True))

    def practice(ability):
        return ActionPlan(32, [PlanSegment(0, 0, (), {f"P{i}": PlanPhase(f"P{i}", ActionCode.PRACTICE, ability.value, [0]) for i in range(5)})])

    gift = PlanPhase("P0", ActionCode.TRADE, 5, [0, 32])
    hire = PlanPhase("P2", ActionCode.HIRE, 32, [20], nested_plan=practice(Ability.MARCH))
    orders = [
        _turn_leader(1, "Aldric", _fire("P1")),
        TurnLeader(Leader(2, "Borka", ActionPlan(2, [PlanSegment(0, 1, (), {"P2": hire})])), 2),
        TurnLeader(Leader(3, "Cedric", ActionPlan(3, [PlanSegment(0, 1, (), {"P0": gift})])), 3),
        TurnLeader(Leader(32, "Borin", practice(Ability.TACTICAL)), 1),
    ]
    with patch("ak_engine.turn.wandering_units.HERO_WANDER_ACCESS_CHANCE", 0.0):
        results = run_turn(orders, state, board_width=BOARD_WIDTH, rng=random.Random(5))

    practised = [(r.phase_label, r.result.ability) for r in results if r.leader_id == 32 and r.action is ActionCode.PRACTICE]
    assert practised == [("P0", Ability.TACTICAL), ("P3", Ability.MARCH), ("P4", Ability.MARCH)]
    assert state.leaders[32].kingdom_id == 2

    def letters(kingdom_id):
        lines = compose_letter_report(
            results, state, kingdom_id, random.Random(3), board_width=BOARD_WIDTH, pascal_layout=True,
            ability_names={a: a.name.title() for a in Ability},
        )
        text = " ".join(" ".join(lines).split())
        return text[text.index("LETTER REPORTS"):].split("STATE OF THE NATION")[0]

    assert "Tactical" in letters(1) and "Cedric" in letters(1) and "March" not in letters(1)
    assert "March" in letters(2) and "Cedric" not in letters(2) and "Tactical" not in letters(2)
    record_low_severity_world_events(state, results, random.Random(2))
    news = {e.section_kingdom_ids: " ".join(e.lines) for e in state.world_events}
    assert "Borin (#32)" in news[(1,)] and "Borin" in news[(2,)]
