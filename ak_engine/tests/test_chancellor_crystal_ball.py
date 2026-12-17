"""The High Chancellor's Crystal Ball, end to end: a whole turn (``run_turn``) in which the title holder orders CA CL
(Cast Clairvoyance) with no skill at all in psychic magic -- the cast is sure to succeed, uses no Psychic Magic cast of the
turn, and the report tells what the spied-on Kingdom holds."""

from __future__ import annotations

import random

from test_turn_processor import BOARD_WIDTH, _cast_phase

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Spell
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.plan import ActionPlan, PlanSegment
from ak_engine.models.race import Race
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.office_holder import resolve_office_holder
from ak_engine.turn.turn_processor import TurnLeader, run_turn

HOME = HexCoord(3, 3)
FAR = HexCoord(8, 8)
CHANCELLOR_ID = 10
TARGET_ID = 20


def _world(*, titled: bool = True) -> GameState:
    state = GameState()
    state.board_width = BOARD_WIDTH
    state.board_height = 10
    state.add_kingdom(KingdomState(1, "Aland", Race.HUMAN, Alignment.GOOD, HOME, treasury=100))
    state.add_kingdom(KingdomState(2, "Bland", Race.HUMAN, Alignment.EVIL, FAR, treasury=100))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Home"))
    state.add_province(ProvinceState(FAR, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Far"))
    # No skill table at all would be an automatic success anyway: give the Chancellor a real table with psychic 0.
    from ak_engine.models.kingdom import SkillTable

    chancellor = LeaderState(CHANCELLOR_ID, 1, "Indra", HOME, skills=SkillTable(raw_values=[0] * 30))
    chancellor.merit_tally.discoveries_found_first = 1  # meets OFFICE_MIN_POINTS[Office.CHANCELLOR]
    state.add_leader(chancellor)
    state.add_leader(LeaderState(30, 2, "Bland King", FAR, is_king=True))
    target = LeaderState(TARGET_ID, 2, "Rival", FAR)
    target.merit_tally.land_battles_won_points = 1  # a Marshal's points: Bland holds that office
    state.add_leader(target)
    state.turn_number = 3
    if titled:
        state.titles_in_force = {Office.CHANCELLOR: CHANCELLOR_ID, Office.MARSHAL: TARGET_ID}
    return state


def _turn(state: GameState, *, phases: int = 1):
    plan_phases = {f"P{n}": _cast_phase(f"P{n}", Spell.CLAIRVOYANCE, TARGET_ID) for n in range(phases)}
    plan = ActionPlan(leader_id=CHANCELLOR_ID, segments=[PlanSegment(0, phases - 1, (), plan_phases)])
    return run_turn(
        [TurnLeader(Leader(leader_id=CHANCELLOR_ID, name="Indra", plan=plan), 1)],
        state,
        board_width=BOARD_WIDTH,
        rng=random.Random(5),
    )


def test_the_chancellor_is_the_holder_in_force_while_a_turn_runs():
    state = _world()
    state.office_titles_frozen = True
    assert resolve_office_holder(state, Office.CHANCELLOR).leader_id == CHANCELLOR_ID


def test_ca_cl_with_no_psychic_skill_always_succeeds_and_uses_no_cast_of_the_turn():
    for seed in range(1, 25):
        state = _world()
        plan = ActionPlan(
            leader_id=CHANCELLOR_ID,
            segments=[PlanSegment(0, 0, (), {"P0": _cast_phase("P0", Spell.CLAIRVOYANCE, TARGET_ID)})],
        )
        results = run_turn(
            [TurnLeader(Leader(leader_id=CHANCELLOR_ID, name="Indra", plan=plan), 1)],
            state,
            board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        cast = next(r.result for r in results if getattr(r.result, "request", None) is not None)
        assert cast.applied is True, f"seed {seed}: {cast.reason}"
        assert 1 in state.leaders[TARGET_ID].clairvoyance_watchers
        assert state.action_casts_used == {}


def test_the_report_tells_what_the_spied_kingdom_holds():
    state = _world()
    results = _turn(state)

    letter = " ".join(
        " ".join(
            compose_letter_report(
                results, state, 1, random.Random(1), ability_names=ABILITY_NAME, board_width=BOARD_WIDTH, pascal_layout=True
            )
        ).split()
    )

    assert "used the Chancellor's Crystal Ball" in letter
    assert "Bland holds the offices and titles of Imperial Grand Marshal" in letter


def test_without_the_title_a_caster_with_no_psychic_skill_does_not_get_the_sure_success():
    outcomes = set()
    for seed in range(1, 25):
        state = _world(titled=False)
        state.leaders[CHANCELLOR_ID].merit_tally.discoveries_found_first = 0
        plan = ActionPlan(
            leader_id=CHANCELLOR_ID,
            segments=[PlanSegment(0, 0, (), {"P0": _cast_phase("P0", Spell.CLAIRVOYANCE, TARGET_ID)})],
        )
        results = run_turn(
            [TurnLeader(Leader(leader_id=CHANCELLOR_ID, name="Indra", plan=plan), 1)],
            state,
            board_width=BOARD_WIDTH,
            rng=random.Random(seed),
        )
        cast = next(r.result for r in results if getattr(r.result, "request", None) is not None)
        outcomes.add(cast.applied)

    assert outcomes == {False}


def test_the_compose_editor_offers_ca_cl_and_encodes_it_like_the_engine_decodes_it():
    from ak_engine.models.enums import ActionCode
    from ak_engine.models.plan import PlanPhase
    from ak_engine.turn.cast_decode import decode_cast_phase
    from ak_engine.webapp.moves_compose import CAST_ACTION_SPELLS, parse_phase_inputs

    assert Spell.CLAIRVOYANCE in CAST_ACTION_SPELLS
    state = _world()
    form = {f"action_{CHANCELLOR_ID}_{n}": str(int(ActionCode.WAIT)) for n in range(5)}
    form[f"action_{CHANCELLOR_ID}_0"] = str(int(ActionCode.CAST))
    form[f"cast_spell_{CHANCELLOR_ID}_0"] = str(int(Spell.CLAIRVOYANCE))
    form[f"cast_character_target_{CHANCELLOR_ID}_0"] = str(TARGET_ID)

    phase = parse_phase_inputs(form, CHANCELLOR_ID, board_width=BOARD_WIDTH, state=state)[0]

    request = decode_cast_phase(PlanPhase(label="P0", action=phase.action, obj=phase.obj, extra=phase.extra))
    assert (request.spell, request.target) == (Spell.CLAIRVOYANCE, TARGET_ID)
