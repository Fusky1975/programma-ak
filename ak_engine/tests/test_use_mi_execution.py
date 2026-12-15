from __future__ import annotations

from ak_engine.models.alignment import Alignment
from ak_engine.models.army_type import ArmyType
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.game_state import ArmyState, GameState, KingdomState, LeaderState, ProvinceState
from ak_engine.models.kingdom import SkillTable
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.models.treasure import Treasure
from ak_engine.turn.combat import Quality
from ak_engine.turn.hex_numbering import encode_hex_number
from ak_engine.turn.movement import NORMAL_MAP_BOUNDS
from ak_engine.turn.use_mi_decode import UseMIRequest
from ak_engine.turn.use_mi_execution import execute_use_mi

from _helpers import ScriptedRandom

LOCATION = HexCoord(3, 9)
CASTER_ID = 1
KINGDOM_ID = 1
BOARD_WIDTH = NORMAL_MAP_BOUNDS[0]


def _target(coord: HexCoord) -> int:
    return encode_hex_number(coord, BOARD_WIDTH)


def build_state() -> GameState:
    state = GameState()
    state.add_kingdom(KingdomState(KINGDOM_ID, "Testia", Race.HUMAN, Alignment.GOOD, LOCATION))
    state.add_kingdom(KingdomState(2, "Rivalia", Race.HUMAN, Alignment.EVIL, LOCATION))
    state.add_leader(LeaderState(CASTER_ID, KINGDOM_ID, "Caster", LOCATION))
    return state


def test_execute_use_mi_item_not_found():
    state = build_state()
    request = UseMIRequest(item_instance_id=999, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "item not found"


def test_execute_use_mi_rejects_an_item_the_leader_doesnt_own():
    state = build_state()
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=999)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "leader does not possess this item"


def test_execute_use_mi_rejects_a_category_that_operates_automatically():
    # Ability items (e.g. Standard of Command) are never a Use_MI target
    # -- rulebook [5.9] -- unlike wands/books.
    state = build_state()
    item = state.add_item(Treasure.ABILITY_TACTICAL, owner_leader_id=CASTER_ID)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "not a Use_MI target -- operates automatically"


# --- Spell wands (rulebook [3.11]: automatically successful, TREASAB.X2: "at skill-2") ---


def test_execute_use_mi_wand_casts_the_mapped_spell():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    # 0.90: the 15% coma band of a successful Action-cast Kill Enemy (85% kill outright).
    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request, rng=ScriptedRandom([0.90, 0.5, 0.5]))

    assert result.applied is True
    assert result.cast_result is not None
    assert result.cast_result.request.spell is Spell.KILL_ENEMY
    assert 78 in state.leaders
    assert state.leaders[78].is_comatose is True


def test_execute_use_mi_wand_bypasses_the_success_roll_even_with_no_recorded_skill():
    # A real Cast of Kill_Enemy with skills=None still auto-succeeds
    # (Phase 30's own "no data" placeholder) -- so use an explicit
    # *insufficient* skill (0) instead, which would fail a real Cast
    # outright ("insufficient skill"), to prove the wand path really
    # bypasses the roll rather than coincidentally succeeding anyway.
    state = build_state()
    raw_values = [0] * 30
    raw_values[Ability.NECROMANCY.value * 2] = 0
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw_values)
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)
    rng = ScriptedRandom([0.90])  # only the coma-or-death band: no cast-success .random() call happens

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request, rng=rng)

    assert result.applied is True
    assert state.leaders[78].is_comatose is True


def test_execute_use_mi_wand_uses_skill_level_2_regardless_of_casters_real_level():
    # Caster's real Elemental skill is 0 (0% Tornado destroy chance in a
    # real Cast); the wand always casts "at skill-2" (TREASAB.X2), i.e.
    # a 20% chance, regardless.
    state = build_state()
    state.add_province(ProvinceState(LOCATION, Terrain.PLAINS, Race.HUMAN, owner_kingdom_id=2))
    raw_values = [0] * 30
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw_values)  # Elemental level 0
    state.add_army(ArmyState(1, 2, ArmyType.BOWMEN, Quality.AVERAGE, LOCATION))
    item = state.add_item(Treasure.WAND_TORNADO, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=_target(LOCATION))
    # No cast-success roll consumed (automatic) -- this is only the
    # per-army destroy roll. 0.15 destroys at skill-2's 20% chance but
    # would NOT destroy at the caster's real 0% chance.
    rng = ScriptedRandom([0.15])

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request, rng=rng)

    assert result.applied is True
    assert 1 not in state.armies


