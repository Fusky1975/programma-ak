"""What one character makes of another's Alignment and Temper after a Talk or a Trail.

User ruling 2026-12-24: it is an estimate (``REPORTS.PAS Align_Est``/``Temper_Est``, as a Hire or a Spy order gives),
exact for the Psychic Mage, for the "Know Alignment" talent (Alignment only), or when the roll of 10% for each Spy level
comes off (the roll that already made a Trail's other information exact, user ruling 2026-12-23).
"""

from __future__ import annotations

import random

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import Alignment
from ak_engine.models.enums import Ability
from ak_engine.models.game_state import GameState, LeaderState
from ak_engine.models.office import Office
from ak_engine.models.temper import Temper
from ak_engine.turn.discovery_effects import effective_skill_level
from ak_engine.turn.intelligence_estimate import estimate_alignment, estimate_temper
from ak_engine.turn.office_holder import resolve_office_holder

SPY_EXACT_CHANCE_PER_LEVEL = 0.10


def spy_exact_roll(state: GameState, observer: LeaderState, rng: random.Random) -> bool:
    chance = SPY_EXACT_CHANCE_PER_LEVEL * effective_skill_level(state, observer, Ability.SPY)
    return chance > 0 and rng.random() < chance  # no roll without Spy: nothing to draw


def sensed_traits(
    state: GameState, observer: LeaderState, target: LeaderState, *, spy_exact: bool
) -> tuple[Alignment | None, Temper | None]:
    mage = resolve_office_holder(state, Office.PSYCHIC_MAGE)
    exact = spy_exact or (mage is not None and mage.leader_id == observer.leader_id)
    alignment = target.alignment
    if alignment is not None:
        alignment = estimate_alignment(
            alignment,
            target.leader_id,
            observer.leader_id,
            perfect=exact or AdvancedAbility.KNOW_ALIGNMENT_TALENT in observer.advanced_abilities,
        )
    temper = target.temper
    if temper is not None:
        temper = estimate_temper(temper, target.leader_id, observer.birth_x or 0, perfect=exact)
    return alignment, temper
