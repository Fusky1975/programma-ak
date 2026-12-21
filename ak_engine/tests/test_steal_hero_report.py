"""Steal against a Hero of another Kingdom (Challenge / Pursue): what is taken, and what the report tells."""

from __future__ import annotations

import random
import re

import pytest

import ak_engine.turn.challenge_execution as ce
from ak_engine.models.enums import ActionCode, Maneuver, Spell
from ak_engine.models.game_state import LeaderState
from ak_engine.report.turn_report import compose_letter_report
from ak_engine.orchestrator import ABILITY_NAME
from ak_engine.turn.search_decode import SearchTactic
from ak_engine.turn.turn_processor import TurnLeader, run_turn

from test_turn_processor import BOARD_WIDTH, ORIGIN, _base_state, _leader_with_phase
from ak_engine.models.enums import Ability
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.plan import PlanPhase
from ak_engine.models.treasure import Treasure


def _skills(**kw):
    raw = [0] * 31
    for ab, (s, a) in kw.items():
        raw[Ability[ab].value * 2] = s
        raw[Ability[ab].value * 2 + 1] = a
    return SkillTable(raw_values=raw)


def _scenario(action, *, treasury=(100, 100), victim_is_king=False, same_kingdom=False):
    state = _base_state()
    state.add_leader(
        LeaderState(10, kingdom_id=1, name="Thorin", location=ORIGIN, skills=_skills(THIEF=(3, 5), ILLUSION=(4, 5), MELEE=(2, 5)))
    )
    state.add_leader(
        LeaderState(
            20, kingdom_id=1 if same_kingdom else 2, name="Mirela", location=ORIGIN,
            skills=_skills(MELEE=(3, 5), WHITE=(3, 5)), is_king=victim_is_king,
        )
    )
    state.leaders[20].special_encounter_plan = (
        SearchTactic(Maneuver.CAST, Spell.SPIRITWRACK.value),
        SearchTactic(Maneuver.CAST, Spell.HOLY_SYMBOL.value),
        SearchTactic(Maneuver.MELEE),
        SearchTactic(Maneuver.FLEE),
    )
    state.add_item(Treasure.WAND_FIREBALL, 20)
    state.kingdoms[1].treasury, state.kingdoms[2].treasury = treasury
    extra = [0, Maneuver.CAST.value, Spell.INVISIBILITY.value, Maneuver.STEAL.value, Maneuver.FLEE.value, -1]
    phase = PlanPhase(label="P0", action=action, obj=20, extra=extra)
    return state, _leader_with_phase(10, "Thorin", "P0", phase)


def _letter(result, state, kingdom_id):
    text = "\n".join(
        compose_letter_report(result, state, kingdom_id, random.Random(1), ability_names=ABILITY_NAME,
                              board_width=BOARD_WIDTH, pascal_layout=True)
    )
    return " ".join(text[text.find("LETTER REPORTS"):text.find("STATE OF THE NATION")].split())


def _runs(action, seeds=range(1, 40)):
    for seed in seeds:
        state, leader = _scenario(action)
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        yield seed, state, result


def test_pay_theft_takes_up_to_the_pay_from_the_victim_kingdom(monkeypatch) -> None:
    monkeypatch.setattr(ce, "leader_pay", lambda state, leader, king: 30)
    state, _ = _scenario(ActionCode.CHALLENGE)
    thief, victim = state.leaders[10], state.leaders[20]
    seen = set()
    for seed in range(60):
        state, _ = _scenario(ActionCode.CHALLENGE)
        taken = ce._apply_pay_theft(state, state.leaders[10], state.leaders[20], random.Random(seed))
        assert 1 <= taken <= 30
        assert state.kingdoms[2].treasury == 100 - taken
        assert state.kingdoms[1].treasury == 100 + taken
        seen.add(taken)
    assert len(seen) > 5


def test_pay_theft_is_capped_by_the_victim_treasury(monkeypatch) -> None:
    monkeypatch.setattr(ce, "leader_pay", lambda state, leader, king: 30)
    for seed in range(30):
        state, _ = _scenario(ActionCode.CHALLENGE, treasury=(0, 4))
        taken = ce._apply_pay_theft(state, state.leaders[10], state.leaders[20], random.Random(seed))
        assert taken <= 4
        assert state.kingdoms[2].treasury == 4 - taken


