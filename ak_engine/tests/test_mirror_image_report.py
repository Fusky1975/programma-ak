"""Mirror Image Phantasm in the report (playtest 0__ T3, King 4: Alain against a Renegade Illusionist): the illusion is the image of the
VICTIM, it fights him while the caster concentrates, and the whole fight is told (SE3__T6.K8, SE3__T7.K7)."""

from __future__ import annotations

import random

from ak_engine.models.enums import Spell
from ak_engine.report.turn_report import describe_illusion_log, render_combat_spell_cast
from ak_engine.turn.encounter import Combatant, MeleeSwing, MirrorImageIntelligenceTier, resolve_mirror_image_duel


def test_the_illusion_is_an_image_of_the_victim_not_of_the_caster():
    texts = {
        render_combat_spell_cast("the Renegade Illusionist", "Alain", Spell.MIRROR_IMAGE, 0, random.Random(seed)) for seed in range(30)
    }
    assert all("of Alain" in text for text in texts), texts
    assert not any("of the Renegade Illusionist" in text for text in texts)


def test_the_duel_logs_every_round_and_how_it_ended():
    caster = Combatant("Caster", melee_skill=1, hit_points=10)
    victim = Combatant("Victim", melee_skill=1, hit_points=10)
    log: list = []

    resolve_mirror_image_duel(caster, victim, MirrorImageIntelligenceTier.MEDIUM_HUMAN, 1, random.Random(3), log=log)

    assert log and log[-1][0] == "end"
    assert any(entry[0] == "round" for entry in log) or log[-1][1] == "disbelieved"


def test_the_log_is_told_with_the_illusion_of_the_victim_and_his_disbelief():
    log = (
        ("round", 1, (MeleeSwing("a", True, 4), MeleeSwing("b", False, 0))),
        ("end", "disbelieved"),
    )

    lines = describe_illusion_log(log, "the Renegade Illusionist", "Alain", random.Random(1))

    text = " ".join(lines)
    assert "of Alain" in text and "rushed into melee" in text or "charged into melee" in text
    assert "4 " in text  # the illusion's blow on Alain
    assert "Alain disbelieved" in text and "faded away" in text


def test_an_illusion_that_beats_the_victim_turns_on_its_master():
    log = (("round", 1, (MeleeSwing("a", True, 9),)), ("end", "opponent_down"), ("round", 2, (MeleeSwing("a", False, 0),)), ("end", "caster_disbelieved"))

    text = " ".join(describe_illusion_log(log, "Gladstone", "Isis", random.Random(2)))

    assert "switched targets and now attacked its master" in text
    assert "Gladstone disbelieved" in text


def test_a_wandering_illusionist_mirror_image_is_told_end_to_end():
    """The Renegade Illusionist of the playtest: Mirror Image, Invisibility, Psychic Blast, then melee."""

    from unittest.mock import patch

    from test_random_encounter_execution import HOME, _base_state, _hero, _plan

    from ak_engine.models.enums import ActionCode, Maneuver
    from ak_engine.models.monster import Monster
    from ak_engine.models.plan import PlanPhase
    from ak_engine.report.turn_report import describe_random_encounter
    from ak_engine.turn import random_encounter_execution as rex
    from ak_engine.turn.search_decode import SearchTactic

    monster_plan = (
        SearchTactic(Maneuver.CAST, Spell.MIRROR_IMAGE.value), SearchTactic(Maneuver.CAST, Spell.INVISIBILITY.value),
        SearchTactic(Maneuver.CAST, Spell.PSYCHIC_BLAST.value), SearchTactic(Maneuver.MELEE),
    )
    state = _base_state()
    leader = _hero()
    leader.name = "Alain"
    state.add_leader(leader)
    with patch.object(rex, "terrain_roll", return_value=True), patch.object(rex, "select_random_monster", return_value=Monster.ILL_MAGE), patch.object(
        rex, "is_patrol_framing", return_value=False
    ), patch.object(rex, "roll_monster_encounter_plan", return_value=monster_plan), patch.object(
        rex, "_without_magic_most_of_the_time", side_effect=lambda plan, _rng: plan
    ):
        result = rex.resolve_random_encounter(state, 1, HOME, _plan(PlanPhase("P0", ActionCode.LMOVE, 0)), check_escort=True, rng=random.Random(1))

    lines = describe_random_encounter(result, state, "Alain", random.Random(1))
    text = " ".join(lines)

    assert "of Alain sprang into existence" in text  # the victim's image, not the illusionist's
    assert any(word in text for word in ("rushed into melee", "charged into melee"))
    assert "Alain disbelieved" in text or "switched targets" in text or "dissipated" in text
    assert "the Renegade Illusionist cast" in text or "the Renegade Illusionist chanted" in text  # "the" before the monster
