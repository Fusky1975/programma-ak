"""Orders that used to leave no text in the report: a wand used in a duel (which did nothing at all), Give, Say,
Fulfill without a deal or with a broken one, a Trail that fails, and the places that answered with silence."""

from __future__ import annotations

import random
from unittest.mock import patch

import pytest

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import (
    ArmyState,
    ArmyType,
    GameState,
    KingdomState,
    LeaderState,
    ProvinceState,
    Quality,
)
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.magic_feature import MagicFeature
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.power import Power, PowerCondition
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.report.turn_report import (
    _to_first_person,
    compose_letter_report,
    describe_challenge,
    describe_feature_power_attempt,
    describe_search,
    describe_trail,
)
from ak_engine.turn.challenge_execution import _leader_combatant, execute_challenge, resolve_challenge_combat
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.encounter import Combatant
from ak_engine.turn.feature_power_execution import FeaturePowerAttemptResult, FeaturePowerEvent
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search
from ak_engine.turn.trail_execution import TrailExecutionResult
from ak_engine.turn.turn_processor import run_turn

HERE = HexCoord(4, 4)


def _state() -> tuple[GameState, int, int]:
    """Gvidon (#1) and Borak (#2) in one province with a Troll's Crypt; Gvidon holds a Wand of Fire and a book."""

    state = GameState()
    state.turn_number = 5
    state.add_kingdom(KingdomState(1, "K1", Race.HUMAN, Alignment.GOOD, HERE))
    state.add_kingdom(KingdomState(2, "K2", Race.HUMAN, Alignment.EVIL, HexCoord(9, 9)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1))
    state.add_leader(LeaderState(1, 1, "Gvidon", HERE))
    state.add_leader(LeaderState(2, 2, "Borak", HERE))
    state.features[7] = Feature(7, HERE, FeatureType.CRYPT, guardian_monster=Monster.TROLL)
    wand = state.add_item(Treasure.WAND_FIREBALL, owner_leader_id=1, charges=3).item_id
    book = state.add_item(Treasure.BOOK_SAGE, owner_leader_id=1).item_id
    return state, wand, book


def _use(item_id: int) -> SearchTactic:
    return SearchTactic(Maneuver.USE_MI, item_id)


def _say(text: str) -> SearchTactic:
    return SearchTactic(Maneuver.SAY, say_text=text)


MELEE = SearchTactic(Maneuver.MELEE)
FLEE = SearchTactic(Maneuver.FLEE)
TALK = SearchTactic(Maneuver.TALK)


def _duel(state, tactics, seed=1):
    request = ChallengeRequest(2, 0, tactics)
    result = execute_challenge(state, 1, request, rng=random.Random(seed))
    result.request = request  # stamped by the dispatcher in a real turn
    lines = describe_challenge(
        result, challenger_leader_id=1, challenger_name="Gvidon", target_name="Borak", province_name="Hotspot",
        rng=random.Random(seed), state=state,
    )
    return result, lines


def _search(state, tactics, seed=1):
    result = execute_search(state, 1, SearchRequest(7, 0, tactics), rng=random.Random(seed))
    lines = describe_search(
        result, state=state, character_name="Gvidon", feature_name="Crypt", rng=random.Random(seed), leader_id=1
    )
    return result, lines


# -- wands in a duel ---------------------------------------------------------------------------------


def test_a_wand_casts_its_spell_in_a_duel_and_spends_a_charge():
    state, wand, _book = _state()

    result, lines = _duel(state, [_use(wand), MELEE])

    assert state.items[wand].charges == 2
    event = result.cast_events[0]
    assert (event.spell, event.succeeded, event.wand) == (Spell.FIREBALL, True, Treasure.WAND_FIREBALL)
    assert event.damage_dealt > 0  # a Fireball from a wand succeeds by itself, with no magic talent at all
    text = " ".join(lines)
    assert text.index("Wand of Fire") < text.index("Fireball")


