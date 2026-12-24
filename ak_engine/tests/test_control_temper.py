import random

from ak_engine.models.temper import Temper
from ak_engine.report.turn_report import render_control_temper
from ak_engine.turn.encounter import (
    Combatant,
    apply_temper_melee_setup,
    control_temper_adjust,
    resolve_melee_duel,
    take_temper_switches,
    _character_flees_before_swinging,
)


def _holder(temper=Temper.BRAVE, **kwargs):
    return Combatant(name="Aldric", temper=temper, has_control_temper_ability=True, **kwargs)


def test_a_holder_turns_berserk_as_the_fight_starts_and_rolls_rage_once():
    for seed in range(50):
        holder, other = _holder(Temper.CAUTIOUS), Combatant(name="Borin")
        apply_temper_melee_setup(holder, other, random.Random(seed))
        assert holder.temper is Temper.BERSERK
        assert 11 <= holder.hit_points <= 14
        entries = take_temper_switches(holder, other)
        assert [(e.attacker, e.temper_switch) for e in entries] == [("a", Temper.BERSERK)]
        assert take_temper_switches(holder, other) == []


def test_a_berserk_holder_says_nothing_at_the_start():
    holder, other = _holder(Temper.BERSERK), Combatant(name="Borin")
    apply_temper_melee_setup(holder, other, random.Random(1))
    assert holder.hit_points <= 14 and take_temper_switches(holder, other) == []


def test_against_an_even_brave_opponent_he_turns_cautious_before_the_blow():
    holder, other = _holder(), Combatant(name="Borin", temper=Temper.BRAVE)
    rng = random.Random(1)
    apply_temper_melee_setup(holder, other, rng)
    take_temper_switches(holder, other)
    control_temper_adjust(holder, other)
    assert holder.temper is Temper.CAUTIOUS
    assert [e.temper_switch for e in take_temper_switches(holder, other)] == [Temper.CAUTIOUS]
    # The hit terms are those of a fresh Cautious v Brave fight.
    fresh, fresh_other = Combatant(name="x", temper=Temper.CAUTIOUS), Combatant(name="y", temper=Temper.BRAVE)
    apply_temper_melee_setup(fresh, fresh_other, random.Random(1))
    assert holder.offensive_hit_multiplier == round(fresh.offensive_hit_multiplier, 6)
    assert other.offensive_hit_multiplier == round(fresh_other.offensive_hit_multiplier, 6)


def test_an_overwhelmed_holder_takes_the_temper_that_hits_most_often():
    # Elan adds 10 points to a small chance: the original's weight for the Cowardly never makes up for it.
    holder = _holder(melee_skill=0)
    other = Combatant(name="Titan", melee_skill=4, offensive_hit_multiplier=1.45)
    apply_temper_melee_setup(holder, other, random.Random(1))
    control_temper_adjust(holder, other)
    assert holder.temper is Temper.BRAVE


def test_a_crushing_holder_stays_berserk():
    holder = _holder(melee_skill=4, offensive_hit_multiplier=1.45)
    other = Combatant(name="Rat", melee_skill=0, temper=Temper.COWARDLY)
    apply_temper_melee_setup(holder, other, random.Random(1))
    control_temper_adjust(holder, other)
    assert holder.temper is Temper.BERSERK


def test_without_the_ability_nothing_changes():
    holder, other = Combatant(name="Aldric", temper=Temper.BRAVE), Combatant(name="Borin")
    apply_temper_melee_setup(holder, other, random.Random(1))
    control_temper_adjust(holder, other)
    assert holder.temper is Temper.BRAVE and take_temper_switches(holder, other) == []


def test_the_melee_log_tells_the_switches_in_order():
    holder, other = _holder(), Combatant(name="Borin", temper=Temper.BRAVE)
    result = resolve_melee_duel(holder, other, random.Random(3))
    switches = [s for s in result.melee_swings if s.temper_switch is not None]
    assert [s.temper_switch for s in switches][:2] == [Temper.BERSERK, Temper.CAUTIOUS]
    assert result.melee_swings[0].temper_switch is Temper.BERSERK
    assert all(not s.hit and s.damage == 0 and s.attacker == "a" for s in switches)


def test_a_berserk_holder_turns_cautious_to_run_away():
    for seed in range(200):
        holder = _holder(Temper.BERSERK, flees_like_a_character=True, flight_base_chance=0.5)
        other = Combatant(name="Titan", melee_damage_range=(8, 12))
        rng = random.Random(seed)
        apply_temper_melee_setup(holder, other, rng)
        holder.last_checked_hit_points = holder.hit_points
        holder.hit_points = 2
        outcome = _character_flees_before_swinging(holder, other, rng)
        if outcome:
            assert holder.temper is Temper.CAUTIOUS
            assert [e.temper_switch for e in take_temper_switches(holder, other)] == [Temper.CAUTIOUS]
            return
    raise AssertionError("never tried to run")


def test_the_sentence_is_the_original_one():
    line = render_control_temper("Aldric", Temper.CAUTIOUS, random.Random(1))
    assert "special Control Temper ability" in line and "Cautious temper" in line and "Aldric" in line
    assert line.startswith(("Using", "Remembering"))
