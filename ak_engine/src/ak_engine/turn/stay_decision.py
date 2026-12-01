"""Does the loser of a battle stay and fight for the province, or retreat? (rulebook [7.4]/[7.5]/[7.6]).

[7.4]: "Se le unità sconfitte hanno scarse possibilità di vincere una seconda battaglia, si ritireranno";
[7.5] lists five factors -- the province is the loser's capital, an open retreat path, the province's wealth,
the attacker's ability to force another battle in the next phase, and "attackers retreat more readily than
defenders" -- without giving any formula. The formula is in the original program: ``AK.OVR`` 0x6DD4-0x7189
(read from the 8086 code, the Turbo Pascal 6-byte real constants decoded: 0.5, 2.0, 1.15, 0.03, 0.08, -1.0).
``SAY.PAS`` ``_LStays`` is the sentence the report prints when the loser stays ("Although X's host were
victorious, Y regrouped its men and decided to contest P").

With ``ratio = strength of the winning side / strength the losing side has left`` (both the sum of
``Army_Str`` over the armies still alive -- destroyed armies and armies turned mercenary no longer count) the
loser stays if ``ratio < U``; a loser with nothing left, or an attacker with no leader, never does.

``U`` (``tax`` = the province's tax base; ``K`` = the losing side belongs to a real Kingdom; ``cap`` = ``K`` and
the battlefield is that Kingdom's home province; ``d51`` = some attacking army is left with no movement once it has
paid for the move and the battle, so the attacker cannot force another battle -- ``AK.OVR`` 0x3441-0x35A9 sets it
when an invading army's own movement points plus its commander's bonus come to exactly the one point that is left
for the battle; here it is the test ``_dispatch_contested_rebattles`` makes afterwards):

* losing **attacker**: ``-1`` (never stays) when ``d51``, else ``cap + 1.15 + 0.03 tax``;
* losing **defender** of a Kingdom that has a retreat path: ``cap + 1.15 + 0.03 tax``, or ``4 cap + 1.15 +
  0.08 tax`` when ``d51``;
* any other losing defender (an independent Hero, a monster chieftain, a garrison commander, or a Kingdom
  with no way out): ``K + d51 + 2 + R/2`` with ``R`` a fresh number in [0, 1);
* always capped by ``d51 + 2 + R/2`` (``+ cap + 1`` for a Kingdom), another fresh ``R``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StayInputs:
    loser_is_attacker: bool
    winner_strength: float
    loser_remaining_strength: float
    tax: int
    loser_is_kingdom: bool  # the losing side belongs to a real Kingdom (not an independent Hero/monster/garrison)
    loser_at_home: bool  # the battlefield is that Kingdom's home province
    loser_has_retreat_path: bool  # a legal retreat destination exists (only consulted for a Kingdom's defenders)
    attacker_out_of_movement: bool  # "d51": the attacker can't force another battle next phase
    attacker_has_leader: bool = True


def stay_threshold(inputs: StayInputs, rng: random.Random) -> float:
    """``U`` of the module docstring."""

    kingdom = 1 if inputs.loser_is_kingdom else 0
    cap = 1 if (inputs.loser_is_kingdom and inputs.loser_at_home) else 0
    d51 = 1 if inputs.attacker_out_of_movement else 0
    ceiling = d51 + 2 + rng.random() / 2 + (cap + 1 if inputs.loser_is_kingdom else 0)
    if inputs.loser_is_attacker:
        threshold = -1.0 if d51 else cap + 1.15 + 0.03 * inputs.tax
    elif inputs.loser_is_kingdom and inputs.loser_has_retreat_path:
        threshold = 4 * cap + 1.15 + 0.08 * inputs.tax if d51 else cap + 1.15 + 0.03 * inputs.tax
    else:
        threshold = kingdom + d51 + 2 + rng.random() / 2
    return min(threshold, ceiling)


def loser_stays(inputs: StayInputs, rng: random.Random) -> bool:
    """True if the loser regroups and contests the province instead of retreating."""

    if inputs.loser_remaining_strength <= 0:
        return False
    if inputs.loser_is_attacker and not inputs.attacker_has_leader:
        return False
    threshold = stay_threshold(inputs, rng)
    return inputs.winner_strength / inputs.loser_remaining_strength < threshold
