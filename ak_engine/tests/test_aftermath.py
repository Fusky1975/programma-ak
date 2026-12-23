from __future__ import annotations

import random

import pytest

from ak_engine.turn.aftermath import (
    FORMATION_DIVISOR,
    base_quality_change_percent,
    decline_chance,
    improve_chance,
    quality_gain_merit_multiplier,
    roll_quality_change,
)
from ak_engine.turn.combat import Quality


def test_improve_chance_decreases_as_quality_rises():
    assert improve_chance(Quality.DEPLETED) > improve_chance(Quality.VETERAN)
    assert improve_chance(Quality.ELITE) == 0.0


def test_decline_chance_decreases_as_quality_rises():
    assert decline_chance(Quality.GREEN) > decline_chance(Quality.CRACK)
    assert decline_chance(Quality.DEPLETED) == 0.0


def test_winner_improves_when_roll_succeeds():
    rng = random.Random()
    rng.random = lambda: 0.0
    assert roll_quality_change(Quality.AVERAGE, rng, is_winner=True) == Quality.VETERAN


def test_winner_stays_same_when_roll_fails():
    rng = random.Random()
    rng.random = lambda: 0.99
    assert roll_quality_change(Quality.AVERAGE, rng, is_winner=True) == Quality.AVERAGE


def test_winner_cannot_exceed_elite():
    rng = random.Random()
    rng.random = lambda: 0.0
    assert roll_quality_change(Quality.ELITE, rng, is_winner=True) == Quality.ELITE


def test_druid_led_green_unit_has_reduced_improve_chance():
    # Phase 372: improve_chance(GREEN, front) = base_quality_change_percent
    # (GREEN=1, divisor=1) = 60 >> max(0,1+1-2) = 60 >> 0 = 0.60; druid-led
    # multiplier for GREEN is 0.60 -> 0.36. A roll of 0.5 clears the
    # unmodified chance but not the druid-led one.
    rng = random.Random()
    rng.random = lambda: 0.5

    unmodified = roll_quality_change(Quality.GREEN, rng, is_winner=True)
    druid_led = roll_quality_change(Quality.GREEN, rng, is_winner=True, led_by_insufficient_druid=True)

    assert unmodified == Quality.AVERAGE
    assert druid_led == Quality.GREEN


def test_druid_penalty_follows_the_rank_fought_as_not_the_base_rank():
    # Rulebook [7.5]: "If it fought as a Green or Depleted unit because of
    # insufficient Druidic ability, it has 60% and 20% of the normal chance".
    # An Average unit that fought as Green gets the Green 60%: its normal
    # chance is 60 >> 1 = 0.30, so 0.18. A roll of 0.25 clears the plain 0.30
    # but not 0.18.
    rng = random.Random()
    rng.random = lambda: 0.25

    plain = roll_quality_change(Quality.AVERAGE, rng, is_winner=True)
    penalized = roll_quality_change(
        Quality.AVERAGE, rng, is_winner=True, led_by_insufficient_druid=True, druid_fought_as=Quality.GREEN
    )

    assert plain == Quality.VETERAN
    assert penalized == Quality.AVERAGE


def test_druid_penalty_for_a_unit_that_fought_as_depleted_is_twenty_percent():
    # A Green unit (normal chance 0.60) that fought as Depleted: 0.60 * 0.20 = 0.12.
    rng = random.Random()
    rng.random = lambda: 0.2

    assert roll_quality_change(Quality.GREEN, rng, is_winner=True) == Quality.AVERAGE
    assert (
        roll_quality_change(Quality.GREEN, rng, is_winner=True, led_by_insufficient_druid=True, druid_fought_as=Quality.DEPLETED)
        == Quality.GREEN
    )


def test_druid_penalty_does_not_apply_when_the_unit_still_fought_above_green():
    # An Elite unit with a shortfall of 1 still fought as Crack: no 60%/20% rule.
    rng = random.Random()
    rng.random = lambda: 0.0

    assert (
        roll_quality_change(Quality.AVERAGE, rng, is_winner=True, led_by_insufficient_druid=True, druid_fought_as=Quality.AVERAGE)
        == Quality.VETERAN
    )