@pytest.mark.parametrize("kwargs", [{"victim_is_king": True}, {"same_kingdom": True}, {"treasury": (100, 0)}, {"treasury": (100, -5)}])
def test_pay_theft_takes_nothing_in_the_excluded_cases(monkeypatch, kwargs) -> None:
    monkeypatch.setattr(ce, "leader_pay", lambda state, leader, king: 30)
    state, _ = _scenario(ActionCode.CHALLENGE, **kwargs)
    before = (state.kingdoms[1].treasury, state.kingdoms[2].treasury)
    assert ce._apply_pay_theft(state, state.leaders[10], state.leaders[20], random.Random(1)) == 0
    assert (state.kingdoms[1].treasury, state.kingdoms[2].treasury) == before


def test_pay_theft_takes_nothing_from_a_free_hero_or_for_a_free_thief() -> None:
    state, _ = _scenario(ActionCode.CHALLENGE)
    state.leaders[20].kingdom_id = None
    assert ce._apply_pay_theft(state, state.leaders[10], state.leaders[20], random.Random(1)) == 0
    state, _ = _scenario(ActionCode.CHALLENGE)
    state.leaders[10].kingdom_id = None
    assert ce._apply_pay_theft(state, state.leaders[10], state.leaders[20], random.Random(1)) == 0


@pytest.mark.parametrize("action", [ActionCode.CHALLENGE, ActionCode.PURSUE])
def test_theft_is_told_after_the_thief_cast_invisibility(action) -> None:
    told = 0
    for seed, state, result in _runs(action):
        if not any(i.owner_leader_id == 10 for i in state.items.values()):
            continue
        text = _letter(result, state, 1)
        invisibility = text.find("Invisibility")
        theft = text.find("lifted the treasure")
        if invisibility >= 0 and theft >= 0:
            told += 1
            assert invisibility < theft
    assert told


@pytest.mark.parametrize("action", [ActionCode.CHALLENGE, ActionCode.PURSUE])
def test_every_steal_outcome_is_narrated_to_the_thief(action) -> None:
    """Success with a loot, caught, failed: none is mute (the same plan, many dice)."""

    for seed, state, result in _runs(action):
        text = _letter(result, state, 1)
        assert "Mirela" in text, (seed, text)
        stolen = any(i.owner_leader_id == 10 for i in state.items.values())
        if stolen:
            assert re.search(r"Wand of Fire|treasure fondly|lifted", text), (seed, text)


def test_the_thief_flight_after_the_steal_is_narrated() -> None:
    fled = failed = 0
    for seed, state, result in _runs(ActionCode.CHALLENGE, range(1, 80)):
        text = _letter(result, state, 1)
        if "fled from the combat" in text:
            fled += 1
        if "slipped" in text or "could not flee" in text.lower():
            failed += 1
    assert fled > 0


@pytest.mark.parametrize("leads_army", [False, True])
def test_steal_chance_is_halved_when_the_victim_leads_an_army(monkeypatch, leads_army) -> None:
    """Rulebook: "Se il ladro prende di mira un personaggio che è alla guida di un esercito le sue probabilità di riuscita sono
    dimezzate."""

    from ak_engine.models.army_type import ArmyType
    from ak_engine.models.game_state import ArmyState
    from ak_engine.turn.combat import Quality
    from ak_engine.turn.encounter import steal_success_chance

    state, _ = _scenario(ActionCode.CHALLENGE)
    if leads_army:
        state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, ORIGIN, commanded_by=20))
    seen = {}

    def spy(level, rng, **kw):
        seen.update(kw)
        return False

    monkeypatch.setattr(ce, "resolve_steal_attempt", spy)
    caster = type("C", (), {"is_invisible": False})()
    ce._resolve_steal_tactic(state.leaders[10], caster, state.leaders[20], state, random.Random(1))
    assert seen["target_leads_army_or_is_king"] is leads_army
    full = steal_success_chance(3)
    halved = steal_success_chance(3, target_leads_army_or_is_king=True)
    assert halved <= full / 2 + 0.01


# -- Steal against a King or a Hero who leads an army ([3.12], [5.5]) -------------------------------------------------


def _plan_scenario(action, tactics, *, victim_is_king=False, victim_army=False):
    state, _ = _scenario(action, victim_is_king=victim_is_king)
    if victim_army:
        from ak_engine.models.army_type import ArmyType
        from ak_engine.models.game_state import ArmyState
        from ak_engine.turn.combat import Quality

        state.add_army(ArmyState(201, 2, ArmyType.GARRISON, Quality.GREEN, ORIGIN, commanded_by=20))
    phase = PlanPhase(label="P0", action=action, obj=20, extra=[0, *tactics, -1])
    return state, _leader_with_phase(10, "Thorin", "P0", phase)


