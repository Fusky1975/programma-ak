"""Executing a Cast order end-to-end (rulebook [3.10]/[4.21]-[4.25]).

Of the 25 base ``Spell``s, 15 get real execution here as of Phase 193
(13 as of Phase 60):

- **Charm** and **Kill_Enemy** (Phase 29): see their own helpers below.
  Charm gained a real "target must command no armies" precondition and
  an Undead-caster Necromancy-instead-of-Psychic override in Phase 183
  -- see ``_execute_charm``'s own docstring.
- **Resurrect, Part_Sea, Bless, Flood, Tornado, Earthquake, Oratory,
  Plague, Illus_Terrain, Illus_Armies** (Phase 59): each spell's exact
  numeric mechanics were unavailable to this project until Regolamento
  AK.txt (a more detailed Italian-language rulebook the user supplied)
  spelled out precise percentages, ranges, and targeting rules that the
  English ``RULES.AK``/``ADDEND.AK`` sources never gave -- Phase 29's own
  docstring explicitly named this as the blocker for exactly these ten
  spells ("gives no numeric effect magnitude for any of them"). See each
  ``_execute_*`` helper below for its citation.
- **Skeletal_Army** (Phase 60): unblocked by
  ``GameState.battle_graveyard`` (a new per-province "what died here in
  a battle" registry, populated by ``turn/battle_orchestrator.py``'s
  four real destruction sites) -- the exact registry Phase 59's own
  docstring said this spell needed and didn't have. **Bless's own
  addendum rule** ("now also removes dead units from a province,
  10%+10%/level in White Magic") is implemented the same phase, for the
  same reason: it reads/clears the same registry.
- **Hide_Feature** ([4.23.3]) and **Clairvoyance** ([4.22.3])** (Phase
  193): see the "Phase 193 addendum" further down for exactly what
  unblocked each -- the "Still unexecuted" bullets for both spells
  immediately below are now stale, kept verbatim as the historical
  record of what blocked them through Phase 192, not deleted, per this
  project's own "correct via addendum, don't rewrite history"
  convention.

**Still unexecuted, each for its own documented reason** (10 of the 25
as of Phase 193; see the note just above for why the Hide_Feature/
Clairvoyance entries here are stale -- **the "10 Personal-Combat-only
spells" and Charm-combat-form bullets below are now equally stale as of
Phase 289**: the general tactic-sequence engine they claim blocks all
eleven was in fact built, one spell at a time, entirely inside ``turn/
search_execution.py _resolve_cast_tactic()`` across Phase 209-238 and
289 -- not here, since (as this same bullet correctly notes) none of
these spells ever appear as a top-level ``ActionCode.CAST`` phase this
module handles, only inside a Search encounter's own tactic list. Kept
verbatim below as the historical record of what blocked them through
Phase 208, per this project's own "correct via addendum, don't rewrite
history" convention; see ``turn/search_execution.py``'s own module
docstring and ``turn/encounter.py``'s own per-spell addenda for what
actually unblocked each one and when):

- **Hide_Feature** ([4.23.3]): targets a "Special Location" in a
  province, but ``models/map.py``'s ``Feature`` is an unpopulated stub
  (Phase 1's own scope note) -- no per-province feature list exists to
  hide an entry from.
- **Clairvoyance** ([4.22.3]): "for the rest of the turn, the caster
  knows everything that happens to the target" needs a per-character
  event feed -- the "story event" model ``ak_engine/report/prose.py``'s
  own Phase 58 docstring already named as a distinct, not-yet-attempted
  future piece.
- **The 10 Personal-Combat-*only* spells** (Holy_Symbol, Spiritwrack,
  Psychic_Blast, Telek_Storm, Invisibility, Mirror_Image, Fireball,
  Ice_Suspend, Hand_of_Death, Control_Undead -- [4.21.4]-[4.21.5],
  [4.22.4]-[4.22.5], [4.23.4]-[4.23.5], [4.24.4]-[4.24.5],
  [4.25.4]-[4.25.5]): every one of these only ever appears inside an
  encounter's own tactic list (``Maneuver.CAST``, decoded by
  ``turn/search_decode.py`` -- never a top-level ``ActionCode.CAST``
  phase, confirmed by ``turn/cast_decode.py``'s own validation against
  all 108 real sample Cast phases), and casting them requires the
  general tactic-sequence combat engine ``turn/encounter.py``'s own
  docstring explicitly scopes out ("Casting spells / using magic items
  in combat -- no spell-effect or magic-item system exists anywhere in
  this project," plus the missing range-transition state machine and
  monster-HP model a real Piano d'Incontro needs). None of these ten can
  be attempted without building that engine first. This also means
  **Invisibility's own addendum** ("now gives +30% chance to flee") stays
  unmodeled along with the base spell -- there is no Flee tactic
  resolver to apply the bonus to either.
- **Charm is the one spell confirmed (Phase 183) to have *both* an
  Action-Cast form (``_execute_charm`` above) and a Personal-Combat
  form** -- unlike the ten spells above, which are Personal-Combat-
  *only*. Real ``models/monster_encounter_plan.py`` data already used
  ``CA-CH`` (e.g. the Dryad's own encounter plan, Phase 178) before this
  dual nature was explicitly confirmed. The Personal-Combat form --
  "praticamente se usato in combattimento equivale a un comando FL che
  riesce sempre" (a guaranteed-success Flee) -- is modeled as
  ``turn/encounter.py CHARM_FLEE_ALWAYS_SUCCEEDS``, not here, and is
  equally unwired into any real tactic-walk engine for the same reason
  as the ten Personal-Combat-only spells above.
- **Words of Healing** (``Spell.HEAL``, one of the ten secret-ordinal
  spells [2.0], Personal-Combat-only) was added in ``turn/encounter.py``'s
  own Phase 200 addendum -- an eleventh Personal-Combat spell alongside
  the ten above, granted via ``AdvancedAbility.WORDS_OF_HEALING_SPELL``
  (White Magic skill 5+) rather than the base-skill-1+ gate the other
  ten use. **Wired into ``turn/search_execution.py``'s own
  ``_resolve_cast_tactic()`` as of Phase 289** -- see that module's own
  Phase 289 addendum -- alongside every other Personal-Combat-only spell
  named above, all of which were wired there across Phase 209-238. The
  broader "no real tactic-walk engine exists" framing this paragraph
  used through Phase 288 is stale for Search specifically (it still
  holds for Challenge/Pursue, which don't reuse that dispatch yet).

**Every province-targeted spell here shares one targeting mechanism**:
``CastRequest.target`` is a raw hex number (rulebook: "the province you
are in, or one adjacent to it," except Bless, which has no such
restriction). ``_resolve_province_target`` decodes it via
``turn/hex_numbering.py``'s empirically-derived scheme (Phase 11 -- not
100% validated against real adjacency, see that module's own docstring)
and enforces each spell's own same-or-adjacent rule. ``execute_cast``
takes an optional ``board_width`` (Phase 780, default ``None`` -- falls
back to ``state.board_width``, the real value the world was actually
built at), the same value ``turn/plan_dispatch.py`` already threads
through for Move's own hex decoding.

**The success/failure roll (Phase 30, updated Phase 192)**: rulebook
[3.10], "The chance that an action spell will succeed is 15% plus 15%
per level," and "A character may cast a spell in a Magical ability only
if he has a skill level of 1 or higher in that ability." Resolved via
``LeaderState.skills`` when the caster has it recorded; ``skills is
None`` (no ability data at all) makes every cast succeed outright, same
placeholder convention as Phase 29.

**Phase 192 addendum -- the user directly re-quoted Regolamento AK.txt
[3.10] in full, confirming two facts this module had gotten wrong or
left unconfirmed:**

1. **The 95% cap is universal, not just a theoretical ceiling.**
   "Le probabilità di successo per incantesimi non possono mai superare
   il 95%." Previously `_roll_cast_success()` computed `chance`
   uncapped -- at skill level 6+ (15% + 15%*6 = 105%), `rng.random() <
   chance` was *always* true since `random()` never reaches 1.0, so in
   practice the cap was already 100% by accident, not the confirmed
   95%. `ACTION_SPELL_CHANCE_CAP = 0.95` now clamps `chance` for real,
   meaning a level-6+ caster now has a genuine (if small) 5% chance of
   failure that didn't exist before this phase. No existing test
   relied on the old uncapped behavior (every success-path test
   already scripted an explicit roll rather than assuming a guaranteed,
   no-roll outcome), confirmed non-breaking.
2. **Pagan Kingdoms get +10% on every spell except White Magic.** "I
   Reami Pagani... sono coadiuvati da un Ordine di Maghi. Tutti i
   personaggi appartenenti a quel Reame hanno quindi un modificatore
   +10% nei loro tentativi di lanciare qualsiasi incantesimo fuorché
   quelli di Magia Bianca." `PAGAN_MAGE_ORDER_BONUS = 0.10`, applied
   inside `_roll_cast_success()` via the new `_caster_kingdom_is_pagan()`
   helper -- the same "look up ``state.kingdoms[caster.kingdom_id]``'s
   own ``alignment``" pattern `turn/encounter.py`'s own
   `NEUTRAL_DUELIST_BONUS` (Neutral Kingdoms' Order of Duelists, [5.0])
   already established for a structurally identical rule, just for
   spellcasting instead of Melee/Archery. `_roll_cast_success()` now
   takes `state: GameState` as its own first parameter (every one of
   its 13 call sites already had `state` in scope, since `execute_cast`
   threads it through every `_execute_*` helper).

**Not modeled this phase, confirmed facts only** (the same Regolamento
AK.txt [3.10] excerpt also covers two turn-level quota mechanics this
project has no state to enforce yet): "Si può usare un Talento magico
per lanciare un Incantesimo di Azione per turno di gioco (al livello 3
due, al livello 4 tre)... Un personaggio può usare un Talento Magico
per lanciare un Incantesimo di Combattimento Individuale per qualsiasi
numero di incontri... ma non può lanciare due volte lo stesso
incantesimo nel medesimo incontro." Enforcing either limit needs a
per-turn Action-Cast counter and a per-encounter Personal-Combat-cast
history that neither `GameState` nor `turn/turn_processor.py` track
today -- recorded here as a confirmed, sourced gap, not implemented.
Likewise "Ogni Talento magico comprende cinque incantesimi di base" is
descriptive flavor text with no new numeric fact to model (the five
spells per Talent are exactly the ones `_SPELL_ABILITY`/`turn/
encounter.py`'s own ten Personal-Combat spells already enumerate).

**Phase 193 addendum -- Clairvoyance and Hide_Feature now execute,
correcting two Phase 60-era blocker claims above:**

1. **Hide_Feature's own "unpopulated `Feature` stub" claim above is
   stale.** Phase 75 (long before this project reached Hide_Feature)
   replaced `models/map.py`'s never-populated `Feature` stub with a
   real, populated model (`models/feature.py`) plus a real
   `GameState.features`/`features_at(coord)` registry -- nobody
   circled back to re-attempt this spell once that landed. [4.23.3]'s
   rulebook section maps to `Ability.ILLUSION` (confirmed by
   cross-referencing `_SPELL_ABILITY`'s existing `Illus_Terrain`/
   `Illus_Armies` entries, both drawn from the same [4.23] block).
   `CastRequest.target` for Hide_Feature only ever decodes to a
   *province* coordinate (`turn/cast_decode.py PROVINCE_TARGET_SPELLS`
   -- confirmed against all 108 real sample Cast phases, none carries a
   feature-instance id the way Illus_Terrain's own `phase.extra[1]`
   does). Since [3.2] itself says "There can sometimes be more than 1
   feature in a province," and nothing in the decode layer can name
   *which* one, `_execute_hide_feature` hides **every** `Feature` at
   the resolved coordinate -- a deliberate, unsourced judgment call
   (documented on the function itself), not a guess at a
   disambiguation mechanism this project has no data to build. Sets
   the new `Feature.magically_hidden` flag. **Stale as of Phase 683 --
   this used to say "no consuming Explore/Search discovery-roll reads
   it yet," but `turn/exploration.py` has read it (and names itself
   "this flag's own first real consumer") since Phase 193/242; `turn/
   monster_raids.py`/`turn/rumor.py` consume it too.**
2. **Clairvoyance's blocker is real, but the "`report/prose.py`'s own
   Phase 58 docstring" citation above was never accurate** -- a direct
   read of that docstring confirms the phrase "story event" appears
   nowhere in it; the framing originated and stayed local to this
   module. The underlying gap (no game-state mechanism recording "what
   a character did this turn, visible to another kingdom") is still
   real and still unbuilt this phase. [4.22.3] maps to
   `Ability.PSYCHIC` (same cross-referencing method as Hide_Feature,
   via `Charm`/`Oratory`'s existing [4.22]-block entries). What Phase
   193 *does* model is only the confirmed half of the sentence -- see
   `LeaderState.clairvoyance_watchers` in `models/game_state.py`'s own
   docstring: a successful cast adds the caster's `kingdom_id` to the
   target's watcher set. No event feed exists to actually surface
   anything to that watcher yet. **Phase 408**: traced this gap to its
   real Pascal mechanism (`RUMORS.PAS Set_Intel`'s own Clairvoyance
   block) and confirmed it's unreachable dead code in the available
   archive -- see `LeaderState.clairvoyance_watchers`'s own Phase 408
   addendum and `turn/world_events.py`'s module docstring for the full
   citation trail. No event-feed reader is planned; this isn't a "not
   yet built" gap anymore, it's a "the source never really did this"
   finding.

Neither spell gained a co-location/adjacency precondition beyond what
was already sourced: Hide_Feature reuses the standard same-or-adjacent
province rule every other province-targeted spell here already
enforces; Clairvoyance's own sourced text names no such restriction, so
none was invented (unlike Kill_Enemy's own explicit "not co-located"
check, which is Kill_Enemy-specific).

**Secret spells (ordinals 25-34), outside the 25 documented ``Spell``
members counted above**: 10 further spells ``models/advanced_ability.py``
already confirmed real via its own ``ADVANCED_ABILITY_GRANTS_SPELL``
table (Phase 128) -- each granted once a caster reaches skill 5+ in its
base ``Ability`` (``AdvancedAbility``'s own skill-5-and-up mechanic),
and none of them had any ``SPNOTE.X2``/rulebook text anywhere in this
project's archive until the user began supplying each one's own rule
text directly, one at a time. **Phase 761**: the 5 of these 10 that are
Action-Cast spells -- Gate Angel, Scar Terrain, Mystic Winds, Locate
Object, Illusory Fog -- now actually enforce this same skill-5+ "does
the caster even know this spell" gate in ``_roll_cast_success()``
(``SECRET_ACTION_SPELLS``/``SECRET_ACTION_SPELL_KNOWN_ABILITY_LEVEL``);
the other 5, Personal-Combat spells (Illusory Hero, Words of Healing,
Gate Demon, Lava Pool, Augur Combat), get the identical gate in
``turn/search_execution.py``/``turn/challenge_execution.py``. Before
this phase, only Illusory Hero and Words of Healing were ever actually
gated -- the other 8 could be cast by a caster of any skill level 1+,
a real, uncaught correctness gap this project's own docstrings had
mischaracterized as already-uniform for years.

- **Gate Angel** (``AdvancedAbility.GATE_ANGEL_SPELL``, ``Ability.WHITE``,
  Phase 194, corrected Phase 195) -- the user's own quoted rule text
  (verbatim, matching ``models/advanced_ability.py
  ADVANCED_ABILITY_DESCRIPTION`` word for word): "a hero of the same
  alignment as the spellcaster passes [through a gate to Valhalla]...
  The hero appears at the end of the current gameturn. Only one
  Valhalla hero can visit the world during a turn, so no other king
  will receive a visitor from Valhalla. Each alignment from Good to
  Evil can still be visited only once in each 5-turn period (for this
  spell, Divine kingdoms are treated as Good, and Undead as Evil). If
  more than one player casts the Gate Angel spell, one of the spells
  will be nullified. The spellcaster has no control over which hero
  arrives from Valhalla."

  1. **"The spellcaster" reads as the acting Kingdom's own alignment**
     (``state.kingdoms[kingdom_id].alignment``) -- the same "which
     Kingdom this cast concerns" convention ``_execute_charm``'s
     ``target.kingdom_id = kingdom_id`` write already establishes, not
     ``LeaderState.alignment`` (frequently unrecorded/``None``, and this
     rule names no fallback for that case). Unchanged by Phase 195.
  2. *(Phase 194's original judgment calls 2 and 3 -- "first-come-
     first-served" tie-break and "per-alignment independent 5-turn
     cooldown" -- are both superseded by the "Phase 195 addendum"
     below, which the user's own follow-up message corrected with the
     real VALHALLA mechanic. Kept here, struck through in spirit not in
     text, per this project's "correct via addendum, don't rewrite
     history" convention.)*

  **Phase 195 addendum -- the user supplied the full VALHALLA mechanic
  this spell draws its hero from, quoted in full (Italian original,
  the user's own words) plus a following English-language paragraph
  matching this project's usual ADDEND.AK-style source text:**

  "Ciascun allineamento da Buono a Malvagio (quindi non Divine o
  Undead) riceverà una visita una volta ogni cinque turni (se c'è più
  di un giocatore in un allineamento, la scelta verrà fatta a caso)...
  Solo un visitatore dal Vahlalla a turno... I personaggi appariranno a
  fianco del Re... I re Non-Morti e Divini possono entrare nel Vahlalla
  come Buoni o Malvagi, ma non ricevono visite dal Vahlalla... Il
  numero d'ordine del visitatore dal Vahlalla sarà sempre #199."

  This corrects two Phase 194 design errors and confirms new facts:

  1. **The "per-alignment independent 5-turn cooldown"
     (``_gate_angel_alignment_group()``/``gate_angel_alignment_cooldown``)
     was wrong -- replaced by the real mechanic, a rotating exclusion
     cycle over exactly 5 alignments.** "Da Buono a Malvagio" is exactly
     the 5 ``Alignment`` members strictly between ``DIVINE`` (ordinal 0)
     and ``UNDEAD`` (ordinal 7) in ``models/alignment.py``'s own
     ``ALIGNMENT_ORDINAL`` table -- ``GOOD``, ``DRUID``, ``NEUTRAL``,
     ``PAGAN``, ``EVIL`` (``GATE_ANGEL_ELIGIBLE_ALIGNMENTS``), excluding
     not just ``DIVINE``/``UNDEAD`` but also ``ANTI_HOLY``,
     ``MECHANICAL``, ``SPECIAL``. Each 5-turn cycle randomly orders
     these 5 without repetition (``GameState.gate_angel_cycle_visited``,
     cleared once all 5 have had their turn) -- ``_gate_angel_due_
     alignment()`` picks (and caches, once per ``turn_number``) which
     alignment is "due" the first time any Gate Angel cast is attempted
     that turn, exactly mirroring the user's own worked example (turn 0
     Druid, turn 1 not-Druid picks Evil, ..., turn 5 restarts with all 5
     eligible again).
  2. **Divine and Undead kingdoms never receive a visit at all** -- "ma
     non ricevono visite dal Vahlalla" is unconditional, contradicting a
     literal reading of the original Gate Angel spell text's own
     "Divine kingdoms are treated as Good, and Undead as Evil" as
     meaning they share the Good/Evil visit slot. The user's newer,
     more detailed text is authoritative: that phrase instead describes
     which roster a Divine/Undead King's *own* future legendary
     character joins if *they* achieve Valhalla entry -- a fact about
     Valhalla's own membership, not about who can *receive* a visit.
     Since ``GATE_ANGEL_ELIGIBLE_ALIGNMENTS`` never contains ``DIVINE``
     or ``UNDEAD``, a Divine/Undead kingdom's cast always fails with
     "not this alignment's turn for a Valhalla visit" -- no special-case
     check needed.
  3. **"If more than one player casts... one is nullified" /
     "la scelta verrà fatta a caso" is now modeled as genuine uniform
     randomness**, via reservoir sampling (``_gate_angel_register_
     candidate()``): every due-alignment caster whose own roll succeeds
     is a candidate, and each new candidate replaces the current
     ``GameState.last_gate_angel_kingdom``/``last_gate_angel_turn``
     with probability ``1/N`` (``N`` = candidates seen so far this
     turn) -- a well-known single-pass algorithm that produces a
     uniformly random winner among all of a turn's candidates without
     needing new end-of-turn batch-resolution machinery (the concern
     Phase 194's own addendum raised and initially declined to build).
     **This means ``CastExecutionResult.applied=True`` reflects "this
     cast's own roll succeeded and it entered the drawing," not
     necessarily "this kingdom's hero is the one that actually
     arrived"** -- the same distinction this project's contested-
     province Move orders already draw (a successful order can still
     lose a later contest); the authoritative "who actually got the
     visit" fact is ``GameState.last_gate_angel_kingdom`` after the
     whole turn's dispatch completes, not any single ``CastExecutionResult``.
  4. **Stale-claim correction (Phase 877) -- every sub-bullet below
     used to say this whole cluster was "genuinely out of scope this
     phase," waiting on a per-hero roster the user hadn't supplied yet.
     That roster was supplied and wired long ago (Phase 196/386, then
     546-548/756), and nobody came back to correct this paragraph --
     the identical staleness `turn/valhalla_execution.py`'s own module
     docstring already flagged and fixed for its own copy of this note
     (its "Stale as of Phase 689" addendum). Corrected here to match:**
     - **The Valhalla hero is a real, synthesized ``LeaderState``.**
       ``models/valhalla.py VALHALLA_ROSTER`` holds the full 5-per-
       alignment (Good/Druid/Neutral/Pagan/Evil), 150-entry named-hero
       roster; ``turn/valhalla_execution.py _spawn_valhalla_visitor()``
       draws from it and materializes the visitor. Both confirmed
       structural facts hold exactly as stated: **leader id is always
       ``199``** (``models/valhalla.py VALHALLA_VISITOR_LEADER_ID``),
       and it **spawns at the recipient King's own location** (falling
       back to the Kingdom's own ``home_province`` in the one edge case
       of no recorded King -- an unsourced but reasonable fallback,
       not a documented rule).
     - **Escalating per-visit action allowance** (1 action turns 1-2, 2
       actions turns 3-4, ... 5 actions from turn 9 on) is recorded at
       spawn time (``LeaderState.valhalla_allowed_phase_count``, via
       ``models/valhalla.py _valhalla_stay_phase_count()``) and
       enforced at dispatch (``turn/plan_dispatch.py``'s own
       ``valhalla_cap_active`` gate, including the "only one Practice
       phase" rule below).
     - **The visitor's fixed, always-the-same, non-transferable magic
       item** is created via ``GameState.add_item()`` at spawn time and
       tracked as ``LeaderState.valhalla_fixed_item_id``;
       ``turn/trade_execution.py`` blocks Give specifically on it.
       Skipped entirely for the two roster heroes whose own
       ``fixed_item`` is ``None`` (``models/valhalla.py``'s own
       docstring names the two still-unresolved item names) -- no item
       is fabricated in their place.
     - **Practice limited to one phase of the stay, spell-immunity
       except Resurrection, and army hand-off to the lowest-numbered
       leader (or adjacent-province garrison commander) on departure**
       are all wired (the phase cap above; this module's own spell-
       immunity check; ``turn/valhalla_execution.py process_valhalla_
       departure()``/``_reassign_visitor_armies()`` for hand-off and
       item/loot routing). **Turn-deadline voiding stays confirmed out
       of scope entirely**, genuinely not a stale claim: this codebase
       has no in-engine "did this Kingdom miss the deadline" detector
       at all (``turn/missed_deadline.py``'s own module docstring -- an
       external, caller-level fact nothing in ``GameState`` tracks), so
       there is no hook to attach this one rule to without inventing an
       external contract this project doesn't otherwise have.

  ``Spell.GATE_ANGEL`` is added to ``turn/cast_decode.py``'s
  ``NO_TARGET_SPELLS`` -- the rulebook text names no target field at all
  ("the spellcaster has no control over which hero arrives"), matching
  Skeletal_Army's own precedent. No real sample data exists to validate
  this decode against (``cast_decode.py``'s own docstring already notes
  the Trade->Cast rewrite for secret spells 25-34 is "deliberately not
  handled" anywhere in this project), so this is a structural inference
  from the rule text, not confirmed against real Cast phases the way the
  25 documented spells are.

- **Scar Terrain** (``AdvancedAbility.SCAR_TERRAIN_SPELL``,
  ``Ability.NECROMANCY``, Phase 201) -- the user's own quoted rule text
  (verbatim): "-2 Taxation, Change Race at 0. New spell (can be casted
  using the command CA-ST): By the horrible power of this spell, a
  co-located or adjacent province is scarred and mangled, and its tax
  base is reduced by 2 gold immediately and permanently. When the tax
  base reaches 0 gold, the province becomes incapable of supporting
  normal life forms. If it's a land province, the racial type will
  change to Orcs, Dragons or Trolls (usually by immigration from an
  adjacent province) and the army type will change to something
  suitable to the new racial type. Sea provinces will just lose
  whatever provincial racial and army type they may have." Unlike Gate
  Angel, this one names a real target ("a co-located or adjacent
  province"), the same shape as every other province-targeted spell
  here -- added to ``turn/cast_decode.py PROVINCE_TARGET_SPELLS``, not
  ``NO_TARGET_SPELLS``.

  1. **The -2 gold reduction is fully modeled**: ``_execute_scar_
     terrain`` increments the new ``ProvinceState.scar_terrain_gold_
     reduction`` field by ``SCAR_TERRAIN_TAX_REDUCTION`` (2) on every
     successful cast, uncapped (no maximum is stated, the same
     "uncapped when no cap is given" treatment ``turn/encounter.py
     roll_hand_of_death_damage()`` established) and cumulative
     ("immediately and permanently" -- an add, not a set, unlike
     Earthquake's own ``tax_modifier_percent`` which is explicitly "not
     cumulative"). No terrain restriction and no skill-level scaling --
     the text gives neither, unlike Tornado's per-level destroy chance.
  2. **Phase 721 -- "when the tax base reaches 0 gold" is now real,
     fully resolved, and wired.** This paragraph used to say this
     project has no tax/revenue-collection system, blocking the check
     -- stale since Phase 412 (`turn/tax_base.py`) the very next phase,
     never corrected. Closed for real by ``Desktop/SCAR.md`` (user-
     supplied, 2026-09-02, a disassembly-level report of ``AK.EXE``/
     ``AK.OVR`` with a validated Python reference implementation),
     which gives the complete, real algorithm the earlier note assumed
     unrecoverable. Checked immediately at cast-success time (the
     compiled routine does ``ptax[x,y] := Max(0,ptax[x,y]-2)`` then the
     zero-check back-to-back, not deferred to any per-turn sweep): if
     ``province.tax`` is known, ``scar_terrain_is_exhausted(max(0,
     province.tax - province.scar_terrain_gold_reduction))`` (deliberately
     excluding ``mine_gold_bonus`` -- the real ``ptax`` mutation has no
     mine interaction at all; that combination is ``turn/tax_base.py
     province_tax_yield()``'s own separate, later design choice for the
     *displayed yield*, not part of the real exhaustion trigger) decides
     whether ``apply_scar_terrain_collapse()`` runs. A province never
     bridged from a real world file (``tax is None``) never collapses --
     the same "no data isn't a true zero" stance ``province_tax_yield()``
     itself already takes.

     **Real, load-bearing correction from SCAR.md, not assumed**: the
     real trigger is "tax after this cast = 0," not "tax was positive
     and just became 0" -- a successful cast on an *already*-exhausted
     province re-runs the *entire* repopulation roll again, discarding
     whatever race/recruits are already there (SCAR.md's own explicit
     correction #1, its own worked test case). No "already collapsed"
     guard exists anywhere in this mechanic, deliberately.
  3. **The collapse effect, `apply_scar_terrain_collapse()`, implements
     SCAR.md's own full algorithm (sections 1/6/7/8) -- replacing the
     old `scar_terrain_collapse()` stub entirely**, whose own caller-
     supplied-``new_land_race`` shape never matched the real mechanic:
     the real routine determines the race *itself*. Always resets
     ``race``/``recruit_type_1``/``recruit_type_2`` to ``Race.NO_RACE``/
     ``None``/``None`` first (SCAR.md correction #2 -- unconditional,
     before the sea/island check). A true Sea province (``effective_
     terrain() is Terrain.SEA`` -- this alone already correctly excludes
     exactly SCAR.md's own "Sea *without* island" case, since an Island
     province's own ``effective_terrain()`` already returns its *land*
     half per ``ProvinceState.is_island``'s own docstring, needing no
     separate check) stops here, staying ``NO_RACE``/no recruits. A
     land or Island province instead makes up to ``SCAR_TERRAIN_
     IMMIGRATION_ATTEMPTS`` (10) real neighbor rolls via the dedicated
     ``_scar_terrain_step_hex()`` helper (SCAR.md section 7.2's own
     validated dice-direction table -- deliberately *not* a reuse of
     `turn/movement.py neighbors()`, which was independently verified
     against real GW3 samples for a *different* compiled routine using
     the *opposite* y-parity convention for the identical six offset
     vectors; mixing the two would silently apply the wrong parity here).
     The first neighbor whose own real ``race`` is already Orcish/
     Dragons/Trollish (``SCAR_TERRAIN_LAND_COLLAPSE_RACES``) donates its
     ``race``/``recruit_type_1``/``recruit_type_2`` verbatim, even a
     duplicate or ``None`` pair (SCAR.md correction #4 -- no
     "regenerate from a compatibility table" substitute). Ten failed
     attempts fall back to ``_resolve_scar_terrain_fallback()``'s own
     real dice table (1-4 Orcish with a real ``army(3+b-a)`` recruit-type
     arithmetic and an independent Warg Riders coin, 5 Dragons, 6
     Trolls) -- SCAR.md section 8, transcribed exactly, including the
     coin-role warning in its own section 8.1.
  4. **The bystander report notice for this collapse (`SAY.PAS`
     `_STZero`/`_STFite`) is real, sourced, and now mechanically
     reachable -- narration wiring is Phase 722, the immediate next
     phase**, not attempted here (matching this project's own
     established "mechanic now, narration as a short, separate
     follow-up" pattern). See ``report/turn_report.py
     describe_general_intelligence_report()``'s own docstring for the
     current citation, corrected fully once Phase 722 lands.

     **Two further real SCAR.md findings, flagged here at the time,
     both now closed by later phases**: (a) SCAR.md's own section 5.3
     describes True Cross's real halving as a 50% cancellation coin-flip
     *then* the full roll, not naive ``chance / 2`` arithmetic -- closed
     in full by **Phase 725**, which found (via SCAR.md's own entry-
     points table and full 15.5 disassembly) that the gate is a shared,
     generic routine, not Necromancy-specific, and rebuilt ``turn/
     discovery_effects.py resolve_province_protection_block()`` to
     implement the real coin-flip-then-ownership-check for all 10 real
     province-targeted spell call sites, including a real, separate,
     previously-missing own-kingdom exemption the arithmetic version
     never had. (b) SCAR.md independently finds a real, compiled
     ``pt2``/secondary-terrain field (``AK.EXE DS:935D``) with the
     identical "half-Sea, half-land" shape this project's own
     ``ProvinceState.is_island`` already models -- closed by **Phase
     723**, which confirmed the two are the same real field and wired
     it into ``parser/gw_world_bridge.py``.

- **Mystic Winds** (``AdvancedAbility.MYSTIC_WINDS_SPELL``,
  ``Ability.ELEMENTAL``, Phase 204) -- the user's own quoted rule text
  (verbatim, matching ``models/advanced_ability.py
  ADVANCED_ABILITY_DESCRIPTION`` word for word): "Wind-Walking Armies.
  By the mysterious power of the 'Mystic Winds' spell, the great Wind
  Spirits of the heavens carry the mage or a co-located character into
  the sky, his fleets propelled through the air by magic breezes, his
  armies effortlessly wind-walking through the clouds. Each unit led
  by the affected leader has its movement set at 5 while the spell
  lasts and moves as an air unit. No fleet transport or air transport
  takes place: that is, each unit will use up movement points while
  under the effect of this spell. The spell ends just before the
  leader gets involved in any military battle between armies." Unlike
  Gate Angel/Scar Terrain (the two prior secret spells), this one is
  explicitly not a combat spell ("questo non è un incantesimo da
  combattimento," the user's own framing) and targets "the mage or a
  co-located character" -- a character target, the same shape as
  Oratory/Phantasmal Armies (``Spell.ILLUS_ARMIES``) above, not a
  province or no-target spell. Added to ``turn/cast_decode.py
  CHARACTER_TARGET_SPELLS``.

  1. **The movement-points effect is fully modeled, mirroring Oratory's
     own "direct persistent state write" precedent rather than a
     strength-pipeline multiplier**: on a successful cast,
     ``_execute_mystic_winds`` sets ``target.mystic_winds_active =
     True`` and, for every ``ArmyState`` the target currently commands
     (``state.armies_commanded_by``, evaluated once at cast time, the
     same "currently commanded" snapshot Oratory/Phantasmal Armies
     already use), sets ``ArmyState.movement_points =
     MYSTIC_WINDS_MOVEMENT_POINTS`` (5) -- a hard *set*, matching "has
     its movement set at 5" verbatim, not an addition. No idempotency
     guard is needed (unlike Oratory's own ``oratory_boosted_this_turn``
     check): setting an absolute value twice has the same effect as
     once, so repeated casts are naturally non-cumulative without extra
     state. An army the leader picks up *after* the cast is not
     retroactively affected, the same "snapshot at cast time" reading
     Oratory's own army-quality bump already established.
  2. **"Moves as an air unit" -- modeled (2026-11-23), see ``turn/move_execution.py
     wind_walking_army_ids_of()``/``find_transport_illegality()``: the led armies
     cross land and sea without transport, like Dragon/Eagle Wings; no fleet
     boarding takes place; each unit pays its own movement points.** The paragraph
     below is the earlier reasoning, kept for the record. This
     project's only existing "air unit" classification
     (``models/army_type.py OVERFLIGHT_AIR``) is a static, per-
     ``ArmyType`` property (Dragon Wing/Eagle Wing) consumed by combat
     rear-targeting and ``turn/movement.py``'s own terrain-cost rules --
     neither pipeline has a per-leader, per-cast override mechanism, and
     mutating ``ArmyState.army_type`` itself to fake it would corrupt
     every other lookup keyed by that field (quality, nemesis, recruit
     eligibility). ``MYSTIC_WINDS_MOVES_AS_AIR_UNIT = True`` records the
     fact for whichever future phase builds that override, the same
     "confirmed, not modeled" treatment Gate Demon's own "double
     dissipation" facts got.
  3. **"No fleet transport or air transport takes place" is likewise
     confirmed but has no subsystem to negate.** This project has never
     built a fleet-transport or air-transport mechanic anywhere (the
     term only otherwise appears in ``report/turn_report.py``'s own
     Illegal-Move narration template, never as executable logic), so
     this sentence is recorded as ``MYSTIC_WINDS_USES_MOVEMENT_POINTS_
     NORMALLY = True`` with nothing left to actually disable.
  4. **"The spell ends just before the leader gets involved in any
     military battle between armies" is wired as of Phase 250.** Every
     real army-vs-army battle in this project turned out to funnel
     through a single real function -- ``turn/battle_orchestrator.py
     fight_battle()`` -- confirmed by grepping every call site
     (``move_execution.py``, ``pursue_execution.py``, ``turn_
     processor.py``'s forced-rebattle path, and ``fight_multi_attacker_
     battle()``, which itself calls ``fight_battle()`` once per group),
     so clearing ``mystic_winds_active`` there once, for both sides,
     covers every one of those entry points without touching any of
     them -- a much narrower fix than this addendum originally
     estimated. See ``fight_battle()``'s own ``_clear_mystic_winds_
     before_battle()`` helper docstring for the exact mechanics,
     including why ``ArmyState.movement_points`` is deliberately left
     untouched (nothing in this project derives a per-``ArmyType``
     normal value to reset it to).
     ``MYSTIC_WINDS_ENDS_BEFORE_ARMY_BATTLE = True`` still records the
     underlying fact. Also cross-referenced by ``models/advanced_
     ability.py``'s own Illusory Fog description ("All air units...
     and those affected by 'Mystic Winds' Spell... have their strength
     halved", wired Phase 249) -- since the flag is now cleared
     *before* ``_build_battle_units()`` reads it for that very battle,
     a leader entering combat this turn no longer gets Illusory Fog's
     Mystic-Winds-affected treatment from an about-to-end cast, only
     from being a naturally static air unit -- the literal reading of
     "ends just before," not a guess.

- **Locate Object** (`AdvancedAbility.LOCATE_OBJECT_SPELL`,
  `Ability.PSYCHIC`, Phase 206) -- the user's own quoted rule text
  (verbatim, matching `models/advanced_ability.py
  ADVANCED_ABILITY_DESCRIPTION` word for word): "By the enchanting
  power of this spell, the provincial location of any magic item will
  be revealed to the spellcaster, as well as who is guarding the item,
  if anyone. If the magic item was lost to a wandering monster, it
  will be seen as guarded by a monster. The Psychic must specify the
  identifying number of the magic item, not the treasure name itself
  -- this is because there is sometimes more than one of the same
  magic item in the game." Not a combat spell (confirmed by the user's
  own framing) and, unlike every spell above, its target is an
  item-instance id (`models/item.py ItemInstance.item_id`) rather than
  a character, province, or nothing -- added to `turn/cast_decode.py`'s
  new `ITEM_TARGET_SPELLS`, the fourth target-shape category.

  1. **The cast-success roll is fully modeled, the same as every other
     spell** -- `_execute_locate_object` gates on
     `_roll_cast_success()` and mutates nothing (this is a pure
     information query, unlike every mutating spell above).
  2. **The actual query is a separate primitive, `locate_object(state,
     item_id)`** -- returns `LocateObjectResult(location, holder_
     leader_id)` for a leader-held item, `None` otherwise. **Phase 878**:
     wired end-to-end -- `_execute_locate_object()` now calls it itself
     on a successful cast and stashes the result on `CastExecutionResult.
     located_object`, the same "per-spell payload field on the shared
     result type" convention `discovery_defended`/`kill_enemy_berserk_
     winner`/`looted_item_ids` already established elsewhere in this
     same dataclass (a stale, corrected claim: this paragraph used to
     say `CastExecutionResult` "carries no per-spell payload field by
     design," contradicted by those very fields already existing when
     it was written). `report/turn_report.py describe_locate_object()`
     renders it via project-original text (no `SAY.PAS`/`.X2`/POWMSG
     source survives for this secret spell's own success message,
     confirmed by exhaustive grep -- user-confirmed directly to author
     replacement text, the same standing convention already used
     elsewhere for a confirmed-unsourced gap).
  3. **Only the leader-held half of "who is guarding the item, if
     anyone" is answerable at all -- confirmed absent, not guessed.**
     `models/item.py`'s own module docstring already scopes
     `ItemInstance` to leader-held items only: the real Pascal
     structure also tracks feature/monster-guarded treasure via a
     `feature_id + 256` owner-array convention, but that half was
     explicitly never modeled ("this project has no monster/feature
     loot-generation pipeline at all"). So `locate_object()` returns
     `None` for any `item_id` that doesn't exist in `GameState.items`
     or whose `owner_leader_id` is `None` -- which covers both "unknown
     item" and "guarded by a monster/lost to a wandering monster,"
     since this project has no data to distinguish those two cases
     from each other. Confirmed as a real, sourced gap (the same
     `item.py` scope boundary this project already accepted for
     Trade/Give, Phase 133), not silently guessed at.

- **Illusory Fog** (`AdvancedAbility.ILLUSORY_FOG_SPELL`,
  `Ability.ILLUSION`, Phase 207) -- the user's own quoted rule text
  (verbatim, matching `models/advanced_ability.py
  ADVANCED_ABILITY_DESCRIPTION` word for word): "Slow and Weaken Air
  Armies. By the murky power of the 'Illusory Fog' spell, the
  Illusionist summons a dense fog to blanket a province, reaching up
  to the very heavens. All air units (Dragon Wings, Eagle Wings and
  those affected by 'Mystic Winds' Spell) have their strength halved
  for any battle in the affected province, and must expend 1
  additional movement point when entering or leaving it. The movement
  point is deducted after the unit(s) have already moved. The spell
  must be cast on an adjacent or co-located province, and it
  dissipates at the end of the gameturn." Not a combat spell
  (confirmed by the user's own framing), and a province target -- the
  same shape Scar Terrain already established -- added to
  `turn/cast_decode.py PROVINCE_TARGET_SPELLS`.

  1. **The cast itself is fully modeled, the same "co-located or
     adjacent province" pattern `_execute_scar_terrain` already
     established**: `_execute_illus_fog` resolves the target via
     `_resolve_province_target`, rolls cast success, and on success
     sets the new `ProvinceState.illusory_fog_active = True` -- a
     persistent flag, the same "spell writes real state, no consuming
     pipeline exists yet" shape `illusory_terrain`/`scar_terrain_gold_
     reduction` already use above.
  2. **The strength-halving effect has a real, testable primitive,
     wired into the battle-strength pipeline as of Phase 249.**
     `ILLUSORY_FOG_STRENGTH_MULTIPLIER = 0.5` and
     `is_illusory_fog_affected_air_unit(army_type, mystic_winds_
     active)` combine the static `models/army_type.py OVERFLIGHT_AIR`
     membership with a per-army Mystic Winds flag -- resolved, as of
     Phase 249, by `turn/battle_orchestrator.py _mystic_winds_active_
     for()` the same "derive from the commanding leader, 0/False for an
     unled army" pattern `_phantasmal_armies_level_for()` already
     established, closing the "no per-army way to derive that flag"
     gap this addendum originally flagged. `illusory_fog_strength(base_
     strength, affected=...)` applies the halving, called from
     `turn/strength.py compute_effective_strength()`'s own new
     `illusory_fog_affected` parameter. `_build_battle_units()` looks
     up `state.provinces.get(province_coord).illusory_fog_active`
     once per side and combines it with each army's own Mystic-Winds-
     derived affected flag -- see that function's own docstring.
  3. **The movement surcharge is wired (Phase 651); end-of-turn
     dissipation is wired too (Phase 576, predates 651 -- this note
     was simply never updated to reflect it).** `ILLUSORY_FOG_EXTRA_
     MOVEMENT_COST = 1` ("must expend 1 additional movement point when
     entering or leaving it... deducted after the unit(s) have already
     moved") is applied in `turn/move_execution.py execute_move()`,
     right alongside `turn/conquest.py movement_cost_for_move()`'s own
     deduction -- kept separate since it targets only `is_illusory_fog_
     affected_air_unit()` units, not the whole moving party, using
     `turn/battle_orchestrator.py mystic_winds_active_for()` (made
     public this same phase) for the per-army Mystic Winds check, the
     identical derivation the strength-halving effect above already
     uses. `ILLUSORY_FOG_DISSIPATES_AT_END_OF_GAMETURN = True` records
     "it dissipates at the end of the gameturn" -- `turn/turn_
     processor.py _replenish_turn_scoped_state()` already sets
     `province.illusory_fog_active = False` unconditionally every real
     turn (Phase 576, with its own dedicated regression test), so this
     is not an open gap at all -- stale wording corrected here (Phase
     794).

**Level-dependent magnitudes with no recorded caster skill** (Tornado's
per-unit destroy chance, Plague's per-unit destroy chance, Illus_Armies'
strength bonus): fall back to level 0 (no effect), the same "no data ->
no numeric effect" convention ``turn/battle_orchestrator.py``'s
``compute_druidic_shortfall`` already uses, not a guessed level -- see
``_caster_level``.

**``wand_skill_level`` (Phase 141)**: every one of the 20 spell-casting
wands (``models/treasure.py Treasure.SPELL_WAND``) has its own
``TREASAB.X2`` label reading ``"Cast '<Spell>' at skill-2"`` -- e.g.
``Treasure.WAND_FIREBALL``'s own ``TREASURE_LABEL`` entry, transcribed
verbatim in Phase 77. Combined with rulebook [3.11]'s "A spell cast
from a magic item is automatically successful," a wand-triggered cast
is a genuinely different mechanic from a real Cast order: no success
roll at all, and every level-dependent magnitude computed as if the
caster had exactly skill level 2 in the relevant ability, regardless of
what (if anything) ``LeaderState.skills`` actually records. ``turn/
use_mi_execution.py`` (Phase 141) is the only caller that ever passes
this; every existing Cast caller/test leaves it ``None`` and gets the
prior behavior unchanged.
"""

