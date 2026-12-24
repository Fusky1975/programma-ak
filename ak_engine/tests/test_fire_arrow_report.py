"""The Fire Arrow order: every arrow and every order that cannot be carried out is told (audit of 2026-12-24)."""

import random

from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability, Maneuver
from ak_engine.models.feature import Feature, FeatureType
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.monster import Monster
from ak_engine.models.race import Race
from ak_engine.report import turn_report
from ak_engine.turn import encounter
from ak_engine.turn.challenge_execution import execute_challenge
from ak_engine.turn.challenge_pursue_decode import ChallengeRequest
from ak_engine.turn.search_decode import SearchRequest, SearchTactic
from ak_engine.turn.search_execution import execute_search

HERE = HexCoord(3, 3)
NO_SKILL = "had no skill in Archery"
NO_ARROWS = "had no arrows left to fire"


def _fighter(leader_id, name, kingdom_id, archery=0, plan=()):
    raw = [0] * 30
    raw[Ability.ARCHERY.value * 2] = archery
    raw[Ability.ARCHERY.value * 2 + 1] = 5
    leader = LeaderState(
        leader_id, kingdom_id=kingdom_id, name=name, location=HERE, skills=SkillTable(raw), alignment=Alignment.GOOD
    )
    leader.special_encounter_plan = tuple(plan)
    return leader


def _world(ann_archery, bob_archery=0, bob_plan=()):
    state = GameState()
    state.add_kingdom(KingdomState(1, "Attackia", Race.HUMAN, Alignment.GOOD, HexCoord(0, 0)))
    state.add_kingdom(KingdomState(2, "Defendia", Race.HUMAN, Alignment.EVIL, HexCoord(7, 7)))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN))
    state.add_leader(_fighter(10, "Ann", 1, ann_archery))
    state.add_leader(_fighter(11, "Bob", 2, bob_archery, bob_plan))
    return state


def _search(tactics, archery, monster, seed):
    state = _world(archery)
    state.add_feature(
        Feature(1, HERE, list(FeatureType)[0], guardian_monster=monster, guardian_alignment=Alignment.EVIL,
                discovered_by_kingdom={1: 3})
    )
    result = execute_search(state, 10, SearchRequest(1, 0, tactics), random.Random(seed))
    lines = turn_report.describe_search(
        result, state=state, character_name="Ann", feature_name="Glade", rng=random.Random(2), leader_id=10
    )
    return result, lines


def _challenge(tactics, ann_archery, bob_archery, bob_plan, seed):
    state = _world(ann_archery, bob_archery, bob_plan)
    result = execute_challenge(state, 10, ChallengeRequest(11, 0, tactics), random.Random(seed))
    lines = turn_report.describe_encounter_combat(
        result, a_leader_id=10, a_name="Ann", b_name="Bob", rng=random.Random(2), state=state, b_leader_id=11
    )
    return result, lines


def _count_arrows(monkeypatch):
    """``[shot, told]``: the arrows the engine lets fly and the sentences the report writes for them."""

    counts = [0, 0]
    real_roll = encounter.roll_fire_arrow_attack

    def rolled(*args, **kwargs):
        counts[0] += 1
        return real_roll(*args, **kwargs)

    monkeypatch.setattr(encounter, "roll_fire_arrow_attack", rolled)
    for name in (
        "render_fire_arrow_attack",
    ):
        real = getattr(turn_report, name)

        def told(*args, _real=real, **kwargs):
            counts[1] += 1
            return _real(*args, **kwargs)

        monkeypatch.setattr(turn_report, name, told)
    return counts


def _plan(rng):
    return [
        SearchTactic(rng.choice([Maneuver.SHOOT] * 3 + [Maneuver.MELEE, Maneuver.FLEE]))
        for _ in range(rng.randint(0, 4))
    ]


