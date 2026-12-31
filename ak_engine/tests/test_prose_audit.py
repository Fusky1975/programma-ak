"""Writing defects found by reading the reports the engine produces (2026-12-04 prose audit)."""

from __future__ import annotations

import random
import re

from ak_engine.models.office import OFFICE_TITLE_DESCRIPTION, Office
from ak_engine.report.prose import render
from ak_engine.report.turn_report import _FRUMOR_ITEM_TEMPLATES, _to_first_person
from ak_engine.turn.battle_luck import CLUCK2_TEMPLATE, render_cluck_event


def test_the_rumor_that_some_say_starts_its_sentence_with_a_capital():
    template = next(t for t in _FRUMOR_ITEM_TEMPLATES if "maintain" in t)
    assert "They/RSome say/Rmaintain" in template
    for seed in range(40):
        text = render(template, {"<": "Aldo", "&": "Cave", "$": "Kalabo", "#": "3", "§": "Cave", "\\": "Excalibur"}, rng=random.Random(seed))
        assert not re.search(r"[.!?] (some|they)\b", text)


def test_the_commander_who_picks_up_a_weapon_has_a_possessive_not_a_stray_marker():
    for seed in range(60):
        text = render_cluck_event(24, "the 5th Legion", random.Random(seed), secondary=True)
        assert ">" not in text
    texts = {render_cluck_event(24, "the 5th Legion", random.Random(seed), secondary=True) for seed in range(60)}
    assert any("his pike" in t or "his sword" in t for t in texts)


def test_the_supreme_commander_rallies_them_to_an_excellent_effort_not_a_excellent():
    for seed in range(80):
        text = render(CLUCK2_TEMPLATE[33], {"=": "the 5th Legion"}, rng=random.Random(seed))
        assert "a excellent" not in text


def test_the_chameleon_text_has_no_doubled_if():
    assert "if if" not in OFFICE_TITLE_DESCRIPTION[Office.ILLUS_MAGE]


def test_a_sentence_that_opens_with_the_writers_possessive_starts_with_a_capital_in_his_own_letter():
    assert _to_first_person("Kahn's forces took Rejaf.", "Kahn") == "My forces took Rejaf."
    assert _to_first_person("A horde invaded X (#6).  Kahn's forces took Rejaf.", "Kahn").endswith("My forces took Rejaf.")
    assert _to_first_person("Then Kahn's men left.", "Kahn") == "Then my men left."


def test_every_guardian_offer_reads_cleanly_whatever_the_dice_say():
    from ak_engine.models.treasure import Treasure
    from ak_engine.report.turn_report import render_guardian_talk_offer
    from ak_engine.turn.encounter import MONSTER_TALK_OFFER_TEXT, MonsterTalkReply

    for reply in MONSTER_TALK_OFFER_TEXT:
        if reply in (MonsterTalkReply.R_RIDDLE, MonsterTalkReply.R_VISIT):
            continue  # told by their own renderers (a riddle, a place to visit)
        for seed in range(25):
            lines = render_guardian_talk_offer(
                "Aldo", "Troll", reply, province_name="Wrangell", treasure_name="Excalibur", feature_name="Cave",
                rng=random.Random(seed), target_name="Bruno", price=100, required_name="Holy Grail",
            )
            text = " ".join(lines)
            assert not re.search(r"\b[Aa] [aeiou]\w+", text) or re.search(r"\b[Aa] (one|unique|useful|usual|university|uniform|union)", text), (reply, text)
            assert not re.search(r"[.!?]\"? [a-z]", text), (reply, text)
            assert "⟦" not in text and "^A" not in text, (reply, text)


def test_the_deferred_article_of_a_quest_text_is_decided_after_its_choices_are_made():
    from ak_engine.report.turn_report import _resolve_ctrl_a_markers

    template = _resolve_ctrl_a_markers("I have ⟦CTRL-A:a/an⟧ terrible/Rexcruciating pain.", defer=True)
    outs = {render(template, {}, rng=random.Random(seed)) for seed in range(30)}
    assert outs == {"I have a terrible pain.", "I have an excruciating pain."}


def test_a_name_that_already_has_its_article_does_not_get_a_second_one():
    assert render("< entered the & warily.", {"<": "Aldo", "&": "the Daedalus Sea"}) == "Aldo entered the Daedalus Sea warily."


def test_a_hero_tells_his_own_possessions_with_my():
    assert _to_first_person("Indra gathered her courage and her wits and entered the Uman.", "Indra") == (
        "I gathered my courage and my wits and entered the Uman."
    )
    assert _to_first_person("And so it was that Indra met her unseemly end.", "Indra").endswith("that I met my unseemly end.")
    # the writer's own blow: his sword (2026-12-16, SE0__T2.K3: "I swang at the Red Dragon but her sword whiffed")
    assert _to_first_person("Indra swang at the Succubus but her sword whiffed.", "Indra") == "I swang at the Succubus but my sword whiffed."
    # somebody else's pronoun is left alone (real letter: "Mbaba treacherously thrust at me but her sword whiffed")
    assert _to_first_person("Mbaba treacherously thrust at Indra but her sword whiffed.", "Indra") == "Mbaba treacherously thrust at me but her sword whiffed."