_THIEF_PLAN = [Maneuver.CAST.value, Spell.INVISIBILITY.value, Maneuver.STEAL.value, Maneuver.FLEE.value]
_STEAL_ONLY = [Maneuver.STEAL.value, Maneuver.FLEE.value]
_ATTACK_PLAN = [Maneuver.MELEE.value, Maneuver.STEAL.value]


@pytest.mark.parametrize("tactics", [_THIEF_PLAN, _STEAL_ONLY])
@pytest.mark.parametrize("target", ["king", "army"])
def test_a_thief_plan_meets_a_king_or_an_army_leader_and_the_theft_is_told(tactics, target) -> None:
    """Encounter used to fail every time against a King or a Hero who leads an army; a plan without an attack now meets them
    (CA-IN, ST, FL is the rulebook's thief plan) and the report tells the theft, the loot or the execution."""

    outcomes = set()
    for seed in range(1, 30):
        state, leader = _plan_scenario(ActionCode.CHALLENGE, tactics, victim_is_king=target == "king", victim_army=target == "army")
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        text = _letter(result, state, 1)
        assert "would not meet" not in text, (seed, text)
        assert "Mirela" in text
        if "put to death" in text:
            outcomes.add("executed")
            assert 10 not in state.leaders
            assert "mortally" not in text and "fatally" not in text
        elif any(i.owner_leader_id == 10 for i in state.items.values()) or (target == "king" and " gold" in text):
            outcomes.add("stolen")  # a King is robbed of gold (any thief), a Hero of items
        else:
            outcomes.add("other")
    assert {"executed", "stolen"} <= outcomes


@pytest.mark.parametrize("target", ["king", "army"])
def test_an_encounter_with_a_combat_tactic_against_a_king_or_army_leader_is_refused_and_told(target) -> None:
    state, leader = _plan_scenario(ActionCode.CHALLENGE, _ATTACK_PLAN, victim_is_king=target == "king", victim_army=target == "army")
    result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(1))
    expected = "Mirela would not meet me." if target == "king" else "I could not encounter Mirela because Mirela led an army and I didn't."
    assert expected in _letter(result, state, 1)
    assert 10 in state.leaders and any(i.owner_leader_id == 20 for i in state.items.values())


def test_the_invisibility_spell_in_the_thief_plan_is_told_in_the_first_person() -> None:
    for seed in range(1, 15):
        state, leader = _plan_scenario(ActionCode.CHALLENGE, _THIEF_PLAN, victim_army=True)
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        text = _letter(result, state, 1)
        assert "I gestured with his" not in text and "Weaving his" not in text, text


def test_pursue_with_a_thief_plan_meets_a_king() -> None:
    accepted = 0
    for seed in range(1, 15):
        state, leader = _plan_scenario(ActionCode.PURSUE, _THIEF_PLAN, victim_is_king=True)
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        if "would not meet" not in _letter(result, state, 1):
            accepted += 1
    assert accepted == 14


def test_an_executed_thief_items_go_to_who_had_him_executed_and_the_weapon_is_told_as_my() -> None:
    from ak_engine.models.treasure import Treasure

    for target in ("army", "king"):
        executed = 0
        for seed in range(1, 40):
            state, leader = _plan_scenario(
                ActionCode.CHALLENGE, _STEAL_ONLY, victim_is_king=target == "king", victim_army=target == "army"
            )
            item = state.add_item(Treasure.WEAPON_1, 10)
            result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
            text = _letter(result, state, 1)
            assert "drew out his" not in text
            if 10 not in state.leaders and "put to death" in text:
                executed += 1
                assert state.items[item.item_id].owner_leader_id == 20, seed
        assert executed


# -- a King as the thief ([5.5]) -----------------------------------------------------------------------------------------


def _king_thief_run(seed, *, victim="king", treasury=(100, 100), landless=False, raid=False):
    from ak_engine.models.advanced_ability import AdvancedAbility

    state, leader = _plan_scenario(
        ActionCode.CHALLENGE, _STEAL_ONLY, victim_is_king=victim == "king", victim_army=victim == "army"
    )
    state.leaders[10].is_king = True
    state.kingdoms[1].treasury, state.kingdoms[2].treasury = treasury
    if landless:
        for province in state.provinces.values():
            if province.owner_kingdom_id == 1:
                province.owner_kingdom_id = None
    if raid:
        state.leaders[10].advanced_abilities = {AdvancedAbility.THIEF_TREASURY_RAIDS}
    result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
    return state, result