def test_a_wand_alone_is_a_combat_plan():
    state, wand, _book = _state()

    result, _lines = _duel(state, [_use(wand)])

    assert result.combat_occurred
    assert state.items[wand].charges == 2


def test_a_wand_has_no_limit_per_fight_and_crumbles_with_its_last_charge():
    state, wand, _book = _state()
    state.items[wand].charges = 2
    caster = Combatant(name="Gvidon", hit_points=200, melee_skill=0)
    target = Combatant(name="Borak", hit_points=200, melee_skill=0)

    outcome = resolve_challenge_combat(
        [_use(wand)] * 3 + [FLEE], state.leaders[1], caster, state.leaders[2], target, state, random.Random(1)
    )

    spells = [event for event in outcome.cast_events if event.wand is Treasure.WAND_FIREBALL]
    assert [event.wand_exhausted for event in spells] == [False, True]  # the third order finds no wand
    assert wand not in state.items


def test_a_wand_of_the_other_side_is_used_too():
    state, _wand, _book = _state()
    theirs = state.add_item(Treasure.WAND_FIREBALL, owner_leader_id=2, charges=2).item_id
    caster = Combatant(name="Gvidon", hit_points=200, melee_skill=0)
    target = Combatant(name="Borak", hit_points=200, melee_skill=0)

    outcome = resolve_challenge_combat(
        [FLEE, MELEE], state.leaders[1], caster, state.leaders[2], target, state, random.Random(1),
        target_tactics=[_use(theirs)],
    )

    assert any(event.by_target and event.wand is Treasure.WAND_FIREBALL for event in outcome.cast_events)
    assert state.items[theirs].charges == 1


# -- Give and Say ------------------------------------------------------------------------------------


def test_a_gift_made_in_a_duel_is_told():
    state, _wand, book = _state()

    _result, lines = _duel(state, [SearchTactic(Maneuver.GIVE, book), FLEE])

    assert state.items[book].owner_leader_id == 2
    assert "Gvidon gave the Library of Science to Borak." in lines


def test_a_gift_after_an_opening_talk_is_told():
    state, _wand, book = _state()

    _result, lines = _duel(state, [TALK, SearchTactic(Maneuver.GIVE, book)])

    assert "Gvidon gave the Library of Science to Borak." in lines


def test_a_wandering_monster_takes_no_gift():
    state, _wand, book = _state()
    caster = Combatant(name="Gvidon", hit_points=200, melee_skill=0)
    target = Combatant(name="Troll", hit_points=5, melee_skill=0)
    stand_in = LeaderState(900, None, "Troll", HERE)

    outcome = resolve_challenge_combat(
        [SearchTactic(Maneuver.GIVE, book), MELEE], state.leaders[1], caster, stand_in, target, state, random.Random(1),
        target_monster=Monster.TROLL,
    )

    assert state.items[book].owner_leader_id == 1
    assert any(marker[0] == "give_refused" for marker in outcome.round_markers)


def test_the_words_of_say_are_told_in_a_duel_without_costing_a_round():
    state, _wand, _book = _state()

    result, lines = _duel(state, [_say("$Ayield, <villain>  "), MELEE])

    assert 'Sayeth Gvidon, "yield, <villain>"' in lines
    assert [marker[0] for marker in result.round_markers].count("say") == 1


def test_say_alone_is_told_in_a_peaceful_meeting():
    state, _wand, _book = _state()

    result, lines = _duel(state, [_say("good day")])

    assert not result.combat_occurred
    assert 'Sayeth Gvidon, "good day"' in lines


def test_say_in_first_person_keeps_the_words_as_written():
    assert _to_first_person('Sayeth Gvidon, "Gvidon is here"', "Gvidon") == 'Sayeth I, "Gvidon is here"'


