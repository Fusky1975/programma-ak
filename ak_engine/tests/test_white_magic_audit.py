"""Controllo della Magia Bianca in combattimento (2026-12-26)."""

import random

from test_mute_actions import MELEE, _duel, _search, _state

import ak_engine.turn.challenge_execution as duel
import ak_engine.turn.search_execution as search
from ak_engine.models.enums import Ability, Maneuver, Spell
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.monster import Monster
from ak_engine.report.turn_report import render_melee_attack
from ak_engine.turn.search_decode import SearchTactic
from secret_spells import learn_secret_spells

SHOOT = SearchTactic(Maneuver.SHOOT)


def _cast(spell):
    return SearchTactic(Maneuver.CAST, spell.value)


def _skills(state, leader_id, **levels):
    raw = [0] * 31
    for name, level in levels.items():
        raw[Ability[name].value * 2] = level
    state.leaders[leader_id].skills = SkillTable(raw_values=raw)


def _setup(**mine):
    state, _, _ = _state()
    _skills(state, 1, **(mine or {"WHITE": 3, "MELEE": 2}))
    _skills(state, 2, MELEE=2)
    return state


def test_words_of_healing_in_a_duel_restores_the_casters_own_maximum(monkeypatch):
    monkeypatch.setattr(duel, "arcane_valor_hit_points_bonus", lambda state, leader: 4)
    restored = []
    original = duel.words_of_healing_heal
    monkeypatch.setattr(duel, "words_of_healing_heal", lambda c, m: (restored.append(m), original(c, m))[1])
    for seed in range(1, 60):
        state = _setup(WHITE=5, MELEE=2)
        learn_secret_spells(state)
        _duel(state, [_cast(Spell.HEAL), MELEE], seed=seed)
        if restored:
            break
    assert restored and restored[0] == duel.CHARACTER_HIT_POINTS + 4


def _spiritwracked_report(monster, mine, theirs, monkeypatch):
    monkeypatch.setattr(search, "roll_monster_encounter_plan", lambda *a, **k: tuple(theirs))
    for seed in range(1, 600):
        state = _setup(WHITE=3, MELEE=2, ARCHERY=2)
        state.features[7].guardian_monster = monster
        result, lines = _search(state, mine, seed=seed)
        cast_off = any(e.spell is Spell.SPIRITWRACK and e.succeeded for e in result.cast_events)
        closed = any(m[0] == "close" and m[1] == "b" for m in result.round_markers)
        if cast_off and (closed or theirs[0].maneuver is Maneuver.CAST):
            yield "\n".join(lines)


def test_a_shot_lost_to_spiritwrack_on_the_way_to_bow_range_is_told(monkeypatch):
    lines = next(_spiritwracked_report(Monster.TITAN, [SHOOT, MELEE], [_cast(Spell.SPIRITWRACK), MELEE], monkeypatch))
    assert "Gvidon reached for a bow, but the convulsions racking his body" in lines


def test_a_spiritwracked_guardian_is_told_with_its_own_missile(monkeypatch):
    lines = next(_spiritwracked_report(Monster.R_DRAGON, [_cast(Spell.SPIRITWRACK), MELEE], [SHOOT, MELEE], monkeypatch))
    assert "the Red Dragon tried to use its flame breath, but the convulsions" in lines


def test_the_knockback_sentence_is_split_from_the_blow_as_in_the_original():
    seen = [render_melee_attack("Gvidon", "Borak", "Swang at", random.Random(seed)) for seed in range(200)]
    forced = [line for line in seen if "tactics" in line or "assault" in line]
    assert forced
    assert all("tactics.  Gvidon then" in line or "assault.  Gvidon then" in line for line in forced)


def test_a_wand_still_works_under_spiritwrack(monkeypatch):
    monkeypatch.setattr(search, "roll_monster_encounter_plan", lambda *a, **k: (_cast(Spell.SPIRITWRACK), MELEE))
    for mode in ("duel", "search"):
        for seed in range(1, 600):
            state, wand, _ = _state()
            _skills(state, 1, MELEE=2)  # no magic of his own: the wand does the casting
            _skills(state, 2, WHITE=3, MELEE=2)
            state.features[7].guardian_monster = Monster.TITAN
            mine = [MELEE, SearchTactic(Maneuver.USE_MI, wand), MELEE]  # the spell reaches him before the wand
            if mode == "duel":
                state.leaders[2].special_encounter_plan = [_cast(Spell.SPIRITWRACK), MELEE]
                result, lines = _duel(state, mine, seed=seed)
            else:
                result, lines = _search(state, mine, seed=seed)
            after = None
            for index, event in enumerate(result.cast_events):
                if event.spell is Spell.SPIRITWRACK and event.succeeded:
                    after = [e for e in result.cast_events[index + 1 :] if e.spell is Spell.FIREBALL]
                    break
            if after:
                break
        else:
            raise AssertionError(f"{mode}: no wand was used after a Spiritwrack")
        assert after[0].succeeded and not after[0].blocked
        assert "made it impossible" not in "\n".join(lines)
