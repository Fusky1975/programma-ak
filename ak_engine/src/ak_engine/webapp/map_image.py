"""The "MA" file: a colour JPEG hex map of the provinces one Kingdom knows, to write its orders with (user, 2026-12-31).

A graphical copy of the report's ASCII map (``report/ascii_map.py``) that also places the Kingdom's own heroes, armies and
known special places. It shows nothing the Kingdom can't already read in its own report: the same known provinces and the
same words per province, its own people, the friendly armies listed in its ARMIES section and the places of its ADVENTURE
section. A neighbouring province it doesn't know is only an outline with its number.

``build_map()`` gathers the contents (no drawing, so it can be tested); ``render_map_jpeg()`` draws them with Pillow. The
grid is the one of ``webapp/hex_map.py``: pointy-top hexagons, even ``y`` rows shifted right by half a hexagon.
"""

from __future__ import annotations

import io
import math
from collections import Counter
from dataclasses import dataclass, field

from ak_engine.models.army_type import ARMY_TYPE_DESIGNATION
from ak_engine.models.feature import FEATURE_TYPE_NAMES
from ak_engine.models.game_state import GameState
from ak_engine.models.map import HexCoord, Terrain, province_code
from ak_engine.report.ascii_map import _middle_fields, _recruit_abbreviation, people_seen_by, terrain_seen_by
from ak_engine.report.turn_report import _friendly_armies_in_own_provinces
from ak_engine.turn.exploration import feature_hidden_from
from ak_engine.turn.movement import MapBounds, neighbors
from ak_engine.webapp.hex_map import TERRAIN_LABEL, kingdom_color

# Chosen by the user (2026-12-31); the sea light blue.
TERRAIN_COLOUR: dict[Terrain, str] = {
    Terrain.SEA: "#aedcf7",
    Terrain.PLAINS: "#dcec9b",
    Terrain.FOREST: "#8cc872",
    Terrain.JUNGLE: "#4fb596",
    Terrain.MTNS: "#c6b5a5",
    Terrain.DESERT: "#ffdc8c",
    Terrain.NO_TERRAIN: "#dddddd",
}

HEX_RADIUS = 160  # centre to vertex, px
_HEX_WIDTH = math.sqrt(3) * HEX_RADIUS
_ROW_STEP = 1.5 * HEX_RADIUS
_MARGIN = 40
_MIN_WIDTH = 1500
_INK = "#161616"
_FAINT = "#7d7d7d"
_PAGE = "#fdfcf8"
_PLACE = "#5b2a86"


@dataclass(slots=True)
class MapProvince:
    coord: HexCoord
    code: str
    name: str
    terrain: Terrain
    owner_kingdom_id: int | None
    is_home: bool
    ruler: str
    race: str
    recruits: str
    status: str  # "Tax: 5" for one's own, "Poor"/"Prosperous"/"Rich" for anybody else's
    explored: int
    heroes: list[tuple[str, bool]] = field(default_factory=list)  # ("Name (id)", is the King)
    armies: list[tuple[str, list[str]]] = field(default_factory=list)  # (commander, ["3 Legion", ...])
    units: str = ""  # every army standing there, "2 Le, 2 El" (the codes of the recruit line)
    places: list[tuple[int, str]] = field(default_factory=list)  # (feature number, kind)


@dataclass(slots=True)
class KingdomMap:
    title: str
    kingdom_id: int
    provinces: list[MapProvince]
    unknown: list[HexCoord]  # in-bounds neighbours of a known province that this Kingdom doesn't know
    kings: list[tuple[int, str]]  # (kingdom id, King) for the owners shown on the map
    board_width: int
    troops: list[tuple[str, str]] = field(default_factory=list)  # ("Le", "Legion") for every code written on the map