def test_every_arrow_is_told(monkeypatch):
    counts = _count_arrows(monkeypatch)
    in_all = 0
    for seed in range(1500):
        rng = random.Random(seed)
        counts[:] = [0, 0]
        if seed % 2:
            _, lines = _search(_plan(rng), rng.choice([0, 0, 1, 3, 6]), rng.choice(list(Monster)), seed)
        else:
            result, lines = _challenge(_plan(rng), rng.choice([0, 2, 5]), rng.choice([0, 2, 5]), _plan(rng), seed)
            if not result.combat_occurred:
                continue
        in_all += counts[0]
        assert counts[1] == counts[0], (seed, lines)
    assert in_all > 1000


def test_an_order_without_any_skill_in_archery_is_told():
    for lines in (
        _search([SearchTactic(Maneuver.SHOOT)], 0, Monster.GIANT, 1)[1],
        _challenge([SearchTactic(Maneuver.SHOOT)], 0, 0, (), 1)[1],
    ):
        assert sum(NO_SKILL in line for line in lines) == 1
        assert not any("advanced to bow range" in line for line in lines[: _index(lines, NO_SKILL)])


def test_the_challenged_character_shoots_when_his_own_plan_says_so():
    plan = [SearchTactic(Maneuver.SHOOT), SearchTactic(Maneuver.MELEE)]
    for seed in range(20):
        result, _ = _challenge([SearchTactic(Maneuver.MELEE)], 0, 3, plan, seed)
        arrows = [shot.shooter for shot in result.fire_arrow_shots].count("b")
        ann_died_under_them = sum(shot.damage for shot in result.fire_arrow_shots) >= 10
        assert arrows == 3 or ann_died_under_them, seed


def test_the_challenged_character_without_skill_is_told():
    result, lines = _challenge([SearchTactic(Maneuver.MELEE)], 0, 0, [SearchTactic(Maneuver.SHOOT)], 1)

    assert not result.fire_arrow_shots
    assert lines[0] == "Bob could not Fire arrows at Ann because Bob had no skill in Archery."


def test_no_shot_for_the_challenged_character_whose_fire_order_comes_after_melee():
    plan = [SearchTactic(Maneuver.MELEE), SearchTactic(Maneuver.SHOOT)]
    result, _ = _challenge([SearchTactic(Maneuver.MELEE)], 0, 3, plan, 1)

    assert not result.fire_arrow_shots


def test_a_second_fire_order_finds_no_arrows():
    twice = [SearchTactic(Maneuver.SHOOT), SearchTactic(Maneuver.SHOOT)]
    for seed in range(40):
        for result, lines in (_search(twice, 2, Monster.GARGOYLE, seed), _challenge(twice, 2, 0, (), seed)):
            assert sum(shot.shooter == "a" for shot in result.fire_arrow_shots) <= 2, seed
            if any(marker[0] == "no_arrows" for marker in result.round_markers):
                assert any(NO_ARROWS in line for line in lines), seed


def _index(lines, text):
    return next(index for index, line in enumerate(lines) if text in line)


def test_nobody_shoots_without_an_order_of_his_own():
    shoots = lambda plan: any(t.maneuver is Maneuver.SHOOT for t in plan)
    for seed in range(400):
        rng = random.Random(seed)
        mine, theirs = _plan(rng), _plan(rng)
        result, _ = _challenge(mine, 3, 3, theirs, seed)
        sides = {shot.shooter for shot in result.fire_arrow_shots}
        assert "a" not in sides or shoots(mine), (seed, mine, theirs)
        assert "b" not in sides or shoots(theirs), (seed, mine, theirs)


def test_two_archers_on_fire_together_take_turns_and_a_dry_one_is_told():
    fire = [SearchTactic(Maneuver.SHOOT)]
    more_than_their_level = dry = 0
    for seed in range(300):
        result, lines = _challenge(fire, 1, 1, fire, seed)
        sides = [shot.shooter for shot in result.fire_arrow_shots]
        more_than_their_level += max(sides.count("a"), sides.count("b")) > 1
        if any(marker[0] == "dry" for marker in result.round_markers):
            dry += 1
            assert any("did not have enough skill in archery to fire an arrow" in line for line in lines), seed

    assert more_than_their_level and dry