def _action_report(result, state, kingdom_id):
    """What a King's own report tells of his turn (a King writes no letter: his heroes' and his own deeds are in the ACTION REPORT)."""

    text = "\n".join(
        compose_letter_report(result, state, kingdom_id, random.Random(1), ability_names=ABILITY_NAME,
                              board_width=BOARD_WIDTH, pascal_layout=True)
    )
    return " ".join(text[text.find("ACTION REPORT"):text.find("STATE OF THE NATION")].split())


def _king_is_dead(state) -> bool:
    # a King killed is replaced at once by his Royal Heir (same order number)
    return 10 not in state.leaders or state.leaders[10].is_royal_heir or 10 in state.pending_king_successions


def _king_outcomes(**kwargs):
    for seed in range(1, 60):
        state, result = _king_thief_run(seed, **kwargs)
        yield seed, state, result


@pytest.mark.parametrize("victim", ["king", "army"])
def test_a_king_thief_caught_by_a_king_or_an_army_leader_pays_half_his_treasury_as_ransom(victim) -> None:
    found = 0
    for seed, state, result in _king_outcomes(victim=victim):
        text = _action_report(result, state, 1)
        if "to pay" in text and "ransom" in text:
            found += 1
            assert "put to death" not in text
            # User ruling 2026-12-21: a King caught is never fought: he pays and is let go, the rest of his plan is not played.
            assert not _king_is_dead(state)
            assert "tried to flee" not in text and "melee" not in text.lower() and "damage points" not in text
            # half of 100 went to the other Kingdom (a gold or two of upkeep aside)
            assert state.kingdoms[1].treasury <= 52 and state.kingdoms[2].treasury >= 147, seed
            assert "ransom" in _action_report(result, state, 2)
    assert found


def test_a_king_thief_without_gold_is_executed() -> None:
    executed = 0
    for seed, state, result in _king_outcomes(treasury=(0, 100)):
        text = _action_report(result, state, 1)
        assert "ransom" not in text, text
        if "put to death" in text:
            executed += 1
            assert _king_is_dead(state)
    assert executed


def test_a_landless_king_thief_is_executed_even_with_gold() -> None:
    executed = 0
    for seed, state, result in _king_outcomes(landless=True):
        text = _action_report(result, state, 1)
        assert "ransom" not in text, text
        if "put to death" in text:
            executed += 1
            assert _king_is_dead(state)
            assert state.kingdoms[1].treasury >= 98  # nothing was paid
    assert executed
    # the same King with a province is ransomed (not executed) when caught
    assert any("ransom" in _action_report(r, s, 1) and "put to death" not in _action_report(r, s, 1) for _, s, r in _king_outcomes())


def test_treasury_raid_takes_between_an_eighth_and_half_of_the_victim_treasury() -> None:
    taken = []
    for seed, state, result in _king_outcomes(treasury=(100, 1000), raid=True):
        if " gold from " in _action_report(result, state, 1) or "gold while" in _action_report(result, state, 1):
            taken.append(1000 - state.kingdoms[2].treasury)
    assert taken
    assert all(124 <= amount <= 502 for amount in taken), taken


def test_any_thief_takes_gold_from_a_foreign_king_not_only_one_with_treasury_raids() -> None:
    """[5.5] point 2: "Se la vittima è un Re, c'è la possibilità di sottrargli una certa quantità di oro" -- no advanced ability
    needed; the amount is the Treasury Raid formula (an eighth to half of the treasury)."""

    taken = []
    for seed in range(1, 60):
        state, leader = _plan_scenario(ActionCode.CHALLENGE, _STEAL_ONLY, victim_is_king=True)
        state.kingdoms[1].treasury, state.kingdoms[2].treasury = 100, 1000
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        gained = state.kingdoms[1].treasury - 100
        if gained > 20:
            taken.append(gained)
            assert " gold" in _letter(result, state, 1)
            assert 1000 - state.kingdoms[2].treasury >= gained
    assert taken
    assert all(124 <= amount <= 502 for amount in taken), taken