def test_loser_that_retreated_may_decline():
    rng = random.Random()
    rng.random = lambda: 0.0
    assert roll_quality_change(Quality.AVERAGE, rng, is_winner=False, retreated=True) == Quality.GREEN


def test_loser_that_retreated_cannot_go_below_depleted():
    rng = random.Random()
    rng.random = lambda: 0.0
    assert roll_quality_change(Quality.DEPLETED, rng, is_winner=False, retreated=True) == Quality.DEPLETED


def test_loser_that_did_not_retreat_can_improve_or_decline():
    rng = random.Random()

    rng.random = lambda: 0.0
    declined = roll_quality_change(Quality.AVERAGE, rng, is_winner=False, retreated=False)
    assert declined == Quality.GREEN

    rng.random = lambda: 0.99
    unchanged = roll_quality_change(Quality.AVERAGE, rng, is_winner=False, retreated=False)
    assert unchanged == Quality.AVERAGE


# -- Phase 350: the confirmed AK.EXE/AK.OVR quality-change formula --------


def test_base_quality_change_percent_matches_the_source_table():
    # Source: base_percent_table, one row per formation depth, indexed
    # by Quality's own 0-5 ordinal (Depleted..Elite).
    table = {
        "front": [0.60, 0.60, 0.30, 0.15, 0.07, 0.03],
        "second": [0.60, 0.30, 0.15, 0.07, 0.03, 0.01],
        "third": [0.15, 0.07, 0.03, 0.01, 0.0, 0.0],
        "fourth_and_later": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    }
    for depth, expected_row in table.items():
        divisor = FORMATION_DIVISOR[depth]
        for quality, expected in zip(Quality, expected_row):
            assert base_quality_change_percent(quality, divisor) == pytest.approx(expected), (depth, quality)


def test_quality_gain_merit_multiplier_matches_the_source_table():
    assert quality_gain_merit_multiplier(0) == 1.0
    assert quality_gain_merit_multiplier(5) == 1.0
    assert quality_gain_merit_multiplier(-1) == 0.6
    assert quality_gain_merit_multiplier(-2) == 0.2
    assert quality_gain_merit_multiplier(-3) == 0.0
    assert quality_gain_merit_multiplier(-10) == 0.0


# -- Phase 372: the real formula wired into improve_chance/decline_chance/
# roll_quality_change ------------------------------------------------------


def test_decline_chance_uses_the_real_formula_by_formation_depth():
    # AVERAGE (ordinal 2): front 60>>1=30%, second 60>>2=15%, third
    # 60>>4=3%, fourth_and_later 60>>8=0%.
    assert decline_chance(Quality.AVERAGE, FORMATION_DIVISOR["front"]) == pytest.approx(0.30)
    assert decline_chance(Quality.AVERAGE, FORMATION_DIVISOR["second"]) == pytest.approx(0.15)
    assert decline_chance(Quality.AVERAGE, FORMATION_DIVISOR["third"]) == pytest.approx(0.03)
    assert decline_chance(Quality.AVERAGE, FORMATION_DIVISOR["fourth_and_later"]) == 0.0


def test_decline_chance_defaults_to_front_line():
    assert decline_chance(Quality.AVERAGE) == decline_chance(Quality.AVERAGE, FORMATION_DIVISOR["front"])


def test_improve_chance_scales_by_the_real_merit_multiplier():
    # The source's AVERAGE front base is 30% (x1.25 since the 2026-12-17 ruling, see below) -- score>=0 keeps it, -1/-2
    # scale it down by the source's own gain_merit_multiplier, -3-or-worse zeroes it. Checked on GREEN, which has no bonus.
    front = FORMATION_DIVISOR["front"]
    assert improve_chance(Quality.GREEN, front, score=0) == pytest.approx(0.60)
    assert improve_chance(Quality.GREEN, front, score=-1) == pytest.approx(0.36)
    assert improve_chance(Quality.GREEN, front, score=-2) == pytest.approx(0.12)
    assert improve_chance(Quality.GREEN, front, score=-3) == 0.0


