"""A secret spell needs its own special ability, whatever the caster's skill (the original's ``ssdex``/``Has_SA``)."""

import pytest

from ak_engine.models.advanced_ability import ADVANCED_ABILITY_GRANTS_SPELL, SECRET_SPELLS, knows_spell
from ak_engine.models.enums import Spell
from ak_engine.webapp.moves_compose import cast_spell_options, spell_options

from secret_spells import learn_secret_spells
from test_cast_refusals import HERE, _cast, _number, _play, _world
from test_white_magic_audit import MELEE, _duel, _search, _setup
from test_white_magic_audit import _cast as _tactic


def test_each_secret_spell_has_its_own_ability():
    assert len(SECRET_SPELLS) == 10
    state = _world(WHITE=9)
    leader = state.leaders[1]
    for spell in SECRET_SPELLS:
        assert not knows_spell(leader, spell)
    for ability, spell in ADVANCED_ABILITY_GRANTS_SPELL.items():
        leader.advanced_abilities.add(ability)
        assert knows_spell(leader, spell)
    assert knows_spell(state.leaders[2], Spell.HOLY_SYMBOL)  # an ordinary spell needs none


@pytest.mark.parametrize("knows", [False, True])
def test_an_action_cast_of_a_secret_spell(knows):
    state = _world(ELEMENTAL=9)
    if knows:
        learn_secret_spells(state)
    lines = "\n".join(_play(state, _cast(Spell.MYSTIC_WINDS, 1)))
    assert ("beyond" not in lines) == knows


@pytest.mark.parametrize("fight", [_duel, _search])
def test_a_secret_combat_spell_without_the_ability(fight):
    state = _setup(WHITE=9, MELEE=2)
    _, told = fight(state, [_tactic(Spell.HEAL), MELEE], seed=1)
    lines = "\n".join(told)
    assert "Words of Healing, a spell which was beyond" in lines


def test_the_compose_menus_offer_only_the_secret_spells_known():
    state = _world(WHITE=9, ELEMENTAL=9)
    for options, spell in ((spell_options, Spell.HEAL), (cast_spell_options, Spell.MYSTIC_WINDS)):
        assert int(spell) not in [value for value, _ in options(state, 1)]
        assert int(spell) in [value for value, _ in options()]
    learn_secret_spells(state)
    assert int(Spell.HEAL) in [value for value, _ in spell_options(state, 1)]
    assert int(Spell.MYSTIC_WINDS) in [value for value, _ in cast_spell_options(state, 1)]