def test_a_king_robbed_loses_gold_and_his_magic_items() -> None:
    both = 0
    for seed in range(1, 80):
        state, leader = _plan_scenario(ActionCode.CHALLENGE, _STEAL_ONLY, victim_is_king=True)
        state.kingdoms[1].treasury, state.kingdoms[2].treasury = 100, 1000
        result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
        text = _letter(result, state, 1)
        if state.kingdoms[1].treasury - 100 > 20 and any(i.treasure is Treasure.WAND_FIREBALL and i.owner_leader_id == 10 for i in state.items.values()):
            both += 1
            assert " gold" in text and "Wand of Fire" in text
    assert both


# -- nothing about a Steal is mute ------------------------------------------------------------------------------------------

_STEAL_OUTCOME_WORDS = {
    "success": r"gold|treasure|lifted|robbed|appropriat|laying|greedy|found nothing|could not find|fruitless|any treasure|searching|stole|haul|hoard",
    "evaded": r"encased|cheap|fake|imitation|open the lock|any treasure|inaccessible|steel|glass|could not find a way|could not pick|could not open",
    "combat": r"detected|noticed|spotted|perceived|was seen|engaged at|saw|sneak",
    "ransom": r"ransom",
    "executed": r"put to death",
}


@pytest.mark.parametrize("action", [ActionCode.CHALLENGE, ActionCode.PURSUE])
def test_every_steal_outcome_is_told_to_the_thief_and_to_the_victim(action) -> None:
    """Hero or King thief, against a Hero, an army leader or a King, with each plan: whatever the Steal came to (loot, gold,
    nothing, a fake, caught, ransom, execution) both Kingdoms' reports tell it."""

    seen = set()
    for plan in (_STEAL_ONLY, _THIEF_PLAN):
        for thief_king in (False, True):
            for victim in ("hero", "army", "king"):
                for seed in range(1, 26):
                    state, leader = _plan_scenario(action, plan, victim_is_king=victim == "king", victim_army=victim == "army")
                    state.leaders[10].is_king = thief_king
                    state.kingdoms[1].treasury, state.kingdoms[2].treasury = 100, 300
                    results = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
                    outcomes = [getattr(r.result, "steal_outcome", None) for r in results if r.leader_id == 10]
                    outcome = next((o for o in outcomes if o), None)
                    if outcome is None:
                        continue
                    for kingdom_id in (1, 2):
                        is_action_report = (kingdom_id == 1 and thief_king) or (kingdom_id == 2 and victim == "king")
                        text = _action_report(results, state, kingdom_id) if is_action_report else _letter(results, state, kingdom_id)
                        assert re.search(_STEAL_OUTCOME_WORDS[outcome], text, re.I), (outcome, kingdom_id, text[:500])
                        seen.add(outcome)
    assert seen == set(_STEAL_OUTCOME_WORDS)


def test_a_pursuer_without_an_army_meets_an_army_leader_with_a_plan_that_does_not_attack() -> None:
    """[3.16] + [3.12]: the Encounter Plan of a pursuer without an army applies; an army leader refuses only an attacking plan."""

    for plan in (_STEAL_ONLY, _THIEF_PLAN):
        steals = 0
        for seed in range(1, 25):
            state, leader = _plan_scenario(ActionCode.PURSUE, plan, victim_army=True)
            result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
            text = _letter(result, state, 1)
            assert "could not encounter" not in text and "would not meet" not in text, text
            steals += any(getattr(r.result, "steal_outcome", None) for r in result if r.leader_id == 10)
        assert steals
    state, leader = _plan_scenario(ActionCode.PURSUE, _ATTACK_PLAN, victim_army=True)
    result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(1))
    assert "I could not encounter Mirela because Mirela led an army and I didn't." in _letter(result, state, 1)


def test_the_thief_own_letter_says_my_not_his_in_the_cast_and_the_fake_treasure() -> None:
    for action in (ActionCode.CHALLENGE, ActionCode.PURSUE):
        for seed in range(1, 40):
            state, leader = _plan_scenario(action, _THIEF_PLAN, victim_army=True)
            result = run_turn([TurnLeader(leader, 1)], state, board_width=BOARD_WIDTH, rng=random.Random(seed))
            text = _letter(result, state, 1)
            for wrong in ("chanted his", "stolen it me", "to his chagrin", "drew out his", "gestured with his"):
                assert wrong not in text, (wrong, text)


def test_the_ransom_sentence_tells_the_gold_paid_to_both_kingdoms() -> None:
    found = 0
    for seed, state, result in _king_outcomes():
        text = _action_report(result, state, 1)
        if "in ransom" in text:
            found += 1
            assert "half his treasury (50 gold) in ransom" in text, text
            assert "treasury (50 gold) in ransom" in _action_report(result, state, 2)
    assert found
