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


def alternate_word(state: GameState, leader_id: int, label: str, action: ActionCode) -> str:
    """The word the real reports put before the substitute Practice: always "So," after a Recruit, "Instead," or "So," after a
    Move ("...thwarted the move.  Instead, I practiced my Tactics diligently", "...  So, I worked hard on my Archery")."""

    if action is not ActionCode.LMOVE:
        return "So,"
    stream = random.Random(f"alternate-word:{state.game_number}:{state.turn_number}:{leader_id}:{label}")
    return stream.choice(("Instead,", "So,"))


def move_could_not_be_carried_out(error: Exception | None, result: object | None) -> bool:
    """A Move the original refuses with an ILLMOVE sentence the character then practices instead of ("it is illegal to
    move ... from one non-sea province to another", "a non-adjacent province", "had no transport", "further than his army
    could move", "owned by a Neutral player-King").

    The Move cancelled to fight for a province joined them on 2026-12-27: every such line of the real reports is followed
    by the substitute Practice ("Kahn cancelled his move to the Angel Sea in order to fight for the province of Ravenwood.
    So, Kahn worked on his Tactics", SE3__T10.K6, and others).

    "Further than his army could move" (no movement points left) joined on 2026-12-22 (user report): in the real reports
    it is always followed by the substitute Practice ("... So, he worked hard on his Tactics", SE3__T9.K1 and five more)."""

    from ak_engine.turn.contested_province import IllegalMoveFromContestedError
    from ak_engine.turn.move_execution import MovementExhaustedError, TransportIllegalMoveError
    from ak_engine.turn.movement import NonAdjacentMoveError

    if error is not None:
        return isinstance(
            error,
            (NonAdjacentMoveError, TransportIllegalMoveError, MovementExhaustedError, IllegalMoveFromContestedError),
        )
    return bool(getattr(result, "blocked_by_neutral_relations", False))


def alternate_practice_phase(state: GameState, leader_id: int, label: str) -> PlanPhase:
    return PlanPhase(label=label, action=ActionCode.PRACTICE, obj=alternate_practice_ability(state, leader_id, label).value, extra=[])