def test_the_words_of_say_are_told_in_a_search_even_after_the_guardian_fell():
    for seed in range(1, 60):
        state, _wand, _book = _state()
        skills = [0] * 31
        skills[Ability.MELEE.value * 2] = 9
        state.leaders[1].skills = SkillTable(skills)
        state.add_item(Treasure.WEAPON_2, owner_leader_id=1)
        result, lines = _search(state, [MELEE, _say("3")], seed)
        if result.winner == "leader":
            break
    assert result.winner == "leader"
    assert lines.count('Sayeth Gvidon, "3"') == 1


def test_a_question_asked_to_a_looted_place_is_told():
    state, _wand, _book = _state()
    state.features[7].looted = True

    _result, lines = _search(state, [SearchTactic(Maneuver.SCOUT), _say("3")])

    assert 'Sayeth Gvidon, "3"' in lines


# -- Give and Fulfill in a Search --------------------------------------------------------------------


def test_a_guardian_that_takes_nothing_says_so():
    state, _wand, book = _state()

    _result, lines = _search(state, [SearchTactic(Maneuver.GIVE, book)])

    assert state.items[book].owner_leader_id == 1
    assert "Gvidon offered the Library of Science to the Troll, but the Troll would not take it." in lines


def test_the_druid_trade_is_told():
    state, _wand, book = _state()
    state.features[7].treasure = Treasure.WEAPON_2
    state.leaders[1].advanced_abilities.add(AdvancedAbility.DRUIDIC_TRADES)

    _result, lines = _search(state, [SearchTactic(Maneuver.GIVE, book)])

    text = " ".join(lines)
    assert "Gvidon gave the Library of Science to the Troll." in text
    assert "Shadow Sword" in text


def test_fulfill_without_a_deal_gets_the_guardians_answer():
    state, _wand, _book = _state()

    _result, lines = _search(state, [SearchTactic(Maneuver.FULFILL)])

    assert any("Fulfill what?" in line and "Troll" in line for line in lines)


def test_a_broken_deal_is_told():
    for seed in range(60):
        state, _wand, _book = _state()
        state.features[7].pending_deal_leader_id = 1
        result, lines = _search(state, [SearchTactic(Maneuver.FULFILL)], seed)
        if result.winner != "leader":
            break
    assert any("tricked" in line or "deceived" in line for line in lines)


# -- Trail and the places ----------------------------------------------------------------------------


def test_a_trail_that_fails_tells_the_search():
    result = TrailExecutionResult(spied_on=False, reason="did not find the target this phase")

    line = describe_trail(
        result, trailer_name="Gvidon", target_name="Borak", province_name="Hotspot", rng=random.Random(1)
    )

    assert line in ("Gvidon wandered in search of Borak.", "Gvidon travelled in search of Borak.")


def test_places_never_answer_with_silence():
    state, _wand, _book = _state()
    outcomes = [
        FeaturePowerAttemptResult(power=Power.MAP_FEAT, applied=True, revealed_feature_id=7),
        FeaturePowerAttemptResult(power=Power.MAP_PROV, applied=True, revealed_province_coords=(HERE,)),
        FeaturePowerAttemptResult(power=Power.UP_APT, applied=True, at_limit=True, ability=Ability.MARCH),
        FeaturePowerAttemptResult(power=Power.ORAC_GOLD, applied=False, reason="not a King", oracle_target_leader_id=77),
        FeaturePowerAttemptResult(power=Power.ORAC_TREAS, applied=True, oracle_feature_id=7),
        *(
            FeaturePowerAttemptResult(power=power, applied=False, reason="invalid target")
            for power in (Power.ORAC_ALIGN, Power.ORAC_POWER, Power.ORAC_OFFICE, Power.ORAC_TREAS)
        ),
    ]

    for outcome in outcomes:
        line = describe_feature_power_attempt(outcome, random.Random(1), state=state, character_name="Gvidon")
        assert line, outcome.power
        assert "^" not in line and "@" not in line and "&" not in line, line


# -- spells that are stopped -------------------------------------------------------------------------


