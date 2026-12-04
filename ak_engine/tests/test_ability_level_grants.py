"""Reaching a high skill level grants the Advanced Ability of that level whatever raised the skill (user-confirmed,
2026-12-03): experience, a skill book, a feature's power, a wish -- not only a Practice."""

from __future__ import annotations

import random

from ak_engine.models.enums import Ability, ActionCode
from ak_engine.models.game_state import GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.alignment import Alignment
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.plan import PlanPhase
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.turn.plan_dispatch import dispatch_phase
from ak_engine.turn.practice_execution import commit_pending_skill_advancements, grant_advanced_ability_for_level
from ak_engine.turn.use_mi_execution import UseMIRequest, execute_use_mi
from ak_engine.worldgen.thief_ability_level_schedule import build_thief_ability_level_schedule

HERE = HexCoord(3, 2)


def _state(thief_skill: int = 4) -> GameState:
    state = GameState()
    state.board_width = 18
    state.add_kingdom(KingdomState(1, "Realm1", Race.HUMAN, Alignment.EVIL, HERE))
    state.add_province(ProvinceState(HERE, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=1, name="Home"))
    raw = [0] * 30
    raw[Ability.THIEF.value * 2] = thief_skill
    raw[Ability.THIEF.value * 2 + 1] = 9
    state.add_leader(LeaderState(20, kingdom_id=1, name="Mortimer", location=HERE, skills=SkillTable(raw_values=raw)))
    return state


def _level_five_ability(state: GameState):
    return build_thief_ability_level_schedule(state.game_number).get(5)


def test_the_helper_grants_the_ability_of_the_level_once():
    state = _state()
    leader = state.leaders[20]

    granted = grant_advanced_ability_for_level(state, leader, Ability.THIEF, 5)

    assert granted is not None and granted is _level_five_ability(state)
    assert granted in leader.advanced_abilities
    assert grant_advanced_ability_for_level(state, leader, Ability.THIEF, 5) is granted  # idempotent


def test_a_skill_book_that_brings_the_skill_to_level_five_grants_the_ability():
    state = _state(thief_skill=4)
    item = state.add_item(Treasure.BOOK_THIEF, owner_leader_id=20)

    result = execute_use_mi(state, 1, 20, UseMIRequest(item_instance_id=item.item_id, target=0))

    assert result.applied is True
    assert state.leaders[20].skills.pair_for_ability(Ability.THIEF)[0] == 5
    assert _level_five_ability(state) in state.leaders[20].advanced_abilities


def test_a_skill_book_below_level_five_grants_nothing():
    state = _state(thief_skill=2)
    item = state.add_item(Treasure.BOOK_THIEF, owner_leader_id=20)

    execute_use_mi(state, 1, 20, UseMIRequest(item_instance_id=item.item_id, target=0))

    assert not state.leaders[20].advanced_abilities


def test_a_book_phase_is_noted_so_the_letter_can_congratulate(monkeypatch):
    state = _state(thief_skill=4)
    item = state.add_item(Treasure.BOOK_THIEF, owner_leader_id=20)

    dispatch_phase(
        PlanPhase("P1", ActionCode.USE_MI, item.item_id, [0]), state, kingdom_id=1, leader_id=20, board_width=18
    )

    assert [(note[0], note[1], note[2], note[3]) for note in state.ability_grant_notes] == [
        (20, "P1", Ability.THIEF, 5)
    ]


def test_experience_that_reaches_level_five_in_any_phase_grants_the_ability(monkeypatch):
    from ak_engine.turn import plan_dispatch as plan_dispatch_module
    from ak_engine.turn.experience import add_experience

    state = _state(thief_skill=4)
    monkeypatch.setattr("ak_engine.turn.experience.roll_practice_aptitude_gate", lambda *a, **k: True)

    def fake_inner(phase, state_, kingdom_id, leader_id, army_ids=None, **kwargs):
        leader = state_.leaders[leader_id]
        leader.experience_credit = 99
        add_experience(leader, Ability.THIEF, 15, random.Random(1))

    monkeypatch.setattr(plan_dispatch_module, "_dispatch_phase_inner", fake_inner)

    dispatch_phase(PlanPhase("P2", ActionCode.EXPLORE, 0, [0]), state, kingdom_id=1, leader_id=20)

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities
    assert [(n[1], n[2], n[3]) for n in state.ability_grant_notes] == [("P2", Ability.THIEF, 5)]


def test_a_pending_rise_committed_later_still_grants_the_ability():
    # Experience earned outside a dispatched phase (an end-of-turn battle) reaches the skill table when the pending
    # advancements are committed: the ability of the level reached comes with it.
    state = _state(thief_skill=4)
    state.leaders[20].pending_skill_advancement[Ability.THIEF] = (5, 9)

    commit_pending_skill_advancements(state)

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities


def test_a_discovery_that_lifts_the_skill_to_a_high_level_grants_the_ability():
    # "Trap Finding Dust (+1 skill in Thievery)": a Thief of level 4 reads 5 and takes the level-5 ability.
    from ak_engine.models.discovery import Discovery

    state = _state(thief_skill=4)
    state.kingdoms[1].discoveries.add(Discovery.TRAP_FINDING_DUST)

    commit_pending_skill_advancements(state, "P3")

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities
    assert [(n[0], n[1], n[2], n[3]) for n in state.ability_grant_notes] == [(20, "P3", Ability.THIEF, 5)]


