"""Every blow of a personal combat is told in the report (audit of the Melee command, 2026-12-24)."""

import random

import pytest

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.models.temper import Temper
from ak_engine.report import turn_report
from ak_engine.turn import challenge_execution, encounter, search_execution
from ak_engine.turn.challenge_execution import (
    ChallengeExecutionResult,
    CombatCastEvent,
    execute_challenge,
)
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.encounter import (
    Combatant,
    MeleeSwing,
    MirrorImageIntelligenceTier,
    mark_summoned_duel,
    resolve_hand_of_death_channel,
    resolve_illusory_hero_duel,
)
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import SearchExecutionResult, execute_search

HERE = HexCoord(3, 3)


def _count_blows(monkeypatch):
    """``[rolled, told]``: the Melee blows the engine rolls and the Melee sentences the report writes."""

    counts = [0, 0]
    for module in (encounter, challenge_execution, search_execution):
        real = module.roll_melee_attack

        def rolled(*args, _real=real, **kwargs):
            counts[0] += 1
            return _real(*args, **kwargs)

        monkeypatch.setattr(module, "roll_melee_attack", rolled)
    real_render = turn_report.render_melee_attack

    def told(*args, **kwargs):
        counts[1] += 1
        return real_render(*args, **kwargs)

    monkeypatch.setattr(turn_report, "render_melee_attack", told)
    return counts


def _fighter(rng, leader_id, name, kingdom_id):
    raw = [0] * 30
    for ability in Ability:
        if ability.value * 2 + 1 < 30:
            raw[ability.value * 2] = rng.choice([0, 0, 1, 2, 3, 5, 7])
            raw[ability.value * 2 + 1] = 5
    return LeaderState(
        leader_id, kingdom_id=kingdom_id, name=name, location=HERE, skills=SkillTable(raw),
        alignment=rng.choice(list(Alignment)), temper=rng.choice([None, *Temper]),
    )


def _world(rng):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.EVIL, HexCoord(7, 7)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN))
    state.add_leader(_fighter(rng, 10, "Ann", 1))
    if rng.random() < 0.3:
        visitor = _fighter(rng, 99, "Gilga", None)
        visitor.location = HexCoord(0, 0)
        state.add_leader(visitor)
    return state


def _plan(rng):
    tactics = []
    for _ in range(rng.randint(0, 4)):
        maneuver = rng.choice(
            [Maneuver.CAST] * 5 + [Maneuver.MELEE] * 3
            + [Maneuver.SHOOT, Maneuver.FLEE, Maneuver.STEAL, Maneuver.TALK, Maneuver.SQUEEZE]
        )
        spell = rng.choice([s for s in Spell if s.name != "NOSPELL"]).value if maneuver is Maneuver.CAST else None
        tactics.append(SearchTactic(maneuver, spell))
    return tactics


def _narrated_with_counter_blows(counts, lines):
    # the blow that breaks a Hand of Death channel has its own sentence
    return counts[1] + sum(line.count("concentration with a counter-blow") for line in lines)


def test_every_blow_of_a_search_is_told(monkeypatch):
    counts = _count_blows(monkeypatch)
    rolled_in_all = 0
    for seed in range(600):
        rng = random.Random(seed)
        state = _world(rng)
        state.add_feature(
            Feature(1, HERE, rng.choice(list(FeatureType)), guardian_monster=rng.choice(list(Monster)),
                    guardian_alignment=rng.choice(list(Alignment)), discovered_by_kingdom={1: 3})
        )
        request = SearchRequest(1, 0, _plan(rng))
        counts[:] = [0, 0]
        result = execute_search(state, 10, request, random.Random(seed * 7 + 1))
        lines = turn_report.describe_search(
            result, state=state, character_name="Ann", feature_name="Glade", rng=random.Random(2), leader_id=10
        )
        rolled_in_all += counts[0]
        assert _narrated_with_counter_blows(counts, lines) == counts[0], (seed, request.tactics, lines)
    assert rolled_in_all > 500


def test_every_blow_of_a_challenge_is_told(monkeypatch):
    counts = _count_blows(monkeypatch)
    rolled_in_all = 0
    for seed in range(600):
        rng = random.Random(seed)
        state = _world(rng)
        state.add_leader(_fighter(rng, 11, "Bob", 2))
        request = ChallengeRequest(11, 0, _plan(rng))
        counts[:] = [0, 0]
        result = execute_challenge(state, 10, request, random.Random(seed * 7 + 1))
        if not result.combat_occurred:
            continue
        lines = turn_report.describe_encounter_combat(
            result, a_leader_id=10, a_name="Ann", b_name="Bob", rng=random.Random(2), state=state, b_leader_id=11
        )
        rolled_in_all += counts[0]
        assert _narrated_with_counter_blows(counts, lines) == counts[0], (seed, request.tactics, lines)
    assert rolled_in_all > 500


def test_hand_of_death_records_and_tells_the_counter_blows_that_missed():
    for seed in range(200):
        caster = Combatant(name="A", hit_points=30)
        victim = Combatant(name="B", hit_points=30)
        result = resolve_hand_of_death_channel(caster, victim, 3, random.Random(seed))
        if len(result.counter_misses) >= 2 and result.squeeze_hits:
            break
    else:
        pytest.fail("no channel with two missed counter-blows")

    lines = turn_report.render_hand_of_death_channel(
        "Ann", "Bob", result.squeeze_hits, result.interrupt_damage, "interrupted", random.Random(1),
        counter_misses=result.counter_misses,
    )
    assert len(lines) >= len(result.squeeze_hits) + len(result.counter_misses)