def test_a_spell_stopped_by_an_amulet_is_told():
    state, wand, _book = _state()
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=2)

    result, lines = _duel(state, [_use(wand), FLEE])

    event = result.cast_events[0]
    assert (event.succeeded, event.detail, event.wand) == (False, "warded", Treasure.WAND_FIREBALL)
    assert "the Fireball spell cast by Gvidon seemed to have no effect." in lines
    assert state.items[wand].charges == 2  # the wand did act


def test_a_guardians_spell_stopped_by_the_searchers_amulet_is_told():
    state, _wand, _book = _state()
    state.add_item(Treasure.AMULET_ANTI_ELEMENTAL, owner_leader_id=1)
    skills = [0] * 31
    skills[Ability.ELEMENTAL.value * 2] = 4
    state.leaders[1].skills = SkillTable(skills)

    with patch.dict(
        "ak_engine.turn.search_execution.MONSTER_MAGIC_ABILITIES", {Monster.TROLL: {Ability.ELEMENTAL: 4}}
    ), patch(
        "ak_engine.turn.search_execution.roll_monster_encounter_plan",
        lambda *args, **kwargs: (SearchTactic(Maneuver.CAST, Spell.FIREBALL.value),),
    ):
        result, lines = _search(state, [MELEE])

    assert result.cast_events[0].detail == "warded"
    assert "the Fireball spell cast by the Troll seemed to have no effect." in lines


def test_a_place_whose_spell_fails_says_so():
    state, _wand, _book = _state()
    outcome = FeaturePowerAttemptResult(
        power=Power.CAST_SPELL, applied=False, reason="not a sea province", cast_spell=Spell.PART_SEA,
        magic_feature=MagicFeature.BOOK,
    )

    line = describe_feature_power_attempt(outcome, random.Random(1), state=state, character_name="Gvidon")

    assert line.startswith("the Part Sea spell cast by the ") and line.endswith("seemed to have no effect.")


def test_a_spell_of_a_banned_school_is_told_in_a_search():
    state, wand, _book = _state()
    event = FeaturePowerEvent(
        power=Power.DAMP_COLLEGE, magic_feature=MagicFeature.BOOK, ability_parameter=Ability.ELEMENTAL,
        condition=PowerCondition.PC_NONE,
    )

    with patch("ak_engine.turn.search_execution.derive_feature_event", lambda *args, **kwargs: event):
        result, lines = _search(state, [_use(wand), FLEE])

    assert result.cast_events[0].detail == "antimagic"
    assert any("strange anti-magic field in the Crypt!" in line for line in lines)
    assert state.items[wand].charges == 3  # the field stops it before the item acts


def test_an_order_the_spell_cannot_carry_out_is_never_silent():
    """A victim it cannot touch, a secret spell not mastered, a combat cast already used."""

    skills = [0] * 31
    for ability in (Ability.NECROMANCY, Ability.ELEMENTAL):
        skills[ability.value * 2] = 1
    cases = [
        [Spell.CONTROL_UNDEAD],  # on the living
        [Spell.GATE_DEMON],  # not mastered
        [Spell.LAVA_POOL],
        [Spell.FIREBALL, Spell.FIREBALL],  # one combat cast only
    ]
    for spells in cases:
        state, _wand, _book = _state()
        state.leaders[1].skills = SkillTable(skills)
        result, lines = _duel(state, [SearchTactic(Maneuver.CAST, spell.value) for spell in spells] + [FLEE])
        assert len(result.cast_events) == len(spells), spells
        state, _wand, _book = _state()
        state.leaders[1].skills = SkillTable(skills)
        result, lines = _search(state, [SearchTactic(Maneuver.CAST, spell.value) for spell in spells] + [FLEE])
        assert len([event for event in result.cast_events if event.caster_name == "leader"]) == len(spells), spells

    state, _wand, _book = _state()
    state.leaders[1].skills = SkillTable(skills)
    _result, lines = _duel(state, [SearchTactic(Maneuver.CAST, Spell.GATE_DEMON.value), FLEE])
    assert "Gvidon could not cast Gate Demon, a spell which was beyond his knowledge." in lines


