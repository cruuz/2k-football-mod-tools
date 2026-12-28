"""The arrowhead star's geometry and club colours as assembler data (design: 2026-12-22, "CHEVRON STACK").

One design unit is STAR_SCALE cm. A point is (across the arm, outward along it) from the star's centre."""
from __future__ import annotations

import json
import math
from pathlib import Path
import struct

# The tips (242 units, 248 with the edge) keep the reach of the earlier star's edge, 95.8 cm.
STAR_SCALE = 95.8 / 248.2
ARMS = 5
EDGE = 4                                   # units of near-black edge around each arrowhead
PAIRS = {'dark': 0x40, 'middle': 0x48, 'white': 0x50, 'team': 0x58, 'glow': 0x60}   # runtime.S frame offsets
GLOW_RIM = 250
# Art code order of the game's 32 clubs (code 37 is Houston, the last row), then the fallback green.
CLUBS = ('ARI', 'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'DAL', 'DEN', 'DET', 'GB', 'IND', 'JAX', 'KC', 'MIA', 'MIN',
         'NE', 'NO', 'NYG', 'NYJ', 'LV', 'PHI', 'PIT', 'LA', 'LAC', 'SF', 'SEA', 'TB', 'TEN', 'WAS', 'CLE', 'HOU')
FALLBACK = {'light': '#7dffdf', 'mid': '#00e0a4', 'dark': '#00a37a', 'far': ['light', 0]}
COLOURS = Path(__file__).with_name('team_colors.json')


def arrowhead(reach, width, height, thick):
    """The design's chev(): tip, wing, tail, notch of the right half."""
    return [(0, reach), (width, reach-height), (width-thick*.5, reach-height-thick), (0, reach-thick*1.25)]


def _outline(half):
    tip, wing, tail, notch = half
    return [tip, wing, tail, notch, (-tail[0], tail[1]), (-wing[0], wing[1])]


def _edged(half, grow):
    """The mitred outline ``grow`` units outside the arrowhead."""
    points = _outline(half)

    def line(p, q):                        # clockwise outline: the outward normal of p -> q
        dx, dy = q[0]-p[0], q[1]-p[1]
        size = math.hypot(dx, dy)
        nx, ny = -dy/size, dx/size
        return nx, ny, nx*p[0]+ny*p[1]+grow
    out = []
    for i in range(4):
        (a, b, c), (d, e, f) = line(points[i-1], points[i]), line(points[i], points[(i+1) % 6])
        det = a*e-d*b
        out.append(((c*e-f*b)/det, (a*f-d*c)/det))
    return out


def _wedge(radius):
    """One fifth of the centre pentagon (a corner between every two arms), as a quad."""
    x, y = radius*math.sin(math.pi/5), radius*math.cos(math.pi/5)
    return [(0, 0), (-x, y), (0, y), (x, y)]


def _shape(white, team, white_edge, team_edge, edge, core, rim, glow):
    """The points of each group in drawing order; an arrowhead is its right half, which the runtime also mirrors."""
    return (glow, _wedge(rim), _edged(arrowhead(*white_edge), edge) + _edged(arrowhead(*team_edge), edge),
            _wedge(core), arrowhead(*white), arrowhead(*team))


# The picked design, and what it turns into where the star is small on the screen (the review, 2026-12-22): thicker
# white points that touch the middle, the team arrowheads and the pentagon grown into one solid star, no glow around it.
# The runtime blends point by point from one to the other, so there is no jump.
NEAR = _shape((242, 62, 74, 40), (158, 44, 48, 28), (242, 62, 74, 44), (158, 44, 48, 30), EDGE, 39, 49,
              [(0, 0), (-127, 175), (0, GLOW_RIM), (127, 175)])
FAR = _shape((244, 72, 116, 70), (134, 56, 58, 107), (244, 72, 116, 70), (134, 56, 58, 107), 11, 60, 60,
             [(0, 0), (-60, 80), (0, 110), (60, 80)])


def _own_fifth(points):
    """Points of one arm's right half held just inside its fifth of the circle. The far shape's arms touch, and an edge
    reaching over the neighbour drawn before it would leave dark specks in the solid middle."""
    return [(min(x, y*math.tan(math.radians(35))), y) for x, y in ((x, min(255, max(0, y))) for x, y in points)]


FAR = (*FAR[:2], _own_fifth(FAR[2]), *FAR[3:])


def groups():
    """[(pass, colour pair, gradient centre, gradient rate, mirrored, [(near point, far point)])] of one arm, in order."""
    rows = (('glow', 'glow', 0, 0, False), ('solid', 'dark', 0, 0, False), ('solid', 'dark', 0, 0, True),
            ('solid', 'middle', 0, 0, False), ('solid', 'white', 177, 126, True), ('solid', 'team', 114, 186, True))
    whole = lambda points: [(round(x), max(0, round(y))) for x, y in points]  # noqa: E731
    out = [(*row, list(zip(whole(near), whole(far)))) for row, near, far in zip(rows, NEAR, FAR)]
    for x, y in (point for row in out for pair in row[5] for point in pair):
        if not (-128 <= x <= 127 and 0 <= y <= 255):
            raise ValueError(f'({x}, {y}) does not fit the runtime data')
    return out


def _rows():
    table = json.loads(COLOURS.read_text(encoding='utf-8'))
    if set(table) != set(CLUBS):
        raise ValueError('team_colors.json does not hold exactly the 32 clubs')
    return [*(table[club] for club in CLUBS), FALLBACK]


def club_colours():
    """33 rows of (light, middle, dark) as (red, green, blue): the clubs in CLUBS order, then the fallback.

    The far star's middle is ``far``: that many eighths of the way from the club's middle shade to its light or dark one.
    The dark shade carries it in its last bits (blue: eighths, green: 1 for the dark side), too little to see."""
    rows = []
    for row in _rows():
        light, middle, (r, g, b) = (tuple(int(row[shade][i:i+2], 16) for i in (1, 3, 5)) for shade in ('light', 'mid', 'dark'))
        side, eighths = row['far']
        g = g & ~1 | ('light', 'dark').index(side)
        rows.append((light, middle, (r, g, b & ~7 | eighths)))
    return rows


def far_colours():
    """The far star's middle for the same rows, as the runtime works it out."""
    out = []
    for light, middle, dark in club_colours():
        end, part = dark if dark[1] & 1 else light, (dark[2] & 7) * 32
        out.append(tuple(m + ((e-m)*part >> 8) for m, e in zip(middle, end)))
    return out


def scale_bits() -> int:
    """cm per 1/256 design unit, the runtime's fixed point."""
    return struct.unpack('<I', struct.pack('<f', STAR_SCALE/256))[0]


def includes() -> dict[str, str]:
    """The files runtime.S includes."""
    def data(which):
        lines = []
        for p, pair, centre, rate, mirrored, points in groups():
            if p == which:
                lines.append(f'.byte {PAIRS[pair]:#x}, {centre}, {rate}, {len(points) | mirrored << 7}')
                lines.append('.byte ' + ', '.join(f'{x}, {y}' for near_far in points for x, y in near_far))
        return '\n'.join([*lines, '.long 0', ''])
    colours = '\n'.join('.byte ' + ', '.join(str(c) for shade in row for c in reversed(shade)) for row in club_colours())
    return {'star_solid.inc': data('solid'), 'star_glow.inc': data('glow'), 'star_colours.inc': colours + '\n'}
