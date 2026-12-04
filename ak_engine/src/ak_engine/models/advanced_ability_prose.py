"""The "Congratulations!" announcement of a new Advanced Ability, as the real reports write it.

Source: ``HostAK/TP/PROSE/SA.X2`` (the 90 Advanced Ability announcements, "HEADING:  description" -- the real
reports, e.g. SE3__T11.K5, print them verbatim) and ``SAL.X2`` (what changes at level 5 of each skill, the text that
follows "Congratulations!  You have reached level 5 in Thievery." in the real reports). ``SAY.PAS _LCong`` writes
them. The engine's own ``ADVANCED_ABILITY_DESCRIPTION`` words some of the abilities a little differently (it was
transcribed from another dump), so the announcement uses these texts; an ability without an entry of its own in
``SA.X2`` (the file leaves a few numbered placeholders) falls back to its engine name and description.

The ``SA.X2`` texts are joined with the sentence stops glued ("scale.Whenever"): ``report/layout.py`` spaces them.
"""

from __future__ import annotations

from ak_engine.models.advanced_ability import ADVANCED_ABILITY_DESCRIPTION, ADVANCED_ABILITY_NAME, AdvancedAbility
from ak_engine.models.enums import Ability

# ``SAL.X2``, one entry per ``Ability`` in declaration order (Druidism has none). "^" is the skill's name.
LEVEL_FIVE_NOTE: dict[Ability, str] = {
    Ability.TACTICAL: (
        'At levels 5 and up, the automatic 20% per level increase in army strength is '
        'discontinued.Instead, '
    ),
    Ability.MARCH: (
        'At levels 5 and up, the "Ability Level 4" on the March Table is used, and the usual increases in '
        'army speed on land are not necessarily continued.Instead, '
    ),
    Ability.NAVAL: (
        'At levels 5 and up, you keep the plus 1 Naval move per level, but the usual 20% per level '
        'increase in sea strength is gone.Instead, '
    ),
    Ability.ARCHERY: (
        'At levels 5 and up, the usual 10% per level increase in the chance to hit with a Fire attack is '
        'reduced to 5% per level, and the automatic increase in the number of free attacks stops at 4 '
        '(however, skill level will still determine who attacks first in combat).Instead, '
    ),
    Ability.MELEE: (
        'At levels 5 and up, the usual 10% per level increase in the chance to hit in melee is '
        'discontinued, as well as the damage plus (however, skill level will still determine who attacks '
        'first in combat).Instead, '
    ),
    Ability.WHITE: (
        'At levels 5 and up, the usual 15% per level increase in the cast chance is discontinued, and the '
        'number of spells you can cast in ^ is capped at 3 Action, 2 Combat.The effects of the "Holy '
        'Symbol" and "Spiritwrack" spells are also capped at level 4 (however, skill level will still '
        'determine who attacks first in personal combat).Instead, '
    ),
    Ability.NECROMANCY: (
        'At levels 5 and up, the usual 15% per level increase in the cast chance is discontinued, and the '
        'number of spells you can cast in ^ is capped at 3 Action, 2 Combat.The effects of the "Skeletal '
        'Armies", "Plague" and "Hand of Death" spells are also capped at level 4 (however, skill level '
        'will still determine who attacks first in personal combat).Instead, '
    ),
    Ability.ELEMENTAL: (
        'At levels 5 and up, the usual 15% per level increase in the cast chance is discontinued, and the '
        'number of spells you can cast in ^ is capped at 3 Action, 2 Combat.The effects of the '
        '"Tornadoes", "Fireball" and "Ice Suspension" spells are also capped at level 4 (however, skill '
        'level will still determine who attacks first in personal combat). Instead, '
    ),
    Ability.PSYCHIC: (
        'At levels 5 and up, the usual 15% per level increase in the cast chance is discontinued, and the '
        'number of spells you can cast in ^ is capped at 3 Action, 2 Combat (however, skill level will '
        'still determine who attacks first in personal combat).Instead, '
    ),
    Ability.ILLUSION: (
        'At levels 5 and up, the usual 15% per level increase in the cast chance is discontinued, and the '
        'number of spells you can cast in ^ is capped at 3 Action, 2 Combat.The effects of the "Mirror '
        'Image" and "Phantasmal Armies" spells are also capped at level 4 (however, skill level will '
        'still determine who attacks first in personal combat).Instead, '
    ),
    Ability.THIEF: (
        'At levels 5 and up, the usual 15% per level increase in stealing ability is '
        'discontinued.Instead, '
    ),
    Ability.EXPLORER: (
        'At levels 5 and up, the usual exploration increase by the Basic Exploration Number per level is '
        'discontinued.Instead, '
    ),
    Ability.SPY: (
        'At levels 5 and up, there are no further increases in the Spy Table.Instead, '
    ),
    Ability.SAGE: (
        'At levels 5 and up, there is not necessarily an increase in the chance to invent '
        'something.Instead, the Sage attracts a company of philosophers and builds a University in his '
        'province of birth.'
    ),
}