# -- places that are always on, unpaid Heroes, the undead King ---------------------------------------


@pytest.mark.parametrize("power", [Power.DAMP_COLLEGE, Power.DAMP_MAGIC, Power.WARP_SPACE, Power.CHANCE, Power.ORAC_POWER])
def test_the_first_discovery_of_a_place_tells_what_it_does(power):
    state, _wand, _book = _state()
    state.features[7].looted = True
    state.armies[5] = ArmyState(5, 2, ArmyType.LEGION, Quality.AVERAGE, HERE, commanded_by=2)
    event = FeaturePowerEvent(power=power, magic_feature=MagicFeature.BOOK, ability_parameter=Ability.ELEMENTAL)
    plan = [SearchTactic(Maneuver.SCOUT), _say("2")]

    with patch("ak_engine.turn.search_execution.derive_feature_event", lambda *args, **kwargs: event):
        _result, lines = _search(state, plan)
        _again, later = _search(state, plan)

    assert sum(line.startswith("Magic runes formed on the") for line in lines) == 1
    assert not any("emits an anti-magic field" in line or "space-warp" in line for line in later)  # once only


@pytest.mark.parametrize("power", [Power.DAMP_COLLEGE, Power.DAMP_MAGIC, Power.WARP_SPACE])
def test_two_scouts_at_an_always_on_place_never_described_still_say_what_it_does(power):
    state, _wand, _book = _state()
    state.features[7].looted = True
    event = FeaturePowerEvent(power=power, magic_feature=MagicFeature.BOOK, ability_parameter=Ability.ELEMENTAL)

    with patch("ak_engine.turn.search_execution.derive_feature_event", lambda *args, **kwargs: event):
        _result, lines = _search(state, [SearchTactic(Maneuver.SCOUT)] * 2)

    assert sum(line.startswith("Magic runes formed on the") for line in lines) == 1


def test_an_oracle_of_wealth_given_no_number_answers_once():
    state, _wand, _book = _state()
    state.features[7].looted = True
    event = FeaturePowerEvent(power=Power.ORAC_GOLD, magic_feature=MagicFeature.BOOK)

    with patch("ak_engine.turn.search_execution.derive_feature_event", lambda *args, **kwargs: event):
        _result, lines = _search(state, [SearchTactic(Maneuver.SCOUT)])

    text = " ".join(lines)
    assert "needs more information" in text
    assert "knows nothing" not in text


def test_a_hero_who_goes_unpaid_and_stays_is_told():
    for seed in range(1, 40):
        state, _wand, _book = _state()
        state.add_leader(LeaderState(3, 1, "Kingly", HERE, is_king=True))
        state.kingdoms[1].treasury = 0
        results = run_turn([], state, board_width=10, rng=random.Random(seed))
        if state.turn_maintenance_by_kingdom[1].standby_leader_ids:
            break

    letter = compose_letter_report(results, state, 1, random.Random(1), board_width=10)

    assert "Gvidon went unpaid this turn, but still stands loyally with Kingly." in letter


def test_an_undead_king_who_leaves_at_years_end_is_told():
    state, _wand, _book = _state()
    state.leaders[1].is_king = True
    state.leaders[1].undead_pact = True

    results = run_turn([], state, board_width=10, rng=random.Random(1))
    mine = compose_letter_report(results, state, 1, random.Random(1), board_width=10)
    theirs = compose_letter_report(results, state, 2, random.Random(1), board_width=10)

    line = "at year's end, Gvidon became fully undead and wandered off into the darkness."
    assert line in mine and line not in theirs


# -- necromancy in personal combat -------------------------------------------------------------------


def _necromancer(state, **levels):
    raw = [0] * 31
    for name, value in levels.items():
        raw[Ability[name].value * 2] = value
    return SkillTable(raw_values=raw)


def _cast(spell: Spell) -> SearchTactic:
    return SearchTactic(Maneuver.CAST, spell.value)