def test_the_average_to_veteran_step_is_a_quarter_easier_than_the_original_formula_and_only_that_step():
    # User ruling 2026-12-17: 30% -> 37.5% in the front line (the second and third line keep their 15% / 3%).
    front, second, third = FORMATION_DIVISOR["front"], FORMATION_DIVISOR["second"], FORMATION_DIVISOR["third"]
    assert improve_chance(Quality.AVERAGE, front) == pytest.approx(0.375)
    assert improve_chance(Quality.AVERAGE, front, score=-1) == pytest.approx(0.375 * 0.6)
    # every other step, and the chance to fall, are the original ones
    assert improve_chance(Quality.GREEN, front) == pytest.approx(0.60)
    assert improve_chance(Quality.CRACK, front) == pytest.approx(0.07)
    assert decline_chance(Quality.AVERAGE, front) == pytest.approx(0.30)


def test_the_veteran_to_crack_step_is_seventeen_and_a_half_percent_in_the_front_line_only():
    # User ruling 2026-12-23: 15% -> 17.5%; the second and third line keep 7% / 1%, and falling is as before.
    front, second, third = FORMATION_DIVISOR["front"], FORMATION_DIVISOR["second"], FORMATION_DIVISOR["third"]
    assert improve_chance(Quality.VETERAN, front) == pytest.approx(0.175)
    assert improve_chance(Quality.VETERAN, front, score=-1) == pytest.approx(0.175 * 0.6)
    assert improve_chance(Quality.VETERAN, second) == pytest.approx(0.07)
    assert improve_chance(Quality.VETERAN, third) == pytest.approx(0.01)
    assert decline_chance(Quality.VETERAN, front) == pytest.approx(0.15)


def test_improve_chance_stays_zero_at_elite_regardless_of_score():
    assert improve_chance(Quality.ELITE, FORMATION_DIVISOR["front"], score=5) == 0.0


def test_roll_quality_change_threads_formation_divisor_into_the_winner_roll():
    # AVERAGE front improve chance is 30%; second-line is 15% -- a roll of
    # 0.20 clears the front-line chance but not the second-line one.
    rng = random.Random()
    rng.random = lambda: 0.20

    front = roll_quality_change(Quality.AVERAGE, rng, is_winner=True, formation_divisor=FORMATION_DIVISOR["front"])
    second = roll_quality_change(Quality.AVERAGE, rng, is_winner=True, formation_divisor=FORMATION_DIVISOR["second"])

    assert front == Quality.VETERAN
    assert second == Quality.AVERAGE


def test_roll_quality_change_threads_score_into_the_winner_roll():
    # AVERAGE front improve chance is 30% at score=0, 6% at score=-2 --
    # a roll of 0.10 clears the first but not the second.
    rng = random.Random()
    rng.random = lambda: 0.10

    neutral_score = roll_quality_change(Quality.AVERAGE, rng, is_winner=True, score=0)
    low_score = roll_quality_change(Quality.AVERAGE, rng, is_winner=True, score=-2)

    assert neutral_score == Quality.VETERAN
    assert low_score == Quality.AVERAGE


def test_the_veteran_bonus_is_for_the_front_line_only_and_a_rear_unit_needs_to_have_taken_part():
    # User ruling 2026-12-17: second / third line keep the original 15% / 3% (no bonus), and only if the unit took part
    # (outflanked, or flew over / dived under the enemy's line); an idle one has no chance at all.
    second, third = FORMATION_DIVISOR["second"], FORMATION_DIVISOR["third"]
    assert improve_chance(Quality.AVERAGE, second) == pytest.approx(0.15)
    assert improve_chance(Quality.AVERAGE, third) == pytest.approx(0.03)
    assert improve_chance(Quality.AVERAGE, second, engaged=False) == 0.0
    assert improve_chance(Quality.GREEN, third, engaged=False) == 0.0
    # the front line never depends on it
    assert improve_chance(Quality.AVERAGE, FORMATION_DIVISOR["front"], engaged=False) == pytest.approx(0.375)
