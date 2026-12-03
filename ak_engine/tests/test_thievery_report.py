"""Practicing Thievery as a bandit/pirate ("(PR) TH", Advanced Abilities Banditry/Piracy) "also counts as a normal Spy
action in all respects": the raid, the Spy report of the province, the watch it gives the thief's Kingdom, and the
Spy experience, all of it told in the thief's letter."""

from __future__ import annotations

import random

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import ABILITY_NAME, Ability, ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.leader import Leader
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.race import Race
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.turn.aspy_execution import SpyReport
from ak_engine.turn.plan_dispatch import run_leader_plan

WIDTH = 18
TARGET = HexCoord(3, 2)
HOME = HexCoord(2, 2)


def _skills(thief: int = 2) -> SkillTable:
    raw = [0] * 30
    raw[Ability.THIEF.value * 2] = thief
    raw[Ability.THIEF.value * 2 + 1] = 5
    raw[Ability.SPY.value * 2 + 1] = 5
    return SkillTable(raw_values=raw)


def _state(*, sea: bool = False, abilities: frozenset[AdvancedAbility] | None = None) -> GameState:
    state = GameState()
    state.board_width = WIDTH
    state.add_kingdom(KingdomState(1, "Realm1", Race.HUMAN, Alignment.EVIL, HOME))
    state.add_kingdom(KingdomState(2, "Realm2", Race.HUMAN, Alignment.GOOD, HexCoord(4, 2)))
    state.add_province(ProvinceState(HOME, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Home"))
    state.add_province(
        ProvinceState(TARGET, Terrain.SEA if sea else Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2, name="Target", tax=20)
    )
    state.add_leader(LeaderState(1, kingdom_id=1, name="King1", location=HOME))
    state.add_leader(LeaderState(2, kingdom_id=2, name="King2", location=HexCoord(4, 2)))
    thief = LeaderState(20, kingdom_id=1, name="Mortimer", location=TARGET, skills=_skills())
    thief.advanced_abilities |= (
        {AdvancedAbility.THIEF_BANDITRY, AdvancedAbility.THIEF_PIRACY} if abilities is None else set(abilities)
    )
    state.add_leader(thief)
    return state


def _practice_thievery(state: GameState, seed: int = 0):
    phases = {"P0": PlanPhase("P0", ActionCode.PRACTICE, Ability.THIEF.value, [0])}
    leader = Leader(20, "Mortimer", ActionPlan(20, [PlanSegment(0, 0, (), phases)]))
    return run_leader_plan(leader, state, 1, board_width=WIDTH, rng=random.Random(seed))


def _letter(results, state: GameState, seed: int = 0) -> str:
    lines = compose_letter_report(
        results, state, 1, random.Random(seed), board_width=WIDTH, ability_names=ABILITY_NAME, pascal_layout=True
    )
    text = "\n".join(lines)
    start = text.find("From:")
    return " ".join(text[start : text.find("Thy humble", start)].split())


def test_a_bandit_raid_gives_the_thief_the_spy_report_of_the_province():
    state = _state()

    results = _practice_thievery(state)

    practice = results[0].result
    assert practice.acted_as_bandit is True
    assert practice.gold_looted_as_bandit > 0
    assert isinstance(practice.spy_report, SpyReport)
    assert practice.spy_report.province == TARGET
    letter = _letter(results, state)
    assert "raided Target as a bandit" in letter
    assert "Approximate Taxation:" in letter
    assert "Mortimer also kept tabs on the characters in Target" in letter


def test_a_bandit_raid_lets_the_thiefs_kingdom_watch_the_province_in_that_phase():
    state = _state()

    _practice_thievery(state)

    assert state.spy_watches == [(1, TARGET, "P0")]


def test_a_pirate_raid_at_sea_is_a_spy_action_too():
    state = _state(sea=True)

    results = _practice_thievery(state)

    assert results[0].result.spy_report is not None
    assert "raided Target as a pirate" in _letter(results, state)


def test_a_raid_that_loots_nothing_still_gives_the_spy_report():
    state = _state()
    state.provinces[TARGET].tax = 0

    results = _practice_thievery(state)

    assert results[0].result.gold_looted_as_bandit == 0
    assert results[0].result.spy_report is not None


def test_practicing_thievery_without_banditry_is_no_spy_action():
    state = _state(abilities=frozenset())

    results = _practice_thievery(state)

    assert results[0].result.spy_report is None
    assert state.spy_watches == []
    assert "Approximate Taxation" not in _letter(results, state)


def test_practicing_thievery_in_ones_own_province_is_no_raid():
    state = _state()
    state.leaders[20].location = HOME

    results = _practice_thievery(state)

    assert results[0].result.acted_as_bandit is False
    assert results[0].result.spy_report is None


def test_the_spy_experience_of_a_raid_is_credited_and_told(monkeypatch):
    monkeypatch.setattr("ak_engine.turn.experience.roll_practice_aptitude_gate", lambda *args: True)
    state = _state()
    state.leaders[20].experience_credit = 190  # the Practice itself uses 100 of it; one Spy action (about 10 points) then crosses the next 100

    results = _practice_thievery(state)

    assert (20, "P0", Ability.SPY, "skill") in state.experience_notes
    letter = _letter(results, state)
    assert "skill in Spying" in letter or "prowess in Spying" in letter


def test_the_practiced_ability_itself_is_not_told_twice():
    # Practice narrates its own skill rise; only other abilities go through the experience notes.
    state = _state(abilities=frozenset())
    state.leaders[20].experience_credit = 95

    _practice_thievery(state)

    assert all(note[2] is not Ability.THIEF for note in state.experience_notes)


def test_reaching_level_five_in_thievery_is_congratulated_in_the_letter_and_at_the_end(monkeypatch):
    # SE3__T11.K5: "Congratulations!  You have reached level 5 in Thievery. ..." inside the letter, and again
    # after the report's "END MOVES REPORT" with the announcement of the new Advanced Ability.
    monkeypatch.setattr("ak_engine.turn.practice_execution.roll_practice_aptitude_gate", lambda *args, **kwargs: True)
    state = _state(abilities=frozenset())
    state.leaders[20].skills = _skills(thief=4)
    state.leaders[20].experience_credit = 200

    results = _practice_thievery(state)

    practice = results[0].result
    assert practice.skill_rose is True and practice.new_skill == 5
    assert practice.advanced_ability_granted is not None
    lines = compose_letter_report(
        results, state, 1, random.Random(0), board_width=WIDTH, ability_names=ABILITY_NAME, pascal_layout=True
    )
    text = "\n".join(lines)
    flat = " ".join(text.split())
    assert flat.count("Congratulations!") == 2  # once in the letter, once after the report
    assert "level 5 in Thievery." in flat
    assert "At levels 5 and up, the usual 15% per level increase in stealing ability is discontinued." in flat
    assert text.rstrip().endswith("END MOVES REPORT")
    assert lines.count("END MOVES REPORT") == 2


def test_a_treasury_raid_is_told_with_the_gold_it_took(monkeypatch):
    from ak_engine.report.turn_report import describe_steal
    from ak_engine.turn.challenge_execution import ChallengeExecutionResult

    result = ChallengeExecutionResult(accepted=True, steal_outcome="success", gold_raided=443)

    line = describe_steal(result, thief_name="Mortimer", victim_name="King2", rng=random.Random(0))

    assert line is not None and "443 gold" in line and "Mortimer" in line and "King2" in line


def test_dispatch_phase_notes_every_advanced_ability_a_skill_level_grants(monkeypatch):
    from ak_engine.models.advanced_ability import grant_advanced_ability
    from ak_engine.turn import plan_dispatch as plan_dispatch_module
    from ak_engine.turn.plan_dispatch import dispatch_phase

    state = _state(abilities=frozenset())

    def fake_inner(phase, state_, kingdom_id, leader_id, army_ids=None, **kwargs):
        grant_advanced_ability(state_.leaders[leader_id], AdvancedAbility.THIEF_MASTERY_I, Ability.THIEF, 5)

    monkeypatch.setattr(plan_dispatch_module, "_dispatch_phase_inner", fake_inner)

    dispatch_phase(PlanPhase("P1", ActionCode.EXPLORE, 0, [0]), state, kingdom_id=1, leader_id=20)

    assert state.ability_grant_notes == [(20, "P1", Ability.THIEF, 5, AdvancedAbility.THIEF_MASTERY_I)]


def test_a_level_reached_by_experience_is_congratulated_inline_and_at_the_end():
    state = _state(abilities=frozenset())
    state.ability_grant_notes.append((20, "P0", Ability.THIEF, 5, AdvancedAbility.THIEF_MASTERY_I))

    results = _practice_thievery(state)

    lines = compose_letter_report(
        results, state, 1, random.Random(0), board_width=WIDTH, ability_names=ABILITY_NAME, pascal_layout=True
    )
    flat = " ".join("\n".join(lines).split())
    assert flat.count("Congratulations!") == 2  # inside the letter, then after the report


def test_every_hero_reaching_the_level_is_congratulated_even_if_another_already_had_it():
    # User-confirmed: the paragraph comes each time a hero reaches a high level, and again after the report, also
    # when that skill was already reached by another hero of the Kingdom.
    state = _state(abilities=frozenset())
    state.add_leader(LeaderState(21, kingdom_id=1, name="Second", location=HOME))
    state.ability_grant_notes.append((20, "P0", Ability.THIEF, 5, AdvancedAbility.THIEF_MASTERY_I))
    state.ability_grant_notes.append((21, "P0", Ability.THIEF, 5, AdvancedAbility.THIEF_MASTERY_I))

    results = _practice_thievery(state)

    lines = compose_letter_report(
        results, state, 1, random.Random(0), board_width=WIDTH, ability_names=ABILITY_NAME, pascal_layout=True
    )
    assert lines.count("END MOVES REPORT") == 3  # the report's own, then one per hero


def test_the_province_owner_is_told_how_much_a_bandit_looted():
    from ak_engine.report.turn_report import record_theft_victim_notices

    state = _state()
    results = _practice_thievery(state)
    looted = results[0].result.gold_looted_as_bandit
    assert looted > 0

    record_theft_victim_notices(state, results, random.Random(0))

    notices = state.theft_victim_notices_by_kingdom[2]
    assert len(notices) == 1
    assert f"{looted} gold" in notices[0] and "Mortimer (#20)" in notices[0] and "Target" in notices[0]
    assert 1 not in state.theft_victim_notices_by_kingdom  # the thief's own Kingdom reads nothing of the kind


def test_a_pirate_raid_is_told_to_the_owner_of_the_sea_province():
    from ak_engine.report.turn_report import record_theft_victim_notices

    state = _state(sea=True)
    results = _practice_thievery(state)

    record_theft_victim_notices(state, results, random.Random(0))

    assert "pirate captain" in state.theft_victim_notices_by_kingdom[2][0]


def test_the_robbed_king_is_told_how_much_a_treasury_raid_took():
    from ak_engine.report.turn_report import record_theft_victim_notices
    from ak_engine.turn.challenge_execution import ChallengeExecutionResult
    from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
    from ak_engine.turn.plan_dispatch import PhaseDispatchResult

    state = _state()
    result = ChallengeExecutionResult(
        accepted=True,
        steal_outcome="success",
        gold_raided=443,
        request=ChallengeRequest(target_character_id=2, unconfirmed_extra0=0),
    )
    results = [PhaseDispatchResult(20, 0, "P0", ActionCode.CHALLENGE, result, None)]

    record_theft_victim_notices(state, results, random.Random(0))

    assert state.theft_victim_notices_by_kingdom[2] == [
        "Mortimer (#20), a thief in the service of Realm1 (#1), slipped into the royal treasury and stole 443 gold."
    ]


def test_the_victims_action_report_carries_the_notice():
    from ak_engine.report.turn_report import record_theft_victim_notices

    state = _state()
    results = _practice_thievery(state)
    record_theft_victim_notices(state, results, random.Random(0))

    lines = compose_letter_report(
        results, state, 2, random.Random(0), board_width=WIDTH, ability_names=ABILITY_NAME, pascal_layout=True
    )

    assert "bandit chief in the service of" in " ".join("\n".join(lines).split())
