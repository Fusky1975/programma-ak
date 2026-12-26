"""A secret spell is known only by the holder of its own special ability: this gives a test caster all of them."""

from ak_engine.models.advanced_ability import ADVANCED_ABILITY_GRANTS_SPELL


def learn_secret_spells(state_or_leader) -> None:
    leaders = state_or_leader.leaders.values() if hasattr(state_or_leader, "leaders") else [state_or_leader]
    for leader in leaders:
        for ability in ADVANCED_ABILITY_GRANTS_SPELL:
            leader.advanced_abilities.add(ability)