# --- Skill books (rulebook [5.9]: one-shot, self-consuming +1 Ability) ---


def test_execute_use_mi_book_boosts_the_ability_and_consumes_the_item():
    state = build_state()
    item = state.add_item(Treasure.BOOK_MELEE, owner_leader_id=CASTER_ID)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert result.ability_boosted is Ability.MELEE
    # Phase 833 bug fix: book_treasure must be captured before the item
    # is removed from state.items below -- report/turn_report.py's own
    # describe_turn_results() needs it to resolve the book's display
    # name, since it can no longer look the item up by id afterward.
    assert result.book_treasure is Treasure.BOOK_MELEE
    assert state.leaders[CASTER_ID].skills.pair_for_ability(Ability.MELEE) == (1, 0)
    assert item.item_id not in state.items


def test_execute_use_mi_book_creates_a_fresh_skill_table_if_none_recorded():
    state = build_state()
    assert state.leaders[CASTER_ID].skills is None
    item = state.add_item(Treasure.BOOK_SAGE, owner_leader_id=CASTER_ID)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert state.leaders[CASTER_ID].skills is not None
    assert state.leaders[CASTER_ID].skills.pair_for_ability(Ability.SAGE) == (1, 0)


def test_execute_use_mi_book_clamps_skill_at_the_real_ceiling_of_9():
    # CTBOTH.PAS: skillrange = 0..9: one level from 8 reaches 9 (books raise past 4: "I libri ora alzano i Talenti anche
    # sopra il livello 4").
    state = build_state()
    raw_values = [0] * 30
    raw_values[Ability.MELEE.value * 2] = 8
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw_values)
    item = state.add_item(Treasure.BOOK_MELEE, owner_leader_id=CASTER_ID)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert state.leaders[CASTER_ID].skills.pair_for_ability(Ability.MELEE) == (9, 0)


def test_execute_use_mi_book_at_level_9_is_kept_not_wasted():
    state = build_state()
    raw_values = [0] * 30
    raw_values[Ability.MELEE.value * 2] = 9
    state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw_values)
    item = state.add_item(Treasure.BOOK_MELEE, owner_leader_id=CASTER_ID)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, UseMIRequest(item_instance_id=item.item_id, target=0))

    assert result.applied is False and result.reason == "skill already at its maximum level"
    assert item.item_id in state.items  # the book is still there


def test_execute_use_mi_book_raises_a_skill_past_level_4():
    state = build_state()
    for before in (4, 5, 7):
        raw_values = [0] * 30
        raw_values[Ability.MELEE.value * 2] = before
        state.leaders[CASTER_ID].skills = SkillTable(raw_values=raw_values)
        item = state.add_item(Treasure.BOOK_MELEE, owner_leader_id=CASTER_ID)
        execute_use_mi(state, KINGDOM_ID, CASTER_ID, UseMIRequest(item_instance_id=item.item_id, target=0))
        assert state.leaders[CASTER_ID].skills.pair_for_ability(Ability.MELEE)[0] == before + 1


# --- Wand charge consumption (Phase 172, TREASURE.X2's own wand descriptions) ---


# --- Tactical-intent classification (Phase 542, dossier SS6.2) ---


def test_execute_use_mi_wand_marks_aggressive_intent_on_a_successful_cast():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert result.marks_aggressive_intent is True