def build_map(state: GameState, kingdom_id: int, *, title: str = "") -> KingdomMap:
    known = {
        coord: province
        for coord, province in state.provinces.items()
        if province.known_to_kingdom(kingdom_id) or province.owner_kingdom_id == kingdom_id
    }
    kingdom = state.kingdoms.get(kingdom_id)
    home = kingdom.home_province if kingdom is not None else None

    cells: dict[HexCoord, MapProvince] = {}
    troops: dict[str, str] = {}
    for coord, province in known.items():
        # The same words, in the same cases, as the report's own map cell.
        fields = _middle_fields(state, province, viewing_kingdom_id=kingdom_id)
        ruler, race, status = fields[0], fields[1], fields[-1]
        cells[coord] = MapProvince(
            coord=coord,
            code=f"{province_code(coord):04d}",
            name=province.name or "",
            terrain=terrain_seen_by(state, province, kingdom_id),
            owner_kingdom_id=province.owner_kingdom_id,
            is_home=coord == home and province.owner_kingdom_id == kingdom_id,
            ruler=ruler,
            race=race,
            recruits=fields[2] if len(fields) == 4 else "",
            status=status,
            explored=province.explored_percent_for(kingdom_id),
        )
        for army_type in people_seen_by(state, province, kingdom_id)[1]:
            troops[_recruit_abbreviation(army_type)] = ARMY_TYPE_DESIGNATION[army_type]

    own = [
        leader
        for leader in state.leaders.values()
        if leader.kingdom_id == kingdom_id and leader is not state.valhalla_departed
    ]
    for leader in sorted(own, key=lambda one: (not one.is_king, one.leader_id)):
        if leader.location in cells:
            cells[leader.location].heroes.append((f"{leader.name} ({leader.leader_id})", leader.is_king))

    armies = [army for army in state.armies.values() if army.kingdom_id == kingdom_id]
    armies += _friendly_armies_in_own_provinces(state, kingdom_id)
    by_place: dict[HexCoord, dict[tuple[int, int, str], Counter]] = {}
    totals: dict[HexCoord, Counter] = {}
    for army in armies:
        if army.location not in cells:
            continue
        if army.kingdom_id != kingdom_id:
            other = state.kingdoms.get(army.kingdom_id)
            key = (2, army.kingdom_id, f"{other.name if other else army.kingdom_id}'s men")
        elif army.commanded_by is None:
            key = (1, 0, "Garrison")
        else:
            leader = state.leaders.get(army.commanded_by)
            key = (0, army.commanded_by, leader.name if leader is not None else f"Leader {army.commanded_by}")
        by_place.setdefault(army.location, {}).setdefault(key, Counter())[ARMY_TYPE_DESIGNATION[army.army_type]] += 1
        totals.setdefault(army.location, Counter())[_recruit_abbreviation(army.army_type)] += 1
        troops[_recruit_abbreviation(army.army_type)] = ARMY_TYPE_DESIGNATION[army.army_type]
    for coord, groups in by_place.items():
        cell = cells[coord]
        cell.armies = [(key[2], [f"{number} {kind}" for kind, number in sorted(groups[key].items())]) for key in sorted(groups)]
        cell.units = ", ".join(f"{number} {code}" for code, number in sorted(totals[coord].items()))

    for feature in sorted(state.features.values(), key=lambda one: one.feature_id):
        # As the report's ADVENTURE section: found by this Kingdom and not under another's Hide Feature.
        if feature.coord not in cells or feature.discovery_level(kingdom_id) <= 0:
            continue
        if not feature_hidden_from(state, feature, kingdom_id):
            cells[feature.coord].places.append((feature.feature_id, FEATURE_TYPE_NAMES[feature.kind]))

    bounds = MapBounds(state.board_width, state.board_height)
    unknown = sorted(
        {
            beside
            for coord in cells
            for beside in neighbors(coord, bounds)
            if beside not in cells and beside in state.provinces
        },
        key=lambda c: (c.y, c.x),
    )

    owners = sorted({cell.owner_kingdom_id for cell in cells.values() if cell.owner_kingdom_id is not None})
    kings = []
    for owner in owners:
        king = next((one for one in state.leaders.values() if one.kingdom_id == owner and one.is_king), None)
        name = king.name if king is not None else (state.kingdoms[owner].name if owner in state.kingdoms else "?")
        kings.append((owner, name))

    return KingdomMap(
        title=title,
        kingdom_id=kingdom_id,
        provinces=sorted(cells.values(), key=lambda cell: (cell.coord.y, cell.coord.x)),
        unknown=unknown,
        kings=kings,
        board_width=state.board_width,
        troops=sorted(troops.items()),
    )