# ``SA.X2`` entries (heading, colon, description), by index into the file.
_SA_ENTRIES: dict[int, str] = {
    0: (
        'TACTICAL MASTERY:  The armies commanded by a character at a battle are increased in strength by '
        '10%.'
    ),
    1: (
        'TACTICAL MASTERY:  The armies commanded by a character at a battle are increased in strength by '
        '15%.'
    ),
    2: (
        'TACTICAL MASTERY:  The armies commanded by a character at a battle are increased in strength by '
        '20%.'
    ),
    3: (
        'TACTICAL COMBINED ARMS:  A character can use Combined Arms when in supreme command at a land '
        'battle.This allows the first two units in a column, if they are different army types, to '
        "complement each other's fighting abilities.They both fight at 100% strength.The commander will "
        'tend to make use of this ability by placing different army types in a battle column.'
    ),
    4: (
        'TACTICAL WARGAME MASTERY:  The chance for a unit to increase in quality when Practicing Tactics '
        '(or Naval) is increased by 100% (example: an Average unit now has a 10% chance to improve per '
        'phase).'
    ),
    5: (
        'TACTICS- ADAPT TACTICS TO TERRAIN:  When A character directly leads a unit at a battle, the '
        'effect of adverse terrain is reduced.The unit is reduced to 75% of normal strength, instead of '
        '50%.'
    ),
    6: (
        'MARCH INFANTRY:  The character adds one to the movement rate of land armies which start with 1-2 '
        'movement points.'
    ),
    7: (
        'MARCH CAVALRY:  The character adds one to the movement rate of land armies which start with 3 or '
        'more movement points.'
    ),
    8: (
        'MARCH THROUGH FLOODS:  By using pontoon bridges, ferries and so forth, it becomes possible for '
        'armies to enter or leave any province affected by the Flood spell.One movement point is deducted '
        'from all units which have to use this ability, after they have moved.'
    ),
    12: (
        'NAVAL MASTERY:  The units commanded by a character at a sea battle are increased in strength by '
        '10%.'
    ),
    13: (
        'NAVAL MASTERY:  The units commanded by a character at a sea battle are increased in strength by '
        '15%.'
    ),
    14: (
        'NAVAL MASTERY:  The units commanded by a character at a sea battle are increased in strength by '
        '20%.'
    ),
    15: (
        'NAVAL HUG COASTLINE:  A character can now move along a coastline directly from one land province '
        'to another, slipping in and out of shallows along the coast, without having to move into the '
        'adjacent sea province.If both fleets and land units accompany the character, as many of them as '
        'possible are transported on ships (units with a speed of 1 or 2 have the highest priority for '
        'transport, the tiebreaker being won by the lowest-numbered unit designations).'
    ),
    16: (
        'NAVAL COMBINED ARMS:  A character can use Naval Combined Arms when in supreme command at a sea '
        'battle.This allows the first two units in a column, if they are different army types, to '
        "complement each other's fighting abilities.They both fight at 100% strength.The commander will "
        'tend to make use of this ability by placing different unit types in a battle column.'
    ),
    17: (
        'NAVAL LONG DEFEND:  The "Long Naval Defend" ability increases the range for the Defend order for '
        'naval forces.The character will defend against an attack on any province that is: a) 2 or less '
        'hexes away from the leader, and b) 2 or less hexes away from the stated hex to defend.For '
        'example, if the character is in a land province, and an adjacent land province is invaded, he '
        'can respond to the invasion by moving into an adjacent friendly sea province, then into the '
        'province under attack.Even if the province is 2 hexes away, only 1 movement point is used.The '
        'character must lead at least 1 Fleet, Mermen or Whale unit to use this ability.Note: with the '
        '"Move" command, you can\'t use this ability to "skip" a province.'
    ),
    18: (
        'ARCHERY- FREE ATTACK:  One more free attack is gained when using the Fire tactic in personal '
        'combat.'
    ),
    19: (
        'ARCHERY- LONG RANGE: The Archer may now use the Fire tactic at Spell Range, with half the normal '
        'chance to hit the target.'
    ),
    20: (
        'ARCHERY- SHORT RANGE:  The Archer may now use the Fire tactic at Melee Range, with the normal '
        'chance to hit.'
    ),
    24: (
        'MELEE MASTERY:  A character gains a plus 10% chance to hit and plus 1 damage (the opponent in '
        'melee does not get a -10% chance or less damage).'
    ),
    25: (
        'MELEE- CONTROL TEMPER:  With this ability, the Berserk temper is used initially to gain the '
        'extra 1-4 hit points, then the temper is usually adjusted to whatever temper gains the most '
        'favorable benefits in combat.'
    ),
    26: (
        'MELEE- ORDER OF DUELLISTS SWORDSMANSHIP MEDAL:  When fighting against humanoid creatures, the '
        'character has a plus 10% chance to hit and plus 1 damage in melee, while the opponent has -10% '
        'chance to hit and -1 damage.'
    ),
    27: (
        'MELEE- ADDED HIT POINTS:  The Gods grant 1-5 additional hit points in any encounter (depending '
        'on how many of the Gods are betting on the character in their gambling sessions).'
    ),
    28: (
        'MELEE- EVASION:  A character becomes expert at evading opponents when using the Flee tactic.Slow '
        'opponents can always be evaded, Medium-speed opponents can be evaded 20% of the time, and Fast '
        'opponents are evaded 50% of the time.'
    ),
    30: (
        'WHITE MAGIC- ENHANCED RESURRECTION:  A resurrected character becomes the same alignment as the '
        "spellcaster's king."
    ),
    31: (
        'WHITE MAGIC- ENHANCED HOLY SYMBOL:  The Holy Symbol spell now has the same effect against '
        'opponents who have an Evil alignment as it does against Undead creatures.'
    ),
    32: (
        'WHITE MAGIC- "GATE ANGEL" SPELL (abbreviated "GA"):  By the mystical power of this spell, an '
        'extra-dimensional gate is opened to Valhalla, through which a hero of the same alignment as the '
        'spellcaster passes.The hero appears at the end of the current gameturn.Only one Valhalla hero '
        'can visit the world during a turn, so no other king will receive a visitor from Valhalla.Each '
        'alignment from Good to Evil can still be visited only once in each 5-turn period (for this '
        'spell, Divine kingdoms are treated as Good, and Undead as Evil).If more than one player casts '
        'the Gate Angel spell, one of the spells will be nullified.The spellcaster has no control over '
        'which hero arrives from Valhalla.With old Saga programs, order this action with "GI 25 to '
        '(self)".'
    ),
    33: (
        'WHITE MAGIC- "WORDS OF HEALING" SPELL (abbreviated "WH"):  A new Combat Spell is gained called '
        '"Words of Healing".With this spell, a White Magician is able to heal himself even in the heat of '
        'battle (before now, healing required time-consuming magic rituals unusable in combat '
        'situations).The character is completely healed when the Words of Healing are spoken, gaining '
        "back all lost hit points.The spell is also half as likely to be disrupted by your opponent's "
        'tactics as other spells.Note: with old Saga programs, order this spell with "GI 26".'
    ),
    34: (
        'WHITE MAGIC- PLACES OF POWER:  The White Magician can now use the magic of certain Holy Places '
        'of Power to increase the success chance of spells.At any Monastery, Altar or Great Hall, the '
        'success chance to cast a White Magic spell is increased by 20%.For Search actions, the 20% bonus '
        'is applied when that type of feature is searched.For Action spells, the bonus is applied if that '
        'feature type is in the same province as the character, and is not occupied by a monster.'
    ),
    35: (
        'WHITE MAGIC- "KNOW ALIGNMENT" TALENT:  This special White Magic Talent constantly operates by '
        'itself, without having to cast a spell.Whenever another character or monster is encountered, his '
        'exact alignment will immediately become apparent, as soon as the encounter or Search action is '
        'initiated.A temper estimate will also be made.'
    ),
    36: (
        'NECROMANCY- ENHANCED SKELETAL ARMIES:  The necromancer may now Leave skeletal armies to another '
        'character or the garrison commander, even if there is no Undead leader to control the armies.He '
        'may also Pick Up skeletal armies freely, but other characters are not given the ability to pick '
        'up armies from the necromancer.The necromancer can use this ability even for skeletal armies '
        'that were raised before now.'
    ),
    37: (
        'NECROMANCY- ENHANCED COMBAT SPELLS:  The "Hand of Death" and "Control Undead" spells are '
        'enhanced."Hand of Death" now works against all creatures, and "Control Undead" will work against '
        'anti-holy creatures, in addition to affecting the Undead (but if you use the "Control Undead" '
        'against anti-holies, there is a percentage chance that they will resist the spell, equal to half '
        'their current hit points).'
    ),
    38: (
        'NECROMANCY- "SCAR TERRAIN" SPELL (abbreviated "ST"):  By the horrible power of this spell, a '
        'co-located or adjacent province is scarred and mangled, and its tax base is reduced by 2 gold '
        'immediately.When the tax base reaches 0 gold, the province becomes incapable of supporting '
        "normal life forms.If it's a land province, the racial type will change to Orcs, Dragons or "
        'Trolls (usually by immigration from an adjacent province) and the army type will change to '
        'something suitable to the new racial type.Sea provinces will just lose whatever provincial '
        'racial and army type they may have.Note: with old Saga programs, order this action with "GI 27 '
        'to (self)".'
    ),
    39: (
        'NECROMANCY- "GATE DEMON" SPELL (abbreviated "GD"):  By the dark power of this spell, an '
        'extra-dimensional gate is opened to the nether worlds, from where a demon is summoned to fight '
        'in place of the spellcaster.The caster has no control over what type of demon will appear.If the '
        'Demon wins, it will return to the Abyss from whence it came.If it loses, the caster must '
        'continue the fight at the current combat range.If another Mirror Image or Gate Demon spell is '
        'cast against it, both spells will be nullified.A Demon may refuse to fight an opponent of Evil '
        'to Undead alignment (50% chance).Note: with old Saga programs, order this spell with "GI 28".'
    ),
    40: (
        'NECROMANCY- PLACES OF POWER:  The Necromancer is now able to use the magic of certain Dark '
        'Places of Power to increase the success chance of spells.At any Tomb, Crypt or Catacombs, the '
        'success chance to cast a Necromancy spell is increased by 20%.For Search actions, the 20% bonus '
        'is applied when that type of feature is searched.For Action spells, the bonus is applied if that '
        'feature type is in the same province as the character, and is not occupied by a monster.'
    ),
    41: (
        'NECROMANCY- "WITCHSIGHT" TALENT: This special Necromancy Talent constantly operates by itself, '
        'without having to cast a spell.Whenever an opponent turns Invisible in combat, the Necromancer '
        'can still see his opponent and is unaffected by the spell.'
    ),
    42: (
        'ELEMENTAL- ENHANCED EARTHQUAKE:  When an Earthquake is cast on a Sea province, the upheaval on '
        'the ocean floor creates a humongous tidal wave.Every military unit in the province has a 5% '
        'chance per level of the spellcaster of being destroyed (except for Whales and Mermen, who just '
        'dive under the wave).The tidal wave will continue on, moving generally in the opposite direction '
        'from the spellcaster, destroying units in sea provinces as it moves along (but weakening by 5% '
        'upon entering each new province).When it finally hits a land province, it will end there, but '
        'will be effective against Fleets, Mermen and Whales (only) in that province, as they are washed '
        'ashore and beached.If the wave hits the Ice Cap, it simply ends there.'
    ),
    43: (
        'ELEMENTAL MAGIC- ENHANCED COMBAT SPELLS:  The "Fireball" and "Ice Suspension" spells are '
        'enhanced.They are now strong enough that Fireball can be cast against underwater monsters, and '
        'Ice Suspension will work against any monster.'
    ),
    44: (
        'ELEMENTAL MAGIC- "MYSTIC WINDS" SPELL (abbreviated "MW"):  By the mysterious power of the '
        '"Mystic Winds" spell, the great Wind Spirits of the heavens carry the mage or a co-located '
        'character into the sky, his fleets propelled through the air by magic breezes, his armies '
        'effortlessly wind-walking through the clouds.Each unit led by the affected leader has its '
        'movement set at 5 while the spell lasts, and moves as an air unit.No fleet transport or air '
        'transport takes place: that is, each unit will use up movement points while under the effect of '
        'this spell.The spell ends just before the leader gets involved in any military battle between '
        'armies.Note: with old Saga programs, order this action with "GI 29 to (self)".'
    ),
    45: (
        'ELEMENTAL MAGIC- "LAVA POOL" SPELL (abbreviated "LP"):  The "Lava Pool of Fiery Death" spell '
        'enables the Elemental Mage to call upon the elemental spirits of Fire and Earth to cause the '
        "magma beneath the earth's surface to rise up and break apart the earth beneath the victim, who "
        'is sucked into a fiery whirlpool of death and sucked down into the very bowels of the earth.The '
        "spell won't work against flying, underwater, ghostly or anti-holy monsters, and there is usually "
        'a chance to escape it (30% chance for medium-speed opponents, 60% for fast opponents).Note: with '
        'old Saga programs, order this spell with "GI 30".'
    ),
    46: (
        'ELEMENTAL MAGIC- PLACES OF POWER:  The Elemental Mage is now able to use the magic of certain '
        'Elemental Places of Power to increase the success chance of spells.At any Sacred Rock, Mountain '
        'Peak or Ancient Megaliths, the success chance to cast an Elemental Magic spell is increased by '
        '20%.For Search actions, the 20% bonus is applied when that type of feature is searched.For '
        'Action spells, the bonus is applied if that feature type is in the same province as the '
        'character, and is not occupied by a monster.'
    ),
    47: (
        'ELEMENTAL MAGIC- "MAKE GEMS" TALENT:  Using this Elemental Talent, each time the mage practices '
        'elemental ability (PR EL), he makes gems as a natural byproduct of his researches, worth between '
        '1-3 gold per practice session.'
    ),
    48: (
        'PSYCHIC MAGIC- ENHANCED CLAIRVOYANCE SPELL:  In addition to gaining information on the '
        "character's actions, the target's characteristic lines are also printed out on your turn report."
    ),
    49: (
        'PSYCHIC MAGIC- ENHANCED CHARM SPELL:  In addition to its other effects, the victim now will also '
        "hand over one magic item, if available.If it's used as an encounter spell and it fails, of "
        'course the victim will be unhappy...'
    ),
    50: (
        'PSYCHIC MAGIC- "LOCATE OBJECT" SPELL (abbreviated "LO"): By the enchanting power of this spell, '
        'the provincial location of any magic item will be revealed to the spellcaster, as well as who is '
        'guarding the item, if anyone.If the magic item was lost to a wandering monster, it will be seen '
        'as guarded by a monster.The Psychic must specify the identifying number of the magic item, not '
        'the treasure name itself!!This is because there is sometimes more than one of the same magic '
        'item in the game.Notice also that the spell can be used to discover what magic item is in a '
        'feature, by giving the ID number of that feature or item.Note: with old Saga programs, order '
        'this action with "GI 31 to (self)".'
    ),
    51: (
        'PSYCHIC MAGIC- "AUGUR COMBAT" SPELL (abbreviated "AC"):  The Psychic Mage performs a powerful '
        'augury (forecast), whereby he divines the probable outcome of the combat.The computer will '
        'estimate the percentage chance of victory, if combat were to occur.If the plan following the '
        "spell is a combat-oriented plan, then if the chances are too low for the character's courage, he "
        'will shirk combat (Coward 80%, Cautious 60%, Brave 40%, Berserk 20%).Any encounter plan can be '
        'stated after casting this spell.Usually this spell should be the first tactic ordered, when it '
        "won't cost you a combat round; if it comes later, then the result will be an attempt to "
        'flee.Note: with old Saga programs, order this spell with "GI 32".'
    ),
    52: (
        'PSYCHIC MAGIC- PLACES OF POWER:  The mage is now able to use the magic of certain Psychic Places '
        'of Power to increase the success chance of spells.At any Tower, Temple or Lost Temple, the '
        'success chance to cast a Psychic Magic spell is increased by 20%.For Search actions, the 20% '
        'bonus is applied when that type of feature is searched.For Action spells, the bonus is applied '
        'if that feature type is in the same province as the character, and is not occupied by a monster.'
    ),
    53: (
        'PSYCHIC MAGIC- "SENSE DANGER" TALENT:  The "Sense Danger" Talent constantly operates by itself, '
        'without having to cast a spell.The Psychic is able to sense the approach of dangerous '
        'enemies.The Talent prevents having to enter combat in random encounters, and encounters with '
        'unfriendly characters can be avoided 50% of the time.It is used only when the Flee tactic is the '
        'first one in the special encounter plan.'
    ),
    54: (
        'ILLUSORY MAGIC- ENHANCED ILLUSORY TERRAIN:  When another player sees the enhanced terrain '
        'illusion, he will also see a randomly generated race and army type.Also, armies fighting there '
        'will have their strength affected 67% by the illusory terrain, instead of 50%.'
    ),
    55: (
        'ILLUSORY MAGIC- ENHANCED INVISIBILITY:  The spell now includes some masking of the senses of '
        'smell and hearing, giving the Illusionist an additional plus 15% chance when Stealing.Also, any '
        'attempt to Flee while Invisible will have a plus 30% chance to succeed.'
    ),
    56: (
        'ILLUSORY MAGIC- "ILLUSORY FOG" SPELL (abbreviated "IF"):  By the murky power of the "Illusory '
        'Fog" spell, the Illusionist summons an dense fog to blanket a province, reaching up to the very '
        'heavens.All air units have their strength halved for any battle in the affected province, and '
        'must expend 1 additional movement point when entering or leaving it.The movement point is '
        'deducted after the unit(s) have already moved.The spell must be cast on an adjacent or '
        'co-located province, and it dissipates at the end of the gameturn.Note: with old Saga programs, '
        'order this action with "GI 33 to (self)".'
    ),
    57: (
        'ILLUSORY MAGIC- "ILLUSORY HERO" SPELL (abbreviated "IH"):  By the wondrous magic power of this '
        'spell, the Illusionist creates an image of whatever Valhalla hero is currently in the world, to '
        'fight in his place.It is similar to "Mirror-Image Phantasm", except that 15% is subtracted from '
        'the chance to disbelieve, and the illusory hero will usually not turn on its master if the '
        'illusion wins (unless the alignments of the illusion and the spellcaster are implacably hostile, '
        'for example Good versus Evil).Note: with old Saga programs, order this spell with "GI 34".'
    ),
    58: (
        'ILLUSORY MAGIC- PLACES OF POWER:  The Illusionist can now use the magic of certain Illusory '
        'Places of Power to increase the success chance of spells.At any Maze, Labyrinth or Magic Pool, '
        'the success chance to cast an Illusory spell is increased by 20%.For Search actions, the 20% '
        'bonus is applied when that type of feature is searched.For Action spells, the bonus is applied '
        'if that feature type is in the same province as the character, and is not occupied by a monster.'
    ),
    59: (
        'ILLUSORY MAGIC- "DETECT ILLUSIONS" TALENT:  This Talent constantly operates by itself, without '
        'having to cast a spell.In combat, it gives the Illusionist a plus 25% chance to disbelieve a '
        'magical illusion.Also, the Phantasmal Armies spell has only half its normal effect when the '
        'Illusionist is present at a battle on the opposite side.'
    ),
    60: (
        'DRUIDIC ANIMAL SPIES:  The Druid is able to befriend the small animals and birds, who willingly '
        'serve as spies.When the Druid issues a Spy order, animals will scout adjacent provinces, then '
        'come back and squeak their little reports in their own language to the comprehending '
        'Druid.However, only military forces are reported.'
    ),
    61: (
        'DRUIDIC WHALE TRANSPORT:  The Druid can now train Whale Leagues to transport infantry armies '
        'overseas.Each whale unit may transport one infantry unit.'
    ),
    62: (
        'DRUIDIC HORSE CONTROL:  The Druid is able to calm horses who are threatened in battle by the '
        'various beasts that frighten them.As a result, cavalry units directly led by the Druid no longer '
        'have the "Beasts" nemesis listed in the Army Type Table.'
    ),
    63: (
        'DRUIDIC DINOSAUR ARMIES:  The Druid can now recruit Dinosaur armies.Many dinosaurs roam this '
        'world, trainable only by skilled Elven riders (the only race with enough natural empathy to '
        'control these beasts).Their abilities are: Strength: Unpredictable (5 to 10); Speed: 3; Pay: 3; '
        'Home Terrain: None; Adverse Terrain: Sea; Nemesis: Phalanx; Race: Saurian.For full quality, '
        'Druid level 5 is required.They qualify as "Beasts", the nemesis to mounted units.They can\'t be '
        'transported by sea or air, but each can transport one infantry unit.Only one can be recruited '
        'per province per turn ("RE ..,.., DI"), only in place of elven EL, LC or HC, and no further '
        'units may be recruited in the province that turn.Saga users: recruit Dinosaurs with the Ctrl-D '
        'keystroke.'
    ),
    64: (
        'DRUIDIC SPECIAL TRANSPORT:  The Druid can now coax onto fleets those army types which normally '
        'would never venture to board them, such as Ents and Dinosaurs.Each fleet may transport one such '
        'unit.'
    ),
    65: (
        'DRUIDIC MONSTER TRADES:  Druid is now able to establish trade relations with monsters.The Druid '
        'can trade any magic item he possesses for one treasure held by a monster occupying a '
        'feature.This is done by just using the "GI-ve" order.If there is a specific treasure number you '
        'want to trade for, just use the "Say" tactic to say the item number (e.g., "Give me item 100").'
    ),
    66: (
        'THIEF MASTERY:  The Thief adds 15% to his chance to Steal (however, the maximum chance is always '
        '95%).'
    ),
    67: (
        'THIEF- BANDITRY:  The Thief attracts a following among the bandit population of the world, and '
        'can now carry out highway robbery on a humongous scale.Whenever he practices thievery (the "(PR) '
        'TH" action) in another king\'s land province, and no other character is practicing with him, he '
        'will ravage the countryside as a bandit, robbing and looting the population.The Thief will rake '
        "in about 15% of the province's tax base for each phase he acts as a bandit.Military units are "
        'not required to be with the character.This action also counts as a normal "Spy" action in all '
        'respects.'
    ),
    68: (
        'THIEF- PIRACY:  The Thief attracts a following among the pirate population of the world, and can '
        'now carry out piracy on a large scale.Whenever he practices thievery (the "(PR) TH" action) in '
        "another king's sea province, and no other character is practicing with him, he will sail the "
        'seas with rogue pirate ships, chasing down and looting the seagoing commerce.The Thief will '
        "snare about 40% of the province's tax value for each phase he acts as a pirate, and the province "
        "owner's taxation will be reduced accordingly.In zero-taxation provinces, the Thief will still "
        'often loot 1 gold.Military units are not required to be with the character.This action also '
        'counts as a normal "Spy" action in all respects.'
    ),
    69: (
        'THIEF- TREASURY RAIDING:  The Raid Treasury targets the treasury of a foreign king.The thief '
        'must be in either the hex where the king is located, or his home province, if he still owns '
        'it.The Raid Treasury ability is activated by giving an order to Encounter that king number (even '
        "if the thief is in the king's home province while the king is elsewhere).Of course, there must "
        'be a ST-eal tactic in the encounter plan.The success chance is halved (normal when stealing from '
        'kings).If successful, the thief gets away with up to half of the treasury.If he fails, he '
        'suffers the fate described in the rules section on stealing.In either case, the guard is doubled '
        'for that kingdom against further attempts.'
    ),
    72: (
        'EXPLORER- MILITARY MAPS:  The explorer can now make Military Maps.This ability enables the '
        'Explorer to explore provinces up to 200%, increasing the maximum effect of exploration on army '
        'strength from 25% to 50%.'
    ),
    73: (
        'EXPLORER- FIND WATER:  The Explorer is now able to find water even in the desert (at oases, by '
        'draining water from cacti, and so on).If the Explorer is present at a battle, no units fighting '
        'with his side will suffer from thirst.'
    ),
    74: (
        "EXPLORER- EXPLORER'S SOCIETY MAPS:  The Explorer starts receiving maps from the Explorer's "
        'Society.Each time he Practices Exploration, he receives 1-3 maps telling about new provinces not '
        'yet found by your kingdom.If he Explores a province, 0-2 maps are received.'
    ),
    75: (
        'EXPLORER- LONG-RANGE TRADE ROUTES:  With Long-Range Trade Routes, for each explorer of this '
        'level employed by your kingdom, you can use the scientific-treaty rule to trade Sage Inventions '
        "with a faraway foreign kingdom, even if your kingdoms aren't adjacent and no character is there "
        'to make the trade.'
    ),
    76: (
        'EXPLORER- DIFFICULT TERRAIN EXPLORATION:  With the Explore Difficult Terrain ability, every '
        '"Basic Exploration Number" on the terrain table is increased by 10% for the Explorer.'
    ),
    77: (
        'EXPLORER- FIND MINES:  With the Find Mines ability, whenever a province is explored, there is a '
        'chance to find a Mine which will increase the provincial tax base by 1-3 gold per turn (maximum '
        'of 10 gold).In mountains the base chance is 35%, in other land terrain 15%.Each time he explores '
        'a province, the chance of finding another mine in that province is halved.When exploring an '
        'enemy province, this ability is not used.'
    ),
    78: (
        'SPY- ASSASSINATION:  The spy can encounter kings and army leaders even if he has an attacking '
        'encounter plan.Also, King characters can now encounter other characters freely, without being '
        'avoided half the time.'
    ),
    79: (
        'SPY- BLACKMAIL:  When the Spy Trails a foreign king and ends any phase in the same province, '
        'there is about a 20% chance of getting some dirt on him.If that happens, a message is delivered, '
        'with instructions to pay off your kingdom (the amount will average about 15 gold).If no payola '
        'is coughed up, he will lose 3 times that much in tax revenues when the dirt is given to the '
        "tabloids, causing great social turmoil.If the blackmail money isn't paid, the next attempt will "
        "be worth about half as much gold.Note: it's easier to find dirt on a king tending towards evil, "
        'harder for good kings; but evil kings pay less gold because their bad habits are already '
        'somewhat known; and, rich kings pay more gold.Blackmail is usable once per turn on a kingdom.'
    ),
    80: (
        'SPY- DOUBLE AGENT:  The Spy can now give the impression of being a wandering hero, and will show '
        "up as such in any foreign king's turn report, if the spy is detected at all.If a foreign king "
        'tries to hire the Spy, the hiring will appear to be successful, but the spy will continue to '
        "execute the orders you give him, and at the end of the Spy's last action, you will gain spy "
        'reports on the province he occupies and the surrounding provinces, if they belong to the hiring '
        'king.Naturally, kings may not use this ability.'
    ),
    81: (
        'SPY- BRAINWASH:  When the spy uses the Talk tactic on any hero, that character will move one '
        "step closer in alignment to the Spy's alignment."
    ),
    82: (
        'SPY- SUPER SLEUTH:  When the Spy uses the Trail or Pursue actions, success is automatic, and the '
        'Spy can also guess how far away the target is (the guess may be off by one province).'
    ),
    83: (
        'SPY- EXPANDED SPYING:  When using the Spy Province action, the Spy gains information on what '
        'features are known to the owning kingdom.With the Trail action, estimates are gained for skills, '
        'and for offices held.'
    ),
}