@pytest.mark.parametrize("play", [_duel, _search])
def test_control_undead_on_a_living_foe_is_told_and_does_nothing(play):
    state, _wand, _book = _state()
    state.leaders[1].skills = _necromancer(state, NECROMANCY=4)

    _result, lines = play(state, [_cast(Spell.CONTROL_UNDEAD), MELEE])

    assert any("Control Undead spell" in line and "no effect" in line for line in lines)


@pytest.mark.parametrize("play", [_duel, _search])
def test_a_resisted_control_undead_is_not_told_as_a_success(play):
    state, _wand, _book = _state()
    state.leaders[1].skills = _necromancer(state, NECROMANCY=4)
    state.leaders[1].advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
    state.leaders[2].alignment = Alignment.ANTI_HOLY
    state.features[7].guardian_monster = Monster.BAL_DEMON

    resisted = 0
    for seed in range(200):
        fresh, _w, _b = _state()
        fresh.leaders[1].skills = state.leaders[1].skills
        fresh.leaders[1].advanced_abilities.add(AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS)
        fresh.leaders[2].alignment = Alignment.ANTI_HOLY
        fresh.features[7].guardian_monster = Monster.BAL_DEMON
        result, lines = play(fresh, [_cast(Spell.CONTROL_UNDEAD), MELEE], seed=seed)
        if any(e.detail == "resisted" for e in result.cast_events):
            resisted += 1
            text = " ".join(lines)
            assert "under his control" not in text and "under her control" not in text
            assert "seemed ineffective against" in text
            break
    assert resisted


@pytest.mark.parametrize("play", [_duel, _search])
def test_a_failed_control_undead_tells_the_berserk_rage(play):
    for seed in range(200):
        state, _wand, _book = _state()
        state.leaders[1].skills = _necromancer(state, NECROMANCY=1)
        state.leaders[2].alignment = Alignment.UNDEAD
        state.features[7].guardian_monster = Monster.VAMPIRE
        result, lines = play(state, [_cast(Spell.CONTROL_UNDEAD), MELEE], seed=seed)
        if any(e.detail == "enraged" for e in result.cast_events):
            text = " ".join(lines)
            assert "flew into a berserk rage and fought with increased strength." in text
            return
    raise AssertionError("no failed cast in 200 seeds")


# -- squeezed by a Hand of Death, the victim goes on with its plan (no spells, no bow) ----------------

SHOOT = SearchTactic(Maneuver.SHOOT)


def _duel_squeezed(victim_plan, wanted, *, challenger_is_victim=False):
    """The first seed in which a Hand of Death duel, with the victim on ``victim_plan``, does what ``wanted`` asks."""

    for seed in range(600):
        state, wand, _book = _state()
        caster_id, victim_id = (2, 1) if challenger_is_victim else (1, 2)
        state.leaders[caster_id].skills = _necromancer(state, NECROMANCY=1, MELEE=1)
        state.leaders[victim_id].skills = _necromancer(state, ELEMENTAL=4, ARCHERY=2, MELEE=1)
        victim_wand = state.add_item(Treasure.WAND_FIREBALL, owner_leader_id=victim_id, charges=3).item_id
        squeeze = [_cast(Spell.HAND_OF_DEATH), MELEE]
        mine, theirs = (victim_plan(victim_wand), squeeze) if challenger_is_victim else (squeeze, victim_plan(victim_wand))
        state.leaders[2].special_encounter_plan = list(theirs)
        result, lines = _duel(state, list(mine), seed=seed)
        if result.hand_of_death_channels and wanted(result):
            return result, " ".join(lines)
    raise AssertionError("no seed showed it")


@pytest.mark.parametrize("challenger_is_victim", [False, True])
def test_a_squeezed_character_loses_spell_and_bow_but_goes_on_with_the_plan(challenger_is_victim):
    result, text = _duel_squeezed(
        lambda wand: [MELEE, _cast(Spell.FIREBALL), SHOOT, MELEE],
        lambda r: any(e.blocked for e in r.cast_events) and any(m[0] == "blocked_shot" for m in r.round_markers),
        challenger_is_victim=challenger_is_victim,
    )

    assert "too weakened in body and spirit" in text or "Fireball" in text
    assert "made it impossible to shoot" in text