def test_execute_use_mi_charm_wand_is_exempt_from_aggressive_intent():
    # RUMORS.PAS:839-857 -- Cologne of Charming is one of the two named
    # exceptions, even though the cast itself succeeds.
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Charm Target", LOCATION))
    item = state.add_item(Treasure.WAND_CHARM, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert result.marks_aggressive_intent is False


def test_execute_use_mi_invisibility_wand_never_marks_aggressive_intent():
    # Ring of Invisibility is the other named exception. Invisibility is
    # a Personal-Combat-only spell with no effect outside combat -- see
    # test_execute_use_mi_personal_combat_only_wand_is_used_improperly()
    # below for the 2026-11-19, user-confirmed specific rejection this
    # now reports (and the un-consumed charge) -- so this also confirms
    # the flag stays False when nothing was actually cast, not just the
    # exemption itself.
    state = build_state()
    item = state.add_item(Treasure.WAND_INVISIBILITY, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=CASTER_ID)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.marks_aggressive_intent is False


def test_execute_use_mi_personal_combat_only_wand_is_used_improperly():
    # 2026-11-19 bug fix, user-confirmed: "Sono oggetti che vanno usati
    # solo in combattimento. Se usati fuori dal combattimento non
    # funzionano e compare un messaggio tipo: 'L'oggetto non funziona
    # perché è stato usato in maniera impropria'" -- before this fix,
    # using the Ring of Invisibility (or any of its 4 siblings) outside
    # personal combat always fell through to the generic "spell effect
    # not modeled" rejection instead. No charge is spent either way
    # (same "a charge is spent only when the cast genuinely happens"
    # rule this module's own docstring already establishes).
    state = build_state()
    item = state.add_item(Treasure.WAND_INVISIBILITY, owner_leader_id=CASTER_ID, charges=1)
    request = UseMIRequest(item_instance_id=item.item_id, target=CASTER_ID)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "the item doesn't work because it was used improperly"
    assert state.items[item.item_id].charges == 1


def test_execute_use_mi_book_read_does_not_mark_aggressive_intent():
    state = build_state()
    item = state.add_item(Treasure.BOOK_TACTICAL, owner_leader_id=CASTER_ID)
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert result.marks_aggressive_intent is False


def test_execute_use_mi_rejected_cast_does_not_mark_aggressive_intent():
    state = build_state()
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=0)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.marks_aggressive_intent is False


def test_execute_use_mi_wand_decrements_charges_on_a_successful_cast():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=3)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is True
    assert item.charges == 2


def test_execute_use_mi_wand_rejects_an_item_with_zero_charges():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=0)
    request = UseMIRequest(item_instance_id=item.item_id, target=78)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "item has no charges remaining"
    assert result.cast_result is None
    assert 78 in state.leaders  # spell never actually cast


def test_execute_use_mi_wand_does_not_decrement_charges_on_a_rejected_cast():
    # An invalid target fails Cast's own validation before the wand's
    # automatic-success rule is even reached -- nothing was "cast," so no
    # charge should be spent.
    state = build_state()
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=2)
    request = UseMIRequest(item_instance_id=item.item_id, target=999)  # no such leader

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert item.charges == 2


def test_execute_use_mi_wand_becomes_useless_after_its_last_charge():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    state.add_leader(LeaderState(79, 2, "Another Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=1)

    first = execute_use_mi(state, KINGDOM_ID, CASTER_ID, UseMIRequest(item_instance_id=item.item_id, target=78))
    second = execute_use_mi(state, KINGDOM_ID, CASTER_ID, UseMIRequest(item_instance_id=item.item_id, target=79))

    assert first.applied is True
    assert first.wand_exhausted is True and first.wand_treasure is Treasure.WAND_KILL_ENEMY
    # [5.9] "Quando la loro carica e' esaurita si disintegrano" (SAY.PAS `_TrDust`): the wand is gone, not left at 0 charges.
    assert item.item_id not in state.items
    assert second.applied is False
    assert second.reason == "item not found"
    assert 79 in state.leaders  # second cast never happened


def test_execute_use_mi_wand_with_charges_left_is_kept():
    state = build_state()
    state.add_leader(LeaderState(78, 2, "Enemy Hero", LOCATION))
    item = state.add_item(Treasure.WAND_KILL_ENEMY, owner_leader_id=CASTER_ID, charges=2)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, UseMIRequest(item_instance_id=item.item_id, target=78))

    assert result.applied is True and result.wand_exhausted is False
    assert state.items[item.item_id].charges == 1


def test_execute_use_mi_by_a_dead_leader_is_a_clean_refusal_not_a_crash():
    # Phase 826: a leader who died earlier this same turn can still have a
    # later-phase Use_MI order dispatched for them (turn/plan_dispatch.py's
    # own per-phase loop has no leader-liveness gate of its own). GameState.
    # remove_leader() never clears an ordinary dead Hero's own item
    # ownership, so a skill-book Use_MI previously reached a bare
    # state.leaders[leader_id] lookup and raised a real, unhandled KeyError.
    state = build_state()
    item = state.add_item(Treasure.BOOK_MELEE, owner_leader_id=CASTER_ID)
    del state.leaders[CASTER_ID]  # died in an earlier phase this same turn
    request = UseMIRequest(item_instance_id=item.item_id, target=0)

    result = execute_use_mi(state, KINGDOM_ID, CASTER_ID, request)

    assert result.applied is False
    assert result.reason == "acting leader not found"
    assert result.ability_boosted is None
    assert item.item_id in state.items  # untouched, not consumed