def test_the_counter_blows_stand_between_the_squeezes():
    lines = turn_report.render_hand_of_death_channel(
        "Ann", "Bob", (2, 3), None, "won", random.Random(1), counter_misses=(0, 1)
    )
    assert [line.split()[0] for line in lines] == ["Bob", "Ann", "Bob", "Ann"]


def test_the_blows_of_a_summoned_demon_name_the_demon_on_both_sides():
    swings = (MeleeSwing("a", True, 8), MeleeSwing("b", True, 5), MeleeSwing("b", True, 9))
    mark_summoned_duel(swings, "the Succubus", slain=True, demon=Monster.SUCCUBUS)
    result = ChallengeExecutionResult(
        accepted=True, combat_occurred=True, winner_leader_id=None, loser_leader_id=None, melee_swings=swings,
        cast_events=(CombatCastEvent("Ann", "Bob", Spell.GATE_DEMON, True, detail="Succubus"),),
    )

    lines = turn_report.describe_encounter_combat(
        result, a_leader_id=10, a_name="Ann", b_name="Bob", rng=random.Random(3)
    )

    assert "Gate Demon" in lines[0]
    for line in lines[1:4]:
        assert "Bob" in line and "the Succubus" in line and "Ann" not in line
    assert lines[4].startswith("The Succubus")  # its death is told too


def test_the_illusory_hero_fight_is_told_blow_by_blow():
    for seed in range(200):
        log: list = []
        caster = Combatant(name="Ann", hit_points=20)
        opponent = Combatant(name="Bob", hit_points=20)
        hero = Combatant(name="Gilga", hit_points=20)
        resolve_illusory_hero_duel(
            caster, opponent, hero, MirrorImageIntelligenceTier.ANIMAL, 5, random.Random(seed), log=log
        )
        swings = sum(len(entry[2]) for entry in log if entry[0] == "round")
        if swings >= 3:
            break
    else:
        pytest.fail("no illusion that fought")

    lines = turn_report.describe_illusion_log(tuple(log), "Ann", "Bob", random.Random(1), hero_name="Gilga")

    assert len(lines) >= swings + 1
    assert any("of Gilga" in line for line in lines)


def test_what_is_said_after_the_first_blows_is_told_after_them():
    result = SearchExecutionResult(
        accepted=True,
        combat_resolved=False,
        guardian_monster=Monster.HYDRA,
        talk_ignored=True,
        melee_swings=(MeleeSwing("a", True, 3),),
        round_markers=(("parley", "a", None, 0, 0, 1, 0),),
    )

    lines = turn_report.describe_search(result, character_name="Ann", feature_name="Glade", rng=random.Random(1))

    blow = next(index for index, line in enumerate(lines) if "3 " in line)
    assert blow == 2  # the approach, the encounter, the blow -- and only then what came of the words
    assert len(lines) == 4


def test_words_before_a_fight_stay_before_it():
    result = SearchExecutionResult(
        accepted=True,
        combat_resolved=False,
        guardian_monster=Monster.HYDRA,
        talk_ignored=True,
        melee_swings=(MeleeSwing("a", True, 3),),
        round_markers=(("parley", "a", None, 0, 0, 0, 0),),
    )

    lines = turn_report.describe_search(result, character_name="Ann", feature_name="Glade", rng=random.Random(1))

    assert "3 " in lines[3] and len(lines) == 4


def _search(tactics, seed):
    rng = random.Random(seed)
    state = _world(rng)
    state.add_feature(
        Feature(1, HERE, rng.choice(list(FeatureType)), guardian_monster=rng.choice(list(Monster)),
                guardian_alignment=rng.choice(list(Alignment)), discovered_by_kingdom={1: 3})
    )
    return execute_search(state, 10, SearchRequest(1, 0, tactics), random.Random(seed * 7 + 1))


@pytest.mark.parametrize(
    "spell", [spell for spell in Spell if spell.name not in ("NOSPELL", "AUGUR_COMBAT")], ids=lambda s: s.name
)
def test_a_plan_of_spells_alone_goes_on_in_melee(spell):
    """User ruling 2026-12-24: no Melee written after the spells -- the fight goes on in Melee anyway."""

    for seed in range(40):
        result = _search([SearchTactic(Maneuver.CAST, spell.value)], seed)
        if result.accepted:
            assert "no Melee or Fire Arrow" not in (result.reason or ""), (spell, seed)


def test_a_plan_of_spells_alone_is_played_as_if_melee_were_written_at_its_end():
    casts = [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value)]
    for seed in range(100):
        assert _search(casts, seed) == _search([*casts, SearchTactic(Maneuver.MELEE)], seed), seed


def test_spells_and_a_parley_do_not_start_a_melee_by_themselves():
    tactics = [SearchTactic(Maneuver.CAST, Spell.INVISIBILITY.value), SearchTactic(Maneuver.TALK)]
    unsettled = [result for result in (_search(tactics, seed) for seed in range(200)) if not result.combat_resolved]

    assert unsettled and not any(result.melee_swings for result in unsettled if result.talk_ignored)


@pytest.mark.parametrize(
    "tactics",
    [
        [SearchTactic(Maneuver.FLEE)],
        [SearchTactic(Maneuver.CAST, Spell.FIREBALL.value), SearchTactic(Maneuver.FLEE)],
    ],
    ids=["FL", "CA,FL"],
)
def test_after_a_failed_flee_the_fight_goes_on_in_melee(tactics):
    """User ruling 2026-12-24."""

    failed = 0
    for seed in range(300):
        result = _search(tactics, seed)
        if result.accepted and any(marker[0] == "flee_failed" for marker in result.round_markers):
            failed += 1
            assert result.combat_resolved or result.fled or result.monster_fled, (seed, result)
            assert result == _search([*tactics, SearchTactic(Maneuver.MELEE)], seed), seed
    assert failed > 30