def first_column(columns: set[int], board_width: int) -> int:
    """The world wraps east to west: the map starts just after the widest run of columns holding nothing."""

    ordered = sorted(columns)
    if not ordered:
        return 0
    gaps = [((column - ordered[index - 1]) % board_width, column) for index, column in enumerate(ordered)]
    return max(gaps, key=lambda gap: (gap[0], -gap[1]))[1]


# --- drawing ----------------------------------------------------------------------------------------------------------

_FONT_FILES = {
    False: ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"),
    True: ("arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"),
}


class _Fonts:
    def __init__(self) -> None:
        self._cache: dict[tuple[int, bool], object] = {}

    def get(self, size: int, bold: bool = False):
        from PIL import ImageFont

        if (size, bold) not in self._cache:
            for name in _FONT_FILES[bold]:
                try:
                    self._cache[size, bold] = ImageFont.truetype(name, size)
                    break
                except OSError:
                    continue
            else:
                self._cache[size, bold] = ImageFont.load_default(size)
        return self._cache[size, bold]


def _fit(draw, fonts: _Fonts, text: str, width: float, size: int, bold: bool = False, smallest: int = 13):
    """``(text, font)`` no wider than ``width``: the type shrinks first, then the text is cut."""

    while size > smallest and draw.textlength(text, font=fonts.get(size, bold)) > width:
        size -= 1
    font = fonts.get(size, bold)
    if draw.textlength(text, font=font) <= width:
        return text, font
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…", font


def _hexagon(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (cx + radius * math.cos(math.radians(60 * corner - 90)), cy + radius * math.sin(math.radians(60 * corner - 90)))
        for corner in range(6)
    ]


def _width_at(dy: float) -> float:
    """The room for a line of text ``dy`` pixels below the hexagon's centre, keeping clear of its border."""

    edge = abs(dy) + 9  # half a line
    full = _HEX_WIDTH if edge <= HEX_RADIUS / 2 else _HEX_WIDTH * max(HEX_RADIUS - edge, 0) / (HEX_RADIUS / 2)
    return max(full - 30, 40)


def _star(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (
            cx + (radius if point % 2 == 0 else radius * 0.45) * math.cos(math.radians(36 * point - 90)),
            cy + (radius if point % 2 == 0 else radius * 0.45) * math.sin(math.radians(36 * point - 90)),
        )
        for point in range(10)
    ]


def _cell_lines(cell: MapProvince, own_colour: str) -> list[tuple[float, str, int, bool, str, bool]]:
    """``(distance below the centre, text, size, bold, colour, on a white label)`` for one province."""

    lines = [
        (-112, cell.code, 34, True, _INK, False),
        (-77, cell.name, 25, True, _INK, False),
        (-47, cell.ruler, 21, False, _INK, False),
        (-21, f"{cell.race} · {cell.recruits}" if cell.recruits else cell.race, 21, False, _INK, False),
        (5, f"{cell.status} · {cell.explored}% Expl.", 21, cell.status.startswith("Tax"), _INK, False),
    ]
    heroes = cell.heroes
    if len(heroes) > 3:  # the panel under the map lists them all
        heroes = heroes[:2] + [(f"+ {len(cell.heroes) - 2} more heroes", False)]
    dy = 33
    for name, is_king in heroes:
        lines.append((dy, name, 21, is_king, own_colour, True))
        dy += 24
    if cell.units:
        lines.append((dy, cell.units, 20, True, _INK, False))
        dy += 23
    if cell.places:
        # Low in the hexagon there is little room: a few numbers, the rest counted (the panel lists them all).
        shown = 2 if dy > 80 else 4
        numbers = [f"#{number}" for number, _kind in cell.places]
        rest = f" +{len(numbers) - shown}" if len(numbers) > shown else ""
        lines.append((dy, f"F {' '.join(numbers[:shown])}{rest}", 20, True, _PLACE, False))
    return lines