from __future__ import annotations

import random
from contextvars import ContextVar
from dataclasses import dataclass, field

from ak_engine.models.advanced_ability import AdvancedAbility
from ak_engine.models.alignment import ALIGNMENT_BY_ORDINAL, ALIGNMENT_ORDINAL, Alignment
from ak_engine.models.army_type import (
    ARMY_TABLE,
    MONSTROUS_ARMY_RACE,
    OVERFLIGHT_AIR,
    OVERFLIGHT_SEA,
    SEA_ARMY_TYPES,
    ArmyType,
    is_land_army,
)
from ak_engine.models.discovery import Discovery
from ak_engine.models.enums import Ability, Spell
from ak_engine.models.feature import FeatureType
from ak_engine.models.game_state import ArmyState, GameState, LeaderState, MeritTally, ProvinceState
from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.office import Office
from ak_engine.models.race import HUMANOID_RACES, Race
from ak_engine.models.sex import Sex
from ak_engine.turn.sea_transport import apply_carrier_destruction
from ak_engine.models.temper import Temper
from ak_engine.models.sex import Sex
from ak_engine.models.treasure import ENHANCED_CHARM_ELIGIBLE_CATEGORIES, TREASURE_CATEGORY, Treasure
from ak_engine.turn.sickness import make_sick
from ak_engine.models.valhalla import VALHALLA_VISITOR_LEADER_ID
from ak_engine.turn.cast_decode import CHARACTER_TARGET_SPELLS, CastRequest
from ak_engine.turn.combat import Quality
from ak_engine.turn.discovery_effects import (
    arcane_valor_hit_points_bonus,
    effective_skill_level,
    equipped_combat_weapon,
    holder_is_immune_to_spell,
    holds_bow_of_elven_kings,
    resolve_province_protection_block,
)
from ak_engine.turn.encounter import (
    CHARACTER_HIT_POINTS,
    Combatant,
    MeleeSwing,
    archery_free_attack_bonus,
    bow_of_elven_kings_archery_damage_bonus,
    bow_of_elven_kings_archery_hit_bonus,
    loot_defeated_leader,
    melee_mastery_damage_bonus,
    combine_melee_hit_multipliers,
    melee_mastery_offensive_hit_multiplier,
    resolve_melee_duel,
    weapon_defensive_hit_multiplier,
    weapon_grants_auto_invisibility,
    weapon_melee_damage_bonus,
    weapon_offensive_hit_multiplier,
)
from ak_engine.turn.experience import add_experience
from ak_engine.turn.hex_numbering import decode_hex_number
from ak_engine.turn.movement import Direction, MapBounds, direction_between, is_adjacent, neighbor_in_direction
from ak_engine.turn.office_holder import resolve_all_office_holders, resolve_office_holder

ACTION_SPELL_BASE_CHANCE = 0.15
ACTION_SPELL_CHANCE_PER_LEVEL = 0.15

# Regolamento AK.txt [3.10] (Phase 192): "Le probabilita' di successo per
# incantesimi non possono mai superare il 95%" -- a universal cap on every
# spell-cast success chance, not just Action-Cast's own formula.
ACTION_SPELL_CHANCE_CAP = 0.95

# [3.10]: "I Reami Pagani... sono coadiuvati da un Ordine di Maghi... un
# modificatore +10% nei loro tentativi di lanciare qualsiasi incantesimo
# fuorche' quelli di Magia Bianca."
PAGAN_MAGE_ORDER_BONUS = 0.10

# Office.PAGAN_KING's own second, unique perk (models/office.py
# OFFICE_TITLE_DESCRIPTION, Phase 664): "The League will supply all
# your Pagan characters with charms which will add 10% to their chance
# to cast a White Magic spell." Genuinely separate from PAGAN_MAGE_
# ORDER_BONUS above -- that one is alignment-based (any Pagan Kingdom,
# every school except White) and pre-existing; this one is title-gated
# (only while a leader of this Kingdom holds PAGAN_KING) and White-
# Magic-only, the opposite polarity. The two branches are mutually
# exclusive (``ability is not Ability.WHITE`` vs. ``ability is Ability.
# WHITE``), so a Pagan Kingdom holding the title never double-counts.
PAGAN_KING_WHITE_MAGIC_BONUS = 0.10

# Phase 703: the 5 "_PLACES" Advanced Abilities (`models/advanced_
# ability.py` -- HOLY/DARK/ELEMENTAL/PSYCHIC/ILLUSORY_PLACES), each
# identically worded, e.g. HOLY_PLACES: "At any Monastery, Altar or
# Great Hall, the success chance to cast a White Magic spell is
# increased by 20%... For Action spells, the bonus is applied if that
# feature type is in the same province as the character, and is not
# occupied by a monster." A separate, same-valued constant from `turn/
# encounter.py`'s own `PERSONAL_COMBAT_PLACES_BONUS_PERCENT` (Search
# Feature's own consumer, a different formula entirely) -- matching
# this project's own established per-module citation convention
# (`PAGAN_MAGE_ORDER_BONUS`/`PERSONAL_COMBAT_PAGAN_MAGE_ORDER_BONUS`
# are likewise two separate 0.10 constants, one per system).
PLACES_BONUS_PERCENT = 0.20

# Each _PLACES ability's own real spell-school scope -- there is no
# White/Necromancy/Elemental/Psychic/Illusion member missing and no
# ability covers more than one school (confirmed by reading all 5
# descriptions directly, not inferred).
PLACES_ABILITY_FOR_ABILITY: dict[Ability, AdvancedAbility] = {
    Ability.WHITE: AdvancedAbility.HOLY_PLACES,
    Ability.NECROMANCY: AdvancedAbility.DARK_PLACES,
    Ability.ELEMENTAL: AdvancedAbility.ELEMENTAL_PLACES,
    Ability.PSYCHIC: AdvancedAbility.PSYCHIC_PLACES,
    Ability.ILLUSION: AdvancedAbility.ILLUSORY_PLACES,
}

# Each _PLACES ability's own 3 named Feature types, verbatim from its
# own description text (`models/feature.py FeatureType`'s own real
# members -- no missing-concept blocker, every named Feature already
# exists in this project).
PLACES_FEATURE_TYPES: dict[AdvancedAbility, frozenset[FeatureType]] = {
    AdvancedAbility.HOLY_PLACES: frozenset({FeatureType.MONASTERY, FeatureType.ALTAR, FeatureType.GREAT_HALL}),
    AdvancedAbility.DARK_PLACES: frozenset({FeatureType.TOMB, FeatureType.CRYPT, FeatureType.CATACOMBS}),
    AdvancedAbility.ELEMENTAL_PLACES: frozenset(
        {FeatureType.SACRED_ROCK, FeatureType.MOUNT_PEAK, FeatureType.AS_MONUMENT}
    ),
    AdvancedAbility.PSYCHIC_PLACES: frozenset({FeatureType.TOWER, FeatureType.TEMPLE, FeatureType.LOST_TEMPLE}),
    AdvancedAbility.ILLUSORY_PLACES: frozenset({FeatureType.MAG_POOL, FeatureType.MAZE, FeatureType.LABYRINTH}),
}

# Office.GOOD_KING's own second, unique perk: "the Plague spell has a
# -15% chance of affecting any unit owned by your Kingdom or in its
# territory." Applied inside ``apply_plague_exposure()``.
GOOD_KING_PLAGUE_PROTECTION = 0.15

# AKGEN runtime_mechanics.spellcasting.action_slots_per_school (Phase 387):
# how many real Cast orders a leader may attempt per Ability, per turn,
# keyed by their own skill level in that Ability -- independent of the
# success-chance formula above, and independent of *which* spell in that
# Ability's own pool is attempted each time ("same_action_spell_may_
# repeat": true -- confirmed by scoping the slot counter to (leader,
# Ability) below, never to the specific Spell requested).
ACTION_CAST_SLOTS_LEVEL_1_TO_2 = 1
ACTION_CAST_SLOTS_LEVEL_3 = 2
ACTION_CAST_SLOTS_LEVEL_4_PLUS = 3