# Which ``SA.X2`` entry announces each Advanced Ability (matched on its text; the masteries of one skill share one).
_SA_INDEX: dict[AdvancedAbility, int] = {
    AdvancedAbility.TACTICAL_WARGAMES_MASTERY: 4,
    AdvancedAbility.TACTICAL_MASTERY_10: 0,
    AdvancedAbility.TACTICAL_MASTERY_15: 1,
    AdvancedAbility.TACTICAL_MASTERY_20: 2,
    AdvancedAbility.TACTICAL_COMBINED_ARMS: 3,
    AdvancedAbility.ADAPT_TACTICS_TO_TERRAIN: 5,
    AdvancedAbility.MARCH_THROUGH_FLOODS: 8,
    AdvancedAbility.MARCH_CAVALRY: 7,
    AdvancedAbility.MARCH_INFANTRY: 6,
    AdvancedAbility.NAVAL_LONG_DEFEND: 17,
    AdvancedAbility.NAVAL_MASTERY_10: 12,
    AdvancedAbility.NAVAL_MASTERY_GREAT_15: 13,
    AdvancedAbility.NAVAL_MASTERY_EXALTED_20: 14,
    AdvancedAbility.NAVAL_HUG_COASTLINE: 15,
    AdvancedAbility.NAVAL_COMBINED_ARMS: 16,
    AdvancedAbility.ARCHERY_FREE_ATTACK: 18,
    AdvancedAbility.SHORT_RANGE_ARCHERY: 20,
    AdvancedAbility.LONG_RANGE_ARCHERY: 19,
    AdvancedAbility.MELEE_DUELLISTS_MEDAL: 26,
    AdvancedAbility.MELEE_MASTERY: 24,
    AdvancedAbility.MELEE_CONTROL_TEMPER: 25,
    AdvancedAbility.MELEE_HIT_POINTS: 27,
    AdvancedAbility.MELEE_EVASION: 28,
    AdvancedAbility.DRUIDIC_ANIMAL_SPIES: 60,
    AdvancedAbility.DRUIDIC_WHALE_TRANSPORT: 61,
    AdvancedAbility.DRUIDIC_TRANSPORT: 64,
    AdvancedAbility.DRUIDIC_HORSE_CONTROL: 62,
    AdvancedAbility.DRUIDIC_DINOSAURS: 63,
    AdvancedAbility.DRUIDIC_TRADES: 65,
    AdvancedAbility.THIEF_MASTERY_I: 66,
    AdvancedAbility.THIEF_BANDITRY: 67,
    AdvancedAbility.THIEF_MASTERY_II: 66,
    AdvancedAbility.THIEF_PIRACY: 68,
    AdvancedAbility.THIEF_MASTERY_III: 66,
    AdvancedAbility.THIEF_TREASURY_RAIDS: 69,
    AdvancedAbility.THIEF_MASTERY_IV: 66,
    AdvancedAbility.THIEF_MASTERY_V: 66,
    AdvancedAbility.EXPLORER_MILITARY_MAPS: 72,
    AdvancedAbility.EXPLORER_FIND_WATER: 73,
    AdvancedAbility.EXPLORERS_SOCIETY_MAPS: 74,
    AdvancedAbility.EXPLORERS_LONG_RANGE_TRADE_ROUTES: 75,
    AdvancedAbility.EXPLORING_DIFFICULT_TERRAIN: 76,
    AdvancedAbility.EXPLORER_FIND_MINES: 77,
    AdvancedAbility.SPY_BLACKMAIL: 79,
    AdvancedAbility.SPY_DOUBLE_AGENT: 80,
    AdvancedAbility.SPY_SUPER_SLEUTH: 82,
    AdvancedAbility.SPY_EXPANDED_SPYING: 83,
    AdvancedAbility.SPY_BRAINWASH: 81,
    AdvancedAbility.SPY_ASSASSINATE: 78,
    AdvancedAbility.ENHANCED_HOLY_SYMBOL: 31,
    AdvancedAbility.WORDS_OF_HEALING_SPELL: 33,
    AdvancedAbility.HOLY_PLACES: 34,
    AdvancedAbility.KNOW_ALIGNMENT_TALENT: 35,
    AdvancedAbility.ENHANCED_RESURRECTION: 30,
    AdvancedAbility.GATE_ANGEL_SPELL: 32,
    AdvancedAbility.DARK_PLACES: 40,
    AdvancedAbility.ENHANCED_SKELETAL_UNITS: 36,
    AdvancedAbility.WITCHSIGHT_TALENT: 41,
    AdvancedAbility.ENHANCED_COMBAT_NE_SPELLS: 37,
    AdvancedAbility.SCAR_TERRAIN_SPELL: 38,
    AdvancedAbility.GATE_DEMON_SPELL: 39,
    AdvancedAbility.ENHANCED_EARTHQUAKE: 42,
    AdvancedAbility.ELEMENTAL_PLACES: 46,
    AdvancedAbility.ENHANCED_COMBAT_EL_SPELLS: 43,
    AdvancedAbility.MAKE_GEMS_TALENT: 47,
    AdvancedAbility.LAVA_POOL_SPELL: 45,
    AdvancedAbility.MYSTIC_WINDS_SPELL: 44,
    AdvancedAbility.AUGUR_COMBAT_SPELL: 51,
    AdvancedAbility.PSYCHIC_PLACES: 52,
    AdvancedAbility.ENHANCED_CLAIRVOYANCE: 48,
    AdvancedAbility.SENSE_DANGER_TALENT: 53,
    AdvancedAbility.LOCATE_OBJECT_SPELL: 50,
    AdvancedAbility.ENHANCED_CHARM: 49,
    AdvancedAbility.ILLUSORY_PLACES: 58,
    AdvancedAbility.DETECT_ILLUSIONS_TALENT: 59,
    AdvancedAbility.ENHANCED_ILLUSORY_TERRAIN: 54,
    AdvancedAbility.ENHANCED_INVISIBILITY: 55,
    AdvancedAbility.ILLUSORY_FOG_SPELL: 56,
    AdvancedAbility.ILLUSORY_HERO_SPELL: 57,
}


def advanced_ability_announcement(ability: AdvancedAbility) -> str:
    """"THIEF- BANDITRY:  The Thief attracts a following ..." -- the heading and description of an Advanced Ability
    (the two spaces after the heading are a no-break space and a space)."""

    index = _SA_INDEX.get(ability)
    if index is not None:
        text = _SA_ENTRIES[index]
    else:
        text = f"{ADVANCED_ABILITY_NAME[ability].upper()}:  {ADVANCED_ABILITY_DESCRIPTION[ability]}"
    # The real reports keep two spaces after the heading ("THIEF MASTERY:  The Thief ..."); the layout collapses runs
    # of spaces, so the first of the two is a no-break space, which ``report/layout.py`` writes back as a space.
    heading, colon, body = text.partition(":")
    return f"{heading}:\u00a0 {body.lstrip()}" if colon else text


def level_five_note(ability: Ability, ability_name: str) -> str:
    """What changes at level 5 of ``ability`` ("At levels 5 and up, the usual 15% per level increase in stealing
    ability is discontinued.  Instead,"), empty when there is nothing to say (Druidism)."""

    return LEVEL_FIVE_NOTE.get(ability, "").replace("^", ability_name)