def test_a_discovery_grants_only_the_levels_above_the_heros_own_skill():
    from ak_engine.models.discovery import Discovery

    state = _state(thief_skill=5)
    state.kingdoms[1].discoveries.add(Discovery.TRAP_FINDING_DUST)

    commit_pending_skill_advancements(state, "P0")

    assert [(n[2], n[3]) for n in state.ability_grant_notes] == [(Ability.THIEF, 6)]


def test_no_discovery_no_grant_below_level_five():
    from ak_engine.models.discovery import Discovery

    state = _state(thief_skill=2)
    state.kingdoms[1].discoveries.add(Discovery.TRAP_FINDING_DUST)

    commit_pending_skill_advancements(state, "P0")

    assert state.ability_grant_notes == []


def test_the_grant_is_told_once_not_every_phase():
    from ak_engine.models.discovery import Discovery

    state = _state(thief_skill=4)
    state.kingdoms[1].discoveries.add(Discovery.TRAP_FINDING_DUST)

    commit_pending_skill_advancements(state, "P0")
    commit_pending_skill_advancements(state, "P1")
    commit_pending_skill_advancements(state, "P2")

    assert len(state.ability_grant_notes) == 1


def test_a_rise_committed_after_the_phase_is_noted_for_that_phase():
    state = _state(thief_skill=4)
    state.leaders[20].pending_skill_advancement[Ability.THIEF] = (5, 9)

    commit_pending_skill_advancements(state, "P1")

    assert [(n[1], n[2], n[3]) for n in state.ability_grant_notes] == [("P1", Ability.THIEF, 5)]


def test_an_ability_item_that_lifts_the_skill_to_a_high_level_grants_the_ability():
    state = _state(thief_skill=4)
    state.add_item(Treasure.ABILITY_THIEF, owner_leader_id=20)

    commit_pending_skill_advancements(state, "P2")

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities
    assert [(n[1], n[2], n[3]) for n in state.ability_grant_notes] == [("P2", Ability.THIEF, 5)]


def test_the_ability_goes_when_the_item_that_lifted_the_skill_is_lost():
    # User: "se si perde l'oggetto, si perde il livello addizionale e si perde anche l'abilita'".
    state = _state(thief_skill=4)
    item = state.add_item(Treasure.ABILITY_THIEF, owner_leader_id=20)
    commit_pending_skill_advancements(state, "P0")
    assert _level_five_ability(state) in state.leaders[20].advanced_abilities

    state.remove_item(item.item_id)
    commit_pending_skill_advancements(state, "P1")

    assert _level_five_ability(state) not in state.leaders[20].advanced_abilities
    assert (Ability.THIEF, 5) not in state.leaders[20].advanced_abilities.slots


def test_the_ability_comes_back_with_the_item_and_is_announced_again():
    state = _state(thief_skill=4)
    item = state.add_item(Treasure.ABILITY_THIEF, owner_leader_id=20)
    commit_pending_skill_advancements(state, "P0")
    state.remove_item(item.item_id)
    commit_pending_skill_advancements(state, "P1")

    state.add_item(Treasure.ABILITY_THIEF, owner_leader_id=20)
    commit_pending_skill_advancements(state, "P2")

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities
    assert [n[1] for n in state.ability_grant_notes] == ["P0", "P2"]


def test_a_level_the_skill_reached_itself_is_kept_when_the_item_goes():
    state = _state(thief_skill=4)
    item = state.add_item(Treasure.ABILITY_THIEF, owner_leader_id=20)
    commit_pending_skill_advancements(state, "P0")
    # The skill itself now rises to 5 (a Practice): the ability is the skill's, not the item's.
    state.leaders[20].pending_skill_advancement[Ability.THIEF] = (5, 9)
    commit_pending_skill_advancements(state, "P1")
    grant_advanced_ability_for_level(state, state.leaders[20], Ability.THIEF, 5)

    state.remove_item(item.item_id)
    commit_pending_skill_advancements(state, "P2")

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities


def test_a_discovery_lifting_the_skill_is_not_lost_while_the_kingdom_has_it():
    from ak_engine.models.discovery import Discovery

    state = _state(thief_skill=4)
    state.kingdoms[1].discoveries.add(Discovery.TRAP_FINDING_DUST)
    for label in ("P0", "P1", "P2"):
        commit_pending_skill_advancements(state, label)

    assert _level_five_ability(state) in state.leaders[20].advanced_abilities


def test_a_hero_with_bonus_slots_of_two_different_talents_does_not_crash_the_turn():
    # ``sync_advanced_abilities_with_bonuses`` used to sort the (talent, level) pairs: two different talents are not
    # orderable (``Ability`` is a plain Enum), so any hero holding two bonus slots at once stopped the whole turn.
    from ak_engine.models.advanced_ability import AdvancedAbilities
    from ak_engine.turn.practice_execution import sync_advanced_abilities_with_bonuses

    state = _state(thief_skill=0)
    leader = state.leaders[20]
    from ak_engine.models.advanced_ability import AdvancedAbility

    leader.advanced_abilities = AdvancedAbilities()
    leader.advanced_abilities.grant(AdvancedAbility.THIEF_BANDITRY, Ability.THIEF, 5)
    leader.advanced_abilities.grant(AdvancedAbility.SPY_ASSASSINATE, Ability.SPY, 6)
    leader.advanced_abilities.mark_bonus(Ability.THIEF, 5)
    leader.advanced_abilities.mark_bonus(Ability.SPY, 6)

    sync_advanced_abilities_with_bonuses(state)  # must not raise

    assert not leader.advanced_abilities.slots  # no skill reaches those levels: both bonus slots are taken back
