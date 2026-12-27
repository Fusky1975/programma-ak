"""Audit of the Psychic Magic personal-combat spells: what the report tells in a duel, a Search and a
wandering-monster encounter."""

import random
import re
from unittest.mock import patch

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import ActionCode, Maneuver, Spell
from ak_engine.models.monster import Monster
from ak_engine.models.plan import ActionPlan, PlanPhase, PlanSegment
from ak_engine.models.temper import Temper
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import (
    TREASURE_NAME, describe_random_encounter, describe_random_encounter_combat, render_enhanced_charm,
)
from ak_engine.turn import random_encounter_execution as wander
from ak_engine.turn import search_execution
from ak_engine.turn.search_execution import SearchTactic

from secret_spells import learn_secret_spells
from test_mute_actions import MELEE, _duel, _search
from test_white_magic_audit import _cast, _setup

AUGUR = _cast(Spell.AUGUR_COMBAT)
ODDS = re.compile(r"(augured|forecast) .* (of victory|of prevailing over .+?) (as being|at) (\d+)%\.")


def _hero(temper=Temper.BRAVE):
    state = _setup(PSYCHIC=4, ELEMENTAL=4, MELEE=3)
    learn_secret_spells(state)
    state.leaders[1].temper = temper
    return state


def _guardian(monkeypatch, monster, tactics, seed, temper=Temper.BRAVE, theirs=(MELEE,)):
    state = _hero(temper)
    state.features[7].guardian_monster = monster
    monkeypatch.setattr(search_execution, "roll_monster_encounter_plan", lambda *a, **k: tuple(theirs))
    return _search(state, list(tactics), seed=seed)


def _wandering(monster, tactics, seed, temper=Temper.BRAVE):
    state = _hero(temper)
    state.leaders[1].special_encounter_plan = tuple(tactics)
    plan = ActionPlan(leader_id=1, segments=[PlanSegment(
        plan_start=0, plan_end=0, sp=(), phases={"P0": PlanPhase("P0", ActionCode.LMOVE, 0)}
    )])
    mod = "ak_engine.turn.random_encounter_execution."
    with patch(mod + "random_encounter_gate_open", return_value=True), \
            patch(mod + "is_leader_eligible_for_random_encounter", return_value=True), \
            patch(mod + "terrain_roll", return_value=True), patch(mod + "select_random_monster", return_value=monster), \
            patch(mod + "is_patrol_framing", return_value=False), \
            patch(mod + "roll_monster_encounter_plan", return_value=(MELEE,)):
        result = wander.resolve_random_encounter(
            state, 1, state.leaders[1].location, plan, check_escort=False, rng=random.Random(seed)
        )
    return result, describe_random_encounter_combat(
        result, character_name="Gvidon", opponent_name="the Titan", rng=random.Random(seed)
    )


def _runs(monkeypatch, tactics, temper=Temper.BRAVE, monster=Monster.TITAN, seeds=range(1, 80)):
    """(result, lines, the spell's event) of every fight in which the Augur Combat was cast, in the three engines."""

    for seed in seeds:
        state = _hero(temper)
        for result, lines in (
            _duel(state, list(tactics), seed=seed),
            _guardian(monkeypatch, monster, tactics, seed, temper),
            _wandering(monster, tactics, seed, temper),
        ):
            for event in result.cast_events:
                if event.spell is Spell.AUGUR_COMBAT and event.succeeded:
                    yield result, lines, event
                    break


@pytest.mark.parametrize("tactics", [(AUGUR, MELEE), (MELEE, AUGUR, MELEE)])
def test_every_augur_combat_tells_the_odds_and_the_verdict(monkeypatch, tactics):
    seen = set()
    for _result, lines, event in _runs(monkeypatch, tactics, temper=Temper.BRAVE):
        (line,) = [l for l in lines if "Augur Combat spell" in l]
        assert ODDS.search(line), line
        assert f"{event.detail.partition(':')[2]}%" in line
        if event.outcome == "fled":
            assert "Foreseeing defeat" in line or "declined to encounter" in line, line
        elif event.detail.startswith("augur_caught"):
            assert "decided to fight" not in line and "Augur Combat spell" in line and len(line.split("%.")[1]) > 10, line
        else:
            assert line.endswith("decided to fight."), line
        seen.add((event.detail.partition(":")[0], event.outcome))
    assert seen >= ({("augur", "fled"), ("augur", "")} if tactics[0] is AUGUR else {("augur_late", "fled"), ("augur_caught", "")})


@pytest.mark.parametrize("tactics", [(AUGUR, MELEE), (MELEE, AUGUR, MELEE)])
def test_an_augur_that_stays_is_told_and_never_as_no_effect(monkeypatch, tactics):
    seen = 0
    for _result, lines, _event in _runs(monkeypatch, tactics, temper=None, seeds=range(1, 15)):
        assert not any("no effect" in l for l in lines), lines
        assert any("decided to fight." in l for l in lines), lines
        seen += 1
    assert seen


def _charm_lines(lines):
    return [l for l in lines if "Charm spell" in l]