# The same AKGEN source also confirmed 4 more real spellcasting rules,
# originally left deliberately NOT wired here (Phase 387):
# - `combat_slots_per_school` (1 slot at level 1, 2 at level 2+, per
#   encounter), plus its tightly-coupled sibling `same_combat_spell_
#   may_repeat_in_encounter: false`: DONE (Phase 732) -- `turn/
#   encounter.py try_consume_combat_cast_slot()`, called from `turn/
#   search_execution.py`/`turn/challenge_execution.py`'s own two real
#   `resolve_personal_combat_spell_cast()` call sites, both leader and
#   guardian-monster casters alike, a wand-cast (`[3.11]`) exempt.
# - `damp_magic` (halves the roll) / `damp_college` (blocks a specific
#   Ability's combat spells entirely inside that feature): DONE (Phase
#   617) -- `Power.DAMP_MAGIC`/`Power.DAMP_COLLEGE` are both live,
#   consulted via `search_execution.py`'s own `feature_power_event`
#   (`derive_feature_event()`) at the real Cast-tactic call sites.
# - `places_of_power_bonus_percentage_points` (+20% to the roll): DONE
#   (Phase 703) -- the 5 `_PLACES` Advanced Abilities (`HOLY_PLACES`
#   et al., `models/advanced_ability.py`) turned out to be the real,
#   sourced mechanism this note's own "no code checks" gap was
#   describing. `_caster_holds_places_bonus()` below (Action-Cast) and
#   `turn/search_execution.py`'s own Cast-tactic resolver (Search
#   Feature) both wire it now -- see `PLACES_BONUS_PERCENT`'s own
#   citation just below.

# Regolamento AK.txt [4.25.3]: "10% di probabilita' di essere distrutte, piu'
# un 10% per livello dell'autore dell'incantesimo" (Plague).
PLAGUE_BASE_DESTROY_CHANCE = 0.10
PLAGUE_DESTROY_CHANCE_PER_LEVEL = 0.10

# [4.24.2]: "un 10% di probabilita' per livello del mago di essere distrutte" (Tornado).
TORNADO_DESTROY_CHANCE_PER_LEVEL = 0.10
# SAL.X2 (the text a character reads on reaching skill level 5 in a magic school): "At levels 5 and up, the usual 15% per level
# increase in the cast chance is discontinued ... The effects of the "Tornadoes", "Fireball" and "Ice Suspension" spells [Necromancy:
# "Skeletal Armies", "Plague" and "Hand of Death"; Illusion: "Mirror Image" and "Phantasmal Armies"] are also capped at level 4".
# The Personal-Combat spells already work that way (``turn/encounter.py PERSONAL_COMBAT_SPELL_LEVEL_CAP``); the Action spells here
# now do too: both the per-level term of the cast chance and the level an effect scales with stop at 4.
ACTION_SPELL_LEVEL_CAP = 4
# [4.2.5]: 350 armies in the whole game, living and dead -- also the size of the table the original's Skeletal Army scans.
WORLD_UNIT_CAP = 350

# [4.25.2] Kill Enemy cast as an Action spell: chance that a success kills instead of causing a coma
# (user ruling 2026-11-25).
KILL_ENEMY_ACTION_DEATH_CHANCE = 0.85

# [4.22.1]: "+60% for one turn" (Bless) / [4.24.3]: zeroes revenue (Earthquake).
BLESS_TAX_BONUS_PERCENT = 60
EARTHQUAKE_TAX_MODIFIER_PERCENT = -100

# Phase 704 (AdvancedAbility.ENHANCED_EARTHQUAKE, the Tidal Wave): "a
# 5% chance per level of the spellcaster of being destroyed... but
# weakening by 5% upon entering each new province."
TIDAL_WAVE_CHANCE_PER_LEVEL = 0.05
TIDAL_WAVE_CHANCE_DECAY_PER_PROVINCE = 0.05

# Discovery.txt (Phase 270, anti-spell ward Discoveries -- see module
# docstring's own Phase 270 addendum): each of these replaces the base
# spell's own effect for the defended side, rather than reducing it by a
# formula this project has any source for.
# Penicillin (vs Plague): "affected armies will have a 50% chance of
# losing one level of quality" -- flat, in place of the caster-level-scaled
# destroy chance.
PENICILLIN_QUALITY_DOWNGRADE_CHANCE = 0.50
# Giant Fan (vs Tornado): "a 50% chance of losing one level of quality" --
# in place of the caster-level-scaled destroy chance.
GIANT_FAN_QUALITY_DOWNGRADE_CHANCE = 0.50
# Reinforced Concrete (vs Earthquake): "income ... will only decrease by
# 3 gold" -- a flat gold reduction, replacing the -100%-revenue effect
# entirely (see ProvinceState.tax_flat_reduction).
REINFORCED_CONCRETE_TAX_REDUCTION = 3
# Propaganda Megaphones (vs Oratory, Phase 391 -- AKGEN's own confirmed
# `battle_engine.special_events` row, independently corroborated by
# this project's own pre-existing Discovery.txt flavor text, both
# saying the exact same "33%" figure): "each opposing army will have
# only a 33% chance of being affected by their leader's Oratory" --
# checked per army (not per caster/target pair), against *that army's
# own* kingdom_id, the same Giant-Fan-style per-army convention above.
PROPAGANDA_MEGAPHONES_AFFECTED_CHANCE = 0.33

# Scar Terrain (Phase 201, secret spell, user-supplied): "-2 Taxation...
# reduced by 2 gold immediately and permanently." An add, not a set --
# see module docstring's own Scar Terrain addendum for why this differs
# from Earthquake's own (not-cumulative) tax_modifier_percent.
SCAR_TERRAIN_TAX_REDUCTION = 2

# "the racial type will change to Orcs, Dragons or Trolls" -- the real
# eligible-donor/fallback race set, SCAR.md sections 1/6/8.
SCAR_TERRAIN_LAND_COLLAPSE_RACES = (Race.ORCISH, Race.DRAGONS, Race.TROLLISH)

# SCAR.md section 7: up to 10 random-direction immigration attempts
# before falling back to the dice table (section 8).
SCAR_TERRAIN_IMMIGRATION_ATTEMPTS = 10

# SCAR.md section 8: the real `army(3+b-a)` arithmetic for an Orcish
# fallback's own recruit_type_1 -- `a` is the first coin (subtracted),
# `b` the second (added), per that section's own worked table.
_SCAR_TERRAIN_ORC_ARMY_BY_ORDINAL_OFFSET: dict[int, ArmyType] = {
    2: ArmyType.AXEMEN,
    3: ArmyType.PHALANX,
    4: ArmyType.LEGION,
}

# "NUOVE REGOLE E MODIFICHE": "L'incantesimo Benedizione (Bless) ora rimuove
# le unita' morte in una provincia. La probabilita' e' del 10% + 10% per
# livello in Magia Bianca di chi lancia l'incantesimo." (Phase 60.)
BLESS_GRAVEYARD_CLEAR_BASE_CHANCE = 0.10
BLESS_GRAVEYARD_CLEAR_CHANCE_PER_LEVEL = 0.10

# [4.24.1]: eligible for Flood -- land, non-mountain (Sea is already water;
# Mountain is explicitly excluded by the rulebook's own wording).
_FLOOD_ELIGIBLE_TERRAIN = frozenset({Terrain.PLAINS, Terrain.DESERT, Terrain.JUNGLE, Terrain.FOREST})

# Discovery.FLOOD_DAMS (Discovery.txt, Phase 885): "When it's cast on a
# province owned by your kingdom, affected armies currently in the
# target province will immediately lose one movement point." Read as
# the *reduced* effect (this project's own established convention for
# every anti-spell ward's descriptive text) -- the rulebook's own base
# [4.24.1] clause already models the un-reduced consequence for land
# armies caught in a Flood ("remain blocked for the rest of the turn",
# `turn/move_execution.py is_flooded_province()`/`_land_crossing_
# blocked()`, Phase 693/737); Flood Dams' own real effect is this
# separate, immediate, one-time movement-point cost, applied once at
# cast time to every land army already standing in the target
# province. **Phase 888**: the same armies are now also excused from
# the ongoing rest-of-turn block their own real "reduction" framing
# implies -- `ArmyState.flood_dams_exempt_at` (set here, consulted by
# `turn/move_execution.py find_transport_illegality()`/`_land_crossing_
# blocked()`) is the per-army "already paid this turn's flood toll"
# state that field's own earlier docstring said didn't exist yet.
FLOOD_DAMS_MOVEMENT_POINT_PENALTY = 1

# Gate Angel (Phase 195, user-supplied VALHALLA text): "Ciascun allineamento
# da Buono a Malvagio (quindi non Divine o Undead)" -- the 5 Alignment
# members strictly between DIVINE (ordinal 0) and UNDEAD (ordinal 7) in
# models/alignment.py's own ALIGNMENT_ORDINAL table.
GATE_ANGEL_ELIGIBLE_ALIGNMENTS = (
    Alignment.GOOD,
    Alignment.DRUID,
    Alignment.NEUTRAL,
    Alignment.PAGAN,
    Alignment.EVIL,
)


# Mystic Winds (Phase 204, user-supplied): "Each unit led by the affected
# leader has its movement set at 5" -- a hard set, not a bonus. See the
# module docstring's own Phase 204 addendum for the remaining three
# confirmed-but-unmodeled facts.
MYSTIC_WINDS_MOVEMENT_POINTS = 5
MYSTIC_WINDS_MOVES_AS_AIR_UNIT = True  # modeled: move_execution.wind_walking_army_ids_of()
MYSTIC_WINDS_USES_MOVEMENT_POINTS_NORMALLY = True  # modeled: no auto-boarding under the spell
MYSTIC_WINDS_ENDS_BEFORE_ARMY_BATTLE = True

_SPELL_ABILITY: dict[Spell, Ability] = {
    Spell.CHARM: Ability.PSYCHIC,
    Spell.KILL_ENEMY: Ability.NECROMANCY,
    Spell.RESURRECTION: Ability.WHITE,
    Spell.PART_SEA: Ability.WHITE,
    Spell.BLESS: Ability.WHITE,
    Spell.FLOOD: Ability.ELEMENTAL,
    Spell.TORNADO: Ability.ELEMENTAL,
    Spell.EARTHQUAKE: Ability.ELEMENTAL,
    Spell.ORATORY: Ability.PSYCHIC,
    Spell.PLAGUE: Ability.NECROMANCY,
    Spell.ILLUS_TERRAIN: Ability.ILLUSION,
    Spell.ILLUS_ARMIES: Ability.ILLUSION,
    Spell.SKELETAL_ARMY: Ability.NECROMANCY,
    Spell.CLAIRVOYANCE: Ability.PSYCHIC,
    Spell.HIDE_FEATURE: Ability.ILLUSION,
    Spell.GATE_ANGEL: Ability.WHITE,
    Spell.SCAR_TERRAIN: Ability.NECROMANCY,
    Spell.MYSTIC_WINDS: Ability.ELEMENTAL,
    Spell.LOCATE_OBJECT: Ability.PSYCHIC,
    Spell.ILLUS_FOG: Ability.ILLUSION,
}


def action_spell_ability(caster: LeaderState, spell: Spell) -> Ability:
    """The talent ``caster`` casts the Action spell ``spell`` with."""

    return _spell_ability(caster, spell)


@dataclass(frozen=True)
class CastRoll:
    """The dice of an Action Cast, for the GM's processing log: the chance the spell had (0..1) and what was rolled (0..1);
    it takes effect when ``roll < chance``."""

    chance: float
    roll: float

    def describe(self) -> str:
        """"prob. 60% rolled 78" -- whole percentages when the chance is one, one decimal otherwise."""

        percent = self.chance * 100
        if abs(percent - round(percent)) < 1e-9:
            return f"prob. {round(percent)}% rolled {int(self.roll * 100)}"
        return f"prob. {percent:.1f}% rolled {self.roll * 100:.1f}"


# Set by ``_roll_cast_success()`` and picked up by ``execute_cast()``, which hangs it on the result: the many
# ``_execute_*`` handlers each call ``_roll_cast_success()`` once and none of them needs to know.
_LAST_CAST_ROLL: ContextVar[CastRoll | None] = ContextVar("last_cast_roll", default=None)


@dataclass(slots=True)
class CastExecutionResult:
    request: CastRequest
    applied: bool
    reason: str | None = None  # set when applied is False
    # The dice of the cast, when it came to a roll (the GM's processing log shows them: prob. 60% rolled 78).
    cast_roll: CastRoll | None = None
    # Phase 270: set when the defending side's own anti-spell ward
    # Discovery changed the spell's effect (see module docstring's own
    # Phase 270 addendum) -- ``applied`` stays True (the spell *was*
    # cast/resolved), this only flags that its outcome isn't the base,
    # un-defended one.
    discovery_defended: Discovery | None = None
    # Phase 310: Kill_Enemy's own [4.25.2] Berserk-retaliation-on-
    # failure -- "a" (caster survived, the retaliating target died in
    # the melee) / "b" (target survived, the caster died) / None (no
    # melee -- every spell but a failed Kill_Enemy, or the exhausted-
    # max_rounds draw). See ``_execute_kill_enemy``'s own docstring.
    kill_enemy_berserk_winner: str | None = None
    # A successful Action-cast Kill Enemy that killed its victim outright (85%) instead of
    # leaving him in a coma (15%); ``looted_item_ids`` then lists what the caster took.
    kill_enemy_victim_killed: bool = False
    # ... or left him in the coma instead; either way, the victim's sex, for the pronouns of the telling.
    kill_enemy_coma: bool = False
    kill_enemy_victim_sex: Sex | None = None
    # The battle forced by raising a Skeletal Army in a province held by an enemy ([4.2.5]),
    # fought by ``turn/plan_dispatch.py`` right after the cast; a ``BattleReport`` (typed loosely
    # to avoid importing the battle orchestrator here). ``None`` for every other cast.
    battle_report: object | None = None
    # Phase 313: item ids the Berserk retaliation's loser owned, transferred
    # to the winner via `turn/encounter.py loot_defeated_leader()` -- [5.9]'s
    # "looting a vanquished foe's treasure, magic items changing hands".
    # Empty unless `kill_enemy_berserk_winner` is set and the loser owned
    # something.
    looted_item_ids: list[int] = field(default_factory=list)
    # Phase 612: every Melee swing of the Berserk-retaliation duel itself
    # (`resolve_melee_duel()`'s own `EncounterCombatResult.melee_swings`,
    # discarded before this phase), for narrating each individually --
    # the same `ChallengeExecutionResult`/`PursueExecutionResult` field
    # `report/turn_report.py describe_kill_enemy_berserk_retaliation()`
    # now reads. `"a"` = the caster, `"b"` = the target (the same order
    # `resolve_melee_duel(caster_combatant, target_combatant, rng)` is
    # called in below). Empty unless `kill_enemy_berserk_winner` is set.
    melee_swings: tuple[MeleeSwing, ...] = ()
    wielded_weapons: tuple[Treasure | None, Treasure | None] = (None, None)  # (caster, target) in that duel (_LWield)
    # Phase 492: High Chancellor's own Crystal Ball addendum -- "It will
    # also list all offices and titles held by the kingdom of the
    # spied-upon character." Set only by a Chancellor-cast Clairvoyance
    # (``_execute_clairvoyance()``'s own Phase 492 addendum); ``None`` for
    # every other spell, and for an ordinary (non-Chancellor) Clairvoyance
    # cast -- this payload is the Crystal Ball's own extra benefit, not
    # something base Clairvoyance grants on its own.
    clairvoyance_target_offices: list[Office] | None = None
    # A Charm cast by an Undead King that bent the Hero's alignment ([4.21] "Seduzione"): (before, after). ``None`` when it
    # changed nothing (or the caster is no Undead King).
    alignment_changed: tuple[Alignment, Alignment] | None = None
    # Phase 722: True exactly when this successful Scar Terrain cast
    # triggered ``apply_scar_terrain_collapse()`` (the province's tax
    # base hit 0). Needed by ``report/turn_report.py record_spell_
    # world_events()`` to render the real ``_STZero``/``_STFite`` SAY.PAS
    # notices -- can't be safely re-derived from ``province.race is
    # Race.NO_RACE`` alone, since a Sea province can legitimately
    # already be NO_RACE from world generation, unrelated to this cast.
    scar_terrain_collapsed: bool = False
    # A successful Gate Angel: whether this Kingdom's prayer held the turn's one visit right after it was cast (the report
    # tells a refusal apart from a promise broken later by another caster).
    gate_angel_took_slot: bool = False
    # Phase 878: a successful Locate Object cast's own real answer
    # (``locate_object()``'s return value, called from within
    # ``_execute_locate_object()`` itself rather than left for a caller
    # to recompute independently). ``None`` for every other spell, and
    # for a Locate Object cast whose own target item can't be answered
    # at all (unknown item, or a feature/monster-guarded one -- this
    # project's data model can't distinguish those two cases from each
    # other, see ``locate_object()``'s own docstring).
    located_object: LocateObjectResult | None = None
    # Phase 935: a successful Bless's own graveyard-cleanup roll (Phase
    # 60 addendum, below) -- the ``ArmyType`` of every ``GraveyardEntry``
    # the roll actually cleared from ``GameState.battle_graveyard[coord]``,
    # in the same order they were stored. Empty (the default) both when
    # the roll missed and when the province's own graveyard was already
    # empty -- ``report/turn_report.py``'s own companion-sentence
    # renderer treats both the same way real fixture text does (see that
    # module's own Phase 935 addendum), so this field doesn't need to
    # distinguish them. ``[]`` for every other spell.
    bless_graveyard_cleared: list[ArmyType] = field(default_factory=list)
    # The order numbers of those armies (parallel to ``bless_graveyard_cleared``; ``None`` for a hand-built grave entry).
    bless_graveyard_cleared_ids: list[int | None] = field(default_factory=list)
    # Phase 936: a successful Skeletal Army cast's own real raised
    # armies (``ArmyState`` references, already added to ``state.
    # armies`` by ``_execute_skeletal_army()`` -- kept here only so
    # ``report/turn_report.py render_skeletal_army_outcome()`` can build
    # each one's own real "Nth Skel <ArmyType>" display name via
    # ``turn/army_naming.py make_army_display_name()``, the same
    # ``army_id``-based ordinal the real Army List table itself uses).
    # Empty both when the roll missed and when ``raised_count`` was 0
    # for any reason (empty graveyard, ``necromancy_level`` 0) -- see
    # ``_execute_skeletal_army()``'s own Phase 936 addendum for why
    # those two cases are no longer distinguished. ``[]`` for every
    # other spell.
    skeletal_army_raised: list[ArmyState] = field(default_factory=list)
    # Phase 937: a successful Tornado's own real destroyed armies
    # (``ArmyState`` snapshots taken right before ``state.remove_army()``
    # -- the ``ArmyState`` objects themselves are otherwise gone from
    # ``state.armies`` by the time a caller could read this). Needed by
    # ``report/turn_report.py render_tornado_outcome()`` to build each
    # one's own real "the Nth <ArmyType>" display name. Empty both when
    # the roll missed and when nothing was actually destroyed (every
    # army present was Giant-Fan-defended, or there were no armies at
    # all in the target province) -- that companion sentence reads the
    # same either way, matching Bless's own identical convention.
    # ``[]`` for every other spell.
    tornado_destroyed: list[ArmyState] = field(default_factory=list)
    # Phase 948: a successful Tornado's own real Giant-Fan-defended
    # quality-downgrade outcome (``Discovery.GIANT_FAN``, `_execute_
    # tornado()`'s own already-existing mechanic, previously computed and
    # discarded) -- ``SAY.PAS``'s own shared `_APSick,_ATTorn` label
    # (`"the ~ spell struck = in @ and reduced them by one quality
    # level."`) confirms Tornado shares Plague's exact real template for
    # this outcome, structurally inferred (no independent Tornado-
    # specific fixture example survives) from Plague's own fixture-
    # confirmed version of the identical text. ``[]`` for every other
    # spell, and whenever no Giant-Fan-protected army actually rolled the
    # downgrade this cast.
    tornado_quality_downgraded: list[ArmyState] = field(default_factory=list)
    # Flood: the land armies standing in the province that Discovery.FLOOD_DAMS made lose one movement point
    # (``SPELL_CAST_ANNOUNCEMENT[Spell.FLOOD]``, SAY.PAS ``_ASlow``: "the Flood slowed = in @, causing them to lose
    # one movement point"). Empty for every other case.
    flood_slowed: list[ArmyState] = field(default_factory=list)
    # Earthquake on a Sea province with ENHANCED_EARTHQUAKE: the Tidal Wave -- every province it went through (with the
    # armies it destroyed there) and whether it ran off the map. ``tidal_wave_cast`` tells a wave with nothing in its way
    # from an ordinary Earthquake.
    tidal_wave_cast: bool = False
    tidal_wave_steps: list[TidalWaveStep] = field(default_factory=list)
    tidal_wave_left_the_map: bool = False
    # Phase 944: a successful Plague's own real destroyed armies, the same
    # "``ArmyState`` snapshot before ``state.remove_army()``" idiom as
    # ``tornado_destroyed`` above (via ``apply_plague_exposure()``'s own
    # Phase 944 return value). Empty when the roll missed, when the
    # province's own plague was already active (a repeat cast, no-op --
    # see ``_execute_plague()``'s own docstring), or when nothing was
    # actually destroyed (every army present was immune/Penicillin-
    # protected/missed its own roll). Needed by ``report/turn_report.py
    # render_plague_outcome()`` to build each one's own real "the Nth
    # <ArmyType>" display name. ``[]`` for every other spell.
    plague_destroyed: list[ArmyState] = field(default_factory=list)
    # Phase 948: a successful Plague's own real quality-downgrade outcome
    # (Penicillin-protected or already-immune, `apply_plague_exposure()`'s
    # own Phase 948 second return value) -- real fixture text confirms a
    # distinct sentence for this ("The Plague spell struck the 209th Warg
    # Riders in Rejaf and reduced them by one quality level.",
    # `SE3__T11.K1`, immediately after that same cast's own destroy
    # sentence for a different army). ``[]`` for every other spell.
    plague_quality_downgraded: list[ArmyState] = field(default_factory=list)


# 2026-11-19 bug fix, user-confirmed: of the 20 real spell-wands
# (``models/treasure.py TREASURE_WAND_SPELL``, ordinals 0-19), exactly
# 5 cast one of this module's own "Personal-Combat-only" spells (see
# this module's own docstring) -- Holy Symbol (Golden Cross), Hand of
# Death (Glove of Death), Fireball (Wand of Fire), Psychic Blast
# (Antennae of Psychic Blasting), Invisibility (Ring of Invisibility).
# Before this fix, using one of these 5 items via Use_MI always fell
# through to the generic ``"spell effect not modeled"`` rejection below
# -- accurate (nothing *is* modeled for these spells outside personal
# combat) but not what the real game tells the player. User's own
# words, quoted directly: "Sono oggetti che vanno usati solo in
# combattimento. Se usati fuori dal combattimento non funzionano e
# compare un messaggio tipo: 'L'oggetto non funziona perché è stato
# usato in maniera impropria'" (these are items usable only in combat;
# used outside combat they don't work, and a message like "the item
# doesn't work because it was used improperly" appears). Scoped to
# exactly these 5 (not the other 10 Personal-Combat-only spells, which
# have no real wand item at all and can never reach this dispatch in
# practice) and to a genuine wand trigger (``wand_skill_level is not
# None``) specifically, since that's what the user's own description
# names ("oggetti") -- an ordinary skill-based Cast order naming one of
# these 5 ordinals directly is a separate, still-unconfirmed scenario
# (never observed in any real sample Cast phase, per ``turn/cast_
# decode.py``'s own docstring) left on the pre-existing generic
# fallback rather than guessed at here.
WAND_PERSONAL_COMBAT_ONLY_SPELLS = frozenset(
    {Spell.HOLY_SYMBOL, Spell.HAND_OF_DEATH, Spell.FIREBALL, Spell.PSYCHIC_BLAST, Spell.INVISIBILITY}
)

# Named so ``report/turn_report.py describe_cast()`` can render the
# user-supplied message for this one specific rejection reason (every
# other reason this module ever sets stays correctly silent, per that
# function's own docstring) without duplicating the literal string.
WAND_USED_IMPROPERLY_REASON = "the item doesn't work because it was used improperly"
# The reason of a Cast of one of the spells this project does not execute: nothing happened, so nothing is reported.
SPELL_EFFECT_NOT_MODELED_REASON = "spell effect not modeled"


