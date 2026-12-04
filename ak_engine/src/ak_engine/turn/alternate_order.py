"""The alternative order the computer gives a character whose order cannot be carried out (rulebook [2.2]).

"Può darsi che un personaggio non possa eseguire un ordine impartitogli, per esempio Recruit se non ci sono in quel
momento nel tesoro abbastanza pezzi d'oro.  In questo caso il computer genererà automaticamente un ordine alternativo,
di solito un Practice riferito a qualche Talento in cui il personaggio possiede una buona potenzialità oppure un
Practice in Tactics se si trova al comando di un esercito."

The real reports tell it right after the refusal: "Marlboro could not recruit Garrison in Chirfa because Uga-Buga Makumb
does not own that province, and mercenaries weren't available.  So, Marlboro worked hard on his Navigation but was
thwarted in his efforts."  Today only a Recruit that recruited nothing gets one (``RecruitExecutionResult.carried_out``).
"""

from __future__ import annotations

import random

from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import GameState
from ak_engine.models.map import Terrain
from ak_engine.models.plan import PlanPhase


def alternate_practice_ability(state: GameState, leader_id: int, label: str) -> Ability:
    """Tactics (Naval at sea) for a character who leads an army; otherwise the Talent with the most aptitude left to
    grow into (ties at random, from a stream of its own so the draw never shifts the turn's other dice)."""

    leader = state.leaders[leader_id]
    if state.armies_commanded_by(leader_id):
        province = state.provinces.get(leader.location)
        at_sea = province is not None and province.effective_terrain() is Terrain.SEA
        return Ability.NAVAL if at_sea else Ability.TACTICAL
    if leader.skills is None:
        return Ability.TACTICAL

    def room(ability: Ability) -> tuple[int, int]:
        skill, aptitude = leader.skills.pair_for_ability(ability)
        return (aptitude - skill if aptitude > skill else 0, aptitude)

    best = max(room(ability) for ability in Ability)
    candidates = sorted((ability for ability in Ability if room(ability) == best), key=lambda a: a.value)
    stream = random.Random(f"alternate:{state.game_number}:{state.turn_number}:{leader_id}:{label}")
    return stream.choice(candidates)


def alternate_practice_phase(state: GameState, leader_id: int, label: str) -> PlanPhase:
    return PlanPhase(label=label, action=ActionCode.PRACTICE, obj=alternate_practice_ability(state, leader_id, label).value, extra=[])