def _panel_entries(data: KingdomMap) -> list[tuple[str, list[str]]]:
    """Under the map, in full: who and what stands where."""

    entries = []
    for cell in sorted(data.provinces, key=lambda one: one.code):
        rows = []
        if cell.heroes:
            rows.append("Heroes: " + ", ".join(name for name, _king in cell.heroes))
        for commander, units in cell.armies:
            rows.append(f"{commander}: {', '.join(units)}")
        if cell.places:
            rows.append("Places: " + ", ".join(f"#{number} {kind}" for number, kind in cell.places))
        if rows:
            entries.append((f"{cell.code}  {cell.name}", rows))
    return entries


def _wrap(draw, text: str, font, width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        attempt = f"{current} {word}".strip()
        if current and draw.textlength(attempt, font=font) > width:
            lines.append(current)
            current = "    " + word
        else:
            current = attempt if not current.startswith("    ") else f"{current} {word}"
    if current:
        lines.append(current)
    return lines


def hex_centre(coord: HexCoord, start: int, top: int, board_width: int) -> tuple[float, float]:
    """Where the hexagon of ``coord`` is drawn, from the grid's own top left corner."""

    column = (coord.x - start) % board_width
    shift = _HEX_WIDTH / 2 if coord.y % 2 == 0 else 0.0
    return column * _HEX_WIDTH + shift + _HEX_WIDTH / 2, (coord.y - top) * _ROW_STEP + HEX_RADIUS


def outer_sides(owners: dict[HexCoord, int | None], centres: dict[HexCoord, tuple[float, float]]) -> dict[HexCoord, list[bool]]:
    """For every owned province, which of its six sides (from the upper right one, clockwise) bound its realm: a side
    shared with a province of the same Kingdom carries no border (user, 2027-01-01). Neighbours are the hexagons drawn
    touching, so the map's own left and right ends stay closed."""

    at = {(round(x), round(y)): coord for coord, (x, y) in centres.items()}
    sides = {}
    for coord, owner in owners.items():
        if owner is None:
            continue
        x, y = centres[coord]
        beside = (
            at.get((round(x + _HEX_WIDTH * math.cos(angle)), round(y + _HEX_WIDTH * math.sin(angle))))
            for angle in (math.radians(60 * side - 60) for side in range(6))
        )
        sides[coord] = [other is None or owners.get(other) != owner for other in beside]
    return sides


def _border_segments(cx: float, cy: float, outer: list[bool], inset: float = 6.0) -> list[list[tuple[float, float]]]:
    """The outer sides of a hexagon as lines drawn ``inset`` pixels inside it. Where a side runs on into a neighbour of
    the same realm the line reaches the side they share, so that the realm's contour has no gaps."""

    apothem = _HEX_WIDTH / 2
    normals = [(math.cos(math.radians(60 * side - 60)), math.sin(math.radians(60 * side - 60))) for side in range(6)]

    def corner(before: int, after: int) -> tuple[float, float]:
        (a, b), (c, d) = normals[before], normals[after]
        first = apothem - (inset if outer[before] else 0.0)
        second = apothem - (inset if outer[after] else 0.0)
        determinant = a * d - b * c
        return cx + (first * d - b * second) / determinant, cy + (a * second - first * c) / determinant

    return [[corner((side - 1) % 6, side), corner(side, (side + 1) % 6)] for side in range(6) if outer[side]]


def kingdom_map_jpeg(state: GameState, kingdom_id: int, game_name: str, turn_number: int) -> bytes:
    """The MA file of ``kingdom_id`` for ``state``, which must be as turn ``turn_number`` left it."""

    kingdom = state.kingdoms[kingdom_id]
    title = f"{kingdom.name} (Kingdom {kingdom_id}) — {game_name}, end of turn {turn_number}"
    return render_map_jpeg(build_map(state, kingdom_id, title=title))


def _king_label(data: KingdomMap, owner: int, king: str) -> str:
    return f"{king} (K{owner})" + (" — you" if owner == data.kingdom_id else "")


def _king_entry_width(draw, fonts: _Fonts, data: KingdomMap, owner: int, king: str) -> float:
    return 44 + draw.textlength(_king_label(data, owner, king), font=fonts.get(20, owner == data.kingdom_id)) + 34


def render_map_jpeg(data: KingdomMap) -> bytes:
    from PIL import Image, ImageDraw

    fonts = _Fonts()
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    coords = [cell.coord for cell in data.provinces] + data.unknown
    start = first_column({coord.x for coord in coords}, data.board_width)
    top = min((coord.y for coord in coords), default=0)

    centres = {coord: hex_centre(coord, start, top, data.board_width) for coord in coords}
    grid_width = max((x + _HEX_WIDTH / 2 for x, _y in centres.values()), default=0)
    grid_height = max((y + HEX_RADIUS for _x, y in centres.values()), default=0)
    width = int(max(grid_width + 2 * _MARGIN, _MIN_WIDTH))
    left = (width - grid_width) / 2
    header = 120
    key_lines = _wrap(
        probe, "Troops:  " + "  ·  ".join(f"{code} = {name}" for code, name in data.troops), fonts.get(20), width - 2 * _MARGIN
    ) if data.troops else []

    owner_rows, x = 1, _MARGIN
    for owner, king in data.kings:
        needed = _king_entry_width(probe, fonts, data, owner, king)
        if x + needed > width - _MARGIN and x > _MARGIN:
            owner_rows, x = owner_rows + 1, _MARGIN
        x += needed
    legend = 80 + 36 * owner_rows + 28 * len(key_lines)

    # The panel is laid out first, to know how tall the picture must be.
    entries = _panel_entries(data)
    column_count = max(1, min(4, (width - 2 * _MARGIN) // 620))
    column_width = (width - 2 * _MARGIN) / column_count
    body = fonts.get(19)
    blocks = [
        (heading, [line for row in rows for line in _wrap(probe, row, body, column_width - 40)])
        for heading, rows in entries
    ]
    heights = [30 + 25 * len(lines) + 14 for _heading, lines in blocks]
    target = sum(heights) / column_count
    columns: list[list[int]] = [[]]
    used = 0.0
    for index, block_height in enumerate(heights):
        if used + block_height / 2 > target and len(columns) < column_count and columns[-1]:
            columns.append([])
            used = 0.0
        columns[-1].append(index)
        used += block_height
    panel = 70 + max((sum(heights[i] for i in column) for column in columns), default=0) if blocks else 0

    height = int(header + grid_height + legend + panel + _MARGIN)
    image = Image.new("RGB", (width, height), _PAGE)
    draw = ImageDraw.Draw(image)

    draw.text((_MARGIN, 30), data.title, font=fonts.get(40, True), fill=_INK)
    draw.text(
        (_MARGIN, 82),
        "Province number = the one to write in the orders.  F # = special place (Search).  Dashed = not yet known.",
        font=fonts.get(20),
        fill=_FAINT,
    )

    def place(coord: HexCoord) -> tuple[float, float]:
        x, y = centres[coord]
        return x + left, y + header

    for coord in data.unknown:
        cx, cy = place(coord)
        corners = _hexagon(cx, cy, HEX_RADIUS - 6)
        for first, second in zip(corners, corners[1:] + corners[:1]):
            for dash in range(0, 10, 2):
                a, b = dash / 10, (dash + 1) / 10
                draw.line(
                    [
                        (first[0] + (second[0] - first[0]) * a, first[1] + (second[1] - first[1]) * a),
                        (first[0] + (second[0] - first[0]) * b, first[1] + (second[1] - first[1]) * b),
                    ],
                    fill="#b5b5b5",
                    width=3,
                )
        draw.text((cx, cy), f"{province_code(coord):04d}", font=fonts.get(28, True), fill="#a5a5a5", anchor="mm")

    own_colour = kingdom_color(data.kingdom_id)
    sides = outer_sides({cell.coord: cell.owner_kingdom_id for cell in data.provinces}, centres)
    for cell in data.provinces:
        draw.polygon(_hexagon(*place(cell.coord), HEX_RADIUS), fill=TERRAIN_COLOUR[cell.terrain], outline="#ffffff", width=3)
    for cell in data.provinces:
        cx, cy = place(cell.coord)
        if cell.owner_kingdom_id is None:
            outline = _hexagon(cx, cy, HEX_RADIUS - 6)
            draw.line(outline + outline[:2], fill="#8f8f8f", width=2, joint="curve")
        else:  # only the contour of each realm
            colour = kingdom_color(cell.owner_kingdom_id)
            thickness = 11 if cell.owner_kingdom_id == data.kingdom_id else 7
            for start_point, end_point in _border_segments(cx, cy, sides[cell.coord]):
                draw.line([start_point, end_point], fill=colour, width=thickness)
                for x, y in (start_point, end_point):  # round joints
                    half = thickness / 2 - 0.5
                    draw.ellipse([x - half, y - half, x + half, y + half], fill=colour)
        if cell.is_home:  # a gold star beside the number
            draw.polygon(_star(cx - 62, cy - 112, 16), fill="#ffc400", outline=_INK)
        for dy, text, size, bold, colour, label in _cell_lines(cell, own_colour):
            if text:
                fitted, font = _fit(draw, fonts, text, _width_at(dy), size, bold)
                if label:
                    half = draw.textlength(fitted, font=font) / 2 + 7
                    draw.rounded_rectangle([cx - half, cy + dy - 11, cx + half, cy + dy + 11], radius=8, fill="#ffffff")
                draw.text((cx, cy + dy), fitted, font=font, fill=colour, anchor="mm")

    # Legend: terrains, then whose border is whose.
    y = header + grid_height + 24
    x = _MARGIN
    for terrain, colour in TERRAIN_COLOUR.items():
        if terrain is Terrain.NO_TERRAIN:
            continue
        draw.polygon(_hexagon(x + 18, y + 16, 19), fill=colour, outline="#777777")
        label = TERRAIN_LABEL[terrain]
        draw.text((x + 44, y + 16), label, font=fonts.get(20), fill=_INK, anchor="lm")
        x += 44 + draw.textlength(label, font=fonts.get(20)) + 34
    y += 48
    x = _MARGIN
    for owner, king in data.kings:
        label = _king_label(data, owner, king)
        needed = _king_entry_width(draw, fonts, data, owner, king)
        if x + needed > width - _MARGIN and x > _MARGIN:
            x, y = _MARGIN, y + 36
        shape = _hexagon(x + 18, y + 14, 16)
        draw.line(shape + shape[:2], fill=kingdom_color(owner), width=6, joint="curve")
        draw.text((x + 44, y + 14), label, font=fonts.get(20, owner == data.kingdom_id), fill=_INK, anchor="lm")
        x += needed
    for number, line in enumerate(key_lines):
        draw.text((_MARGIN, y + 38 + 28 * number), line, font=fonts.get(20), fill=_INK)

    if blocks:
        y = header + grid_height + legend
        draw.line([(_MARGIN, y), (width - _MARGIN, y)], fill="#999999", width=2)
        draw.text((_MARGIN, y + 16), "Your heroes, armies and places", font=fonts.get(28, True), fill=_INK)
        for number, column in enumerate(columns):
            x = _MARGIN + number * column_width
            line_y = y + 66
            for index in column:
                heading, lines = blocks[index]
                draw.text((x, line_y), heading, font=fonts.get(21, True), fill=own_colour)
                line_y += 30
                for line in lines:
                    draw.text((x + 14, line_y), line, font=body, fill=_INK)
                    line_y += 25
                line_y += 14

    output = io.BytesIO()
    image.save(output, "JPEG", quality=90, optimize=True)
    return output.getvalue()