def execute_cast(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random | None = None,
    *,
    board_width: int | None = None,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Apply a decoded Cast request to ``state``, for the spells this project can execute.

    See the module docstring for exactly which spells that is and why.
    ``rng`` is only ever consumed when the caster has real ``skills``
    data recorded (see the module docstring's success-roll section) --
    every existing caller/test that doesn't set it is unaffected.
    ``board_width`` only matters for the province-targeted spells; every
    other spell ignores it. ``wand_skill_level`` is Phase 141's own
    Use_MI wand-cast override -- see the module docstring's own
    "wand_skill_level" section; ``None`` (every existing caller) leaves
    this function's prior behavior unchanged.

    **Phase 547** -- ``VALHALLA.txt``'s own "can be affected by any
    spell except Resurrection" gates every real character-targeted
    spell here (``turn/cast_decode.py CHARACTER_TARGET_SPELLS``, minus
    ``Spell.RESURRECTION`` itself) when the target is the current
    Valhalla visitor (``LeaderState.valhalla_active_turn`` set --
    guards against a stale/departed leader still sitting at id 199).
    Every province/item-targeted spell is untouched -- their own
    ``request.target`` never resolves to a leader id at all.

    ``board_width`` (Phase 780, default ``None``) falls back to ``state.
    board_width``; every internal use of the map's own height now reads
    ``state.board_height`` directly instead of the wrong (Super-AK)
    constant it silently used before this phase.

    **Phase 1046 bug fix**: the acting leader (the one issuing this Cast
    order) was never checked for liveness at all -- a leader who died
    earlier in the same turn can still have a later-phase Cast order
    dispatched for them (directly via ``turn/plan_dispatch.py
    _dispatch_cast()``, or via its Trade-of-a-secret-spell rewrite into
    a Cast), since neither call site, nor ``dispatch_phase()``/``run_
    leader_plan()`` further up, has any leader-liveness gate of their
    own. This is the identical "dead leader with a stale later-phase
    order" gap already fixed for Leave/Pick_Up (Phase 821), Practice
    (822), Hire (823), ASpy (824), Recruit (825), and Use_MI (826) --
    ``use_mi_execution.py``'s own Phase 826 docstring explicitly flagged
    this exact Cast-side exposure as known and deliberately left open at
    the time. Every one of this function's own ``_execute_*`` handlers
    bare-indexes ``state.leaders[leader_id]`` with no guard of its own,
    so without this check the handler raises an unhandled ``KeyError``
    (caught upstream only by ``run_leader_plan()``'s top-level ``try``/
    ``except``, so it never crashed the whole turn, but surfaced as an
    opaque exception instead of a clean refusal). Resolved the same way
    as every sibling fix: refuse outright, before dispatching to any
    spell handler, whenever the acting leader no longer exists -- fixed
    once here rather than at each of the two real call sites, so both
    (and any future one) are covered by construction.
    """

    if leader_id not in state.leaders:
        return CastExecutionResult(request, applied=False, reason="acting leader not found")

    rng = rng if rng is not None else random.Random()
    board_width = board_width if board_width is not None else state.board_width
    spell = request.spell
    _LAST_CAST_ROLL.set(None)

    if spell in CHARACTER_TARGET_SPELLS and spell is not Spell.RESURRECTION and request.target == VALHALLA_VISITOR_LEADER_ID:
        visitor = state.leaders.get(VALHALLA_VISITOR_LEADER_ID)
        if visitor is not None and visitor.valhalla_active_turn is not None:
            return CastExecutionResult(request, applied=False, reason="the Valhalla visitor is immune to this spell")

    refusal = _action_cast_refusal(state, state.leaders[leader_id], spell, wand_skill_level)
    if refusal is not None:
        return CastExecutionResult(request, applied=False, reason=refusal)

    if spell is Spell.CHARM:
        result = _execute_charm(state, kingdom_id, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.KILL_ENEMY:
        result = _execute_kill_enemy(state, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.RESURRECTION:
        result = _execute_resurrection(state, kingdom_id, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.PART_SEA:
        result = _execute_part_sea(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.FLOOD:
        result = _execute_flood(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.TORNADO:
        result = _execute_tornado(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.EARTHQUAKE:
        result = _execute_earthquake(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.BLESS:
        result = _execute_bless(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.ILLUS_TERRAIN:
        result = _execute_illus_terrain(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.ILLUS_ARMIES:
        result = _execute_illus_armies(state, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.ORATORY:
        result = _execute_oratory(state, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.PLAGUE:
        result = _execute_plague(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.SCAR_TERRAIN:
        result = _execute_scar_terrain(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.SKELETAL_ARMY:
        result = _execute_skeletal_army(state, kingdom_id, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.CLAIRVOYANCE:
        result = _execute_clairvoyance(state, kingdom_id, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.HIDE_FEATURE:
        result = _execute_hide_feature(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell is Spell.GATE_ANGEL:
        result = _execute_gate_angel(state, kingdom_id, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.MYSTIC_WINDS:
        result = _execute_mystic_winds(state, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.LOCATE_OBJECT:
        result = _execute_locate_object(state, leader_id, request, rng, wand_skill_level)
    elif spell is Spell.ILLUS_FOG:
        result = _execute_illus_fog(state, leader_id, request, rng, board_width, wand_skill_level)
    elif spell in WAND_PERSONAL_COMBAT_ONLY_SPELLS and wand_skill_level is not None:
        return CastExecutionResult(request, applied=False, reason=WAND_USED_IMPROPERLY_REASON)
    else:
        return CastExecutionResult(request, applied=False, reason=SPELL_EFFECT_NOT_MODELED_REASON)

    result.cast_roll = _LAST_CAST_ROLL.get()
    if result.applied:
        _award_cast_experience(state, leader_id, spell, rng)
        _award_royal_title_spell_merit(state, leader_id, spell)
    return result


def _award_cast_experience(state: GameState, leader_id: int, spell: Spell, rng: random.Random) -> None:
    """Phase 460: AKGEN_reverse_engineering_report (2).md SS3.3's own
    spell-school row (base 10, "lancio pertinente riuscito; skill 0 resta
    esclusa" -- a relevant successful cast; skill 0 stays excluded).
    ``execute_cast()``'s own ``result.applied`` already means "this spell
    genuinely resolved" -- the real trigger this row names -- for every
    spell this project executes, in one choke point, rather than
    threading a separate call into each of the ~19 ``_execute_*``
    handlers individually.

    The "skill 0 excluded" clause needs an explicit check here even
    though ``_roll_cast_success()`` already refuses ``level < 1`` for the
    ordinary case -- ``wand_skill_level is not None`` (Phase 141, a
    wand-triggered cast always succeeds) and ``caster.skills is None``
    (unrecorded, treated as an automatic success) both bypass that gate
    entirely, and neither represents the caster's own real skill genuinely
    being 1+, so both must still be excluded from credit here.
    """

    award_spell_experience(state.leaders[leader_id], spell, rng)


def award_spell_experience(caster: LeaderState, spell: Spell, rng: random.Random) -> None:
    """The school-experience row of ``_award_cast_experience()`` for a caster already in hand -- shared with
    the spells cast inside a personal combat (a duel), which are real casts too."""

    ability = _spell_ability(caster, spell)
    natural_skill = caster.skills.pair_for_ability(ability)[0] if caster.skills is not None else 0
    if natural_skill < 1:
        return
    add_experience(caster, ability, 10, rng)


def _spell_ability(caster: LeaderState, spell: Spell) -> Ability:
    """``_SPELL_ABILITY[spell]``, with Charm's own Phase 183 addendum
    override: "Per i personaggi Non-Morti questo incantesimo appartiene
    alla magia Negromantica (e non alla magia Psichica)" -- an Undead
    caster's Charm draws on Necromancy instead of Psychic. No other
    spell here has a caster-dependent ability.
    """

    if spell is Spell.CHARM and caster.alignment is Alignment.UNDEAD:
        return Ability.NECROMANCY
    return _SPELL_ABILITY[spell]


# Phase 630: the 4 magic-school royal titles' own MeritTally field
# (`models/game_state.py`, Phase 379) -- `AKGEN_embedded_catalogs.
# json.txt gw_format.royal_title_system` entries 16/21/28/46 (Master of
# Elements/Amazing Houdini/Sorceror of Black Magic/Master Mind).
# `Ability.WHITE` deliberately absent -- the Priest office's own formula
# ("2*(Druid + White)", `turn/merit_points.py`) is a live ability-sum,
# not a `Tit_Pts` cumulative counter, so it has no matching field.
_TITLE_MAGIC_SCHOOL_FIELD: dict[Ability, str] = {
    Ability.ELEMENTAL: "elemental_spell_casts",
    Ability.ILLUSION: "illusionist_spell_casts",
    Ability.NECROMANCY: "necromancy_spell_casts",
    Ability.PSYCHIC: "psychic_spell_casts",
}


def _award_royal_title_spell_merit(state: GameState, leader_id: int, spell: Spell) -> None:
    """``royal_title_system`` entries 16/21/28/46: "+1 cumulative point
    when a successful [school]-school spell reaches the compiled
    title-award branch" -- ``execute_cast()``'s own ``result.applied``
    is that branch, the same "genuinely resolved" trigger ``_award_
    cast_experience()`` already uses for XP (Phase 460), but
    **deliberately without that function's own separate "skill 0
    excluded" gate** -- this counter's own sourced text names no such
    exclusion, so applying one here would be an unsourced guess.
    Recomputes ``_spell_ability()`` independently (cheap, pure lookup)
    rather than threading it through from ``_award_cast_experience``,
    since the two functions have genuinely different gating rules and
    shouldn't be coupled. Reuses ``_spell_ability()`` (not the more
    generic ``worldgen/internal_magical_locations.py spell_college()``)
    specifically to inherit Charm's own Undead-caster Necromancy
    override for free.
    """

    caster = state.leaders[leader_id]
    ability = _spell_ability(caster, spell)
    field = _TITLE_MAGIC_SCHOOL_FIELD.get(ability)
    if field is not None:
        setattr(caster.merit_tally, field, getattr(caster.merit_tally, field) + 1)


def _caster_kingdom_is_pagan(state: GameState, caster: LeaderState) -> bool:
    """Regolamento AK.txt [3.10]: "I Reami Pagani... sono coadiuvati da
    un Ordine di Maghi. Tutti i personaggi appartenenti a quel Reame
    hanno quindi un modificatore +10%..." -- True only when the
    caster's own kingdom is recorded and its alignment is
    ``Alignment.PAGAN``. Independent Heroes (``kingdom_id is None``) or
    kingdoms not yet present in ``state.kingdoms`` never get the bonus.
    """

    if caster.kingdom_id is None:
        return False
    kingdom = state.kingdoms.get(caster.kingdom_id)
    return kingdom is not None and kingdom.alignment is Alignment.PAGAN


def _caster_kingdom_holds_pagan_king_title(state: GameState, caster: LeaderState) -> bool:
    """Office.PAGAN_KING's own White-Magic-only perk (Phase 664): "The
    League will supply all your Pagan characters with charms..." --
    True whenever the current PAGAN_KING titleholder belongs to the
    same Kingdom as ``caster`` (any leader of that Kingdom benefits,
    not just the titleholder himself -- unlike Undead King's Skeletal
    Army bonus below, which is scoped to the caster being the
    titleholder specifically).
    """

    if caster.kingdom_id is None:
        return False
    holder = resolve_office_holder(state, Office.PAGAN_KING)
    if holder is None:
        return False
    holder_leader = state.leaders.get(holder.leader_id)
    return holder_leader is not None and holder_leader.kingdom_id == caster.kingdom_id


def _caster_holds_places_bonus(state: GameState, caster: LeaderState, ability: Ability) -> bool:
    """Action-Cast half of the 5 "_PLACES" Advanced Abilities (Phase
    703): the caster's own current province must hold a matching,
    unoccupied Feature -- "the bonus is applied if that feature type
    is in the same province as the character, and is not occupied by a
    monster." Unoccupied is read as ``guardian_monster is None or the
    guardian has already been looted`` (a dead guardian's own species
    stays recorded on ``Feature.guardian_monster``, only ``looted``
    flips -- see that field's own docstring).

    Distinct from ``turn/search_execution.py``'s own Cast-tactic half
    ("For Search Feature actions, the 20% bonus is applied when that
    type of feature is searched"), which has no occupancy condition at
    all -- Searching is, by definition, targeting that exact Feature,
    guarded or not.
    """

    places_ability = PLACES_ABILITY_FOR_ABILITY.get(ability)
    if places_ability is None or places_ability not in caster.advanced_abilities:
        return False
    matching_types = PLACES_FEATURE_TYPES[places_ability]
    return any(
        feature.kind in matching_types and (feature.guardian_monster is None or feature.looted)
        for feature in state.features_at(caster.location)
    )


def action_cast_slots(level: int) -> int:
    """AKGEN's own confirmed ``action_slots_per_school``: 1 slot at
    skill level 1-2, 2 at level 3, 3 at level 4 and up. ``level`` values
    below 1 (untrained) get the same 1-slot floor as level 1-2 -- moot
    in practice, since ``_roll_cast_success`` already rejects level < 1
    with "insufficient skill" before this is ever consulted.
    """

    if level <= 2:
        return ACTION_CAST_SLOTS_LEVEL_1_TO_2
    if level == 3:
        return ACTION_CAST_SLOTS_LEVEL_3
    return ACTION_CAST_SLOTS_LEVEL_4_PLUS


def _consume_action_cast_slot(state: GameState, leader_id: int, ability: Ability, level: int) -> bool:
    """Spends one of this leader's own per-``Ability``, per-turn action-
    cast slots. AKGEN's own confirmed ``failed_attempt_consumes_slot``
    is true, so this is called (and the slot spent) whenever a real
    success roll is about to happen -- win or lose -- not only on
    success; a Cast order that never reaches a roll at all (e.g. an
    invalid target, checked before ``_roll_cast_success`` by every
    ``_execute_*`` handler's own "check applicability first" order)
    never touches this counter. Returns ``False`` (no state mutated)
    once ``action_cast_slots(level)`` is already exhausted for this
    turn.
    """

    key = (leader_id, ability)
    used = state.action_casts_used.get(key, 0)
    if used >= action_cast_slots(level):
        return False
    state.action_casts_used[key] = used + 1
    return True


# Phase 761: the 5 secret Action-Cast spells (Gate Angel, Scar Terrain,
# Mystic Winds, Locate Object, Illusory Fog) never had the same
# secret-spell skill-5+ eligibility gate `turn/search_execution.py`/
# `turn/challenge_execution.py` already enforce for their own secret
# Personal-Combat spells (Illusory Hero, Words of Healing, and, as of
# this same phase, Gate Demon/Lava Pool/Augur Combat) -- `models/
# advanced_ability.py`'s own module docstring confirms the identical
# "reaching skill level 5... awards one Advanced Ability" mechanic
# applies uniformly to all 10 secret spells, this project just never
# circled back to wire the other 5. A caster below this threshold
# simply doesn't know the spell yet: no roll, no action-cast slot spent
# (checked before ``_consume_action_cast_slot`` below, same "ineligible
# means nothing happened at all" ordering as the ordinary ``level < 1``
# check right above it).
SECRET_ACTION_SPELL_KNOWN_ABILITY_LEVEL = 5
SECRET_ACTION_SPELLS = frozenset(
    {Spell.GATE_ANGEL, Spell.SCAR_TERRAIN, Spell.MYSTIC_WINDS, Spell.LOCATE_OBJECT, Spell.ILLUS_FOG}
)


INSUFFICIENT_SKILL_REASON = "insufficient skill"
SPELL_NOT_KNOWN_REASON = "spell not yet known"
NO_CAST_SLOT_REASON = "no action-cast slots remaining this turn for this ability"


def _action_cast_refusal(state: GameState, caster: LeaderState, spell: Spell, wand_skill_level: int | None) -> str | None:
    """Why this caster may not even try ``spell`` as an Action, checked before anything about its target (AK.EXE's order:
    no skill in the talent, the talent's Action casts of the turn all used, a secret spell not yet known). ``None`` when
    he may try: a magic item, a caster with no recorded skills, a spell that is not an Action spell, and the High
    Chancellor's Crystal Ball ("even if you have no skill in psychic magic") skip the check. Nothing is spent here."""

    if wand_skill_level is not None or caster.skills is None or spell not in _SPELL_ABILITY:
        return None
    if spell is Spell.CLAIRVOYANCE:
        chancellor = resolve_office_holder(state, Office.CHANCELLOR)
        if chancellor is not None and chancellor.leader_id == caster.leader_id:
            return None
    ability = _spell_ability(caster, spell)
    level = effective_skill_level(state, caster, ability)
    if level < 1:
        return INSUFFICIENT_SKILL_REASON
    if state.action_casts_used.get((caster.leader_id, ability), 0) >= action_cast_slots(level):
        return NO_CAST_SLOT_REASON
    if spell in SECRET_ACTION_SPELLS and level < SECRET_ACTION_SPELL_KNOWN_ABILITY_LEVEL:
        return SPELL_NOT_KNOWN_REASON
    return None


def _roll_cast_success(
    state: GameState,
    caster: LeaderState,
    spell: Spell,
    rng: random.Random,
    wand_skill_level: int | None = None,
    *,
    success_chance_multiplier: float = 1.0,
) -> tuple[bool, str | None]:
    """Rulebook [3.10]: 15% + 15%/level, requiring skill >= 1, capped at
    ``ACTION_SPELL_CHANCE_CAP`` (95% -- "Le probabilità di successo per
    incantesimi non possono mai superare il 95%," confirmed to be a
    universal cap, not Action-Cast-specific). Pagan Kingdoms add a
    further ``PAGAN_MAGE_ORDER_BONUS`` (+10%) to every spell except
    White Magic ("un modificatore +10% nei loro tentativi di lanciare
    qualsiasi incantesimo fuorché quelli di Magia Bianca"). See module
    docstring for the ``skills is None`` fallback and the
    ``wand_skill_level`` override (rulebook [3.11]: a wand-triggered
    cast is always successful).

    ``success_chance_multiplier`` (default 1.0, every pre-Phase-310
    caller unaffected): a per-attempt multiplier applied *before* the
    95% cap, at the same point the Pagan bonus is already added --
    Kill_Enemy's own [4.25.2] halving ("la possibilità di riuscita è
    ridotta alla metà in un incontro in un Luogo Speciale o contro un
    Eroe che comanda unità militari") is the first real caller
    (``_execute_kill_enemy``). No order between "halve" and "cap at
    95%" is stated anywhere in the source; applying the halving before
    the cap (like the Pagan bonus) keeps 95% as the one, final,
    universal ceiling regardless of any spell-specific modifier, rather
    than letting a halved-then-uncapped value exceed what a normal cast
    could ever reach.

    Phase 703: the 5 "_PLACES" Advanced Abilities add a further
    ``PLACES_BONUS_PERCENT`` (+20%) when the caster holds the matching
    ability and stands in a province with an unoccupied, matching
    Feature -- see ``_caster_holds_places_bonus()``'s own docstring for
    the full reasoning, added in the same block as the two Pagan
    bonuses, before ``success_chance_multiplier``/the cap.
    """

    if wand_skill_level is not None:
        return True, None
    if caster.skills is None:
        return True, None

    ability = _spell_ability(caster, spell)
    level = effective_skill_level(state, caster, ability)
    if level < 1:
        return False, INSUFFICIENT_SKILL_REASON
    if spell in SECRET_ACTION_SPELLS and level < SECRET_ACTION_SPELL_KNOWN_ABILITY_LEVEL:
        return False, SPELL_NOT_KNOWN_REASON

    if not _consume_action_cast_slot(state, caster.leader_id, ability, level):
        return False, NO_CAST_SLOT_REASON

    chance = ACTION_SPELL_BASE_CHANCE + ACTION_SPELL_CHANCE_PER_LEVEL * min(level, ACTION_SPELL_LEVEL_CAP)
    if ability is not Ability.WHITE and _caster_kingdom_is_pagan(state, caster):
        chance += PAGAN_MAGE_ORDER_BONUS
    if ability is Ability.WHITE and _caster_kingdom_holds_pagan_king_title(state, caster):
        chance += PAGAN_KING_WHITE_MAGIC_BONUS
    if _caster_holds_places_bonus(state, caster, ability):
        chance += PLACES_BONUS_PERCENT
    chance *= success_chance_multiplier
    chance = min(chance, ACTION_SPELL_CHANCE_CAP)
    roll = rng.random()
    _LAST_CAST_ROLL.set(CastRoll(chance=chance, roll=roll))
    if roll < chance:
        return True, None
    return False, "spell failed"


def _effect_level(
    state: GameState, caster: LeaderState, ability: Ability, wand_skill_level: int | None = None
) -> int:
    """The level a spell's *effect* scales with: the caster's level, but never above ``ACTION_SPELL_LEVEL_CAP`` (SAL.X2)."""

    return min(_caster_level(state, caster, ability, wand_skill_level), ACTION_SPELL_LEVEL_CAP)


def _caster_level(
    state: GameState, caster: LeaderState, ability: Ability, wand_skill_level: int | None = None
) -> int:
    """Real skill level (Discovery ability bonuses included, see
    ``turn/discovery_effects.py``) if recorded, else 0 -- see module
    docstring's "level-dependent magnitudes" section. ``wand_skill_level``,
    when given, overrides unconditionally (Phase 141: a wand always casts
    "at skill-2").
    """

    if wand_skill_level is not None:
        return wand_skill_level
    return effective_skill_level(state, caster, ability)


def _resolve_province_target(state: GameState, caster: LeaderState, target_number: int, board_width: int, *, require_adjacent: bool = True):
    """Decodes+validates a province-targeted spell's raw target. See module docstring.

    Returns ``(None, None)`` if the decoded province is unknown to
    ``state`` or (when ``require_adjacent``) isn't the caster's own
    province or one adjacent to it.
    """

    coord = decode_hex_number(target_number, board_width)
    province = state.provinces.get(coord)
    if province is None:
        return None, None
    if require_adjacent and coord != caster.location:
        bounds = MapBounds(board_width, state.board_height)
        if not is_adjacent(caster.location, coord, bounds):
            return None, None
    return coord, province


def _execute_charm(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.22.1] / Phase 183 addendum: "se lanciato su un Eroe che si trova
    nella stessa provincia e che non comanda unita' militari permette a
    chi lo usa di assoldare l'Eroe gratuitamente (fatti salvi i costi di
    mantenimento che vanno comunque pagati)" -- a co-located Hero
    commanding no armies is hired for free; this project has no
    separate "free hire" flag, so upkeep is simply whatever the normal
    per-turn treasury accounting already charges for that Hero's
    commanded armies (there are none here) -- nothing extra to apply.
    See module docstring for why this still differs from Hire in having
    no "must already be independent" requirement.

    **A co-located Hero who commands armies is not a free-hire target**
    -- newly required this phase, since the source's own condition
    ("che non comanda unita' militari") was previously unchecked. The
    quoted text's own "Altrimenti" ("otherwise") branch -- "consente a
    chi lancia l'incantesimo di ingraziarsi il suo avversario e sfuggire
    incolume al combattimento" -- describes Charm's *other* usage mode
    instead: a Personal-Combat cast against an armed opponent, modeled
    separately in ``turn/encounter.py``'s own Phase 183 addendum
    (``CHARM_FLEE_ALWAYS_SUCCEEDS``), not this Action-Cast function.

    **Undead-King "Seduzione" branch, confirmed but not modeled here**:
    when an Undead King (not a Hero) casts Charm on a Hero purely as an
    Action Spell, the source says it gradually transforms the target
    into Undead instead of hiring them (alignment shifts 1-3 ordinal
    positions per successful cast, per ``models/alignment.py
    ALIGNMENT_ORDINAL`` -- Phase 162's own table), with the target's
    own resistance growing with skill level even though the spell's
    base success chance itself doesn't drop. Left unimplemented: the
    resistance formula (how skill level actually reduces the
    transformation, distinct from -- and coexisting with -- the
    unaffected base success roll) isn't specified precisely enough to
    model without guessing, the same category of gap as this file's own
    Resurrection King-Heir case above.

    **Phase 522 addendum -- the paragraph above is now stale**:
    ``AKGEN_reverse_engineering_report (3).md`` SS88-96 (disassembly of
    ``AK.EXE:0x11224-0x11320``, the one physical branch that performs
    this conversion) supplies the exact, deterministic step-budget
    formula the previous paragraph said wasn't sourced precisely enough
    to model: not a random roll and not a flat "1-3 ordinal positions"
    -- New Rules gives ``12 div max(1, Total_USkill(target))`` (this
    project has no Old/New Rules toggle, so -- the same "New Rules,
    unconditionally" convention as Phase 439's alignment-decay formula
    and Phase 450's election-vote-weight formula -- this is simply *the*
    formula here), where ``Total_USkill`` sums the target's own raw
    skill level (not aptitude) across all 15 ``Ability`` members
    (``REPORTS.PAS``'s own ``Total_USkill(ldr) < 7`` King-points check
    reuses the identical helper, confirming what it measures). See
    ``_total_usable_skill()``/``_apply_undead_king_alignment_
    conversion()`` below for the implementation: gated on the caster
    being a King (``LeaderState.is_king`` -- an Undead Hero caster never
    converts, confirmed by ``RQ.TXT:3248-3249``), the target not already
    Undead, and no pending Analytical Psychology return recorded for the
    target. The step loop always takes at least one alignment-ordinal
    increment and is forced to take one more if it lands on
    ``Alignment.ANTI_HOLY`` -- Hellish can never be the final resting
    alignment of a successful conversion.

    Fixing this also required a small correction just below: this
    function used to set ``target.analytical_psychology_revert_
    kingdom_id`` whenever the target's *pre-charm* Kingdom owned the
    Discovery, even on a same-Kingdom Charm that doesn't actually change
    ``target.kingdom_id`` at all. The dossier's own SS90 (gate 4) is
    explicit that "on one's own Hero, ``LKing`` doesn't change and no
    return-King is recorded" -- and an Undead King charming their own
    already-loyal Hero purely to trigger conversion (the dossier's own
    case 6) is exactly the scenario the old, over-eager marker would
    have wrongly blocked. The marker is now only set on a genuine
    cross-Kingdom reassignment.

    **Phase 302 (Discovery.ANALYTICAL_PSYCHOLOGY, a real bug found in a
    dedicated bug-hunt audit)**: the source text is explicit that this
    Discovery does *not* block Charm outright -- "the spell will work,
    but it wears off at the end of the turn, and the charmed character
    will never Search features or risk combat." So when the target's
    own (pre-charm) kingdom owns this Discovery, the reassignment below
    still happens exactly as normal, but ``target.analytical_
    psychology_revert_kingdom_id`` is set to the target's own original
    kingdom -- ``turn/turn_processor.py run_turn()``'s own end-of-turn
    sweep reverts ``kingdom_id`` back to it and clears the field.
    "Never Search" is enforced by ``turn/search_execution.py
    execute_search()`` itself refusing to run while this field is set;
    "risk combat" needs no separate enforcement here, since Search is
    the only combat-risking action this project's Charm precondition
    above (co-located, army-less target) leaves the caster able to
    order the newly-charmed character into.

    **Phase 499 -- ``AdvancedAbility.ENHANCED_CHARM``**: "In addition to
    its other effects, the victim of a Charm spell now will also hand
    over one magic item, if available." Wired here only, not into the
    Personal-Combat Charm-as-Flee usage (``turn/encounter.py
    CHARM_FLEE_ALWAYS_SUCCEEDS``) -- that usage has no failure path
    modeled in this project at all (it always succeeds, no roll), so
    the source's own "if it's used as an encounter spell and it fails"
    qualifier never applies there, and "one magic item" reads most
    naturally as this Action-Cast hiring effect's own addendum, not the
    Flee escape. On a successful cast, if the caster holds the ability
    and the target owns at least one eligible item (``GameState.
    items_held_by``, filtered to ``models/treasure.py ENHANCED_CHARM_
    ELIGIBLE_CATEGORIES`` -- Phase 539, ``AKGEN_reverse_engineering_
    report (4).md`` SS12.1: only ordinals 0-66 are eligible, never Gold
    Hoards/Quest items/the sentinel/the 93-98 Named Uniques), the
    highest-``item_id`` eligible one transfers to the caster via
    ``GameState.transfer_item`` -- SS12.1's own ``NT_Owned`` pseudocode
    always overwrites its ``index`` result on every match while scanning
    ascending, so the *last* (highest-index) eligible instance is the one
    actually picked, not an arbitrary one. (Before Phase 539 this used an
    unfiltered, first-item pick -- a real bug, not a deliberate
    simplification; see that phase's own commit for the fix.) Same
    transfer primitive ``turn/encounter.py loot_defeated_leader()``
    already uses for looting.

    **Phase 529 -- King targets are not Action-Charm-acquirable**:
    ``AKGEN_reverse_engineering_report (3).md`` SS6.1/SS15.1 (``AK.EXE:
    0x11064``'s own eligibility gate, "target non e' un King da
    acquisire") is explicit that a King target -- unlike an ordinary
    Hero -- is excluded from Action Charm's free-hire effect outright,
    while remaining fully charmable in Personal Combat (SS15.1's own
    "non immune al Charm usato negli incontri"). This project's
    ``LeaderState.is_king`` flag (Phase 40) is the exact same signal
    already used by ``turn/hire_fire_decode.py``'s "cannot-hire-a-King"
    check, reused here rather than invented -- checked alongside the
    existing co-location/army-count preconditions above, before the
    cast roll (a King target never even attempts the roll, matching the
    source's own "eleggibilita'" gate ordering).
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.leader_id == caster.leader_id:
        return CastExecutionResult(request, applied=False, reason="a character cannot charm himself")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")
    if state.armies_commanded_by(request.target):
        return CastExecutionResult(request, applied=False, reason="target commands military units")
    if target.is_king:
        return CastExecutionResult(request, applied=False, reason="a King cannot be acquired by Action Charm")

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    # Phase 531: AKGEN_reverse_engineering_report (4).md SS8 -- a target
    # holding the Helm of Psychic Dampening (models/treasure.py AMULET_
    # BLOCKED_SPELLS) is immune to Charm outright, regardless of which
    # school the caster drew on to cast it (the amulet blocks the named
    # spell, not "whatever school this particular cast used") -- checked
    # independent of and before Analytical Psychology's own separate
    # revert-later mechanic.
    if holder_is_immune_to_spell(state, request.target, request.spell):
        return CastExecutionResult(request, applied=False, reason="target is immune (anti-magic amulet)")

    if (
        target.kingdom_id is not None
        and target.kingdom_id != kingdom_id
        and Discovery.ANALYTICAL_PSYCHOLOGY in state.kingdoms[target.kingdom_id].discoveries
    ):
        target.analytical_psychology_revert_kingdom_id = target.kingdom_id
    if target.kingdom_id != kingdom_id:
        # Entering the kingdom's service, exactly as a Hire does.
        target.hire_turn = state.turn_number
        if target.kingdom_id is None:
            target.merit_tally = MeritTally()  # what a free Hero did before counts for no Imperial Office
    target.kingdom_id = kingdom_id
    alignment_before = target.alignment
    if caster.alignment is Alignment.UNDEAD:
        _apply_undead_king_alignment_conversion(caster, target)
    alignment_changed = (
        (alignment_before, target.alignment)
        if alignment_before is not None and target.alignment is not None and target.alignment is not alignment_before
        else None
    )
    if AdvancedAbility.ENHANCED_CHARM in caster.advanced_abilities:
        eligible_items = [
            item
            for item in state.items_held_by(request.target)
            if TREASURE_CATEGORY.get(item.treasure) in ENHANCED_CHARM_ELIGIBLE_CATEGORIES
        ]
        if eligible_items:
            stolen = max(eligible_items, key=lambda item: item.item_id)
            state.transfer_item(stolen.item_id, leader_id)
    return CastExecutionResult(request, applied=True, alignment_changed=alignment_changed)


# Phase 522: AKGEN_reverse_engineering_report (3).md SS90/SS94's own gate-1
# numerator -- "12 div max(1, Total_USkill(target))". Named after the
# source's own identifier (35EB:1EA9), not renamed to this project's usual
# snake_case style, since it's quoted directly in several docstrings above
# and below and a mismatch would make cross-referencing the dossier harder.
UNDEAD_CONVERSION_STEP_BUDGET_NUMERATOR = 12


def _total_usable_skill(leader: LeaderState) -> int:
    """AKGEN_reverse_engineering_report (3).md SS93: ``Total_USkill`` sums a
    character's own raw skill level (not aptitude) across all 15 ``Ability``
    members, ``Tactical`` through ``Sage`` -- confirmed via ``REPORTS.PAS``'s
    own ``Total_USkill(ldr) < 7`` initial-King-points check reusing the
    identical helper (same dossier section, independent call site).

    ``leader.skills is None`` (unrecorded) reads as 0 for every ability,
    the same "unrecorded means weakest case" fallback this module's own
    ``_award_cast_experience()`` already uses for its ``natural_skill``
    read.
    """

    if leader.skills is None:
        return 0
    return sum(leader.skills.pair_for_ability(ability)[0] for ability in Ability)


def is_unfinalized_royal_heir(leader: LeaderState) -> bool:
    """Whether ``leader`` is still eligible for Royal-Heir-specific treatment
    (Resurrection-restores-the-dead-King, the "Royal Heir" report-name
    substitution) -- **Phase 553**, ``AKGEN_reverse_engineering_report
    (5).md`` SS6.2/SS11.1 (``REPORTS.PAS Get_HName``, machine-verified):
    the real engine gates both on ``Total_USkill(ldr) < 7`` every time,
    not on an edge-triggered "has Practice ever raised a skill" flag.
    ``leader.is_royal_heir`` still marks "occupies the Royal-Heir slot,
    not yet finalized into a real King by ``turn/succession.py
    create_king()``" -- this function adds the numeric half of the real
    eligibility check on top of it.
    """

    return leader.is_royal_heir and _total_usable_skill(leader) < 7


def _apply_undead_king_alignment_conversion(caster: LeaderState, target: LeaderState) -> None:
    """AKGEN_reverse_engineering_report (3).md SS88-96 (``Undead_Action_
    Charm``, ``AK.EXE:0x11224-0x11320``) -- see ``_execute_charm``'s own
    Phase 522 addendum for the full citation and design rationale. Call
    site already confirmed ``caster.alignment is Alignment.UNDEAD`` and a
    successful cast; this function applies the remaining three gates and,
    if all pass, the deterministic step loop.
    """

    if not caster.is_king:
        return
    if target.alignment is None or target.alignment is Alignment.UNDEAD:
        return
    if target.analytical_psychology_revert_kingdom_id is not None:
        return

    step_budget = UNDEAD_CONVERSION_STEP_BUDGET_NUMERATOR // max(1, _total_usable_skill(target))
    undead_ordinal = ALIGNMENT_ORDINAL[Alignment.UNDEAD]
    anti_holy_ordinal = ALIGNMENT_ORDINAL[Alignment.ANTI_HOLY]

    ordinal = ALIGNMENT_ORDINAL[target.alignment]
    while True:
        ordinal += 1
        step_budget -= 1
        if ordinal == undead_ordinal:
            break
        if ordinal == anti_holy_ordinal:
            continue
        if step_budget <= 0:
            break
    target.alignment = ALIGNMENT_BY_ORDINAL[ordinal]


def kingdom_has_discovery(state: GameState, kingdom_id: int | None, discovery: Discovery) -> bool:
    """Phase 1048: the common "does this Kingdom hold Discovery X"
    ward-check this module's own counter-Discovery spells (Hidden
    Tattoos vs. Kill Enemy, Flood Dams vs. Flood, Giant Fan vs. Tornado,
    Reinforced Concrete vs. Earthquake, Propaganda Megaphones vs.
    Oratory, Penicillin vs. Plague) each independently re-wrote as
    ``kingdom_id is not None and Discovery.X in state.kingdoms[kingdom_
    id].discoveries`` -- see each call site's own Phase 1048 addendum.
    ``kingdom_id=None`` (an unowned province, an ownerless army) safely
    reads as "doesn't hold it," the same default every one of those
    call sites already used.
    """

    return kingdom_id is not None and discovery in state.kingdoms[kingdom_id].discoveries


def _kill_enemy_combatant(state: GameState, leader: LeaderState, *, temper: Temper | None) -> Combatant:
    """Same construction as ``challenge_execution.py _leader_combatant()`` (Phase 50),
    duplicated rather than shared -- see that function's own docstring for
    why. ``temper`` is an explicit override, not ``leader.temper``: the
    Berserk retaliator below fights with a temperament "assumed for the
    occasion" ([4.25.2]'s own wording), not their own permanently
    recorded one, so the caller decides what to pass.

    **Phase 684 -- now wired with the same weapon/bow bonuses its
    ``challenge_execution.py`` counterpart already had** (Phase 535/536/
    682 had never reached this Augur-Combat retaliator, flagged during
    Phase 682's own audit; closed here alongside the identical gap in
    ``patrol_execution.py``/``pursue_execution.py``'s own duplicate
    ``_leader_combatant()``).

    **Bug fix**: ``arcane_valor_hit_points_bonus()`` (Phase 538, "Arcane's
    Valor" -- +5 combat hit points for personally holding the Scepter of
    Life, +2 more for the King's own whole Kingdom, active only under
    ``GameType.ARCANES``) was introduced independently of Phase 684's own
    weapon-bonus sweep and never propagated here (nor to ``patrol_
    execution.py``'s/``pursue_execution.py``'s own identical duplicate
    builders, fixed alongside this one) even though ``challenge_
    execution.py``/``battle_orchestrator.py``/``search_execution.py``/
    ``turn/random_encounter_execution.py`` all already fold it into
    their own starting ``hit_points`` -- a real, silent inconsistency
    under the ARCANES game type specifically (0 for every other game,
    per that function's own docstring).
    """

    melee_skill = effective_skill_level(state, leader, Ability.MELEE)
    archery_skill = effective_skill_level(state, leader, Ability.ARCHERY)

    neutral_bonus = False
    if leader.kingdom_id is not None:
        kingdom = state.kingdoms.get(leader.kingdom_id)
        neutral_bonus = kingdom is not None and kingdom.alignment is Alignment.NEUTRAL

    defender_office = resolve_office_holder(state, Office.DEFENDER)
    damage_reduction = 1 if defender_office is not None and defender_office.leader_id == leader.leader_id else 0
    illus_mage_office = resolve_office_holder(state, Office.ILLUS_MAGE)
    always_acts_first = illus_mage_office is not None and illus_mage_office.leader_id == leader.leader_id
    necro_mage_office = resolve_office_holder(state, Office.NECRO_MAGE)
    is_necro_mage = necro_mage_office is not None and necro_mage_office.leader_id == leader.leader_id
    has_melee_hit_points_ability = AdvancedAbility.MELEE_HIT_POINTS in leader.advanced_abilities
    effective_race = leader.race
    if effective_race is None and leader.kingdom_id is not None:
        leader_kingdom = state.kingdoms.get(leader.kingdom_id)
        effective_race = leader_kingdom.race if leader_kingdom is not None else None
    is_humanoid = effective_race in HUMANOID_RACES
    weapon = equipped_combat_weapon(state, leader.leader_id)
    holds_bow = holds_bow_of_elven_kings(state, leader.leader_id)

    return Combatant(
        name=leader.name,
        hit_points=CHARACTER_HIT_POINTS + arcane_valor_hit_points_bonus(state, leader),
        melee_skill=melee_skill,
        archery_skill=archery_skill,
        neutral_duelist_bonus=neutral_bonus,
        temper=temper,
        damage_reduction=damage_reduction,
        has_melee_hit_points_ability=has_melee_hit_points_ability,
        offensive_hit_multiplier=(
            combine_melee_hit_multipliers(
                melee_mastery_offensive_hit_multiplier(leader.advanced_abilities), weapon_offensive_hit_multiplier(weapon)
            )
        ),
        melee_damage_dealt_bonus=(
            melee_mastery_damage_bonus(leader.advanced_abilities) + weapon_melee_damage_bonus(weapon)
        ),
        archery_hit_bonus=bow_of_elven_kings_archery_hit_bonus(holds_bow),
        missile_damage_dealt_bonus=bow_of_elven_kings_archery_damage_bonus(holds_bow),
        defensive_hit_multiplier=weapon_defensive_hit_multiplier(weapon),
        is_invisible=weapon_grants_auto_invisibility(weapon),
        equipped_weapon=weapon,
        is_undead_or_anti_holy=leader.alignment in (Alignment.UNDEAD, Alignment.ANTI_HOLY),
        is_humanoid=is_humanoid,
        has_duellists_medal_ability=AdvancedAbility.MELEE_DUELLISTS_MEDAL in leader.advanced_abilities,
        has_control_temper_ability=AdvancedAbility.MELEE_CONTROL_TEMPER in leader.advanced_abilities,
        archery_free_attack_bonus=archery_free_attack_bonus(leader.advanced_abilities),
        always_acts_first=always_acts_first,
        regenerates_hp=(1 if is_necro_mage else 0),
        regenerates_hp_interval=(2 if is_necro_mage else 1),
    )


def _execute_kill_enemy(
    state: GameState, leader_id: int, request: CastRequest, rng: random.Random, wand_skill_level: int | None = None
) -> CastExecutionResult:
    """Rulebook [4.25.2] (quoted in full): "il mago costruisce una statuetta
    dell'avversario di cui desidera la morte, quindi 'uccide' la
    statuetta... Se l'incantesimo riesce, la vittima viene uccisa nello
    stesso modo in cui era stata distrutta la statuetta. Se fallisce, la
    vittima designata attaccherà l'autore dell'incantesimo assumendo per
    l'occasione un temperamento Berserk, se necessario anche
    aggredendolo in quella stessa fase. ... la possibilità di riuscita è
    ridotta alla metà in un incontro in un Luogo Speciale o contro un
    Eroe che comanda unità militari... I Re sono immuni a questo
    incantesimo."

    **Phase 310 -- four gaps closed, all sourced from the same passage
    above (previously undocumented as gaps at all -- Phase 29's own
    version only ever modeled the base "succeeds -> dies" case)**:

    1. **King immunity** ("I Re sono immuni"): checked before any
       success roll, the same "check applicability first" order every
       other precondition here uses.
    2. **Halved chance** ("ridotta alla metà in un incontro in un Luogo
       Speciale o contro un Eroe che comanda unità militari"): read as
       two independent triggers, either one halving the roll --
       ``state.features_at(caster.location)`` non-empty (a Special
       Place feature at the shared province, regardless of who's
       targeted) OR the target leads at least one army
       (``state.armies_commanded_by``). The rulebook's other named
       condition for this same clause -- casting at a monster guarding
       a Special Place -- is structurally unreachable here: this
       project's Kill_Enemy only ever targets a ``LeaderState``
       (``cast_decode.py CHARACTER_TARGET_SPELLS``), never a Monster,
       so that half of the disjunction has no consumer to wire yet.
       Passed to ``_roll_cast_success`` as ``success_chance_multiplier``.
    3. **Coma instead of death** ("Se viene utilizzato come incantesimo
       d'Azione può succedere che, invece di morire, la vittima cada in
       coma profondo... i suoi Talenti sono ridotti a livello zero, ma
       possono essere ripristinati con un incantesimo di
       Resurrezione"): this project's Kill_Enemy is *only* ever cast as
       an Action spell (via ``ActionCode.CAST`` -- there is no
       Individual-Combat-mode dispatch path for it anywhere in this
       project, the same structural gap as point 2's monster case), so
       a success here always produces the Action-cast outcome. No
       percentage for "può succedere" ("can happen") is sourced
       anywhere (English ``RULES.AK`` doesn't mention the coma variant
       at all), so rather than invent one, a success is read as always
       producing coma for this project's one real cast path --
       ``target.is_comatose = True`` (see ``LeaderState.is_comatose``'s
       own docstring for exactly what that zeroes and how it's cured).
       The target is never removed from ``state.leaders`` -- a coma
       victim keeps acting normally, per the user's own 2026-07-31
       clarification ("potrà comunque fare tutte le azioni").
    4. **Berserk counterattack on failure**: a real, immediate
       ``resolve_melee_duel`` between the target (Combatant.temper
       forced to ``Temper.BERSERK`` "for the occasion" -- their own
       recorded ``LeaderState.temper`` is never touched) and the caster
       (their own real temper, ordinary construction) -- "quella stessa
       fase" (that same phase) read as resolving inline, right here,
       not deferred to a later phase the way Pursue/Trail's own
       persistent chases are. Whoever loses is removed via
       ``state.remove_leader()``, same convention as every other
       personal-combat winner/loser this project already has
       (``turn/challenge_execution.py``). ``kill_enemy_berserk_winner``
       records which side won ("a" caster / "b" target / ``None`` for
       the vanishingly rare ``max_rounds``-exhausted draw); ``melee_
       swings`` (Phase 612) carries the duel's own per-round detail
       through too, both now consumed by ``report/turn_report.py
       describe_kill_enemy_berserk_retaliation()``.

    **2026-11-01, bug fix sourced directly from the user**: 5. **Undead
    immunity** ("è inefficace contro Non-Morti, fantasmi, demoni e
    simili, perché queste creature esistono solo parzialmente nel mondo
    materiale"). Checked right after King immunity, same "before any
    roll" order. Only the Undead-*aligned character* case is reachable
    (``target.alignment is Alignment.UNDEAD``) -- "fantasmi, demoni e
    simili" describes Monster-type creatures, and (per point 2 above)
    this project's Kill_Enemy has no Monster-targeted path to attach
    that half of the immunity to.

    **Hidden Tattoos** (Discovery.txt, Phase 270): "neutralize the Kill
    Enemy spell of Necromancers... All characters of the Kingdom are
    protected. Instead of being killed, the target character will be
    sick for the remainder of the gameturn and will spend his time
    practicing abilities somewhat randomly." The target survives (and
    doesn't fall comatose either, reusing the same ward for the Phase 310
    coma outcome) and, as of 2026-11-23, falls sick: its orders become
    Practice for the rest of the turn -- see ``turn/sickness.py`` for the
    user-specified rules.

    **2026-10-31 update**: this function remains the Action-Cast half
    only -- the "no Individual-Combat-mode dispatch path" and "no
    Monster-targeted path" statements in points 2-5 above described a
    real gap at the time they were written, now closed, but only on
    the *other*, newly-built half of this dual-natured spell:
    ``turn/search_execution.py _resolve_cast_tactic()``/``turn/
    challenge_execution.py _resolve_personal_combat_cast()``'s own Kill
    Enemy branches, which do reach a Monster target (Search) and do
    produce a real outright kill rather than this function's coma
    substitute. This Action-Cast function itself is unchanged by that
    build -- still character-only, still coma-on-success.
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")
    if target.is_king:
        return CastExecutionResult(request, applied=False, reason="target is a King, immune to Kill Enemy")
    if target.leader_id == caster.leader_id:
        # The original refuses it (``AK.EXE`` 0xFE75, ILLEG "could not summon the courage to carry out his instructions").
        return CastExecutionResult(request, applied=False, reason="a character cannot kill himself")
    if target.alignment is Alignment.UNDEAD:
        # Bug fix, sourced directly from the user (2026-11-01): "è
        # inefficace contro Non-Morti, fantasmi, demoni e simili, perché
        # queste creature esistono solo parzialmente nel mondo
        # materiale." This project has no Monster-targeted path for
        # Kill_Enemy to cover the "fantasmi, demoni" half of that
        # clause (see this function's own docstring point 2) -- only
        # an Undead-*aligned character* target is a reachable case, so
        # only that one is checked here, before any roll, same "check
        # applicability first" order the King immunity above uses.
        return CastExecutionResult(request, applied=False, reason="target is Undead, immune to Kill Enemy")

    # [4.25.2]: halved "in un incontro in un Luogo Speciale o contro un Eroe che comanda unità
    # militari". As an Action spell (no encounter plan involved) only the second case applies --
    # user ruling 2026-11-25; the encounter-plan uses halve it in turn/challenge_execution.py and
    # turn/search_execution.py.
    halving_applies = bool(state.armies_commanded_by(target.leader_id))
    multiplier = 0.5 if halving_applies else 1.0
    succeeded, reason = _roll_cast_success(
        state, caster, request.spell, rng, wand_skill_level, success_chance_multiplier=multiplier
    )
    if not succeeded:
        caster_combatant = _kill_enemy_combatant(state, caster, temper=caster.temper)
        target_combatant = _kill_enemy_combatant(state, target, temper=Temper.BERSERK)
        combat_result = resolve_melee_duel(caster_combatant, target_combatant, rng)
        # Phase 686: AKGEN_reverse_engineering_report (2).md SS3.3's own
        # Melee row -- "evento di mischia/duello qualificante" -- a
        # landed hit, credited once per encounter per side, independent
        # of who ultimately wins this Berserk retaliation.
        if any(s.hit for s in combat_result.melee_swings if s.attacker == "a"):
            add_experience(caster, Ability.MELEE, 10, rng)
        if any(s.hit for s in combat_result.melee_swings if s.attacker == "b"):
            add_experience(target, Ability.MELEE, 10, rng)
        if combat_result.winner == "a":  # caster survived the Berserk retaliation
            state.remove_leader(request.target)
            looted_items = loot_defeated_leader(state, winner_id=leader_id, loser_id=request.target)
            return CastExecutionResult(
                request,
                applied=False,
                reason=reason,
                kill_enemy_berserk_winner="a",
                looted_item_ids=[item.item_id for item in looted_items],
                melee_swings=combat_result.melee_swings,
                wielded_weapons=(caster_combatant.equipped_weapon, target_combatant.equipped_weapon),
            )
        if combat_result.winner == "b":  # the retaliating target killed the caster
            state.remove_leader(leader_id)
            looted_items = loot_defeated_leader(state, winner_id=request.target, loser_id=leader_id)
            return CastExecutionResult(
                request,
                applied=False,
                reason=reason,
                kill_enemy_berserk_winner="b",
                looted_item_ids=[item.item_id for item in looted_items],
                melee_swings=combat_result.melee_swings,
                wielded_weapons=(caster_combatant.equipped_weapon, target_combatant.equipped_weapon),
            )
        return CastExecutionResult(request, applied=False, reason=reason)

    # Phase 531: AKGEN_reverse_engineering_report (4).md SS8 -- a target
    # holding The True Cross (models/treasure.py AMULET_BLOCKED_SPELLS)
    # is immune to Kill_Enemy, checked before (and independent of) the
    # Hidden Tattoos Discovery ward just below.
    if holder_is_immune_to_spell(state, request.target, request.spell):
        return CastExecutionResult(request, applied=False, reason="target is immune (anti-magic amulet)")

    if kingdom_has_discovery(state, target.kingdom_id, Discovery.HIDDEN_TATTOOS):  # Phase 1048
        make_sick(state, request.target)
        return CastExecutionResult(request, applied=True, discovery_defended=Discovery.HIDDEN_TATTOOS)

    # Phase 447: Grandfather of Assassins (Office.ASSASSIN, id 43) merit
    # -- AKGEN_reverse_engineering_report (2).md SS20.5-10 -- credits the
    # caster only at this real lethal branch (success roll passed, not
    # Hidden-Tattoos-defended). Not credited on spell failure (the
    # Berserk-counterattack branch above is a different combat entirely)
    # or on a Hidden Tattoos defense (disease, no kill).
    caster.merit_tally.successful_assassinations += 1
    # [4.2.5]: as an Action spell "può succedere che, invece di morire, la vittima cada in coma
    # profondo" -- user ruling 2026-11-25: 85% the victim dies, 15% falls into a coma.
    if rng.random() < KILL_ENEMY_ACTION_DEATH_CHANCE:
        state.remove_leader(request.target)
        looted_items = loot_defeated_leader(state, winner_id=leader_id, loser_id=request.target)
        return CastExecutionResult(
            request, applied=True, kill_enemy_victim_killed=True, looted_item_ids=[item.item_id for item in looted_items],
            kill_enemy_victim_sex=target.sex,
        )
    target.is_comatose = True
    return CastExecutionResult(request, applied=True, kill_enemy_coma=True, kill_enemy_victim_sex=target.sex)


def _caster_is_divine_king(state: GameState, caster: LeaderState) -> bool:
    """[4.2.1] "Re Divino": the caster is the King of a Divine kingdom."""

    if not caster.is_king or caster.kingdom_id is None:
        return False
    kingdom = state.kingdoms.get(caster.kingdom_id)
    return kingdom is not None and kingdom.alignment is Alignment.DIVINE


def _note_king_raised_by_stranger(state: GameState, king: LeaderState, caster: LeaderState) -> None:
    """A King raised by a character of another Kingdom: his own Kingdom is told who did it ("King X was resurrected by Y of the
    realm of Z", user ruling 2026-12-20; the original has no such sentence, since there the caster always owns the one raised)."""

    if king.kingdom_id is not None and caster.kingdom_id != king.kingdom_id:
        state.king_resurrection_events.append((king.leader_id, caster.leader_id, caster.kingdom_id))


def _execute_resurrection(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.21.1]: "a character in the same province as a dead one can attempt to
    bring him back to life... with all his Talents but not the items he
    owned... and joins the service of the Kingdom that resurrected him."

    **Phase 259 -- the King-via-Heir case is now modeled too**, sourced
    from the same [4.21.1] passage: "After your King dies, you can cast
    a Resurrection spell on your Royal Heir and get your old King back
    (you're actually casting the spell on the bones carried around by
    the Heir.) If another player casts a Resurrection spell on your
    Royal Heir, you still get your old King back." ``request.target``
    referencing a *living* ``LeaderState`` still flagged
    ``is_royal_heir`` (``GameState.remove_leader()``'s own Phase 259
    addendum installs one under the dead King's own ``leader_id`` the
    instant he dies) routes here instead of the ordinary dead-leader
    path below: on success, the exact archived King (``dead_leaders``,
    keyed by that same ``leader_id`` since the Heir never changed it) is
    restored verbatim, with his own original ``kingdom_id`` intact --
    "resumes his own throne," not the caster's Kingdom, unlike an
    ordinary Hero revival, exactly matching the quote regardless of
    which King's own priest casts it.

    **Phase 251**: a successful cast increments the caster's own
    ``LeaderState.merit_tally.resurrection_bless_casts`` -- see
    ``turn/merit_points.py``'s own "Gran Sacerdote / Priest" section for
    the +1-per-cast formula this feeds, previously never incremented by
    any consumer.

    **Phase 310 -- curing a Kill_Enemy coma is also a Resurrection cast**
    ([4.25.2]: "[i Talenti] possono essere ripristinati con un
    incantesimo di Resurrezione"), checked first, before the Royal-Heir
    branch below: ``request.target`` resolving to a *living*,
    ``is_comatose`` ``LeaderState`` clears the flag on success and
    stops there -- unlike every other branch here, ``target.kingdom_id``
    is deliberately left untouched. The user's own 2026-07-31
    clarification: "Se l'incantesimo viene lanciato da un eroe o un RE
    di un altro reame, l'eroe in coma torna normale ma non cambia
    reame" (if cast by a hero or King of another kingdom, the comatose
    hero returns to normal but doesn't change kingdom) -- the one
    explicit way this project's Resurrection now differs from its own
    base "joins the service of the Kingdom that resurrected him" rule
    quoted above. No skill restoration logic is needed: comatose
    ``LeaderState.skills`` was never mutated in the first place (see
    that field's own docstring) -- clearing the flag alone un-hides the
    real, untouched values everywhere ``effective_skill_level()`` reads
    them.

    **Phase 498 -- ``AdvancedAbility.ENHANCED_RESURRECTION``**: "A
    resurrected character becomes the same alignment as the
    spellcaster's king." Applies only to the ordinary dead-Hero branch
    below (a fresh Kingdom-affiliation, matching the ability's own
    "joins the service" case) -- deliberately excluded from the
    comatose-cure branch above (no Kingdom change happens there at all,
    so there's nothing to re-align) and the King-via-Heir branch above
    (restores the archived King's own original alignment verbatim, a
    different documented rule, not a "revival" in the sense this perk
    describes).
    """

    caster = state.leaders[leader_id]

    comatose_target = state.leaders.get(request.target)
    if comatose_target is not None and comatose_target.is_comatose:
        if comatose_target.location != caster.location:
            return CastExecutionResult(request, applied=False, reason="not co-located")
        succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
        if not succeeded:
            return CastExecutionResult(request, applied=False, reason=reason)
        comatose_target.is_comatose = False
        caster.merit_tally.resurrection_bless_casts += 1
        return CastExecutionResult(request, applied=True)

    heir = state.leaders.get(request.target)
    if heir is not None and heir.is_royal_heir:
        if not is_unfinalized_royal_heir(heir):
            # Phase 553: the flag alone (heir.is_royal_heir) no longer
            # means the Resurrection option is still open -- see
            # is_unfinalized_royal_heir()'s own docstring. Once
            # Total_USkill(heir) reaches 7, the option is gone even
            # though the Heir is still alive and occupying this slot
            # (falling through to the ordinary dead_leaders branch below
            # would incorrectly resurrect the stale archived King on top
            # of a living occupant).
            return CastExecutionResult(request, applied=False, reason="Royal Heir has trained past the Resurrection threshold")
        old_king = state.dead_leaders.get(request.target)
        if old_king is None:
            return CastExecutionResult(request, applied=False, reason="target character not found")
        if heir.location != caster.location:
            return CastExecutionResult(request, applied=False, reason="not co-located")
        succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
        if not succeeded:
            return CastExecutionResult(request, applied=False, reason=reason)
        del state.dead_leaders[request.target]
        state.leaders[request.target] = old_king
        _note_king_raised_by_stranger(state, old_king, caster)
        caster.merit_tally.resurrection_bless_casts += 1
        return CastExecutionResult(request, applied=True)

    resurrector_is_divine_king = _caster_is_divine_king(state, caster)

    living = state.leaders.get(request.target)
    if living is not None:
        # [4.2.1]: "I Re Divini possono lanciare l'incantesimo di Resurrezione
        # anche sui propri personaggi viventi per trasformare il loro
        # allineamento in Buono (non possono invece farlo su personaggi che non
        # controllano)."
        if not resurrector_is_divine_king:
            return CastExecutionResult(request, applied=False, reason="target character not found")
        if living.kingdom_id != caster.kingdom_id:
            return CastExecutionResult(request, applied=False, reason="target character is not controlled by the caster")
        if living.location != caster.location:
            return CastExecutionResult(request, applied=False, reason="not co-located")
        succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
        if not succeeded:
            return CastExecutionResult(request, applied=False, reason=reason)
        living.alignment = Alignment.GOOD
        caster.merit_tally.resurrection_bless_casts += 1
        return CastExecutionResult(request, applied=True)

    target = state.dead_leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    if target.is_king and target.kingdom_id is not None:
        # A King who died THIS turn (his Heir only appears at the end of it) and is raised by the Resurrection of a later
        # phase: the same as raising him through his Heir -- he "resumes his own throne", whoever casts it ([4.21.1]: "Un Re può
        # essere riportato in vita anche da un giocatore di un altro Reame senza per questo diventare un suo personaggio"),
        # and the Heir he was owed never comes (the Divine/Enhanced/Undead alignment rules are for Heroes).
        del state.dead_leaders[request.target]
        state.pending_king_successions.discard(request.target)
        state.leaders[request.target] = target
        _note_king_raised_by_stranger(state, target, caster)
        home = state.kingdoms.get(target.kingdom_id)
        if home is not None and home.out_of_game:
            home.out_of_game = False
            home.final_report_sent = False
        caster.merit_tally.resurrection_bless_casts += 1
        return CastExecutionResult(request, applied=True)

    del state.dead_leaders[request.target]
    target.kingdom_id = kingdom_id
    kingdom = state.kingdoms.get(kingdom_id)
    # The compiled routine (``AK.EXE`` 0xF5D6-0xF72x, 2026-12-11) applies three alignment rules, in this order:
    #   1. the caster is a King of Divine alignment -> the (non-King) hero becomes Good;
    #   2. the caster holds ENHANCED_RESURRECTION -> the hero takes the alignment of the caster's King;
    #   3. whatever the hero is *still* Undead after that -> he takes the alignment of the **caster himself** (a copy of the
    #      caster's own alignment byte), not of the caster's Kingdom ("assumono l'allineamento di chi li ha resuscitati").
    if resurrector_is_divine_king:
        # [4.2.1]: "Un Eroe resuscitato da un Re Divino diventa automaticamente di allineamento Buono."
        target.alignment = Alignment.GOOD
    elif AdvancedAbility.ENHANCED_RESURRECTION in caster.advanced_abilities:
        if kingdom is not None:
            target.alignment = kingdom.alignment
    if target.alignment is Alignment.UNDEAD:
        # [4.2.1]: "I personaggi Non-Morti possono essere riportati in vita se muoiono e in quel caso assumono l'allineamento
        # di chi li ha resuscitati (fanno eccezione i Re Non-Morti)" -- the Undead King's own return is the Royal-Heir branch
        # above, which restores him verbatim.
        if caster.alignment is not None:
            new_alignment = caster.alignment
        else:
            new_alignment = kingdom.alignment if kingdom is not None else Alignment.UNDEAD
        target.alignment = Alignment.GOOD if new_alignment is Alignment.DIVINE else new_alignment
    state.leaders[request.target] = target
    if target.is_king and kingdom is not None and kingdom.out_of_game and target.kingdom_id == kingdom.kingdom_id:
        # The King of an out-of-game Kingdom (contract of the soul) is back among the living: his realm is in the game again.
        kingdom.out_of_game = False
        kingdom.final_report_sent = False
    caster.merit_tally.resurrection_bless_casts += 1
    return CastExecutionResult(request, applied=True)


def _resolve_province_cast(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    board_width: int,
    *,
    require_adjacent: bool = True,
    not_found_reason: str = "province not found or not in range",
) -> tuple[LeaderState, HexCoord, ProvinceState] | CastExecutionResult:
    """Phase 1047: the first half of the "resolve target -> check
    protection -> roll success" preamble every province-targeted spell
    handler below repeats -- see ``_province_cast_gate()`` right below
    for the second half, and each handler's own Phase 1047 addendum for
    why the split sits here rather than as one combined helper (a
    handler's own spell-specific eligibility check, e.g. Part Sea's
    "target must be Sea," has to run between the two halves, using the
    resolved ``province``).

    Returns the usual early-failure ``CastExecutionResult`` when
    ``_resolve_province_target()`` can't resolve a province (unknown
    coordinate, or -- when ``require_adjacent``, the default -- not the
    caster's own province or one adjacent to it); otherwise ``(caster,
    coord, province)`` for the handler's own further checks and effect.
    ``not_found_reason`` lets a caller override the default message --
    Bless's own ``require_adjacent=False`` call has no "or not in range"
    possibility to report, so it supplies the shorter "province not
    found" instead.
    """

    caster = state.leaders[leader_id]
    coord, province = _resolve_province_target(
        state, caster, request.target, board_width, require_adjacent=require_adjacent
    )
    if province is None:
        return CastExecutionResult(request, applied=False, reason=not_found_reason)
    return caster, coord, province


def _province_cast_gate(
    state: GameState,
    caster: LeaderState,
    coord: HexCoord,
    request: CastRequest,
    ability: Ability,
    rng: random.Random,
    wand_skill_level: int | None,
) -> CastExecutionResult | None:
    """Phase 1047: the second half of the shared province-cast preamble
    -- see ``_resolve_province_cast()`` right above. Checks the anti-
    magic amulet ward (``resolve_province_protection_block()``) for the
    spell's own ``ability``, then rolls cast success. Returns the usual
    early-failure ``CastExecutionResult`` for either check, or ``None``
    once both have passed -- the handler's own spell-specific effect
    runs next.
    """

    if resolve_province_protection_block(state, coord, ability, caster.kingdom_id, rng):
        return CastExecutionResult(request, applied=False, reason="province is protected (anti-magic amulet)")
    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)
    return None


def _execute_part_sea(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.21.2]: "a Sea province is transformed into a Plain for the rest of
    the turn... only the caster's own province, or one adjacent to it,
    can be targeted."

    **Phase 1047**: the "resolve target -> check protection -> roll
    success" preamble below is shared with every other province-
    targeted spell handler in this module -- see ``_resolve_province_
    cast()``/``_province_cast_gate()``'s own docstrings.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved
    if province.effective_terrain() is not Terrain.SEA:
        return CastExecutionResult(request, applied=False, reason="target province is not Sea")

    early = _province_cast_gate(state, caster, coord, request, Ability.WHITE, rng, wand_skill_level)
    if early is not None:
        return early

    # "Separare le acque neutralizza gli effetti di Inondazione": a land province that a Flood turned into Sea goes
    # back to what it really was, not to Plains.
    province.terrain_override = None if province.terrain is not Terrain.SEA else Terrain.PLAINS
    province.report_terrain = province.effective_terrain()
    return CastExecutionResult(request, applied=True)


def _execute_flood(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.24.1]: "can only be cast on the non-mountain land province you're in,
    or one adjacent to it, turning it into Sea."

    **Stale as of Phase 693/737**: this docstring used to say the
    secondary "land units trapped there" effect was "deliberately not
    modeled," on two premises that are both false today. First, "flying
    units' status under this specific rule" isn't ambiguous at all --
    `Regolamento AK.txt` [4.24.1] states it plainly: "Tutte le unità
    militari di terra che si trovano nella provincia restano bloccate
    per il resto del turno. Nessuna unità militare di terra può entrare
    in quella provincia. I movimenti e i trasporti per mare e per aria
    sono indenni dall'incantesimo." (Land units already there are stuck
    for the rest of the turn; no land unit may enter; sea and air
    movement are unaffected by the spell.) Second, this project has had
    a first-class "is this a land unit" classification since Phase
    521/523 (`models/army_type.py is_land_army()`). The mechanic itself
    is fully wired: `turn/move_execution.py is_flooded_province()`/
    `_land_crossing_blocked()`/`find_transport_illegality()` (Phase 693,
    reinforced by Phase 737's own sea-transport legality gate) treat a
    Flood-overridden province exactly like Sea for ordinary land armies
    (blocking both entry and exit) unless the caster's own
    `AdvancedAbility.MARCH_THROUGH_FLOODS` excuses it -- and
    `OVERFLIGHT_AIR` units are explicitly exempted there, matching
    "indenni... per l'aria" exactly. `move_execution.py`'s own Phase 693
    addendum already corrects an earlier stale note about this same
    feature in that module; this sibling note, living in a different
    module, was simply never cross-referenced and updated to match.

    **Phase 885**: `Discovery.FLOOD_DAMS` -- see `FLOOD_DAMS_MOVEMENT_
    POINT_PENALTY`'s own citation above for the real text. A successful
    cast against a Flood-Dams-protected, Kingdom-owned province still
    turns the province into Sea exactly as before; the difference is a
    one-time `-1` movement-point charge to every land army already
    standing there, applied once, immediately, at cast time.

    **Phase 888**: those same armies also have `ArmyState.flood_dams_
    exempt_at` set to this province's own coord, excusing them from the
    ongoing rest-of-turn "stuck in a Flooded province" block for the
    rest of the turn -- `turn/move_execution.py find_transport_
    illegality()`/`_land_crossing_blocked()` consult it the same way
    they already consult `AdvancedAbility.MARCH_THROUGH_FLOODS`'s own
    exemption.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved
    if province.effective_terrain() not in _FLOOD_ELIGIBLE_TERRAIN:
        return CastExecutionResult(request, applied=False, reason="target province is not a non-mountain land province")

    early = _province_cast_gate(state, caster, coord, request, Ability.ELEMENTAL, rng, wand_skill_level)
    if early is not None:
        return early

    # ... "e viceversa": flooding a parted Sea simply restores it.
    province.terrain_override = None if province.terrain is Terrain.SEA else Terrain.SEA
    province.report_terrain = province.effective_terrain()

    defended = kingdom_has_discovery(state, province.owner_kingdom_id, Discovery.FLOOD_DAMS)  # Phase 1048
    slowed: list[ArmyState] = []
    if defended:
        for army in state.armies_at(coord):
            if is_land_army(army.army_type):
                army.movement_points -= FLOOD_DAMS_MOVEMENT_POINT_PENALTY
                army.flood_dams_exempt_at = coord
                slowed.append(army)

    return CastExecutionResult(
        request, applied=True, discovery_defended=Discovery.FLOOD_DAMS if defended else None, flood_slowed=slowed
    )


def _destroy_army_by_spell(state: GameState, army: ArmyState, coord: HexCoord) -> None:
    """Removes an army a spell destroyed (Tornado, Plague, Tidal Wave). A destroyed Fleet/Whale takes the units
    boarded on it down with it, exactly as in a battle (``turn/sea_transport.py apply_carrier_destruction``) --
    before this, the cargo stayed behind with ``transported_by`` pointing at an army that no longer existed."""

    army_id = army.army_id
    army_type = army.army_type
    state.remove_army(army_id)
    apply_carrier_destruction(state, army_id, carrier_army_type=army_type, coord=coord)


def _execute_tornado(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.24.2]: "cast on an enemy province you're in or adjacent to it: every
    unit present (even your own or allied ones) has a 10%-per-mage-level
    chance of being destroyed." **User ruling 2026-11-25: despite the word "enemy", the
    target province is not restricted** -- it may be the caster's own, an ally's (an enemy
    using a common ally's territory against you) or an independent one (to conquer it more
    easily). No ownership/allegiance check on which
    units get caught in the blast -- the rulebook explicitly says own
    and allied units aren't exempt.

    **Giant Fan** (Discovery.txt, Phase 270): "Armies hit by Tornadoes
    will have a 50% chance of losing one level of quality" instead of
    being destroyed -- checked per army, against *that army's own*
    ``kingdom_id`` (the rulebook's "own and allied units aren't exempt"
    reading applies equally to which armies get the *defended* outcome:
    each army's own Kingdom decides, not the province owner's).

    **Phase 937**: every actually-destroyed ``ArmyState`` (captured
    *before* ``state.remove_army()``) now survives on
    ``CastExecutionResult.tornado_destroyed`` -- previously computed
    only as a state mutation with no record kept, leaving
    ``report/turn_report.py`` with no way to render the real
    "Tornadoes sucked up the Nth <ArmyType> in @ and destroyed them."
    sentence real fixture text confirms (`SE3__T5`/`T6`/`T8.K1`). See
    ``render_tornado_outcome()``'s own docstring for the full
    derivation, including why it's repeated once per destroyed army
    rather than joined into one list.

    **Phase 948**: every Giant-Fan-protected army that actually rolled
    the quality downgrade above now also survives, on
    ``CastExecutionResult.tornado_quality_downgraded`` -- the same
    "computed, mutated, discarded" gap Phase 937 closed for the destroy
    side. `SAY.PAS`'s own shared `_APSick,_ATTorn` label confirms
    Tornado shares Plague's exact real narration template for this
    outcome (`report/turn_report.py`'s own `QUALITY_DOWNGRADE_TEMPLATE`)
    -- inferred from Plague's own fixture-confirmed version of the
    identical text, since no independent Tornado-specific fixture
    example survives (see that constant's own module comment for the
    full derivation).
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, _province = resolved
    early = _province_cast_gate(state, caster, coord, request, Ability.ELEMENTAL, rng, wand_skill_level)
    if early is not None:
        return early

    chance = TORNADO_DESTROY_CHANCE_PER_LEVEL * _effect_level(state, caster, Ability.ELEMENTAL, wand_skill_level)
    defended = False
    destroyed: list[ArmyState] = []
    quality_downgraded: list[ArmyState] = []
    for army in list(state.armies_at(coord)):
        if kingdom_has_discovery(state, army.kingdom_id, Discovery.GIANT_FAN):  # Phase 1048
            defended = True
            if rng.random() < GIANT_FAN_QUALITY_DOWNGRADE_CHANCE:
                army.quality = quality_one_level_down(army.quality)
                quality_downgraded.append(army)
            continue
        if rng.random() < chance:
            destroyed.append(army)
            _destroy_army_by_spell(state, army, coord)
    return CastExecutionResult(
        request,
        applied=True,
        discovery_defended=Discovery.GIANT_FAN if defended else None,
        tornado_destroyed=destroyed,
        tornado_quality_downgraded=quality_downgraded,
    )


def _apply_tidal_wave_step(
    state: GameState, coord: HexCoord, chance: float, *, land: bool, rng: random.Random
) -> list[ArmyState]:
    """One province's own worth of Tidal Wave destruction (Phase 704).
    At a Sea province (``land=False``): "every military unit... has a
    5% chance per level... of being destroyed (except for Whales and
    Mermen, who just dive under the wave)" -- every army except
    ``OVERFLIGHT_SEA`` (Whales/Mermen) is eligible. At the one land
    province the wave finally reaches (``land=True``): "effective
    against Fleets, Mermen and Whales (only)... as they are washed
    ashore" -- only ``SEA_ARMY_TYPES`` (Fleet/Mermen/Whales) is
    eligible there, the exact opposite exemption. ``chance`` already
    floored at 0.0 by the caller; a zero chance still visits the
    province (see ``_propagate_tidal_wave()``'s own docstring for why)
    but never actually destroys anything. Returns the armies destroyed (for the report).
    """

    eligible_types = SEA_ARMY_TYPES if land else None
    destroyed: list[ArmyState] = []
    for army in list(state.armies_at(coord)):
        if land:
            if army.army_type not in eligible_types:
                continue
        elif army.army_type in OVERFLIGHT_SEA:
            continue
        if chance > 0 and rng.random() < chance:
            destroyed.append(army)
            _destroy_army_by_spell(state, army, coord)
    return destroyed


@dataclass(slots=True)
class TidalWaveStep:
    """One province the Tidal Wave went through: where, whether it was the land province that ended it, and the armies it
    destroyed there (snapshots taken before removal, for the report)."""

    coord: HexCoord
    land: bool
    destroyed: list[ArmyState] = field(default_factory=list)


def _propagate_tidal_wave(
    state: GameState, coord: HexCoord, direction: Direction, chance: float, bounds: MapBounds, rng: random.Random
) -> tuple[list[TidalWaveStep], bool]:
    """The Tidal Wave's own real path (Phase 704): starting at the
    already-validated Sea target, steps one hex at a time in a single
    fixed ``direction``, applying ``_apply_tidal_wave_step()`` at every
    Sea province it passes through and decaying ``chance`` by
    ``TIDAL_WAVE_CHANCE_DECAY_PER_PROVINCE`` (floored at 0) each time it
    moves on. Ends the instant it reaches a land province (one final,
    differently-scoped step there) or runs off the known map -- a
    missing ``ProvinceState`` or an out-of-``bounds`` neighbor both mean
    "hits the Ice Cap," the real world's own northern edge (``report/
    ascii_map.py``'s own Phase 577 addendum: ``y == 1`` is as far as
    this project's coordinate system ever goes) or simply nothing
    further this project's data can represent -- no separate check is
    needed for either, they're the same structural dead end.

    **User-confirmed (Phase 704): the wave keeps moving through Sea
    provinces even once ``chance`` has decayed to 0%**, until it
    genuinely reaches land or the map's edge -- "when it finally hits a
    land province, it will end there" describes a real, definite
    arrival point regardless of how weak the wave has become by then,
    not an early fizzle-out the source never actually describes.

    Returns every province visited and whether the wave went on into a province the world has no record of ("the Wave
    then passed on into parts unknown", SAY.PAS ``_TWPass``) instead of ending on land or at the Ice Cap.
    """

    steps: list[TidalWaveStep] = []
    while True:
        province = state.provinces.get(coord)
        if province is None:
            return steps, True
        if province.effective_terrain() is not Terrain.SEA:
            steps.append(TidalWaveStep(coord, True, _apply_tidal_wave_step(state, coord, chance, land=True, rng=rng)))
            return steps, False
        steps.append(TidalWaveStep(coord, False, _apply_tidal_wave_step(state, coord, chance, land=False, rng=rng)))
        next_coord = neighbor_in_direction(coord, direction, bounds)
        if next_coord is None:
            return steps, False  # the Ice Cap: "it simply ends there"
        coord = next_coord
        chance = max(0.0, chance - TIDAL_WAVE_CHANCE_DECAY_PER_PROVINCE)


def _execute_earthquake(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.24.3]: "zeroes the tax revenue of an enemy land province you're in or
    adjacent to it, for one turn." **User ruling 2026-11-25: any land province may be
    targeted**, not only an enemy one (a deterrent against an ally, for instance). "Not cumulative" -- stored as a
    ``ProvinceState.tax_modifier_percent`` -100 (a set, not an add),
    same convention as Bless's +60.

    **Reinforced Concrete** (Discovery.txt, Phase 270): when the
    province's own owner Kingdom owns it, "income from the affected
    province will only decrease by 3 gold" -- replaces the -100% effect
    entirely with ``ProvinceState.earthquake_flat_reduction`` (see
    ``turn/tax_base.py province_tax_yield()``), rather than stacking
    both.

    **Phase 704 -- `AdvancedAbility.ENHANCED_EARTHQUAKE`, the Tidal
    Wave**: a Sea target is refused (unchanged reason/message) unless
    the caster holds this ability -- casting Earthquake on Sea *at
    all* is the capability this ability grants, not an unmodeled edge
    case of the base spell. On a successful cast against a Sea target,
    no tax effect applies (Sea provinces have no land-style tax base
    this spell's own [4.24.3] clause addresses) -- instead, the wave
    propagates via ``_propagate_tidal_wave()``, starting one full
    ``TIDAL_WAVE_CHANCE_PER_LEVEL * level`` chance at the target itself
    and decaying from there. Direction is "the opposite direction from
    the spellcaster," read literally as continuing straight out along
    the real hex line from the caster's own position through the
    target -- ``direction_between(caster.location, coord)``. **User-
    confirmed same-hex fallback**: when the caster is literally
    co-located with the Sea target (e.g. on a Fleet), there is no real
    "away from the caster" vector to compute at all -- a uniformly
    random ``Direction`` is picked instead, a documented, reasonable
    choice for a case the source text doesn't cover.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved
    if province.effective_terrain() is Terrain.SEA and AdvancedAbility.ENHANCED_EARTHQUAKE not in caster.advanced_abilities:
        return CastExecutionResult(request, applied=False, reason="target province is not land")

    early = _province_cast_gate(state, caster, coord, request, Ability.ELEMENTAL, rng, wand_skill_level)
    if early is not None:
        return early

    if province.effective_terrain() is Terrain.SEA:
        direction = direction_between(caster.location, coord)
        if direction is None:
            direction = rng.choice(list(Direction))
        level = _caster_level(state, caster, Ability.ELEMENTAL, wand_skill_level)
        bounds = MapBounds(board_width, state.board_height)
        steps, left_the_map = _propagate_tidal_wave(
            state, coord, direction, TIDAL_WAVE_CHANCE_PER_LEVEL * level, bounds, rng
        )
        return CastExecutionResult(
            request, applied=True, tidal_wave_steps=steps, tidal_wave_left_the_map=left_the_map, tidal_wave_cast=True
        )

    owner_kingdom_id = province.owner_kingdom_id
    if kingdom_has_discovery(state, owner_kingdom_id, Discovery.REINFORCED_CONCRETE):  # Phase 1048
        province.earthquake_flat_reduction = REINFORCED_CONCRETE_TAX_REDUCTION
        return CastExecutionResult(request, applied=True, discovery_defended=Discovery.REINFORCED_CONCRETE)

    province.tax_modifier_percent = EARTHQUAKE_TAX_MODIFIER_PERCENT
    return CastExecutionResult(request, applied=True)


def _execute_bless(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.21.3]: "the tax revenue of any province on the map (regardless of
    where the caster is) is increased 60% for one turn. Repeated casts
    aren't cumulative." Unlike every other province-targeted spell here,
    Bless has no same-or-adjacent restriction -- ``require_adjacent=False``.

    **Addendum (Phase 60)**: "L'incantesimo Benedizione (Bless) ora
    rimuove le unita' morte in una provincia. La probabilita' e' del 10%
    + 10% per livello in Magia Bianca di chi lancia l'incantesimo." --
    rolled independently, *after* the spell itself has already succeeded
    (a separate roll, not folded into the main 15%+15%/level cast-success
    check): on a hit, every ``GraveyardEntry`` recorded for the target
    province is cleared, so it can no longer be raised as a Skeletal
    Army. On a miss, nothing happens to the graveyard, but the tax bonus
    still applies -- the two effects are independent, per the addendum's
    own wording ("also removes," not "instead of").

    **Phase 251**: a successful cast increments the caster's own
    ``LeaderState.merit_tally.resurrection_bless_casts`` -- see
    ``_execute_resurrection``'s own Phase 251 note; the rulebook's Merit
    Point table doesn't distinguish which of the two spells scores the
    +1, and the graveyard-cleanup roll's own outcome has no bearing on
    whether the cast itself counts.

    **Phase 935**: the graveyard-cleanup roll's own outcome now survives
    on ``CastExecutionResult.bless_graveyard_cleared`` (every cleared
    entry's own ``ArmyType``, in storage order) -- previously computed
    and discarded right here (``state.battle_graveyard.pop(coord,
    None)``'s own return value went unread), leaving no way for
    ``report/turn_report.py`` to render the real ``_ABDestr``/companion-
    sentence narration real turn letters show following every Bless cast
    (e.g. `SE3__T10.K1`: "...blessed and prospered. The skeletal remains
    of the 48th Chariots, the 216th Axemen and the 227th Light Cavalry
    were Blessed and permanently destroyed."). See ``render_bless_
    graveyard_outcome()``'s own docstring for the full sourcing.
    """

    resolved = _resolve_province_cast(
        state, leader_id, request, board_width, require_adjacent=False, not_found_reason="province not found"
    )
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved

    early = _province_cast_gate(state, caster, coord, request, Ability.WHITE, rng, wand_skill_level)
    if early is not None:
        return early

    # An Earthquake zeroes the revenue whatever else is cast on the province the same turn: a Bless cast after it must
    # not give the income back (both are stored as a *set* percentage, so the last cast used to win).
    if province.tax_modifier_percent != EARTHQUAKE_TAX_MODIFIER_PERCENT:
        province.tax_modifier_percent = BLESS_TAX_BONUS_PERCENT

    cleanup_level = _caster_level(state, caster, Ability.WHITE, wand_skill_level)
    cleanup_chance = BLESS_GRAVEYARD_CLEAR_BASE_CHANCE + BLESS_GRAVEYARD_CLEAR_CHANCE_PER_LEVEL * cleanup_level
    cleared_army_types: list[ArmyType] = []
    cleared_army_ids: list[int | None] = []
    if rng.random() < cleanup_chance:
        cleared = state.battle_graveyard.pop(coord, None)
        if cleared:
            cleared_army_types = [entry.army_type for entry in cleared]
            cleared_army_ids = [entry.army_id for entry in cleared]

    caster.merit_tally.resurrection_bless_casts += 1
    return CastExecutionResult(
        request, applied=True, bless_graveyard_cleared=cleared_army_types, bless_graveyard_cleared_ids=cleared_army_ids
    )


def _execute_illus_terrain(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.23.1]: "makes the province you're in (or one adjacent) appear to be a
    different terrain type of your choosing, to anyone examining it from
    an adjacent province." Only the fake-terrain *record* is stored here
    (``ProvinceState.illusory_terrain``); the "who currently believes the
    illusion" half stays project-original (see ``models/game_state.py``'s
    field docstring). The 15%/turn dissolve chance
    (``maybe_dissolve_illusory_terrain()``, right below) and the blended
    real/illusory combat strength (``turn/strength.py compute_effective_
    strength()``'s own ``illusory_terrain`` parameter) are both wired as
    of Phase 724.

    **Phase 757**: also records whether the caster held ``Advanced
    Ability.ENHANCED_ILLUSORY_TERRAIN`` (``ProvinceState.illusory_
    terrain_enhanced``) -- that ability's own text ("armies fighting
    there will have their strength affected 67% by the illusory terrain,
    instead of 50%") widens ``compute_effective_strength()``'s own blend,
    see that function's Phase 757 addendum. The ability's own other
    clause ("another player... will also see a randomly generated race
    and army type") is a report/observer-visibility effect, not a combat
    one -- deliberately not attempted here, matching the base spell's own
    still-project-original "who currently believes the illusion" gap.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved
    if not isinstance(request.terrain, Terrain):
        return CastExecutionResult(request, applied=False, reason="fake terrain not specified")

    early = _province_cast_gate(state, caster, coord, request, Ability.ILLUSION, rng, wand_skill_level)
    if early is not None:
        return early

    province.illusory_terrain = request.terrain
    province.illusory_terrain_enhanced = AdvancedAbility.ENHANCED_ILLUSORY_TERRAIN in caster.advanced_abilities
    province.illusory_terrain_by_kingdom_id = caster.kingdom_id
    return CastExecutionResult(request, applied=True)


ILLUSORY_TERRAIN_DISSOLVE_CHANCE = 0.15


def maybe_dissolve_illusory_terrain(province: ProvinceState, rng: random.Random) -> None:
    """Rulebook [4.23.1]: "L'illusione ha il 15% per turno di dissolversi."
    A flat, independent per-province, per-turn roll -- mirrors ``turn/
    monster_raids.py maybe_dissipate_hidden_feature()``'s own shape
    exactly (Phase 670's identical "10%/turn" Hide Feature dissipation),
    called once per real turn (not per phase) from the same ``turn/
    turn_processor.py run_turn()`` tail position, right alongside it.
    """

    if province.illusory_terrain is None:
        return
    if rng.random() < ILLUSORY_TERRAIN_DISSOLVE_CHANCE:
        province.illusory_terrain = None
        province.illusory_terrain_enhanced = False
        province.illusory_terrain_by_kingdom_id = None


def _execute_illus_armies(
    state: GameState, leader_id: int, request: CastRequest, rng: random.Random, wand_skill_level: int | None = None
) -> CastExecutionResult:
    """Rulebook [4.23.2] (Phantasmal Armies): "summons phantom armies that travel with
    him (or with a co-located character) for the rest of the turn,
    increasing the strength of the units he commands 15% per skill
    level. Not cumulative." Target may be the caster himself (the
    generic character-target decode already allows ``request.target ==
    leader_id``). See ``turn/strength.py phantasmal_armies_multiplier``
    for where the stored level is actually consumed in battle.
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    # "L'uso ripetuto di questo incantesimo non è cumulativo": a second cast never stacks on the
    # first, and a weaker caster never undoes a stronger caster's phantoms -- the best level stands.
    target.phantasmal_armies_level = max(
        target.phantasmal_armies_level, _effect_level(state, caster, Ability.ILLUSION, wand_skill_level)
    )
    return CastExecutionResult(request, applied=True)


def hearten_army_with_oratory(state: GameState, army: ArmyState, rng: random.Random) -> bool:
    """Gives one army the rank Oratory adds for the rest of the turn ([4.22.2]) -- at the cast for every army the target
    leads, and later (``turn/plan_dispatch.py``) for any army that comes under the command of a leader who already
    made his speech this turn (user ruling 2026-12-10: the spell is cast on the commander, he is the one who speaks).
    Not cumulative: an army already heartened is left alone. An enemy's Propaganda Megaphones jam it (33% per
    army). Returns whether the Megaphones were at play (``discovery_defended``)."""

    if army.oratory_boost_levels:
        return False
    opposing_megaphones = any(
        army.kingdom_id is not None
        and not state.is_allied(army.kingdom_id, other_army.kingdom_id)
        and kingdom_has_discovery(state, other_army.kingdom_id, Discovery.PROPAGANDA_MEGAPHONES)  # Phase 1048
        for other_army in state.armies_at(army.location)
    )
    if opposing_megaphones:
        army.oratory_jammed = True
        if rng.random() >= PROPAGANDA_MEGAPHONES_AFFECTED_CHANCE:
            return True
    boosted = Quality(min(int(army.quality) + 1, Quality.ELITE))
    if boosted != army.quality:
        army.quality = boosted
        army.oratory_boost_levels = 1  # taken back at the end of the turn
    return opposing_megaphones


def _execute_oratory(
    state: GameState, leader_id: int, request: CastRequest, rng: random.Random, wand_skill_level: int | None = None
) -> CastExecutionResult:
    """Rulebook [4.22.2]: "cast on yourself or a co-located character: every unit he
    commands is heartened and its rank rises one level for the rest of
    the turn (Green becomes Average, Average becomes Veteran, and so
    on). Repeated casts aren't cumulative." Applied as a direct
    ``ArmyState.quality`` bump (capped at Elite) rather than a
    strength-pipeline multiplier -- see ``turn/strength.py``'s own module
    docstring for why that's the more faithful reading of "becomes"
    Average/Veteran/etc. -- **but only for the rest of the turn**:
    ``ArmyState.oratory_boost_levels`` records the level added, and
    ``turn/turn_processor.py _revert_oratory_boosts()`` takes it back at
    the end of the turn (it used to stay for good, so every cast promoted
    the army permanently).

    **Propaganda Megaphones** (Phase 391, corrected Phase 1046): "used at
    a battle to reduce the effects of any Oratory spell cast by enemy
    Psychics on their forces... each opposing army will have only a 33%
    chance of being affected by their leader's Oratory" (``models/
    discovery.py``'s own flavor text, quoted in full) -- "opposing"/
    "enemy" is relative to the Discovery's *holder*, not to the army
    being boosted: a Kingdom with this Discovery jams an **enemy**
    Psychic's own Oratory cast on the enemy's own co-located troops,
    the same way Observation Balloons/Dry Ice Fog/Lead-Lined Helmet
    elsewhere in this same table all protect their holder *against* an
    opposing caster's spell, never against the caster's own side.
    Checked per boosted army, against whether *any* kingdom present at
    that army's own location and not allied with it holds the
    Discovery -- not against the boosted army's own ``kingdom_id``
    (**Phase 1046 bug fix**: the original Phase 391 code checked
    exactly that -- a direct, uncritical reuse of Giant Fan/Tornado's
    "that army's own kingdom decides" convention, which is correct
    there only because Tornado is an indiscriminate area effect with no
    caster/target asymmetry, rulebook [4.24.2]'s own "even your own or
    allied ones" aren't exempt; Oratory has the opposite shape -- a
    self/ally-only buff -- so checking the *boosted* army's own
    Discovery meant a Kingdom could only ever sabotage its own Oratory
    casts, never resist an enemy's, since ``armies_commanded_by()``
    only ever returns the caster's own side). ``target.oratory_boosted_
    this_turn`` still gates the whole cast to once per turn regardless
    of how many (if any) armies the megaphones end up shielding.
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    defended = False
    if not target.oratory_boosted_this_turn:
        for army in state.armies_commanded_by(request.target):
            defended = hearten_army_with_oratory(state, army, rng) or defended
        target.oratory_boosted_this_turn = True
    return CastExecutionResult(
        request, applied=True, discovery_defended=Discovery.PROPAGANDA_MEGAPHONES if defended else None
    )


def _execute_mystic_winds(
    state: GameState, leader_id: int, request: CastRequest, rng: random.Random, wand_skill_level: int | None = None
) -> CastExecutionResult:
    """"Each unit led by the affected leader has its movement set at 5 while the
    spell lasts" -- cast on yourself or a co-located character, the same
    target shape as Oratory/Illus_Armies above. Sets ``LeaderState.
    mystic_winds_active`` and every currently-commanded army's
    ``movement_points`` to ``MYSTIC_WINDS_MOVEMENT_POINTS``. See the
    module docstring's own Phase 204 addendum for what "moves as an air
    unit," "no fleet/air transport," and "ends before army battle" mean
    and why none of the three is wired into a consuming system yet.
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")
    if target.location != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located")

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    target.mystic_winds_active = True
    for army in state.armies_commanded_by(request.target):
        carry_army_on_mystic_winds(army)
    return CastExecutionResult(request, applied=True)


def carry_army_on_mystic_winds(army: ArmyState) -> None:
    """Sets the army's movement at 5 while the spell lasts ("Each unit led by the affected leader"). A second cast, or an
    army already carried, is a no-op: it must not hand back the movement already spent under the first. Also used for an
    army that comes under the command of a leader already under the spell after the cast (user ruling 2026-12-11, as for
    Oratory: the spell is cast on the commander)."""

    if army.mystic_winds_prior_movement is None:
        army.mystic_winds_prior_movement = army.movement_points
        army.movement_points = MYSTIC_WINDS_MOVEMENT_POINTS


def end_mystic_winds_movement(armies: list[ArmyState]) -> None:
    """The spell ends: each army goes back to the movement it would normally
    have -- the points it had at the cast, less whatever it spent since (it
    may end up negative, like after a conquest). Without this an army kept
    the spell's 5 points after the spell was over."""

    for army in armies:
        prior = getattr(army, "mystic_winds_prior_movement", None)
        if prior is not None:
            spent = MYSTIC_WINDS_MOVEMENT_POINTS - army.movement_points
            army.movement_points = prior - spent
            army.mystic_winds_prior_movement = None


@dataclass(slots=True, frozen=True)
class LocateObjectResult:
    location: HexCoord
    holder_leader_id: int


def locate_object(state: GameState, item_id: int) -> LocateObjectResult | None:
    """"the provincial location of any magic item will be revealed to the
    spellcaster, as well as who is guarding the item, if anyone." Only
    answerable for a currently leader-held item (``models/item.py
    ItemInstance.owner_leader_id`` set) -- see the module docstring's
    own Phase 206 addendum for why feature/monster-guarded items
    (``item_id`` unknown, or known but ``owner_leader_id is None``)
    return ``None`` here rather than a guess. A caller only reaches this
    once the spell's own cast-success roll (``_execute_locate_object``)
    has already succeeded.
    """

    item = state.items.get(item_id)
    if item is None or item.owner_leader_id is None:
        return None
    holder = state.leaders.get(item.owner_leader_id)
    if holder is None:
        return None
    return LocateObjectResult(location=holder.location, holder_leader_id=item.owner_leader_id)


def _execute_locate_object(
    state: GameState, leader_id: int, request: CastRequest, rng: random.Random, wand_skill_level: int | None = None
) -> CastExecutionResult:
    """A pure information spell -- mutates nothing in ``state``, unlike every
    other spell above. Only gates the cast-success roll, then calls the
    real "where is item X" answer, ``locate_object(state, request.
    target)``, and carries it on the result (Phase 878) -- see the
    module docstring's own Phase 206 addendum for the full mechanic.
    """

    caster = state.leaders[leader_id]
    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    return CastExecutionResult(request, applied=True, located_object=locate_object(state, request.target))


# Illusory Fog [IF], module docstring's own Phase 207 addendum -- tied to
# Ability.ILLUSION. No skill-level scaling given in the rule text.
ILLUSORY_FOG_STRENGTH_MULTIPLIER = 0.5
ILLUSORY_FOG_EXTRA_MOVEMENT_COST = 1
ILLUSORY_FOG_DISSIPATES_AT_END_OF_GAMETURN = True


def _execute_illus_fog(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """"the Illusionist summons a dense fog to blanket a province... The spell
    must be cast on an adjacent or co-located province." See the module
    docstring's own Phase 207 addendum for the full quoted rule text and
    why the strength/movement effects below aren't wired into a
    consuming pipeline from here.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved

    early = _province_cast_gate(state, caster, coord, request, Ability.ILLUSION, rng, wand_skill_level)
    if early is not None:
        return early

    province.illusory_fog_active = True
    return CastExecutionResult(request, applied=True)


def is_illusory_fog_affected_air_unit(army_type: ArmyType, mystic_winds_active: bool) -> bool:
    """"All air units (Dragon Wings, Eagle Wings and those affected by 'Mystic
    Winds' Spell)..." -- combines the static per-``ArmyType``
    ``models/army_type.py OVERFLIGHT_AIR`` membership with a caller-
    supplied Mystic Winds flag, since this project has no per-army way
    to derive that flag itself yet (see ``turn/cast_execution.py``'s own
    Phase 204 addendum, ``MYSTIC_WINDS_MOVES_AS_AIR_UNIT``).
    """

    return army_type in OVERFLIGHT_AIR or mystic_winds_active


def illusory_fog_strength(base_strength: float, *, affected: bool) -> float:
    """"have their strength halved for any battle in the affected province."
    ``affected`` is the caller's own ``is_illusory_fog_affected_air_
    unit()`` result (and, implicitly, whether the battle's own province
    has ``ProvinceState.illusory_fog_active`` set). Called from
    ``turn/strength.py compute_effective_strength()`` as of Phase 249,
    via its own ``illusory_fog_affected`` parameter -- see that
    function's own docstring.
    """

    if not affected:
        return base_strength
    return base_strength * ILLUSORY_FOG_STRENGTH_MULTIPLIER


def quality_one_level_down(quality: Quality) -> Quality:
    """One quality level below ``quality``, clamped at ``Quality.DEPLETED``
    -- rulebook [4.25.3]'s own "(it may instead drop a level in quality.)"
    for a plague-immune army, Phase 233. Not the same mechanic as
    ``turn/combat.py roll_quality_change()`` (a battle-outcome step
    function with its own win/loss-conditioned odds) -- this is a flat
    one-level drop, the plague rule's own entire description of the
    effect.
    """

    return Quality(max(Quality.DEPLETED.value, quality.value - 1))


def apply_plague_exposure(
    state: GameState, coord: HexCoord, chance: float, rng: random.Random
) -> tuple[list[ArmyState], list[ArmyState]]:
    """Tests every eligible army at ``coord`` against one Plague exposure --
    rulebook [4.25.3], shared by the initial cast (``_execute_plague()``)
    and the spread mechanic (``turn/plague_spread.py resolve_plague_
    spread()``, Phase 233) so both apply the exact same army-eligibility
    and immunity rules. "Only the four humanoid races can be infected" --
    armies with no recorded ``kingdom_id`` (mercenaries) are skipped, the
    same "no race to check" gap the original cast-only version already
    had.

    **Immunity** ("If a unit survives a plague, it's immunized from
    dying in future plagues (it may instead drop a level in quality.)"):
    an army not yet marked ``plague_immune`` rolls the ordinary destroy
    chance -- destroyed on a hit, marked immune on a miss (it "survived
    a plague"). An already-immune army instead rolls the *same* `chance`
    for a one-level quality downgrade (`quality_one_level_down()`) --
    the rulebook names no separate probability for this "may instead"
    clause, so reusing the destroy chance is a documented, unsourced
    choice, not a recovered formula.

    **Penicillin** (Discovery.txt, Phase 270): "affected armies will
    have a 50% chance of losing one level of quality" -- an army whose
    own ``kingdom_id`` owns Penicillin always takes this flat,
    non-destroy outcome (the same shape as the immunity branch above,
    but at ``PENICILLIN_QUALITY_DOWNGRADE_CHANCE`` regardless of
    ``chance`` or prior ``plague_immune`` status), never the destroy
    roll. **Phase 300 fix**: the source text has a second clause this
    project's own bug-hunt audit found silently dropped -- "all armies
    (yours and your ally's) are protected in your provinces." An army
    whose *own* kingdom lacks Penicillin is still protected here if
    ``coord``'s owning kingdom has it and is allied with (or the same
    as) the army's kingdom -- previously this project only ever
    consulted the army's own kingdom, so an allied army garrisoned in a
    Penicillin-owning kingdom's own territory could be destroyed by the
    ordinary roll instead of only ever risking the flat downgrade.

    **Good King** (Phase 664, ``models/office.py OFFICE_TITLE_
    DESCRIPTION``): "due to their hospitals, the Plague spell has a
    -15% chance of affecting any unit owned by your Kingdom or in its
    territory." A per-army reduction (floored at 0) to the same
    ``chance`` used by both the fresh-exposure and the already-immune
    quality-downgrade rolls below -- "your Kingdom" is the current
    Good King titleholder's own Kingdom; an army is protected if it
    belongs to that Kingdom, or sits in a province that Kingdom owns,
    regardless of the army's own owner.

    **Phase 944**: every actually-destroyed ``ArmyState`` (captured
    *before* ``state.remove_army()``, the same idiom Tornado's own
    Phase 937 fix uses) is now returned -- previously computed and
    discarded, with no way for either real caller (``_execute_plague()``
    below, ``turn/plague_spread.py resolve_plague_spread()``) to narrate
    which armies actually died. Only ``_execute_plague()`` consumes this
    return value so far (into ``CastExecutionResult.plague_destroyed``);
    ``resolve_plague_spread()`` still discards it -- the spread
    mechanic's own narration is a separate, deferred gap (see that
    module's own docstring).

    **Phase 948**: the two quality-downgrade branches (Penicillin,
    already-immune) now also return every affected ``ArmyState`` (a
    second list, the same before-mutation-doesn't-matter capture as the
    destroy list, since quality changes in place and the object identity
    survives) -- real fixture text confirms a separate, distinct
    sentence for this outcome ("The Plague spell struck the 209th Warg
    Riders in Rejaf and reduced them by one quality level.",
    `SE3__T11.K1`, immediately after that same cast's own destroy
    sentence for a different army in the same province), now rendered by
    ``report/turn_report.py render_plague_outcome()``. Returns
    ``(destroyed, quality_downgraded)``.
    """

    province = state.provinces.get(coord)
    province_owner_id = province.owner_kingdom_id if province is not None else None
    province_owner_has_penicillin = kingdom_has_discovery(state, province_owner_id, Discovery.PENICILLIN)  # Phase 1048

    good_king_holder = resolve_office_holder(state, Office.GOOD_KING)
    good_king_kingdom_id = None
    if good_king_holder is not None:
        good_king_leader = state.leaders.get(good_king_holder.leader_id)
        good_king_kingdom_id = good_king_leader.kingdom_id if good_king_leader is not None else None

    destroyed: list[ArmyState] = []
    quality_downgraded: list[ArmyState] = []
    for army in list(state.armies_at(coord)):
        # An army of no Kingdom -- the defenders of an independent province, a mercenary band -- is caught like any
        # other ("tutte le unità militari in quella provincia"): it has no Kingdom race to fall back on, so the
        # province's own race stands in for it. (These used to be skipped, which made every independent province
        # immune to the spell.)
        kingdom = state.kingdoms.get(army.kingdom_id) if army.kingdom_id is not None else None
        fallback_race = kingdom.race if kingdom is not None else (province.race if province is not None else None)
        # "Solo le quattro razze umanoidi possono essere contagiate": the race is the army's own (a Dragon wing or a
        # Troll army serving a Human Kingdom is not humanoid), not its Kingdom's.
        army_race = army.race if army.race is not None else MONSTROUS_ARMY_RACE.get(army.army_type, fallback_race)
        if army_race not in HUMANOID_RACES:
            continue
        protected_by_penicillin = kingdom is not None and (
            Discovery.PENICILLIN in kingdom.discoveries
            or (province_owner_has_penicillin and state.is_allied(army.kingdom_id, province_owner_id))
        )
        if protected_by_penicillin:
            if rng.random() < PENICILLIN_QUALITY_DOWNGRADE_CHANCE:
                army.quality = quality_one_level_down(army.quality)
                quality_downgraded.append(army)
            continue
        army_chance = chance
        if good_king_kingdom_id is not None and (
            army.kingdom_id == good_king_kingdom_id or province_owner_id == good_king_kingdom_id
        ):
            army_chance = max(0.0, chance - GOOD_KING_PLAGUE_PROTECTION)
        if army.plague_immune:
            if rng.random() < army_chance:
                army.quality = quality_one_level_down(army.quality)
                quality_downgraded.append(army)
            continue
        if rng.random() < army_chance:
            destroyed.append(army)
            _destroy_army_by_spell(state, army, coord)
        else:
            army.plague_immune = True
    return destroyed, quality_downgraded


def _execute_plague(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.25.3]: "cast on a province you're in or adjacent to it: every unit
    there has a 10%+10%/level chance of being destroyed. Only the four
    humanoid races can be infected."

    **"Casting more than one Plague spell does not have a cumulative
    effect" (Phase 233)**: if ``province.plague_active`` is already
    ``True``, the cast still succeeds (``applied=True``) but skips
    ``apply_plague_exposure()`` entirely -- the province is already
    afflicted, so a second cast adds nothing. A fresh affliction sets
    ``plague_active = True`` (the spread mechanic's own entry point --
    see ``turn/plague_spread.py``'s module docstring for "the next
    phase, 15%-per-adjacent-province" propagation this now feeds) and
    applies the caster-level-boosted exposure chance via the shared
    ``apply_plague_exposure()``.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved

    early = _province_cast_gate(state, caster, coord, request, Ability.NECROMANCY, rng, wand_skill_level)
    if early is not None:
        return early

    if province.plague_active:
        return CastExecutionResult(request, applied=True)

    province.plague_active = True
    level = _effect_level(state, caster, Ability.NECROMANCY, wand_skill_level)
    province.plague_level = level  # the spread carries it on (``turn/plague_spread.py``)
    chance = PLAGUE_BASE_DESTROY_CHANCE + PLAGUE_DESTROY_CHANCE_PER_LEVEL * level
    destroyed, quality_downgraded = apply_plague_exposure(state, coord, chance, rng)
    return CastExecutionResult(
        request, applied=True, plague_destroyed=destroyed, plague_quality_downgraded=quality_downgraded
    )


def _execute_scar_terrain(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """"a co-located or adjacent province is scarred and mangled, and its tax base
    is reduced by 2 gold immediately and permanently." See module
    docstring's own Scar Terrain addendum for the full quoted rule text
    and the real, SCAR.md-sourced "tax base reaches 0" collapse
    (``scar_terrain_is_exhausted``/``apply_scar_terrain_collapse``
    below), triggered immediately on a successful cast, Phase 721.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, province = resolved

    early = _province_cast_gate(state, caster, coord, request, Ability.NECROMANCY, rng, wand_skill_level)
    if early is not None:
        return early

    province.scar_terrain_gold_reduction += SCAR_TERRAIN_TAX_REDUCTION
    collapsed = False
    if province.tax is not None:
        remaining = max(0, province.tax - province.scar_terrain_gold_reduction)
        if scar_terrain_is_exhausted(remaining):
            apply_scar_terrain_collapse(state, coord, board_width, rng)
            collapsed = True
    return CastExecutionResult(request, applied=True, scar_terrain_collapsed=collapsed)


def scar_terrain_is_exhausted(remaining_tax_base: int) -> bool:
    """"When the tax base reaches 0 gold, the province becomes incapable of
    supporting normal life forms." True once the remaining tax base is
    at or below zero.
    """

    return remaining_tax_base <= 0


def _scar_terrain_step_hex(coord: HexCoord, direction: int, board_width: int, board_height: int) -> HexCoord | None:
    """``AK.EXE:0x41786`` ``StepHex`` -- SCAR.md section 7.2, ported
    directly from that report's own validated ``adjacent()`` reference
    (section 14). ``direction`` is a real ``Rand6`` roll, 1-6.
    Deliberately **not** ``turn/movement.py neighbors()`` -- that
    function was independently verified against real GW3 provinces for
    a *different* compiled routine, and (checked value-by-value) uses
    the *opposite* y-parity convention for the same six offset vectors;
    reusing it here would silently apply the wrong parity for this one
    specific mechanic.

    Horizontal wraparound is unconditional (no ``Europe_V``/`gametyp``
    exception in this specific compiled routine, per SCAR.md's own
    explicit note). A step off the vertical board edge returns ``None``
    -- the caller still counts this as one of the ten consumed
    immigration attempts, it is not a free retry.
    """

    odd = coord.y & 1
    dx, dy = {
        1: (odd, -1),
        2: (1, 0),
        3: (odd, 1),
        4: (odd - 1, 1),
        5: (-1, 0),
        6: (odd - 1, -1),
    }[direction]
    nx, ny = coord.x + dx, coord.y + dy
    if nx == -1:
        nx = board_width - 1
    elif nx == board_width:
        nx = 0
    if ny < 0 or ny >= board_height:
        return None
    return HexCoord(nx, ny)


def _resolve_scar_terrain_fallback(rng: random.Random) -> tuple[Race, ArmyType | None, ArmyType | None]:
    """SCAR.md section 8's own real dice-fallback table, used once all
    ``SCAR_TERRAIN_IMMIGRATION_ATTEMPTS`` neighbor rolls fail to find a
    real Orcish/Dragons/Trollish donor. ``1+Trunc(Random*6)`` for the
    die, ``Trunc(Random*2)`` for each coin -- this project's own
    established "ordinary ``random.Random`` reduction matching the
    Pascal formula's statistical shape" convention, not ``randrange``.

    Section 8.1's own warning: the first coin (``a``) is *subtracted*,
    the second (``b``) is *added* (``army(3+b-a)``) -- do not swap their
    roles, the distribution stays the same but the result for a given
    scripted RNG sequence would not.
    """

    d = 1 + int(rng.random() * 6)
    if d <= 4:
        a = int(rng.random() * 2)
        b = int(rng.random() * 2)
        c = int(rng.random() * 2)
        recruit_1 = _SCAR_TERRAIN_ORC_ARMY_BY_ORDINAL_OFFSET[3 + b - a]
        recruit_2 = ArmyType.WARG_RIDERS if c == 0 else None
        return Race.ORCISH, recruit_1, recruit_2
    if d == 5:
        return Race.DRAGONS, ArmyType.DRAGON_WING, None
    return Race.TROLLISH, ArmyType.TROLLS, None


def apply_scar_terrain_collapse(state: GameState, coord: HexCoord, board_width: int, rng: random.Random) -> None:
    """Applies Scar Terrain's own real tax-exhaustion collapse to the
    province at ``coord`` -- SCAR.md sections 1/6/7/8, replacing the
    earlier ``scar_terrain_collapse()`` stub entirely (that stub's own
    caller-supplied ``new_land_race`` shape never matched the real
    mechanic, which determines the race itself).

    Always resets ``race``/``recruit_type_1``/``recruit_type_2`` to
    ``Race.NO_RACE``/``None``/``None`` first, unconditionally, before
    the sea/island check (SCAR.md correction #2) -- called again on an
    already-exhausted province (e.g. by a second successful cast) this
    still re-rolls a fresh outcome, discarding whatever was there
    before; there is no "already collapsed" guard anywhere in this
    mechanic (SCAR.md correction #1, its own worked test case).

    A true Sea province (``effective_terrain() is Terrain.SEA``) stops
    here, staying ``NO_RACE``/no recruits -- this alone already
    correctly excludes exactly SCAR.md's own "Sea *without* island"
    case, since an Island province's own ``effective_terrain()``
    already returns its *land* half (``ProvinceState.is_island``'s own
    docstring), needing no separate check.

    Otherwise, up to ``SCAR_TERRAIN_IMMIGRATION_ATTEMPTS`` real neighbor
    rolls (``_scar_terrain_step_hex()``): the first neighbor with real
    province data whose own ``race`` is already in ``SCAR_TERRAIN_LAND_
    COLLAPSE_RACES`` donates its ``race``/``recruit_type_1``/
    ``recruit_type_2`` verbatim -- even a duplicate or ``None`` pair
    (SCAR.md correction #4, no "regenerate from a compatibility table"
    substitute). A coordinate with no real province data, or one that
    steps off the vertical board edge, still consumes one of the ten
    attempts (SCAR.md section 7.1/7.2). Ten failed attempts fall back to
    ``_resolve_scar_terrain_fallback()``.
    """

    province = state.provinces[coord]
    province.race = Race.NO_RACE
    province.recruit_type_1 = None
    province.recruit_type_2 = None
    if province.effective_terrain() is Terrain.SEA:
        return

    board_height = state.board_height
    for _attempt in range(SCAR_TERRAIN_IMMIGRATION_ATTEMPTS):
        direction = 1 + int(rng.random() * 6)
        donor_coord = _scar_terrain_step_hex(coord, direction, board_width, board_height)
        donor = state.provinces.get(donor_coord) if donor_coord is not None else None
        if donor is not None and donor.race in SCAR_TERRAIN_LAND_COLLAPSE_RACES:
            province.race = donor.race
            province.recruit_type_1 = donor.recruit_type_1
            province.recruit_type_2 = donor.recruit_type_2
            return

    province.race, province.recruit_type_1, province.recruit_type_2 = _resolve_scar_terrain_fallback(rng)


def _execute_skeletal_army(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.25.1] (Phase 60): "if the caster is in a province where a battle
    was previously fought and armies were destroyed, he can recruit a
    horde of skeletons... one army per skill level, provided enough
    units died in battle... identical in every way to the dead army,
    with all its movement points... the caster has no way to choose
    which unit type answers the call." No target field (``cast_decode.py``'s
    ``NO_TARGET_SPELLS``) -- operates on the caster's own current
    province.

    Draws from ``GameState.battle_graveyard`` (Phase 60), consuming one
    entry per army raised (arbitrary order -- "no way to choose," so
    which specific entry is picked doesn't matter). Capped at
    ``min(caster's Necromancy level, entries available)``.

    **Phase 936 correction**: an empty graveyard used to fail this
    precondition outright, before any success roll -- but real fixture
    text (`SE3__T11.K1`: "I cast a Skeletal Army spell and no skeletons
    answered the spell's call.") shows the real compiled game still lets
    the cast attempt (and succeed) with nothing to raise, narrating a
    real, separately-dispatched ``_SNoSkel`` sentence for it (`SAY.PAS`:
    "no skeletons answered the spell's call.", no standalone `.X`/`.X2`
    file, same "real, hardcoded `Say()` call" category as `_ABDestr`/
    `_BFun`/`_BSpeech`) rather than ever reporting the spell itself as
    having failed. This is exactly the same observable outcome (0 armies
    raised) `test_skeletal_army_raises_nothing_when_caster_has_no_
    recorded_level()` already covered for a *non-empty* graveyard with
    `necromancy_level == 0` -- an empty graveyard now reaches that same
    ``raised_count = min(necromancy_level, len(graveyard)) == 0`` path
    naturally instead of being special-cased away first. See
    ``report/turn_report.py render_skeletal_army_outcome()``'s own
    docstring for the narration side. "All its movement points" is
    approximated as ``movement_points=0`` -- carrying over the exact
    remaining movement the original army had at the moment of its own
    death has no precedent anywhere else in this project's state model
    (and, unlike a fresh Recruit's own full-table allowance as of
    2026-11-18, user-confirmed, there's no real-rule basis here for
    guessing a full allowance instead: the dead army could plausibly
    have already spent all of it in the very battle that killed it).
    **Update (2026-12)**: the raised army now gets the full movement allowance of its army
    type, and the race of the dead army (``GraveyardEntry.race``). Every raised
    army gets ``is_skeletal=True`` (Phase 236) -- the real `Zomboid`
    army-state marker (`turn/army_naming.py`'s own docstring), driving
    the " Skel " tag in the real Army List table's own name column. The
    global 350-unit world cap and ~10%/turn decomposition past it are
    now enforced -- see ``turn/skeletal_decay.py decompose_graveyard()``
    (Phase 309) and ``GameState.battle_graveyard``'s own docstring. That
    decay only ever removes graveyard entries (dead, not yet raised);
    it never touches an army this function has already raised.

    Office.UNDEAD_KING's own second, unique perk (Phase 664, ``models/
    office.py OFFICE_TITLE_DESCRIPTION``): "when < casts the Skeletal
    Armies spell, the maximum number of units that can be raised by <2
    increases by 1." Scoped to "<" -- the titleholder personally
    casting, not every leader of his Kingdom (unlike Pagan King's own
    White-Magic bonus above) -- so this checks ``leader_id`` against
    the resolved holder directly, before capping at graveyard size.
    """

    caster = state.leaders[leader_id]
    graveyard = state.battle_graveyard.get(caster.location) or []

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    necromancy_level = _effect_level(state, caster, Ability.NECROMANCY, wand_skill_level)
    undead_king_holder = resolve_office_holder(state, Office.UNDEAD_KING)
    if undead_king_holder is not None and undead_king_holder.leader_id == leader_id:
        necromancy_level += 1
    # [4.2.5]: only "unità cadute in battaglia nei turni precedenti" can be raised -- not the
    # armies that died earlier in this very turn.
    risable = [entry for entry in graveyard if entry.death_turn < state.turn_number]
    raised_count = min(necromancy_level, len(risable))
    raised_armies: list[ArmyState] = []
    # The original (AK.EXE 0xFC06, 2026-12-11) draws a random starting slot in its table of armies and walks it round, in
    # order of army number, raising the dead armies of this province it meets: nobody chooses the type ("chi lancia
    # l'incantesimo non ha modo di decidere"), and it is not simply the latest to fall. The raised army is the dead army's own
    # record brought back to life, so it keeps its number ("the 250th Skeletal Bowmen" was the 250th Bowmen).
    pivot = int(rng.random() * WORLD_UNIT_CAP) if raised_count else 0
    risable.sort(key=lambda entry: (entry.army_id if entry.army_id is not None else WORLD_UNIT_CAP + entry.death_seq))
    risable = [entry for entry in risable if (entry.army_id or 0) >= pivot] + [
        entry for entry in risable if (entry.army_id or 0) < pivot
    ]
    for _ in range(raised_count):
        entry = risable.pop(0)
        graveyard.remove(entry)
        revived_id = entry.army_id if entry.army_id is not None and entry.army_id not in state.armies else None
        army = ArmyState(
            revived_id if revived_id is not None else state.new_army_id(),
            kingdom_id,
            entry.army_type,
            entry.quality,
            caster.location,
            commanded_by=leader_id,
            is_skeletal=True,
            # "L'Esercito di Scheletri è in tutto e per tutto identico all'esercito morto e ha tutti
            # i suoi punti movimento": the full allowance of its army type.
            movement_points=ARMY_TABLE[entry.army_type].speed,
            # It fights as the race of the dead army: a Human leading ex-Orc skeletons falls under the
            # Druidism rules ("i comandanti sono soggetti alle regole del Druidismo"), not the caster's own race.
            race=entry.race,
        )
        state.add_army(army)
        raised_armies.append(army)
    if not graveyard and caster.location in state.battle_graveyard:
        del state.battle_graveyard[caster.location]

    return CastExecutionResult(request, applied=True, skeletal_army_raised=raised_armies)


def _offices_held_by_kingdom(state: GameState, kingdom_id: int) -> list[Office]:
    """Every Office (including Emperor) currently held by a leader
    belonging to ``kingdom_id`` -- High Chancellor's own Crystal Ball
    addendum needs exactly this list. Reuses ``resolve_all_office_
    holders()`` (Phase 475) rather than re-deriving each office's own
    resolution logic.
    """

    held: list[Office] = []
    for office, holder in resolve_all_office_holders(state).items():
        if holder is None:
            continue
        holder_leader = state.leaders.get(holder.leader_id)
        if holder_leader is not None and holder_leader.kingdom_id == kingdom_id:
            held.append(office)
    return held


def _execute_clairvoyance(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.22.3] (Phase 193): "for the rest of the turn, the caster
    knows everything that happens to the target" -- see the module
    docstring's "Phase 193 addendum" for exactly what this does and
    doesn't model: only the confirmed "who gets to know" half, via
    ``LeaderState.clairvoyance_watchers`` (``models/game_state.py``'s
    own docstring) -- no event feed exists yet to surface anything to
    that watcher. Records ``kingdom_id`` (the acting Kingdom, the same
    parameter ``_execute_charm``'s own "target.kingdom_id = kingdom_id"
    line uses), not ``caster.kingdom_id`` -- identical in every real
    caller, but this is the value the rest of ``execute_cast`` already
    threads through. No co-location/adjacency precondition -- the
    sourced text names none, unlike ``_execute_kill_enemy``'s own
    Kill_Enemy-specific "not co-located" check.

    **Phase 492 addendum -- High Chancellor's own Crystal Ball**
    (``OFFICE_PERK_DESCRIPTION[Office.CHANCELLOR]``, ``CARICHE E
    ABLITÀ.txt``'s real text): "just cast a Clairvoyance spell (CA-CL),
    which will automatically be successful even if you have no skill in
    psychic magic. Using the Crystal Ball will not use up a Psychic
    Magic spell." When ``leader_id`` currently holds the office
    (``resolve_office_holder()``, the established Phase 488-491 lookup
    convention), the whole ``_roll_cast_success()`` gate is skipped
    outright -- not just its own outcome forced to success, since
    "will not use up a Psychic Magic spell" means the per-turn action-
    cast slot ``_roll_cast_success()`` would otherwise consume must
    never be touched at all. The same Chancellor cast also gets the
    Crystal Ball's own extra payload, ``CastExecutionResult.
    clairvoyance_target_offices`` -- "it will also list all offices and
    titles held by the kingdom of the spied-upon character."

    **Phase 637 addendum -- ``Was_Clairved``'s own CHARACTERS-report
    reveal** (``REPORTS.PAS Rep_Leaders``, a *different* real mechanic
    from the Phase 193/408 watcher-feed above): every successful cast
    also records ``caster.clairvoyance_cast_target = target.leader_id``
    (``LeaderState.clairvoyance_cast_target``, mirroring the real
    ``lspec[l2]``'s single packed ``clobj`` value) -- unconditionally,
    not gated on ``AdvancedAbility.ENHANCED_CLAIRVOYANCE`` here. The
    ability gate is checked separately at read time by ``report/
    turn_report.py _was_clairved()``, exactly mirroring how the real
    ``Was_Clairved`` checks ``Has_SA(l2,Expand_Clair)`` against the
    already-written value rather than gating the write.
    """

    caster = state.leaders[leader_id]
    target = state.leaders.get(request.target)
    if target is None:
        return CastExecutionResult(request, applied=False, reason="target character not found")

    chancellor_holder = resolve_office_holder(state, Office.CHANCELLOR)
    is_chancellor = chancellor_holder is not None and chancellor_holder.leader_id == leader_id

    if is_chancellor:
        succeeded, reason = True, None
    else:
        succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    # "Ciascun personaggio può lanciare un solo incantesimo di Chiaroveggenza per turno. Se ne lancia un secondo, quello
    # precedente viene annullato": the Kingdom stops watching the previous target, unless another of its characters
    # still has a Clairvoyance on him.
    previous_id = caster.clairvoyance_cast_target
    if previous_id is not None and previous_id != target.leader_id:
        previous = state.leaders.get(previous_id)
        still_watched = any(
            other.leader_id != caster.leader_id and other.kingdom_id == kingdom_id and other.clairvoyance_cast_target == previous_id
            for other in state.leaders.values()
        )
        if previous is not None and not still_watched:
            previous.clairvoyance_watchers.discard(kingdom_id)
    target.clairvoyance_watchers.add(kingdom_id)
    caster.clairvoyance_cast_target = target.leader_id

    target_offices = None
    if is_chancellor and target.kingdom_id is not None:
        target_offices = _offices_held_by_kingdom(state, target.kingdom_id)

    return CastExecutionResult(request, applied=True, clairvoyance_target_offices=target_offices)


def _execute_hide_feature(
    state: GameState,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    board_width: int,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """Rulebook [4.23.3] (Phase 193): "This feature will become magically
    hidden" (``models/power.py CAST_SPELL_FEATURE_DESCRIPTION`` corroborates
    the same wording). ``CastRequest.target`` for Hide_Feature only ever
    decodes to a *province* coordinate, never a specific feature-instance
    id (``turn/cast_decode.py PROVINCE_TARGET_SPELLS`` -- confirmed
    against all 108 real sample Cast phases, none carries a feature id
    the way Illus_Terrain's own ``phase.extra[1]`` does). Since [3.2]
    itself says "There can sometimes be more than 1 feature in a
    province," and the decode layer gives no way to name which one,
    this hides **every** ``Feature`` at the resolved coordinate when the
    order names no feature (**2026-12-21**: an order composed in the GM
    interface carries the chosen feature's id in ``extra[1]``
    (``CastRequest.feature_id``) and then hides that feature only) -- a
    deliberate, unsourced judgment call (see the module docstring's
    "Phase 193 addendum"), not a guess at a disambiguation mechanism
    this project has no data to build. An empty-features province fails
    the same "check applicability first" way every other province spell
    here does, before any success roll.

    **2026-11-16 correction (user-confirmed)**: unlike every other
    province-target spell here, Hide Feature requires the caster to be
    co-located with the target province, not merely adjacent to it --
    ``_resolve_province_cast()``'s own default ``require_adjacent=True``
    still accepts an adjacent province (the real rule for Part Sea/
    Bless/etc.), so that's checked again, more strictly, here.
    """

    resolved = _resolve_province_cast(state, leader_id, request, board_width)
    if isinstance(resolved, CastExecutionResult):
        return resolved
    caster, coord, _province = resolved
    if coord != caster.location:
        return CastExecutionResult(request, applied=False, reason="not co-located with the target province")
    features = state.features_at(coord)
    if request.feature_id is not None:
        # The order names one Feature of the province: only that one is hidden (user report 2026-12-21: the spell hid all
        # three features of Waterford when the player had chosen one).
        features = [feature for feature in features if feature.feature_id == request.feature_id]
    if not features:
        return CastExecutionResult(request, applied=False, reason="no feature to hide")

    early = _province_cast_gate(state, caster, coord, request, Ability.ILLUSION, rng, wand_skill_level)
    if early is not None:
        return early

    for feature in features:
        feature.magically_hidden = True
        feature.hidden_by_kingdom_id = caster.kingdom_id  # only this Kingdom's Heroes still enter and see it
    return CastExecutionResult(request, applied=True)


GATE_ANGEL_VISITED_REASON = "this alignment was already visited in the current 5-turn period"


def gate_angel_due_alignment(state: GameState, rng: random.Random) -> Alignment:
    """The VALHALLA rotation (Phase 195, user-supplied): "Ciascun
    allineamento da Buono a Malvagio... riceverà una visita una volta
    ogni cinque turni" -- lazily determines (and caches, once per
    ``turn_number``) which of the 5 ``GATE_ANGEL_ELIGIBLE_ALIGNMENTS``
    is due a visit this turn, the first time this function is called
    that turn. Once all 5 have been used in the current 5-turn cycle,
    the cycle resets and all 5 become eligible again -- exactly the
    user's own worked example (turn 0 Druid, turn 1 picks from the
    remaining 4, ..., turn 5 restarts).

    **Phase 386 correction**: AKGEN's own confirmed
    ``recipient_selection.alignment_rotation`` gives this same "pick
    uniformly among the alignments not yet used this cycle" behavior via
    literal rejection sampling on a 5-bit mask (`choose (IRand MOD 5)+1
    by rejection among bits not present`) -- mathematically identical to
    ``rng.choice(remaining)`` below, so that part needed no change. But
    it also names a **second, independent** reset condition this project
    had missed: "clear... also on the internal gameturn MOD 5 = 4
    boundary" -- the cycle now force-resets on that turn-count boundary
    regardless of how many alignments have actually been visited (e.g. a
    turn with no Gate Angel cast at all still advances the boundary).

    **Phase 756 -- promoted from a private, Gate-Angel-only helper to a
    public one.** `Desktop/AKGEN 0xEB8A.md` confirms this rotation runs
    *every turn*, independent of any spell -- previously this function
    was only ever called lazily from `_execute_gate_angel()`, so a game
    with no Gate Angel caster would never advance (or even compute) the
    rotation at all. `turn/valhalla_execution.py finalize_ordinary_
    valhalla_visit()` now also calls this once per turn unconditionally
    (idempotent thanks to the ``gate_angel_due_alignment_turn`` cache
    above, so calling it twice in the same turn -- once from a real Gate
    Angel cast, once from that end-of-turn call -- costs no extra `rng`
    draw and picks no different alignment).
    """

    if state.gate_angel_due_alignment_turn == state.turn_number:
        return state.gate_angel_due_alignment

    if (
        len(state.gate_angel_cycle_visited) >= len(GATE_ANGEL_ELIGIBLE_ALIGNMENTS)
        or state.turn_number % 5 == 4
    ):
        state.gate_angel_cycle_visited.clear()

    remaining = [a for a in GATE_ANGEL_ELIGIBLE_ALIGNMENTS if a not in state.gate_angel_cycle_visited]
    chosen = rng.choice(remaining)
    state.gate_angel_cycle_visited.add(chosen)
    state.gate_angel_due_alignment = chosen
    state.gate_angel_due_alignment_turn = state.turn_number
    state.gate_angel_candidates_this_turn = 0
    return chosen


def _gate_angel_register_candidate(state: GameState, kingdom_id: int, rng: random.Random) -> bool:
    """**Phase 386 correction**: AKGEN's own confirmed ``gate_angel.
    multiple_casts``/``more_than_two_quirk`` replace what this function
    used to do (reservoir sampling for a *uniformly* random winner) with
    the real, much simpler -- and non-uniform -- rule: "first cast
    occupies the slot; every later cast has 50% to be nullified and 50%
    to replace the current incumbent." For ``n`` same-turn, same-due-
    alignment candidates this makes the *last* candidate win with
    probability 1/2, the second-to-last 1/4, and so on geometrically
    back to the *first* candidate, who ties the second one at the tail
    (1/2^(n-1) each) since it never gets an own "replace" roll, only
    survival rolls -- confirmed by hand-deriving these exact fractions
    from the rule before coding it, matching the source's own quoted
    "last has 1/2, preceding 1/4, earlier decay geometrically."
    """

    state.gate_angel_candidates_this_turn += 1
    n = state.gate_angel_candidates_this_turn
    won = n == 1 or rng.random() < 0.5
    if won:
        state.last_gate_angel_kingdom = kingdom_id
        state.last_gate_angel_turn = state.turn_number
    return state.last_gate_angel_kingdom == kingdom_id


def _execute_gate_angel(
    state: GameState,
    kingdom_id: int,
    leader_id: int,
    request: CastRequest,
    rng: random.Random,
    wand_skill_level: int | None = None,
) -> CastExecutionResult:
    """``AdvancedAbility.GATE_ANGEL_SPELL`` (Phase 194, corrected Phase
    195 -- see module docstring's "Secret spells" section for the full
    quote and design rationale).

    Checks whether the caster's own Kingdom alignment matches this
    turn's due alignment *before* rolling (the same "check applicability
    first" order every other spell here uses); a successful roll enters
    the contention drawing for who actually gets the visit
    (``_gate_angel_register_candidate``).

    **Phase 1046 bug fix**: this check used to clamp ``kingdom.alignment``
    through a since-removed ``_gate_angel_clamped_alignment()`` helper
    (Phase 386's "Divine counts as Good, Undead as Evil" mapping) before
    comparing it against ``due_alignment`` -- so a Divine/Undead kingdom
    could pass this gate whenever its clamped alignment happened to be
    due, and go on to actually receive a Valhalla visit. That directly
    contradicted this module's own Phase 195 addendum, which quotes the
    user's authoritative text as unconditional ("ma non ricevono visite
    dal Vahlalla" -- Divine/Undead kingdoms *never* receive a visit) and
    explains the intended enforcement mechanism in so many words: "since
    GATE_ANGEL_ELIGIBLE_ALIGNMENTS never contains DIVINE or UNDEAD, a
    Divine/Undead kingdom's cast always fails... no special-case check
    needed" -- which only holds if the comparison uses the real,
    unclamped alignment (never a member of that 5-alignment set), not a
    clamped stand-in that always lands inside it. Phase 386 introduced
    the clamping without reconciling it against Phase 195's own already-
    documented "no special-case check needed" invariant a few hundred
    lines above it in this same file, and `_gate_angel_clamped_alignment`
    had no other caller anywhere in the codebase -- removed outright
    rather than left as unreachable dead code.
    """

    caster = state.leaders[leader_id]
    kingdom = state.kingdoms[kingdom_id]

    due_alignment = gate_angel_due_alignment(state, rng)
    if kingdom.alignment is not due_alignment:
        # AK.EXE's own words for an alignment already visited in the 5-turn period; any other alignment that is not the
        # one due this turn has no original sentence.
        visited = kingdom.alignment in state.gate_angel_cycle_visited
        return CastExecutionResult(
            request, applied=False, reason=GATE_ANGEL_VISITED_REASON if visited else "not this alignment's turn for a Valhalla visit"
        )

    succeeded, reason = _roll_cast_success(state, caster, request.spell, rng, wand_skill_level)
    if not succeeded:
        return CastExecutionResult(request, applied=False, reason=reason)

    holds_slot = _gate_angel_register_candidate(state, kingdom_id, rng)
    return CastExecutionResult(request, applied=True, gate_angel_took_slot=holds_slot)