@pytest.mark.parametrize("challenger_is_victim", [False, True])
def test_a_squeezed_character_may_run_away(challenger_is_victim):
    result, text = _duel_squeezed(
        lambda wand: [MELEE, FLEE],
        lambda r: any(m[0] == "fled" for m in r.round_markers) and r.hand_of_death_channels[0][2],
        challenger_is_victim=challenger_is_victim,
    )

    assert "fled" in text
    assert "Hand Of Death spell faded" not in text


def test_a_squeezed_character_may_use_a_wand():
    result, text = _duel_squeezed(
        lambda wand: [MELEE, _use(wand), MELEE],
        lambda r: any(e.wand is Treasure.WAND_FIREBALL for e in r.cast_events)
        and len(r.hand_of_death_channels) > 1 and r.hand_of_death_channels[0][2],
    )

    assert text.index("squeez") < text.index("Wand of Fire")


def _guardian_squeezes(plan, wanted):
    for seed in range(2000):
        state, wand, _book = _state()
        state.leaders[1].skills = _necromancer(state, ELEMENTAL=1, ARCHERY=2, MELEE=1)
        state.features[7].guardian_monster = Monster.VAMPIRE
        monster_plan = (_cast(Spell.HAND_OF_DEATH), MELEE)
        with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=monster_plan):
            result, lines = _search(state, plan(wand), seed=seed)
        if result.hand_of_death_aborts and wanted(result):
            return result, " ".join(lines)
    raise AssertionError("no seed showed it")


def test_a_character_squeezed_by_a_guardian_may_run_away():
    result, text = _guardian_squeezes(
        lambda wand: [MELEE, FLEE], lambda r: r.fled and r.hand_of_death_aborts[0][1]
    )

    assert "squeez" in text and "fled" in text


def test_a_character_squeezed_by_a_guardian_loses_spell_and_bow():
    result, text = _guardian_squeezes(
        lambda wand: [MELEE, _cast(Spell.FIREBALL), SHOOT, MELEE],
        lambda r: any(e.blocked for e in r.cast_events) and len(r.hand_of_death_aborts) > 1,
    )

    assert "made it impossible to shoot" in text


def test_a_guardian_squeezed_by_the_character_loses_its_spell():
    monster_plan = (MELEE, _cast(Spell.FIREBALL), MELEE)
    for seed in range(2000):
        state, _wand, _book = _state()
        state.leaders[1].skills = _necromancer(state, NECROMANCY=1, MELEE=1)
        with patch("ak_engine.turn.search_execution.roll_monster_encounter_plan", return_value=monster_plan):
            result, _lines = _search(state, [_cast(Spell.HAND_OF_DEATH), MELEE], seed=seed)
        if result.hand_of_death_aborts and any(e.blocked for e in result.cast_events):
            assert not any(e.spell is Spell.FIREBALL and e.succeeded for e in result.cast_events)
            return
    raise AssertionError("no seed showed it")


@pytest.mark.parametrize("plan", [[_cast(Spell.FIREBALL), MELEE], [_cast(Spell.FIREBALL)]])
def test_a_wounded_wandering_monster_with_flee_next_in_its_plan_does_not_hang_the_fight(plan):
    fled = 0
    for seed in range(60):
        state, _wand, _book = _state()
        state.leaders[1].skills = _necromancer(state, ELEMENTAL=4, MELEE=2)
        caster = _leader_combatant(state.leaders[1], state)
        troll = Combatant("Troll", hit_points=8, melee_skill=1)
        outcome = resolve_challenge_combat(
            plan, state.leaders[1], caster, None, troll, state, random.Random(seed),
            target_tactics=[FLEE], target_retreats_when_wounded=True, target_monster=Monster.TROLL,
        )
        fled += outcome.target_fled
    assert fled