def test_verbs_agree_with_the_writers_i_in_his_own_letter():
    quest = "(The Gods will deem this quest accomplished if Aldo finds and kills Enlil and returns to Fulfill the quest."
    assert _to_first_person(quest, "Aldo") == "(The Gods will deem this quest accomplished if I find and kill Enlil and return to Fulfill the quest."
    assert _to_first_person("Aldo estimates Enlil to be about 6 provinces away.", "Aldo") == "I estimate Enlil to be about 6 provinces away."
    assert _to_first_person("Aldo was in X and Aldo has a sword.", "Aldo") == "I was in X and I have a sword."
    assert _to_first_person("Aldo kills the Imp, and the Imp flees.", "Aldo") == "I kill the Imp, and the Imp flees."


def test_a_sea_that_already_carries_its_article_is_not_given_another():
    from ak_engine.report.turn_report import _with_the

    assert _with_the("the Sixth Sea") == "the Sixth Sea"
    assert _with_the("Cave") == "the Cave"


def test_the_quest_texts_close_every_parenthesis_they_open():
    from ak_engine.turn.encounter import MONSTER_TALK_OFFER_TEXT

    for reply, text in MONSTER_TALK_OFFER_TEXT.items():
        assert text.count("(") == text.count(")"), reply


def test_a_riddle_posed_by_a_guardian_closes_its_quotation():
    from ak_engine.models.treasure import Treasure
    from ak_engine.report.turn_report import QUEST_RIDDLE_TEXT, render_guardian_poses_riddle

    for riddle in QUEST_RIDDLE_TEXT:
        assert render_guardian_poses_riddle("Sphinx", riddle).count('"') % 2 == 0, riddle


def test_a_quest_text_leaves_no_marker_unresolved():
    from ak_engine.report.turn_report import QUEST_VISIT_TEXT, render_guardian_proposes_quest_location

    for item in QUEST_VISIT_TEXT:
        text = render_guardian_proposes_quest_location("the Dragon", item)
        assert not re.search(r"\[1|\]|⟦|\^A", text), (item, text)


def test_the_guardian_that_runs_away_starts_its_sentence_with_a_capital():
    from ak_engine.report.turn_report import render_monster_fled

    for seed in range(20):
        assert render_monster_fled("the Bigfoot", "King2", random.Random(seed))[0].isupper()


def test_one_point_is_singular_and_other_numbers_are_not():
    assert render("x doing 1 points of damage.", {}) == "x doing 1 point of damage."
    assert render("x scored 1 damage points on y", {}) == "x scored 1 damage point on y"
    assert render("x 11 points of damage, 2 points, 1.1 points, 21 damage points", {}) == "x 11 points of damage, 2 points, 1.1 points, 21 damage points"


def test_the_text_the_original_got_wrong_is_corrected():
    from ak_engine.models.monster import MONSTER_DESCRIPTION, Monster
    from ak_engine.models.treasure import TREASURE_NAME, Treasure

    assert "an strong" not in MONSTER_DESCRIPTION[Monster.MINOTAUR]
    assert TREASURE_NAME[Treasure.QUEST_GODS_FULFILL] == "The Fulfilled Gods Quest"


def test_the_writer_who_dies_says_thus_did_i_die_in_his_own_letter():
    # Real letter (SE3__T8.K1, Gladstone): "Thus did I die, a brave end by any standard." -- the name after "did" is the
    # subject of the inversion, so it becomes "I", not "me".
    from ak_engine.report.turn_report import _to_first_person

    assert _to_first_person("Thus did Guerin die, a defiant death by any standard.", "Guerin") == (
        "Thus did I die, a defiant death by any standard."
    )
    assert _to_first_person("Thus did Guerin finally die, a brave end by any standard.", "Guerin").startswith(
        "Thus did I finally die"
    )
    # as an object he is still "me"
    assert _to_first_person("Isis swang at Guerin and missed.", "Guerin") == "Isis swang at me and missed."


def test_recruiting_for_oneself_is_told_as_for_my_army():
    line = "Hope enlisted enough men in Allosia to create the 278th Eagles for the army of {}."

    assert _to_first_person(line.format("Hope"), "Hope") == (
        "I enlisted enough men in Allosia to create the 278th Eagles for my army."
    )
    # Raised for someone else: the name stays.
    assert _to_first_person(line.format("Ningarl"), "Hope").endswith("for the army of Ningarl.")