def test_charm_on_a_mechanical_guardian_is_told_as_ineffective(monkeypatch):
    cast = 0
    for seed in range(1, 30):
        for result, lines in (
            _guardian(monkeypatch, Monster.GOLEM, [_cast(Spell.CHARM), MELEE], seed),
            _wandering(Monster.GOLEM, [_cast(Spell.CHARM), MELEE], seed),
        ):
            if any(e.spell is Spell.CHARM and e.succeeded for e in result.cast_events):
                cast += 1
                (line,) = _charm_lines(lines)
                assert "seemed ineffective against" in line and "befriended" not in line, line
    assert cast


def test_charm_against_analytical_psychology_is_told_as_ineffective():
    cast = 0
    for seed in range(1, 30):
        state = _hero()
        state.kingdoms[2].discoveries.add(Discovery.ANALYTICAL_PSYCHOLOGY)
        result, lines = _duel(state, [_cast(Spell.CHARM), MELEE], seed=seed)
        if any(e.spell is Spell.CHARM and e.succeeded for e in result.cast_events):
            cast += 1
            (line,) = _charm_lines(lines)
            assert "seemed ineffective against Borak" in line and "befriended" not in line, line
            assert not result.fled
    assert cast


@pytest.mark.parametrize("spell, discovery, name", [
    (Spell.PSYCHIC_BLAST, Discovery.LEAD_LINED_HELMET, "Lead-Lined Helmet"),
    (Spell.FIREBALL, Discovery.ASBESTOS_CLOTHING, "Asbestos Clothing"),
])
def test_the_discovery_that_blunts_a_spell_is_named(spell, discovery, name):
    cast = 0
    for seed in range(1, 30):
        state = _hero()
        state.kingdoms[2].discoveries.add(discovery)
        result, lines = _duel(state, [_cast(spell), MELEE], seed=seed)
        if any(e.spell is spell and e.succeeded for e in result.cast_events):
            cast += 1
            text = " ".join(lines)
            assert f"seemed to have been reduced by the {name}, an anti-spell Sage Discovery." in text, lines
    assert cast


def test_enhanced_charm_asks_for_a_treasure_and_tells_what_changed_hands():
    cast = 0
    for seed in range(1, 30):
        state = _hero()
        state.leaders[1].advanced_abilities.add(AdvancedAbility.ENHANCED_CHARM)
        book = state.add_item(Treasure.ABILITY_MELEE, owner_leader_id=2)
        result, lines = _duel(state, [_cast(Spell.CHARM), MELEE], seed=seed)
        if any(e.spell is Spell.CHARM and e.succeeded for e in result.cast_events):
            cast += 1
            (line,) = _charm_lines(lines)
            assert state.items[book.item_id].owner_leader_id == 1
            assert "advanced Psychic powers to ask if Borak had any treasures he might like to give to Gvidon." in line
            assert f"Borak gave his {TREASURE_NAME[Treasure.ABILITY_MELEE]} over to Gvidon." in line
            handover = line.index("over to Gvidon.")
            assert handover < max(line.find("Gvidon befriended"), line.find("Gvidon charmed")), line
    assert cast


def test_enhanced_charm_as_an_action_tells_the_handover():
    text = render_enhanced_charm("Aldric", "Borin", Treasure.ABILITY_MELEE, "his", "her")
    assert text == (
        "Aldric used his advanced Psychic powers to ask if Borin had any treasures she might like to give to Aldric."
        f"  Borin gave her {TREASURE_NAME[Treasure.ABILITY_MELEE]} over to Aldric."
    )
    assert "gave" not in render_enhanced_charm("Aldric", "Borin", None, "his", "his")


def test_sense_danger_tells_why_the_monster_was_avoided():
    for seed in range(1, 10):
        state = _hero()
        state.leaders[1].advanced_abilities.add(AdvancedAbility.SENSE_DANGER_TALENT)
        state.leaders[1].special_encounter_plan = (SearchTactic(Maneuver.FLEE),)
        plan = ActionPlan(leader_id=1, segments=[PlanSegment(
            plan_start=0, plan_end=0, sp=(), phases={"P0": PlanPhase("P0", ActionCode.LMOVE, 0)}
        )])
        mod = "ak_engine.turn.random_encounter_execution."
        with patch(mod + "random_encounter_gate_open", return_value=True), \
                patch(mod + "is_leader_eligible_for_random_encounter", return_value=True), \
                patch(mod + "terrain_roll", return_value=True), \
                patch(mod + "select_random_monster", return_value=Monster.TITAN), \
                patch(mod + "is_patrol_framing", return_value=False):
            result = wander.resolve_random_encounter(
                state, 1, state.leaders[1].location, plan, check_escort=False, rng=random.Random(seed)
            )
        assert result.evaded_via_sense_danger
        lines = describe_random_encounter(result, state, "Gvidon", random.Random(seed))
        assert "talent to sense the" in lines[-1] and lines[-1].endswith("of danger, Gvidon avoided the Titan."), lines
