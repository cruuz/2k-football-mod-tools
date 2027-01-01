"""SportsCenter's weekly show in the look of today's broadcast (beta 82, 12/24).

Every card is a full screen graphic: a slate studio wall in slanted planes, the title across the top, the show's wordmark at the
right, the dark ESPN line along the bottom.  The cards are new scenes in the bytes of the old ones (``nfl2k5_espn_cards.whole_scene``:
wrapper and length stay), filled by the game's own texts, club logos, club colours and portraits.

Measures are pixels of a true 16:9 picture of 1706 x 960; ``At`` turns them into scene units.  On a 4:3 disc the same card is
laid out between the edges of the narrower picture.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_espn_cards as cards, nfl2k5_sportscenter_studio as studio

UNIT = 960 / 448.0                                           # pixels of the 1706 x 960 picture in one scene unit
RED, BAR, INK = (204, 0, 0), (18, 20, 23), (14, 14, 16)
WHITE, NORMAL, QUIET, DIM = (252, 252, 252), (212, 215, 220), (166, 170, 177), (128, 131, 137)      # now; as usual; beside it; over
# What the picture on the television makes of a dark tone (seen in the running game, 12/24): tone -> tone to draw for it
TONES = ((0, 18), (11, 29), (24, 41), (36, 52), (109, 116), (202, 206), (252, 252), (255, 255))
BAND, FOOT, FOOT_END = 96.0, 896.0, 958.0                    # the title band, the ESPN line

# The wordmark, letters 100 high around their middle, from the show's published logo; "/" ends a strip
WORD = tuple(tuple(tuple(map(float, point.split(","))) for point in strip.split()) for strip in """
-643.5,-32 -650.4,-34.5 -648.9,-47.4 -700.6,-35.3 -711.5,-47.3 -710.5,-34.4 -723.1,-43.9 -716.4,-32 -731.3,-36.4 -719.2,-28.1
-734.4,-23.2 -720,-15.2 -734.4,-15.2 / -626.8,19.7 -628.4,35 -641.9,29.2 -634.4,43.1 -645.6,34.1 -646.7,48.2 -655.6,36.6 -667.3,50
-704.1,36.7 -711.4,48.9 -713.8,34.6 -718.8,30 / -710.1,9 -716.7,11.4 -722.8,-1.4 -719.6,15.7 -734.5,22.6 -720.2,21.8 -718.8,30 /
-648.5,-6.4 -642.6,-8.5 -644.4,6.5 -639.7,-12.6 -627.7,-36.4 -638.8,-19.2 -639.9,-27.1 / -633.1,2.1 -644.4,6.5 -626.6,-5.4
-627.7,-36.4 -624.4,-22.3 / -724,44.9 -731.8,36.5 -711.4,48.9 -734.5,22.6 -718.8,30 / -639.9,-27.1 -643.5,-32 -627.7,-36.4
-648.9,-47.4 -636.5,-44.2 / -648.5,-6.4 -644.4,6.5 -706.6,-5 -710.1,9 -722.8,-1.4 / -641.9,29.2 -641.2,19.7 -626.8,19.7 /
-734.5,22.6 -731.7,7.1 -722.8,-1.4 / -589.6,-47 -589.6,-10.3 -604.8,-47 -589.8,2.7 -604.8,49 -589.8,36.2 -526.6,49 -522.3,35.5
-517.4,33.4 / -506,44 -514.8,48 -500.6,35.9 -526.6,49 -499.3,8.4 -514.7,29.5 -513.9,14.7 / -513.9,14.7 -514.8,9.3 -499.3,8.4
-517.4,5.6 -529.1,-10.3 -522,3.4 -589.8,2.7 / -503,-1.8 -499.3,8.4 -512.1,-8.1 -529.1,-10.3 / -499.3,8.4 -498.7,22.3 -500.6,35.9 /
-589.8,2.7 -589.6,-10.3 -529.1,-10.3 / -517.4,33.4 -514.7,29.5 -526.6,49 / -366.1,-29.4 -364.2,-12.9 -379.4,-17.5 -364.2,12.7
-379.4,17.6 -366.1,29.2 -380.6,26 -372.3,40.5 -384.3,31.8 -383,46.9 -390.8,35.1 -398.8,49 -400.1,36.2 -451.3,36.2 / -379.4,-17.5
-380.6,-25.9 -366.1,-29.4 -384.3,-31.7 -383,-47.1 -390.8,-35.1 -398.8,-49.2 -400.1,-36.1 -451.3,-36.1 / -479.1,-40.7 -468.4,-47.1
-485.2,-29.4 -452.5,-49.2 -487.2,-12.9 -467,-31.7 -470.7,-25.9 / -471.9,17.6 -470.7,26 -485.2,29.2 -467,31.8 -452.5,49 -460.6,35.1
-451.3,36.2 / -471.9,-17.5 -471.9,17.6 -487.2,-12.9 -485.2,29.2 -487.2,12.7 / -398.8,-49.2 -451.3,-36.1 -452.5,-49.2 -460.6,-35.1
-467,-31.7 / -479.1,40.5 -485.2,29.2 -468.4,46.9 -452.5,49 / -383,-47.1 -372.3,-40.7 -366.1,-29.4 / -451.3,36.2 -398.8,49 -452.5,49
/ -470.7,-25.9 -471.9,-17.5 -487.2,-12.9 / -235.2,21.3 -236.4,33.4 -251,29.5 -241.1,42 -254.1,33.4 -251,47.2 -260.8,35.5 -267.7,49
-328.2,36.1 -343.6,49 -328.5,-10 -343.6,-47 -328.5,-47 / -250.7,-46.9 -236.3,-46.9 -251.7,-17.3 -237,-15.7 -254.9,-12.7 -259.4,3.7
-260.3,-10.6 -328.2,2.9 -328.5,-10 -328.2,36.1 / -239.1,-10.8 -242.8,-7 -237,-15.7 -248,-4.4 -259.4,3.7 -253.7,6.2 / -243.2,-2.5
-239.1,0.8 -248,-4.4 -250.9,10.1 -253.7,6.2 / -239.1,0.8 -236.2,6 -250.9,10.1 -235.2,21.3 -251,29.5 / -225.9,36.2 -178.8,36.2
-225.9,49 -163.6,36.2 -116.4,49 -116.4,36.2 / -178.8,36.2 -178.8,-46.8 -163.6,36.2 -163.6,-46.8 / -15.7,-32 -22.6,-34.5 -21.1,-47.4
-72.8,-35.3 -83.7,-47.3 -82.7,-34.4 -95.3,-43.9 -88.6,-32 -103.5,-36.4 -91.5,-28.1 -106.6,-23.2 -92.2,-15.2 -106.6,-15.2 / 1,19.7
-0.6,35 -14.1,29.2 -6.6,43.1 -17.8,34.1 -18.9,48.2 -27.8,36.6 -39.5,50 -76.3,36.7 -83.6,48.9 -86,34.6 -91,30 / -82.3,9 -88.9,11.4
-95,-1.4 -91.8,15.7 -106.7,22.6 -92.4,21.8 -91,30 / -20.7,-6.4 -14.9,-8.5 -16.7,6.5 -11.9,-12.6 0.1,-36.4 -11.1,-19.2 -12.1,-27.1 /
-5.4,2.1 -16.7,6.5 1.2,-5.4 0.1,-36.4 3.4,-22.3 / -96.2,44.9 -104,36.5 -83.6,48.9 -106.7,22.6 -91,30 / -12.1,-27.1 -15.7,-32
0.1,-36.4 -21.1,-47.4 -8.7,-44.2 / -20.7,-6.4 -16.7,6.5 -78.8,-5 -82.3,9 -95,-1.4 / -14.1,29.2 -13.4,19.7 1,19.7 / -106.7,22.6
-103.9,7.1 -95,-1.4 / 133.4,23.7 131.4,34.4 118.3,28.4 125.7,42 114.2,33 116.2,46.6 107.9,35 102.9,48.1 55.6,35.4 54.5,48.1
46.3,34.3 39.9,30.9 / 135,-15 119.6,-29.3 133.7,-34.2 116.3,-33.9 118.9,-48.2 110,-36.3 102.2,-50 55.6,-37 54.5,-50 46.3,-35.9
39.9,-32.5 / 39.9,-32.5 36.2,-26.8 21.8,-30.3 35,-18.4 19.9,-13.7 35,16.8 21.8,28.4 36.2,25.2 39.9,30.9 / 28,-41.5 38.7,-48
21.8,-30.3 54.5,-50 39.9,-32.5 / 39.9,30.9 54.5,48.1 21.8,28.4 38.7,46.1 28,39.7 / 133.4,14.5 133.4,23.7 119.7,14.5 118.3,28.4 /
118.9,-48.2 128.9,-42.8 133.7,-34.2 / 135,-15 120.6,-15 119.6,-29.3 / 21.8,28.4 19.9,11.9 19.9,-13.7 / 248.4,34.4 248.4,47.2
169.3,34.4 154.2,47.2 169.3,7.2 154.2,-48.8 169.5,-36 249.1,-48.8 249.1,-36 / 245.3,-5.7 245.3,7.2 169.5,-5.8 169.3,7.2 169.5,-36 /
285.6,49.2 265,49.2 280.1,33.6 265,-46.8 280.1,-46.8 / 363.8,-46.8 384.5,-46.8 369.3,-31.3 384.5,49.2 369.3,49.2 / 285.6,49.2
280.1,33.6 369.3,-31.3 363.8,-46.8 / 394.9,36.2 442.1,36.2 394.9,49 457.2,36.2 504.4,49 504.4,36.2 / 442.1,36.2 442.1,-46.8
457.2,36.2 457.2,-46.8 / 611.1,34.4 611.1,47.2 532,34.4 516.9,47.2 532,7.2 516.9,-48.8 532.3,-36 611.8,-48.8 611.8,-36 / 608.1,-5.7
608.1,7.2 532.3,-5.8 532,7.2 532.3,-36 / 734.5,21.3 733.3,33.4 718.6,29.5 728.5,42 715.5,33.4 718.6,47.2 708.8,35.5 701.9,49
641.4,36.1 626,49 641.1,-10 626,-47 641.1,-47 / 718.9,-46.9 733.3,-46.9 717.9,-17.3 732.6,-15.7 714.7,-12.7 710.2,3.7 709.4,-10.6
641.4,2.9 641.1,-10 641.4,36.1 / 730.5,-10.8 726.8,-7 732.6,-15.7 721.6,-4.4 710.2,3.7 715.9,6.2 / 726.5,-2.5 730.6,0.8 721.6,-4.4
718.7,10.1 715.9,6.2 / 730.6,0.8 733.4,6 718.7,10.1 734.5,21.3 718.6,29.5 /
""".split("/") if strip.strip())
# The league's current shield from its published artwork, height 100 around its middle: colour, strips
SHIELD_COLOURS = ((255, 255, 255), (1, 51, 105), (213, 10, 10))
SHIELD = (
    (0, """
-34,38.6 -36.4,38.6 -28.9,35.9 -36.1,-25.9 -21.6,34.6 36.4,-23.4 21.6,34.6 28.9,35.9 / 0,-50 4.4,-44.1 -6.4,-42.5 8.7,-41.1 -11.3,-40
-36.1,-25.9 -28.7,-35.1 -33.5,-31.2 / -2.2,45.7 -5.3,41.8 5.4,41.8 -10.3,38 10.3,38 -17.2,35.2 -21.6,34.6 / 8.7,-41.1 25.5,-36.5
36.4,-23.4 31.3,-33.2 35.6,-27.5 / 34,38.6 28.9,35.9 36.4,38.6 36.4,-23.4 / 10.3,38 -21.6,34.6 17.2,35.2 21.6,34.6 / 5.4,41.8 0,50
-2.2,45.7 / -28.7,-35.1 -21.8,-37.7 -11.3,-40 / -36.1,-25.9 8.7,-41.1 36.4,-23.4"""),
    (1, """
-10.4,35.5 -16.8,33.1 22.3,32.5 -22.5,32.5 34.2,-23.3 -34,-25.2 10.4,-37.8 -10.5,-37.8 5,-40.6 -5.1,-40.6 -0,-45.8 / -0.1,45.1 -2.5,41.7
5.5,38.6 -5.7,38.6 10.2,35.5 -10.4,35.5 16.6,33.1 22.3,32.5 / -32.9,-28 -30.2,-31.2 -34,-25.2 -25.2,-34.1 -10.5,-37.8 / 10.4,-37.8
25.1,-34.1 34.2,-23.3 30.1,-31.2 32.8,-28 / 34.2,36.3 27.2,33.1 34.2,-23.3 22.3,32.5 / -34.2,36.3 -34,-25.2 -27.3,33.1 -22.5,32.5"""),
    (0, """
-0.1,-39.9 5.6,-35.8 -2.5,-37.8 10.3,-33.8 -10.4,-33.8 -30.1,-24.2 -23.5,-30.6 -27.5,-28.3 / 10.3,-33.8 23.4,-30.6 30.1,-23.4 27.4,-28.3
29.4,-26 / 30.1,-23.4 30.1,7.9 10.3,-33.8 -30.2,7.9 -30.1,-24.2 / -30.1,-24.2 -29.5,-26 -27.5,-28.3"""),
    (2, """
-27.4,4.7 -25.3,-0.2 -20.5,4.7 -20.4,-9.7 -14.1,-15 -13.8,-29 -9.3,-30.4 / -27.4,-22.3 -27.4,-25.7 -25.3,-21.5 -20.4,-22.5 -20.4,-9.7 /
-7.5,0.9 -7.5,4.7 -9.3,-0.2 -14.1,-0.2 -14.1,-15 / -16,0.9 -14.1,-0.2 -16,4.7 -7.5,4.7 / -18.3,-24.1 -20.4,-22.5 -18.3,-28 -27.4,-25.7 /
-27.4,4.7 -27.4,0.9 -25.3,-0.2 / -25.3,-0.2 -25.3,-21.5 -20.4,-9.7 / -14.1,-15 -9.3,-30.4 -9.3,-0.2"""),
    (2, """
5.7,-15.3 8.1,-15.3 4.6,-13.6 4.5,-8.9 1.6,-13.6 1.6,-8.9 -3.7,-0.2 1.6,0.1 -5.7,4.7 10,4.7 / -5.7,-27.9 -5.7,-31.2 -3.7,-27.1 1.6,-28.5
1.6,-13.6 / 6.6,-3.1 10,-3.1 5.5,0.1 10,4.7 1.6,0.1 / 5.7,-7.2 4.5,-8.9 8.1,-7.2 8.1,-15.3 / 3.3,-30.7 1.6,-28.5 3.3,-34.5 -5.7,-31.2 /
-5.7,4.7 -5.7,0.8 -3.7,-0.2 / 1.6,-13.6 -3.7,-0.2 -3.7,-27.1"""),
    (2, """
20.9,0.8 20.9,4.7 19.1,-0.2 13.8,-0.2 19.1,-22.8 13.8,-24.2 11.5,-30 11.5,-26 / 27.4,-15.9 23,-21.8 27.4,-25.7 19.1,-22.8 11.5,-30 /
11.8,0.8 13.8,-0.2 11.8,4.7 20.9,4.7 / 27.4,-15.9 23.7,-15.9 23,-21.8"""),
    (0, """
-29.6,11 -26.9,12.9 -28.6,14.2 -25.2,14.2 -28,16.3 -25.8,16.3 -26.9,19.4 / -25.2,14.2 -22.5,16.3 -25.8,16.3 / -28,16.3 -31.3,16.3
-28.6,14.2 / -26.9,12.9 -24.2,11 -25.2,14.2"""),
    (0, """
-17.8,11 -15.1,12.9 -16.8,14.2 -13.4,14.2 -16.2,16.3 -14,16.3 -15.1,19.4 / -13.4,14.2 -10.7,16.3 -14,16.3 / -16.2,16.3 -19.5,16.3
-16.8,14.2 / -15.1,12.9 -12.4,11 -13.4,14.2"""),
    (0, """
-29.6,21.6 -26.9,23.5 -28.6,24.8 -25.2,24.8 -28,26.9 -25.8,26.9 -26.9,30.1 / -25.2,24.8 -22.5,26.9 -25.8,26.9 / -28,26.9 -31.3,26.9
-28.6,24.8 / -26.9,23.5 -24.2,21.6 -25.2,24.8"""),
    (0, """
-17.8,21.6 -15.1,23.5 -16.8,24.8 -13.4,24.8 -16.2,26.9 -14,26.9 -15.1,30.1 / -13.4,24.8 -10.7,26.9 -14,26.9 / -16.2,26.9 -19.5,26.9
-16.8,24.8 / -15.1,23.5 -12.4,21.6 -13.4,24.8"""),
    (0, """
26.9,19.5 25.8,16.3 28,16.3 25.2,14.3 28.6,14.3 26.9,13 29.6,11.1 / 25.8,16.3 22.4,16.3 25.2,14.3 / 28.6,14.3 31.3,16.3 28,16.3 /
25.2,14.3 24.2,11.1 26.9,13"""),
    (0, """
15,19.5 13.9,16.3 16.1,16.3 13.3,14.3 16.7,14.3 15,13 17.7,11.1 / 13.9,16.3 10.5,16.3 13.3,14.3 / 16.7,14.3 19.4,16.3 16.1,16.3 /
13.3,14.3 12.3,11.1 15,13"""),
    (0, """
26.9,30.1 25.8,27 28,27 25.2,24.9 28.6,24.9 26.9,23.6 29.6,21.7 / 28.6,24.9 31.3,27 28,27 / 25.8,27 22.4,27 25.2,24.9 / 25.2,24.9
24.2,21.7 26.9,23.6"""),
    (0, """
12.3,21.7 15,23.6 13.3,24.9 16.7,24.9 13.9,27 16.1,27 15,30.1 / 15,23.6 17.7,21.7 16.7,24.9 / 16.7,24.9 19.4,27 16.1,27 / 13.9,27 10.5,27
13.3,24.9"""),
    (0, """
9,29.1 8.6,31.1 9.1,27.1 5.3,30 3.4,28.2 4.4,29.2 2.2,29 1.4,30.8 -0.5,30.1 0.8,31 1.2,33.1 1.8,31.7 2.9,31.4 / 2.5,27.2 0.2,28.7
-0.1,27.3 -1.5,29.2 -2.6,28.1 -3.3,30.8 -3.4,27.2 -6.8,27.1 -4.2,26 -4.9,24.9 / -6.7,17.1 -6.2,22.5 -8.9,22.2 -5.7,23.5 -4.9,24.9
-3.1,22.7 -0.8,22.9 -1.6,21.7 -2.2,20.7 / 9.1,27.1 3.4,28.2 8.6,22.9 0.8,25.1 5.3,16.9 -2.2,20.7 2.3,14.5 -1.7,12.6 / -3.4,27.2 -4.2,26
-1.6,26.6 -1.5,24.9 0.8,25.1 -0.1,24 -0.8,22.9 / 0.8,25.1 3.4,28.2 1.6,26.1 2.5,27.2 -0.1,27.3 / -8.2,12.5 -7.8,11.8 -9,16.1 -6.7,17.1
-8.9,22.2 / -7.1,11.4 -1.7,12.6 -5.7,16.9 -2.2,20.7 -3.5,21.6 / 1.2,33.1 -3.3,30.8 -0.5,30.1 -1.5,29.2 / 4.1,30.8 5.3,30 7.6,33.5 8.6,31.1
/ 2.9,31.4 6.8,33.9 1.2,33.1 / 8.6,22.9 9,25 9.1,27.1 / -0.8,22.9 -3.2,24.4 -4.9,24.9 / -4.9,24.9 -6.8,27.1 -8.9,22.2 / -6.7,17.1
-4.8,22.2 -6.2,22.5 / 0.8,25.1 -0.8,22.9 -2.2,20.7 / 5.3,16.9 7.4,19.8 8.6,22.9"""),
)
BALL = (13.5, .6, 83.0)                                      # the ball behind "SC": middle and radius


class At(cards.Mesh):
    """A mesh and its texts in pixels, y downward."""

    def __init__(self, wide=True):
        super().__init__()
        self.wide, self.texts, self.layers = wide, [], []
        self.left, self.right = (86.0, 1620.0) if wide else (220.0, 1486.0)      # where words and plates begin and end
        self.shared = {}

    @staticmethod
    def x(value):
        return (value - 853.0) / UNIT

    @staticmethod
    def y(value):
        return (480.0 - value) / UNIT

    halves = False                                              # the wordmark as two strips: they fill gaps in the scene that one is too long for

    def layer(self, name, strip=None):
        """Drawn in the order of this list."""
        self.layers.append((name, strip or name))
        return strip or name

    @staticmethod
    def tone(layer, colour):
        """Our own planes are drawn lighter so that they show as drawn; a "C", "G", "H", "V" or "W" plane carries the light on a club's colour."""
        if layer[0] in "CGHVW" or layer.startswith(("ground", "title", "light", "card")):
            return tuple(colour)
        return tuple(next(a + (b - a) * (part - low) / (high - low) for (low, a), (high, b) in zip(TONES, TONES[1:]) if part <= high)
                     for part in colour)

    def shape(self, layer, points, z, colour, alpha=1.0, below=None):
        """A strip of points; ``below``: the colour of every second one."""
        colour, below = self.tone(layer, colour), below and self.tone(layer, below)
        self.strip(layer, [self.corner(self.x(x), self.y(y), z, below if below and index % 2 else colour, alpha)
                           for index, (x, y) in enumerate(points)])

    def field(self, layer, x0, y0, x1, y1, z, colour, alpha=1.0, below=None):
        self.quad(layer, self.x(x0), self.y(y1), self.x(x1), self.y(y0), z, self.tone(layer, colour), alpha, below=below and self.tone(layer, below))

    def picture(self, layer, x, y, width, height, z=3.0, alpha=1.0, crop=(0, 0, 1, 1)):
        """A square picture of the game with its middle at x, y."""
        self.quad(layer, self.x(x - width / 2), self.y(y + height / 2), self.x(x + width / 2), self.y(y - height / 2), z, alpha=alpha, uv=crop)

    def text(self, source, x, middle, height, colour=WHITE, align="left", room=0.0, lines=False, capitals=True):
        """``middle``: of the capitals.  Never under 18: smaller strokes are uneven on 480 lines."""
        height = max(height, 18.0)
        self.texts.append(cards.Text(source, self.x(x), self.y(middle - height / 2), height / UNIT, align, colour, room / UNIT, lines,
                                     capitals=capitals))


# ---- what every card has -------------------------------------------------------------------------------------------------------
# The scorebar's pieces, measure for measure those of the menus (tools/menu_look/core.c): black glass with a thin light rim, the
# clubs' light at its ends, the holder on the top edge and the white capsule.  Their colours come with the materials G (a club's
# light) and H (its holder), or V and W for two clubs side by side: if theirs are too close, one takes its second colour; the league's own pages glow in the show's red.
LEAN = .42                                                   # every slanted line: pixels to the right for one upward
ARC = ((0.0, 1.0), (.38, .92), (.71, .71), (.92, .38), (1.0, 0.0))
GLOW = (255, 34, 40)                                         # the show's own red, as light


def slab(at, layer, left, width, colour, z, alpha=1.0, top=0.0, foot=FOOT + 2, low=None):
    """A slanted plane from top to foot, darker towards the floor; ``left`` is its edge at the very bottom (y 960)."""
    strip = []
    for y, light in ((top, 1.0), (foot, .44 if low is None else low)):
        for x in (left, left + width):
            strip.append(at.corner(at.x(x + LEAN * (960.0 - y)), at.y(y), z, at.tone(layer, tuple(light * part for part in colour)), alpha))
    at.strip(layer, strip)


def wall(at, left=None, right=None):
    """The studio wall in slanted planes, lit from both ends.  ``left``, ``right``: the G material of a club, otherwise the show's red."""
    at.layer("wall")
    at.field("wall", -20, 96, 1726, FOOT + 2, -60.0, (20, 23, 25), below=(9, 10, 11))
    for x, width, colour in ((-420, 560, (48, 55, 60)), (140, 250, (34, 39, 43)), (560, 300, (16, 18, 20)), (1080, 190, (40, 45, 50)),
                             (1270, 520, (24, 27, 30))):
        slab(at, "wall", x, width, colour, -59.0, top=96.0)
    for light, edge, end, strength in ((left, -20, 620, .36), (right, 1726, 1240, .30)):
        layer, colour = light or "wall", (255,) * 3 if light else GLOW
        if light:
            layer = at.layer(light, "ground " + light)
        shine(at, layer, edge, end, 96, FOOT + 2, -58.0, colour, strength, .10 if light else .07)


def shine(at, layer, edge, end, top, foot, z, colour, high, low, below=None):
    """Light that is full at ``edge`` and gone at ``end``."""
    here, there = (*at.tone(layer, colour), high), (*at.tone(layer, colour), 0.0)
    under, away = (*at.tone(layer, below or colour), low), (*at.tone(layer, below or colour), 0.0)
    looks = (here, there, under, away) if edge < end else (there, here, away, under)
    x0, x1 = sorted((edge, end))
    at.shade(layer, at.x(x0), at.y(foot), at.x(x1), at.y(top), z, *looks)


def glow(at, layer, edge, end, top, foot, z, colour=(255,) * 3):
    """A club's light at the end of a glass, longer along the top edge."""
    shine(at, layer, edge, edge + (end - edge) * .55, top, foot, z, colour, .88, .82, tuple(.57 * part for part in colour))
    here, gone = (*at.tone(layer, colour), .63), (*at.tone(layer, colour), 0.0)
    x0, x1 = sorted((edge, end))
    at.shade(layer, at.x(x0), at.y(top + (foot - top) * .45), at.x(x1), at.y(top), z, *((here, gone) if edge < end else (gone, here)), gone, gone)


def body(at, layer, x0, y0, x1, y1, z, radius, top, bottom, alpha=1.0):
    """A plate with round corners, its colour running from ``top`` to ``bottom``."""
    strip = []
    for index in range(10):
        across, down = ARC[index if index < 5 else 9 - index]
        side = radius * (1 - across)
        y = y0 + radius * (1 - down) if index < 5 else y1 - radius * (1 - down)
        part = (y - y0) / (y1 - y0)
        colour = at.tone(layer, tuple(a + (b - a) * part for a, b in zip(top, bottom)))
        strip += [at.corner(at.x(x0 + side), at.y(y), z, colour, alpha), at.corner(at.x(x1 - side), at.y(y), z, colour, alpha)]
    at.strip(layer, strip)


def rim(at, layer, x0, y0, x1, y1, z, top, bottom, part="all", radius=8.0):
    """The thin light edge, (colour, strength) above and below; ``part``: "left" or "right" for the end that glows."""
    corners = [(q, k) for q in range(4) for k in range(0, 5, 2)] + [(0, 0)]
    if part == "left":
        corners = corners[9:12] + corners[:3]
    elif part == "right":
        corners = corners[3:9]
    strip, reach = [], min((x1 - x0) * .4, (y1 - y0) * 1.8)

    def pair(x, y, dx, dy, colour, alpha):
        strip.extend((at.corner(at.x(x), at.y(y), z, at.tone(layer, colour), alpha), at.corner(at.x(x + dx), at.y(y + dy), z, at.tone(layer, colour), alpha)))
    if part == "left":
        pair(x0 + reach, y1, 0, -2, bottom[0], 0)
    if part == "right":
        pair(x1 - reach, y0, 0, 2, top[0], 0)
    for q, k in corners:
        a, b = ARC[k]
        dx, dy = ((-b, -a), (a, -b), (b, a), (-a, b))[q]
        cx, cy = x0 + radius if q in (0, 3) else x1 - radius, y0 + radius if q < 2 else y1 - radius
        colour, alpha = top if q < 2 else bottom
        pair(cx + dx * radius, cy + dy * radius, -2 * dx, -2 * dy, colour, alpha)
    if part == "left":
        pair(x0 + reach, y0, 0, 2, top[0], 0)
    if part == "right":
        pair(x1 - reach, y1, 0, -2, bottom[0], 0)
    at.strip(layer, strip)


def glass(at, x0, y0, x1, y1, left=None, right=None, z=-30.0):
    """Black glass with its rim; ``left``, ``right``: the G material that lights this end."""
    body(at, "glass", x0, y0, x1, y1, z, 8.0, (32, 33, 35), (10, 10, 11), .95)
    reach = min((x1 - x0) * .45, (y1 - y0) * 2.2)
    for part, light, edge, end in (("left", left, x0 + 2, x0 + reach), ("right", right, x1 - 2, x1 - reach)):
        if light:
            glow(at, light, edge, end, y0 + 2, y1 - 2, z + 1)
            rim(at, light, x0, y0, x1, y1, z + 2, ((255,) * 3, 1.0), ((255,) * 3, .75), part)
    rim(at, "edges", x0, y0, x1, y1, z + 3, ((222, 226, 232), .5), ((180, 184, 190), .22))


def holder(at, layer, x, y, width, height):
    """The club coloured piece that hangs from a glass' upper edge and carries the down on the scorebar."""
    for inset, light, low, z in ((0.0, "edges", None, -26.0), (2.0, layer, (166,) * 3, -25.0)):
        points = [(x + sign * (width / 2 + out - inset), y + height * down - (inset if down == 1 else 0))
                  for out, down in ((16, 0.0), (5, .14), (0, .3), (0, .74), (-3, .9), (-11, 1.0)) for sign in (-1, 1)]
        colour = (150, 153, 158) if low is None else low
        at.strip(light, [at.corner(at.x(px), at.y(py), z, at.tone(light, tuple(part * (1 if low is None else (1 + .54 * (py - y) / height)) for part in colour)),
                                   .7 if low is None else 1.0) for px, py in points])


def capsule(at, x, y, width, height, layer="edges", near=0.0):
    """The white capsule that carries the clock on the scorebar."""
    for grow, top, bottom, z in ((2.0, (93, 96, 102), (42, 43, 46), -25.0), (0.0, (255,) * 3, (230, 232, 236), -24.0)):
        body(at, layer, x - width / 2 - grow, y - height / 2 - grow, x + width / 2 + grow, y + height / 2 + grow, z + near, height / 2 + grow, top, bottom)


def heading(at, x, y, words, size=1.0):
    """What a part of the page shows: a thin red stroke and quiet letters."""
    at.field("edges", x, y - 12, x + 5, y + 12, -20.0, RED)
    at.text(words, x + 20, y, 24 * size, QUIET)


def frame(at, title, line, second=None, second_at=0.0, light=None, league=False):
    """The title band, lit in the show's red or a club's colour (``light``), the wordmark in it, and the line along the bottom.
    ``league``: the league's shield before the title.
    ``second``: a further text behind a red stroke at ``second_at``."""
    at.layer("frame")
    middle = (FOOT + FOOT_END) / 2
    at.field("frame", -20, 0, 1726, BAND, -4.0, (36, 37, 39), below=(10, 10, 11))
    at.field("frame", -20, FOOT, 1726, FOOT_END + 20, -4.0, (20, 21, 23), below=(8, 8, 9))
    lit, colour = (light, (255,) * 3) if light else ("frame", GLOW)
    if light:
        lit = at.layer(light, "title light")
    for edge, end in ((0, 860), (1706, 1286)):
        glow(at, lit, edge, end, 0, BAND, -3.5, colour if edge == 0 else tuple(.62 * part for part in colour))
    at.layer("frame", "signs")
    for y in (BAND, FOOT - 2):                               # the plain line first: what is drawn before it in front of it would hide it
        at.field("signs", -20, y, 1726, y + 2, -3.2, (150, 154, 160), .38)
        for x0, x1 in ((-20, 853), (1726, 853)):
            shine(at, "signs", x0, x1, y, y + 2, -3.0, (196, 200, 206), .75, .75)
    at.shape("signs", [(at.left + 118, FOOT + 14), (at.left + 125, FOOT + 14), (at.left + 101, FOOT_END - 12), (at.left + 108, FOOT_END - 12)], -2.0, RED)
    mark = 23.0 / 100
    for strip in cards.ESPN:                                 # 401 wide for a height of 100
        at.strip("signs", [at.corner(at.x(at.left + (200.7 + x) * mark), at.y(middle + 1 - y * mark), -2.0, (250,) * 3) for x, y in strip])
    at.text(line, at.left + 150, middle + 1, 25, NORMAL)
    if league:
        shield(at, at.left + 25, BAND / 2, 68)
    at.text(title, at.left + (68 if league else 0), BAND / 2 + 1, 44 if at.wide else 38)
    if second is not None:
        at.shape("signs", [(second_at + 21, 25), (second_at + 28, 25), (second_at, 73), (second_at + 7, 73)], -2.0, RED)
        at.text(second, second_at + 50, BAND / 2 + 2, 28, WHITE, room=420)
    wordmark(at, at.right, BAND / 2, 28.0 if at.wide else 24.0, "signs")


def shield(at, x, middle, height, layer="signs", z=-1.9):
    """The league's shield, 73 wide for a height of 100."""
    for rank, (colour, strips) in enumerate(SHIELD):
        corners = {}
        for strip in strips.split("/"):
            points = [tuple(map(float, point.split(","))) for point in strip.split()]
            for px, py in points:
                if (px, py) not in corners:
                    corners[px, py] = at.corner(at.x(x + px * height / 100), at.y(middle - py * height / 100), z + .06 * rank, SHIELD_COLOURS[colour])
            at.strip(layer, [corners[point] for point in points])


def wordmark(at, right, middle, height, layer="frame"):
    """SPORTSCENTER as on air: white letters, a soft red ball behind the SC."""
    import math
    size = height / 100
    half = max(x for strip in WORD for x, _y in strip)
    centre, (bx, by, radius) = right - half * size, BALL
    ring = [(math.cos(math.radians(24 * step)), math.sin(math.radians(24 * step))) for step in range(16)]
    for inner, outer, low, high in ((0.0, .62, (120, 14, 20), (140, 14, 20)), (.62, 1.0, (140, 14, 20), (214, 26, 30))):
        at.shape(layer, [(centre + (bx + radius * part * c) * size, middle - (by + radius * part * s) * size) for c, s in ring for part in (inner, outer)],
                 -2.0, low, .85, below=high)
    corners = {}
    for index, strip in enumerate(WORD):
        if at.halves and index == len(WORD) // 2:
            layer = at.layer(layer, "second half")
        for point in strip:
            if point not in corners:
                corners[point] = at.corner(at.x(centre + point[0] * size), at.y(middle - point[1] * size), -1.0, (245, 246, 248))
        at.strip(layer, [corners[point] for point in strip])


FACE = (.12, .02, .88, .78)                                  # the part of a portrait that small pictures show
FIRST_NAME, POSITION, RESULT, LARGE = 0x100, 0x110, 0x120, 0x130     # texts only our own code knows (+ the man, + 4 a line)
FACTS, NUMBER, CONFERENCE, SEASON, MORE, OWN = 0x140, 0x151, 0x200, 0x201, 0x210, 0x220
BOARD = 0x202                          # "2027" over "NFL Draft" (news.c); drawn by none of the other cards


# ---- the cards ------------------------------------------------------------------------------------------------------------------
def box_score(at):
    """A finished game as the scorebar shows a game: visitors left, home right, the clubs' light at the ends, week and FINAL between
    them; the three best of each club, the big play with its man, next week's games.  The pictures come in when the game has
    loaded them; words stand where they stand with or without one."""
    wall(at, "V1", "V0")
    names, records, scores = (0x51C7A33E, 0x265971CE), (0xD2BED25F, 0xAEDFF784), (0x66F7FE20, 0xAFE8F69F)
    best = (((0x94E0A88A, 0xB6777618), (0xE8818D51, 0x9D5A25DB), (0x758E6C27, 0x8441149A)),
            ((0x5DFFA035, 0x19DE3BD2), (0x219E85EE, 0x32F36811), (0xBC916498, 0x2BE85950)))
    top, head, start, low, end = 114.0, 306.0, 320.0, 686.0, FOOT - 16
    size = 1.0 if at.wide else .8                             # of the letters
    left, right, gap, face = at.left - 14, at.right + 14, 7.0, 108.0 if at.wide else 92.0
    middle = (left + right) / 2
    sides = ((middle + gap, right), (left, middle - gap))    # home, visitors
    step = (low - start) / 3
    for name in ("glass", "V0", "V1", "W0", "C0", "C1", "C4", "edges"):
        at.layer(name)
    glass(at, left, top, right, head, "V1", "V0")
    holder(at, "W0", middle, top + 1, 240 * size, 50)
    at.text(0xDA1380A8, middle, top + 26, 20 * size, WHITE, "middle", room=226 * size)
    capsule(at, middle, top + 98, 154 * size, 52)
    at.text("Final", middle, top + 99, 27 * size, INK, "middle")
    for side, (x0, x1) in enumerate(sides):
        way, edge, align, other = (1, x0 + (4 if not at.wide else 0), "left", "right") if side else (-1, x1, "right", "left")
        logo, words = edge + way * 96 * size, edge + way * 186 * size
        at.picture(at.layer(f"L{side}"), logo, (top + head) / 2, 160 * size, 160 * size, z=-15.0)
        inner = middle - way * 108 * size                    # the scores stand next to the capsule
        at.text(scores[side], inner, (top + head) / 2 + 2, 94 * size, WHITE, other, room=165 * size)
        room = abs(inner - words) - 182 * size
        at.text(names[side], words, (top + head) / 2 - 16, 34 * size, WHITE, align, room=room)
        at.text(records[side], words, (top + head) / 2 + 34, 26 * size, NORMAL, align, room=room)
        glass(at, x0, start, x1, low)
        glass(at, x0, low + 14, x1, end)
        words, room = x0 + face + 44, x1 - 22 - (x0 + face + 44)
        for row, (name, line) in enumerate(best[side]):
            y = start + step * row
            half = y + step / 2 + (3 - 3 * row)
            at.field(f"C{side}", x0 + 20, half - face / 2, x0 + 20 + face, half + face / 2, -19.5, (220,) * 3, below=(120,) * 3)
            at.picture(at.layer(f"L{chr(ord('6') + side * 3 + row)}"), x0 + 20 + face / 2, half, face - 16, face - 16)
            at.picture(at.layer(f"P{side * 3 + row}"), x0 + 20 + face / 2, half, face, face, crop=FACE)
            at.text(name, words, half - 21, 32 * size, NORMAL, room=room)
            at.text(line, words, half + 24, 25 * size, QUIET, room=room)
    y, (x0, x1), high = low + 14, sides[1], end - low - 14
    face = high - 32
    at.field("C4", x0 + 20, y + 16, x0 + 20 + face, end - 16, -19.5, (220,) * 3, below=(120,) * 3)
    at.picture(at.layer("L5"), x0 + 20 + face / 2, y + high / 2, face - 20, face - 20)
    at.picture(at.layer("P6"), x0 + 20 + face / 2, y + high / 2, face, face, crop=FACE)
    at.field("edges", x0 + 20 + face, y + 16, x0 + 25 + face, end - 16, -18.0, RED)
    words = x0 + face + 48
    for source, down, height, colour in ((0x3CF7ED06, 48, 32, WHITE), (0x1C1F7936, 96, 27, NORMAL), (0x37322AF5, 136, 27, NORMAL)):
        at.text(source, words, y + down, height * size, colour, room=x1 - 22 - words)
    x0, x1 = sides[0]
    heading(at, x0 + 20, y + 32, MORE + 4, size)
    for row, source in ((1, 0x354ACFAF), (0, 0x1E679C6C)):
        down = y + 82 + 54 * (1 - row)
        at.picture(at.layer(f"L{row + 2}"), x0 + 20 + 26, down, 50, 50)
        at.text(source, x0 + 94, down + 1, 27 * size, NORMAL, room=x1 - 22 - (x0 + 94))
    frame(at, "Around the NFL", "Final Scores", league=True)
    first, columns = at.left + (456 if at.wide else 430), 2
    width = (right - first) / columns
    for column in range(columns):                            # the week's next games: a pair around one point, winner before loser, a line between two games
        middle, line = first + width * (column + .5), (FOOT + FOOT_END) / 2 + 1
        at.text(MORE + 2 * column, middle - 11, line, 22 * size, NORMAL, "right", room=width / 2 - 34)
        at.text(MORE + 2 * column + 1, middle + 11, line, 22 * size, DIM, room=width / 2 - 34)
    at.field("frame", first + width - 1, line - 13, first + width + 2, line + 13, -1.0, (96, 100, 106))


def players(at):
    """The week's four best, side by side: portrait on the club's colour, name, what he did."""
    wall(at)
    names = (0xDA453906, 0xF1686AC5, 0xE8735B84, 0xA732CD43)
    lines = ((0x94D4DC7A, 0xADAC713A, 0xBA8415FA, 0xDF5D2BBA, 0xC8754F7A), (0xBFF98FB9, 0x868122F9, 0x91A94639, 0xF4707879, 0xE3581CB9),
             (0xA6E2BEF8, 0x9F9A13B8, 0x88B27778, 0xED6B4938, 0xFA432DF8), (0xE9A3283F, 0xD0DB857F, 0xC7F3E1BF, 0xA22ADFFF, 0xB502BB3F))
    left, right, gap, top, end, high = at.left - 14, at.right + 14, 14.0, 114.0, FOOT - 16, 352.0
    width = (right - left - 3 * gap) / 4
    at.layer("glass")
    for man in range(4):
        x0 = left + man * (width + gap)
        x1, chin = x0 + width, top + high
        glass(at, x0, top, x1, end)
        layer = at.layer(f"C{man}")
        body(at, layer, x0 + 2, top + 2, x1 - 2, chin, -20.0, 6.0, (255,) * 3, (92,) * 3)
        size = min(high - 4, width - 12)
        at.picture(at.layer(f"L{man + 4}"), (x0 + x1) / 2, (top + chin) / 2 + 10, 250 * width / 380, 250 * width / 380)
        at.picture(at.layer(f"P{man}"), (x0 + x1) / 2 + (16 if at.wide else 0), chin - size / 2, size, size)
        at.picture(at.layer(f"L{man}"), x1 - 58, chin - 54, 92, 92, z=6.0)
        at.field("edges", x0 + 2, chin, x1 - 2, chin + 4, 5.0, RED)
        size, room, words = 1.0 if at.wide else .84, width - 40, x0 + 22
        at.text(FIRST_NAME + man, words, chin + 34, 23 * size, QUIET, room=room)
        at.text(names[man], words, chin + 69, 36 * size, room=room)
        at.text(POSITION + man, words, chin + 104, 20 * size, QUIET, room=room)
        for row in range(3):                                 # up to three lines large, more of them small
            at.text(LARGE + 4 * row + man, words, chin + 158 + 58 * row, 35 * size, NORMAL, room=room)
        for row, source in enumerate(lines[man]):
            at.text(source, words, chin + 150 + 39 * row, 27 * size, NORMAL, room=room)
        at.field("edges", x0 + 20, end - 48, x1 - 20, end - 46, -10.0, (62, 65, 70))
        at.text(RESULT + man, words, end - 24, 20 * size, QUIET, room=room)
    at.layer("edges")
    frame(at, "Primetime Players", "Top Performers of the Week")


def playoffs(at):
    """One conference: eight clubs in order, record, what each has reached.  The eighth stands apart: seven go on."""
    wall(at)
    names = (0x9A236AF3, 0xB10E3930, 0xA8150871, 0xE7549EB6, 0xFE4FAFF7, 0xD562FC34, 0xCC79CD75, 0x4BE1D1BA)
    record = ((0x148FA4C0, 0x3FA2F703, 0x26B9C642, 0x69F85085, 0x70E361C4, 0x5BCE3207, 0x42D50346, 0xC54D1F89),
              (0x7B416D5A, 0x506C3E99, 0x49770FD8, 0x0636991F, 0x1F2DA85E, 0x3400FB9D, 0x2D1BCADC, 0xAA83D613),
              (0xD0207AEE, 0xFB0D292D, 0xE216186C, 0xAD578EAB, 0xB44CBFEA, 0x9F61EC29, 0x867ADD68, 0x01E2C1A7))
    reached = (0xC2FF8CC9, 0xE9D2DF0A, 0xF0C9EE4B, 0xBF88788C, 0xA69349CD, 0x8DBE1A0E, 0x94A52B4F, 0x133D3780)
    left, right, size = at.left - 14, at.right + 14, 1.0 if at.wide else .84
    columns = [left + share * (right - left) for share in ((.44, .505, .57) if at.wide else (.45, .525, .60))]
    status, words = left + (.635 if at.wide else .66) * (right - left), left + (196 if at.wide else 166)
    top, head, gap, end = 114.0, 52.0, 10.0, FOOT - 16
    at.layer("glass")
    at.layer("edges")
    glass(at, left, top, right, end)
    for text, x, align in (("Seed", left + 20, "left"), ("Team", words, "left"), ("W", columns[0], "middle"), ("L", columns[1], "middle"),
                           ("T", columns[2], "middle"), ("Clinched", status, "left")):
        at.text(text, x, top + head / 2 + 2, 22 * size, QUIET, align)
    at.field("edges", left + 14, top + head, right - 14, top + head + 2, -19.0, RED)
    y, step = top + head + 6, (end - 8 - gap - top - head - 6) / 8
    for row in range(8):
        out = row == 7
        y += gap if out else 0
        middle = y + step / 2
        if out:
            at.field("edges", left + 14, y - gap / 2 - 1, right - 14, y - gap / 2 + 1, -19.0, (74, 77, 82))
        light = DIM if out else NORMAL
        at.text(str(row + 1), left + 48, middle, 32 * size, DIM if out else QUIET, "middle")
        at.picture(at.layer(f"L{row}"), left + (134 if at.wide else 120), middle - 1, 72, 72, alpha=.5 if out else 1.0)
        at.text(names[row], words, middle, 38 * size, light, room=columns[0] - 50 - words)
        for column, ids in zip(columns, record):
            at.text(ids[row], column, middle, 34 * size, light, "middle")
        at.text(reached[row], status, middle, 28 * size, WHITE if row == 0 else DIM if out else QUIET, room=right - 26 - status)
        y += step
    frame(at, "Playoff Picture", SEASON, CONFERENCE, at.left + (600 if at.wide else 520))


def hero(at, width=0.0):
    """One man at the left in the full light of his club, its logo pale behind him; glass for what is said about him at the right.
    Answers where the words begin, where they end and the size of the letters."""
    at.layer("wall")
    at.field("wall", -20, 96, 1726, FOOT + 2, -60.0, (27, 31, 34), below=(9, 10, 11))
    slab(at, "wall", 1080, 190, (40, 45, 50), -59.0, top=96.0)
    slab(at, "wall", 1270, 520, (24, 27, 30), -59.0, top=96.0)
    left, middle, size = (800.0, 400.0, 1.0) if at.wide else (766.0, 480.0, .84)
    at.layer("C0")
    slab(at, "C0", -520, left + 380, (235,) * 3, -58.0, top=96.0, low=.42)
    at.layer("G0", "ground G0")
    shine(at, "ground G0", -20, 700, 96, FOOT + 2, -57.0, (255,) * 3, .85, .30)
    at.layer("glass")
    lit = at.layer("C0", "light")
    at.layer("edges")
    at.halves = True
    # Words begin at this end, on every club's light: the colour that carries white letters (C, not the bright G: silver, gold), and half of it.
    glass(at, left, 114, at.right + 14, FOOT - 16)
    glow(at, lit, left + 2, left + 380 * size, 116, FOOT - 18, -29.0, (140,) * 3)
    # His card: the club's mark whole at the top, the photo below it from edge to edge.  The game's photos are 128 pixels wide and
    # end at the neck: three times that size is what they bear, and the frame is what cuts them.
    wide, end = 424.0 * size, FOOT - 16.0
    x0, x1, line = middle - wide / 2, middle + wide / 2, end - 6
    top = line - wide                                         # the photo's own frame: the disc's portraits cut the hair off flat
    rim(at, "edges", x0 - 2, 114, x1 + 2, line + 2, -21.0, ((222, 226, 232), .5), ((180, 184, 190), .22))
    body(at, lit, x0, 116, x1, line, -20.0, 6.0, (105,) * 3, (175,) * 3)
    at.field("edges", x0, top - 2, x1, top, -9.0, (150, 154, 160), .5)
    at.picture(at.layer("L0", "mark"), middle, (116 + top - 3) / 2, 270 * size, 270 * size, z=-12.0)
    for source, down, high, colour in ((BOARD, -26, 98, WHITE), (BOARD + 1, 56, 36, QUIET)):       # a prospect, a free agent: words where a club's mark stands
        at.text(source, middle, (116 + top - 3) / 2 + down * size, high * size, colour, "middle", room=wide - 40)
    at.picture(at.layer("L5"), middle, line - wide / 2, 380 * size, 380 * size, z=-12.0)
    at.picture(at.layer("P0"), middle, line - wide / 2, wide, wide, z=-10.0, crop=(.005, .005, .995, .995))   # not its last row: the shirt came back as a line above his hair
    at.field("edges", x0, line, x1, line + 4, 5.0, RED)
    return left + 34, at.right - 14, size


def title_of(at, left, right, size, first, last, below):
    """His names and what stands under them."""
    room = right - 20 - left
    at.text(first, left, 156, 27 * size, QUIET, room=room)
    at.text(last, left, 212, 60 * size, room=room)
    at.text(below, left, 268, 26 * size, NORMAL, room=room)


def awards(at):
    """An award of the season: the man, the award, his numbers, the trophy."""
    labels = (0xEAE7239C, 0x454E6E56, 0x20295510, 0xC16DF383, 0xA40AC8C5)
    values = (0x35FCD549, 0x9A559883, 0xFF32A3C5, 0x1E760556, 0x7B113E10)
    left, right, size = hero(at)
    title_of(at, left, right, size, 0x100, 0xDA453906, 0xD8D48689)
    top, end = 306.0, left + 515 * size
    step = (FOOT - 30 - top) / 5
    at.field("edges", left, top - 2, right, top + 1, -10.0, RED)
    for row in range(5):
        y = top + step * row
        if row:
            at.field("edges", left, y, end, y + 2, -10.0, (62, 65, 70))
        at.text(labels[row], left, y + step / 2 + 2, 22 * size, QUIET, room=(end - left) * .63)      # "Yards Receiving" beside "1,492"
        at.text(values[row], end, y + step / 2 + 2, 44 * size, WHITE, "right", room=(end - left) * .32)
    high = 500.0 * (1 if at.wide else .8)
    at.picture(at.layer("T0"), (end + right) / 2 + 15, FOOT - 36 - high / 2, high / 2, high)
    frame(at, "Season Awards", SEASON, light="G0")


def one_man(at):
    """A man in the news: a new contract, an injury, a rookie.  What happened stands large, below it who he is."""
    left, right, size = hero(at)
    title_of(at, left, right, size, FIRST_NAME, 0x2C85F7DC, POSITION)
    at.field("edges", left, 304, right, 307, -10.0, RED)
    at.text(0x6E00E797, left, 342, 24 * size, QUIET, room=right - left)
    at.text(0xD463CEAB, left, 398, 60 * size, room=right - left)
    at.text(0xFF4E9D68, left, 472, 42 * size, NORMAL, room=right - left)
    top = 520.0
    step = (FOOT - 26 - top) / 4
    for row, label in enumerate(("College", "Height", "Weight", "Years in the NFL")):
        y = top + step * row
        at.field("edges", left, y, right, y + 2, -10.0, (62, 65, 70))
        at.text(label, left, y + step / 2 + 2, 27 * size, QUIET)
        at.text(FACTS + row, right, y + step / 2 + 2, 36 * size, NORMAL, "right", room=(right - left) * .6)
    frame(at, 0xCDCDA10F, SEASON, light="G0")


def man_and_list(at):
    """The first of five large, the other four below him: name, position and club, what is the matter, how long."""
    left, right, size = hero(at)
    title_of(at, left, right, size, FIRST_NAME, 0x2C85F7DC, POSITION)
    at.text(0x15841373, left, 332, 42 * size, room=right - left)
    at.text(0x3EA940B0, left, 382, 30 * size, NORMAL, room=right - left)
    names, what = (0xDC52A4C3, 0xF77FF700, 0xEE64C641, 0xA1255086), (0xC814419E, 0xE339125D, 0xFA22231C, 0xB563B5DB)
    top, words = 420.0, left + 104 * size
    step = (FOOT - 22 - top) / 4
    at.field("edges", left, top, right, top + 3, -10.0, RED)
    for row in range(4):
        y, half = top + step * row, words + (right - words) * .56
        if row:
            at.field("edges", left, y, right, y + 2, -10.0, (62, 65, 70))
        at.picture(at.layer(f"F{row + 1}"), left + 42 * size, y + step / 2 + 1, 82 * size, 82 * size)
        for source, x, down, high, colour, align, room in (
                (names[row], words, .35, 31, NORMAL, "left", half - 24 - words), (POSITION + 1 + row, words, .71, 23, QUIET, "left", half - 24 - words),
                (what[row], right, .35, 27, NORMAL, "right", right - half - 8), (NUMBER + row, right, .71, 23, QUIET, "right", right - half - 8)):
            at.text(source, x, y + step * down + 2, high * size, colour, align, room=room)
    frame(at, 0xCDCDA10F, SEASON, light="G0")


def men(at):
    """Five men with faces: name, position and club, two facts."""
    wall(at)
    names, first = (0xDC52A4C3, 0xF77FF700, 0xEE64C641, 0xA1255086, 0xB83E61C7), (0xB4387ADA, 0x9F152919, 0x860E1858, 0xC94F8E9F, 0xD054BFDE)
    second = (0xF7F99399, 0xDCD4C05A, 0xC5CFF11B, 0x8A8E67DC, 0x9395569D)
    left, right, size, top = at.left - 14, at.right + 14, 1.0 if at.wide else .84, 114.0
    step = (FOOT - 16 + 10 - top) / 5
    at.layer("glass")
    face, words, half = step - 14, left + step + 146 * size, left + (right - left) * .56
    for row in range(5):
        y = top + step * row
        foot = y + step - 10
        middle = (y + foot) / 2
        glass(at, left, y, right, foot, at.layer(f"G{row}"))
        at.picture(at.layer(f"L{row + 5}"), left + 20 + step / 2, (y + foot) / 2, face - 14, face - 14)
        at.picture(at.layer(f"P{row}"), left + 20 + step / 2, foot - 2 - face / 2, face, face, crop=FACE)
        at.picture(at.layer(f"L{row}"), left + step + 82 * size, middle, 96 * size, 96 * size)
        at.text(names[row], words, middle - 22, 40 * size, NORMAL, room=half - 16 - words)
        at.text(POSITION + row, words, middle + 27, 25 * size, QUIET, room=half - 16 - words)
        at.text(first[row], right - 30, middle - 22, 36 * size, WHITE, "right", room=right - 30 - half)
        at.text(second[row], right - 30, middle + 27, 25 * size, QUIET, "right", room=right - 30 - half)
    at.layer("edges")
    frame(at, 0xCDCDA10F, SEASON)


def trades(at):
    """The biggest trade: what each club gets, its best man large on its own light."""
    wall(at, "V0", "V1")
    left, right, size, top, end, gap = at.left - 14, at.right + 14, 1.0 if at.wide else .84, 114.0, FOOT - 16, 7.0
    middle, face, low = (left + right) / 2, 380.0, 590.0
    for name in ("glass", "C0", "C1", "edges"):
        at.layer(name)
    for side, (x0, x1) in enumerate(((left, middle - gap), (middle + gap, right))):
        glass(at, x0, top, x1, end)
        glow(at, f"C{side}", x0 + 2, x0 + 330 * size, low, end - 2, -29.0, (140,) * 3)          # half of the colour that carries letters
        body(at, f"C{side}", x0 + 2, top + 2, x1 - 2, low, -20.0, 6.0, (235,) * 3, (92,) * 3)
        at.picture(at.layer(f"L{side}"), x0 + 100 * size, top + 98, 150 * size, 150 * size, z=-12.0)
        at.text(OWN + side, x0 + 194 * size, top + 98, 42 * size, room=x1 - 20 - x0 - 194 * size)
        at.picture(at.layer(f"L{side + 2}"), (x0 + x1) / 2, low - 150, 260, 260, z=-11.0)
        at.picture(at.layer(f"P{side}"), x1 - 190 * size, low - 170 * size, 340 * size, 340 * size, z=-14.0)          # below the words
        at.field("edges", x0 + 2, low, x1 - 2, low + 4, 5.0, RED)
        step = (end - low - 16) / 3
        for row in range(3):
            y = low + 10 + step * row
            at.text(OWN + 2 + 2 * row + side, x0 + 28, y + step * .36, 34 * size, NORMAL, room=x1 - x0 - 56)
            at.text(OWN + 8 + 2 * row + side, x0 + 28, y + step * .75, 23 * size, QUIET, room=x1 - x0 - 56)
    frame(at, "Trades", SEASON)


def super_bowl(at):
    """The two clubs of the Super Bowl: records, places of offence and defence, the best man of each."""
    wall(at, "V1", "V0")
    left, right, size, top, head, end, gap = at.left - 14, at.right + 14, 1.0 if at.wide else .82, 114.0, 392.0, FOOT - 16, 7.0
    middle, low = (left + right) / 2, 576.0
    for name in ("glass", "V0", "V1", "W0", "C0", "C1", "edges"):
        at.layer(name)
    glass(at, left, top, right, head, "V1", "V0")
    holder(at, "W0", middle, top + 1, 250 * size, 52)
    at.text("Super Bowl", middle, top + 27, 24 * size, WHITE, "middle")
    glass(at, left, head + 14, right, low)
    heading(at, left + 24, head + 42, "Rank in the NFL", size)
    for row, label in enumerate(("Offense", "Defense")):
        y = head + 86 + 54 * row
        at.text(label, middle, y, 30 * size, QUIET, "middle")
        for side, x in enumerate((middle + 300 * size, middle - 300 * size)):
            at.text(OWN + 4 + 2 * row + side, x, y, 42 * size, WHITE, "middle")
    for side, (x0, x1) in enumerate(((middle + gap, right), (left, middle - gap))):
        way, edge, align = (1, left, "left") if side else (-1, right, "right")
        at.picture(at.layer(f"L{side}"), edge + way * 158 * size, (top + head) / 2, 250 * size, 250 * size, z=-15.0)
        at.text(OWN + side, edge + way * 310 * size, (top + head) / 2 - 14, 54 * size, WHITE, align, room=(middle - left) - 330 * size)
        at.text(OWN + 2 + side, edge + way * 310 * size, (top + head) / 2 + 52, 36 * size, NORMAL, align, room=300)
        y, high = low + 14, end - low - 14
        glass(at, x0, y, x1, end)
        body(at, f"C{side}", x0 + 2, y + 2, x0 + high, end - 2, -19.5, 6.0, (235,) * 3, (92,) * 3)
        at.picture(at.layer(f"L{side + 2}"), x0 + high / 2, y + high / 2, high - 60, high - 60)
        at.picture(at.layer(f"P{side}"), x0 + high / 2, end - 2 - (high - 8) / 2, high - 8, high - 8)
        at.field("edges", x0 + high, y + 2, x0 + high + 4, end - 2, -18.0, RED)
        words = x0 + high + 30
        for line, down, height, colour in ((8, .2, 27, QUIET), (10, .4, 46, WHITE), (12, .62, 26, NORMAL), (14, .81, 26, NORMAL)):
            at.text(OWN + line + side, words, y + high * down, height * size, colour, room=x1 - 20 - words)
    frame(at, "Super Bowl Preview", SEASON, league=True)


def sign_off(at):
    """What comes next week: the show's three sentences, each with the club it names, else with the league's shield."""
    wall(at)
    left, right, top, end, size = at.left - 14, at.right + 14, 114.0, FOOT - 16, 1.0 if at.wide else .8
    step = (end - top + 14) / 3
    for name in ("glass", "badge0", "badge1", "badge2", "C0", "C1", "C2", "edges"):       # the game breaks a strip of 1953 corners (seen 12/24)
        at.layer(name)
    for row in range(3):
        y, high = top + step * row, step - 14
        edge, words = left + high * 1.15, left + high * 1.15 + 40
        glass(at, left, y, right, y + high)
        shield(at, (left + edge) / 2, y + high / 2, high * .66, f"badge{row}", -21.0)
        body(at, f"C{row}", left + 2, y + 2, edge, y + high - 2, -19.5, 6.0, (235,) * 3, (92,) * 3)
        at.picture(at.layer(f"L{row}"), (left + edge) / 2, y + high / 2, high - 36, high - 36, z=-15.0)
        at.field("edges", edge, y + 2, edge + 4, y + high - 2, -10.0, RED)
        for part, down in enumerate((.5, .34, .66)):
            at.text(OWN + 3 * row + part, words, y + high * down, 54 * size, WHITE, room=right - 30 - words)
    frame(at, "Next Week", "Top Stories")


def wipe(at):
    """The two helmets before a game's highlights: visitors left, home right, each on its club's light, on one glass shelf."""
    wall(at, "V1", "V0")
    left, right, top, shelf, end, size = at.left - 14, at.right + 14, 114.0, 716.0, FOOT - 16, 1.0 if at.wide else .8
    middle = (left + right) / 2
    for name in ("glass", "V0", "V1", "W0", "edges", "S0", "S1", "L2", "plate"):
        at.layer(name)
    glass(at, left, top, right, end, "V1", "V0")
    wide = middle - left + 6
    for side, x in ((1, left + wide / 2 + 4), (0, right - wide / 2 - 4)):
        high = wide * .637                                   # the picture's lower third is empty
        at.picture(f"S{side}", x, shelf + 4 - high / 2, wide, high, z=-16.0, crop=(0, 0, 1, .637))
    # Pittsburgh's helmet has its mark on the right side only: at home (left side seen) the mark lies on it as on television
    at.picture("L2", right - 4 - wide * .30, shelf + 4 - wide * .40, wide * .32, wide * .32, z=-15.5)
    body(at, "plate", left + 2, shelf, right - 2, end - 2, -14.0, 6.0, (30, 31, 33), (9, 9, 10))
    at.field("plate", left + 2, shelf, right - 2, shelf + 3, -13.0, (210, 214, 220), .6)
    for side, x, align in ((1, left + 40, "left"), (0, right - 40, "right")):
        at.text(OWN + side, x, (shelf + end) / 2 + 1, 66 * size, WHITE, align, room=middle - left - 40 - 80 * size)
    capsule(at, middle, (shelf + end) / 2, 108 * size, 58, "plate", 12.0)
    at.text(OWN + 5, middle, (shelf + end) / 2 + 1, 32 * size, INK, "middle")
    holder(at, "W0", middle, top + 1, 240 * size, 50)
    at.text(OWN + 4, middle, top + 26, 20 * size, WHITE, "middle", room=226 * size)
    frame(at, "Highlights", "Around the NFL", league=True)


# The head of the show's file: ten cards, the turning logo (10, stays), the two helmets.  name -> which of them, the retail scene,
# what draws it, its size now (the ten together keep their length: what the awards no longer need goes to the others)
OUTER, REGION = 18, 0x67620
SCENES = {
    "helmets": dict(place=11, scene="helmetbumper", draw=wipe, size=79344),
    "sign-off": dict(place=0, scene="show_end", draw=sign_off, size=42176),
    "list": dict(place=1, scene="show_multi_player_no_focus", draw=men, size=33344),
    "man and list": dict(place=2, scene="show_multi_player_photo_focus", draw=man_and_list, size=26432),
    "one man": dict(place=3, scene="show_single_player_focus", draw=one_man, size=25216),
    "super bowl": dict(place=4, scene="show_superbowl_preview", draw=super_bowl, size=35776),
    "trades": dict(place=5, scene="show_trade_details", draw=trades, size=28128),
    "playoff picture": dict(place=6, scene="show_playoff_picture", draw=playoffs, size=30080),
    "box score": dict(place=7, scene="primetime", draw=box_score, size=42400),
    "primetime players": dict(place=8, scene="show_primetime_players", draw=players, size=35776),
    "season awards": dict(place=9, scene="show_season_awards", draw=awards, size=27520),
}


class SportsCenterError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise SportsCenterError(message)


def layout(name, wide=True):
    at = At(wide)
    SCENES[name]["draw"](at)
    return at


def _open(span, outer=OUTER):
    from . import nfl2k5_presentation_scenes as scenes
    return scenes.open_resource(bytes(span), outer_index=outer, chunk_index=0)


def compile_scene(name, toss, wide=True):
    """The new card with its wrapper.  ``toss``: the original coin toss scene, whose skeleton it stands on.  The game takes one block
    for a scene and its pictures (0x44E60); the new cards have no pictures of their own."""
    at, spec = layout(name, wide), SCENES[name]
    stored = spec["size"] - 32
    body = struct.pack("<4I", struct.unpack_from("<I", b"MRKS")[0], stored, stored, 0) + bytes(16 + stored)
    return cards.whole_scene(toss, body, spec["scene"], at.layers, at, at.texts,
                             lambda data: _open(data, TOSS[0] if data is toss else OUTER), ("slide", 0.0), reach=640.0)


def compile_region(region, toss, wide=True):
    """All ten cards, the turning logo and the helmets; ``region``: the original ones."""
    require(sha(region) == PINS[0], "the show's cards are not the original ones")
    places, at, made = {spec["place"]: name for name, spec in SCENES.items()}, 0, []
    for place in range(12):
        size = 32 + struct.unpack_from("<I", region, at + 4)[0]
        span = region[at:at + size]
        if place in places:
            require(_open(span).scene["name"] == SCENES[places[place]]["scene"], f"{places[place]}: not the retail scene")
            span = compile_scene(places[place], toss, wide)
        made.append(span)
        at += size
    result = b"".join(made)
    require(at == len(region) == len(result) == REGION, "the cards do not fill their place")
    return result


# ---- the program ----------------------------------------------------------------------------------------------------------------
def _program():
    """name -> (address, SHA-256 of the retail bytes, new bytes).  All in place of the old cards' own code."""
    from . import nfl2k5_sportscenter_code as code
    new = {f"code {at:#x}": (at, data) for at, data in code.CODE.items()}
    new["camera"] = 0x11AE8A, b"\xe8" + struct.pack("<i", code.CAMERA - 0x11AE8F)       # the whole 16:9 picture
    for name, at in (("wide studio", 0x2CD690), ("wide preseason studio", 0x2CD294), ("wide opening", 0x2CD83F)):
        new[name] = at, b"\xe8" + struct.pack("<i", code.WIDE - at - 5)                  # their own cameras fill 16:9 too
    # "Week 1" on the studio's screen: in the preseason "Preseason" over "Week 1", or "Hall of Fame" over "Week"
    new["studio week"] = 0x2CD64D, b"\x8d\x4c\x24\x08\xe8" + struct.pack("<i", code.STUDIO_WEEK - 0x2CD656) + b"\xeb\x15" + b"\x90" * 21
    for k, at in enumerate((0x2CD467, 0x2CD4CF, 0x2CD530, 0x2CD591, 0x2CD5EF), 1):      # the rounds after the season, named as everywhere else
        new[f"studio round {k}"] = at, b"\x8d\x4c\x24\x08\xe8" + struct.pack("<i", code.STUDIO_WEEK - at - 9) + b"\xe9" + struct.pack("<i", 0x2CD66D - at - 14)
    # The Super Bowl card's place of an offence: field 0xD1 is passing + rushing + receiving, for a club the same yards twice; 0xD0 is its yards
    new["offence yards"] = 0x2CDC65, b"\xba\xd0\x00\x00\x00"
    new["offence yards of all"] = 0x2CDC89, b"\xba\xd0\x00\x00\x00"
    new["portraits kept"] = 0x28FBFE, b"\x1c"                                          # 4: four box scores in a row, seven each, before the next highlight loads
    new["logos kept"] = 0x28FC3A, b"\x14"                                              # 2: the playoff picture shows eight, four box scores sixteen
    # A defender's award: the game leaves out what is 0 and showed two rows of five. What a broadcast names, always all five:
    # tackles, sacks, interceptions, passes defended, forced fumbles (label, number, how it is written, leave out a 0).
    # No tackles for loss: the game does not count a sack as one, "20 sacks, 9 tackles for loss" cannot be.
    new["defender's numbers"] = 0xAC25F8, struct.pack("<20I", *(word for label, number, form in (
        (DEFENDER[0], 0x32, DEFENDER[4]), (DEFENDER[1], 0xB8, DEFENDER[5]), (DEFENDER[2], 0x17, DEFENDER[4]),
        (0xEA9134, 0x22, DEFENDER[4]), (DEFENDER[3], 0x11, DEFENDER[4])) for word in (label, number, form, 0)))
    new["awards end"] = 0x50F868, struct.pack("<I", code.AWARDS_END)                     # after the last award its live player goes
    # A text wider than its room gets narrower (flag 0x40 of the text), for the ESPN cards and these.  They bring the same rule and are built
    # first: then theirs stays (_Program.states).  Without it "20" in the score of a game stood as three dots.
    new["narrower"] = 0x15116C, struct.pack("<i", code.NARROW - 0x151170)
    new["loading"] = 0x15DC39, b"\xe8" + struct.pack("<i", code.WAITING - 0x15DC3E)         # the helmets stay while the highlights load
    # The three best of a game are picked and their numbers read right after it (0x15D120).  A quarterback picked for his running gets the
    # passing line, if he threw at all; the game then reads its own passing numbers.  15 idle bytes each behind 0x15BE90 and its two sisters.
    new["passer"] = 0x15D135, bytes.fromhex("e877edffff 668946fa 6690")                  # call; mov [esi-6], ax; two idle bytes; dec eax, cmp, ja stay
    new["passer 1"] = 0x15BEB1, bytes.fromhex("8a4835 8b0433 83f802 7558 84c9 eb21")      # position, kind; no runner: done
    new["passer 2"] = 0x15BEE1, bytes.fromhex("7531 8bcf 33d2 e8a4ffffff f7d8 eb21")      # no quarterback: done; did he throw (0x15BE90)?
    new["passer 3"] = 0x15BF11, bytes.fromhex("83c002 c3")                                # 2 - 1, or 2 - 0; done
    # "Sleepers" of the combine's show: five of the men ranked 97 to 160 by lot.  The game means to take each drawn man out of the pot, as it does for
    # "Top Picks", but ends that with place 63 while these begin at 96: nobody left the pot and a man could stand on the card twice.  Counted from 96 now.
    new["sleepers"] = 0x21A770, bytes.fromhex("8d42a1")                                # lea eax, [edx + 1] -> [edx + 1 - 96]
    # "Wild Card" is two words on every card, on the studio's screen and in the menus: the game's own four "Wildcard" too (the name of a game
    # before it and in its pause, the studio, the third list of rounds, "eliminated from the playoffs in the Wild Card Round"). Each has two bytes to spare.
    for k, at in enumerate((0xE6BD04, 0xE9D634, 0xEB4F6C), 1):
        new[f"wild card {k}"] = at, "Wild Card\0".encode("utf-16le")
    new["wild card round"] = 0xE895E4, "Wild Card Round. Try to improve your team in the offseason.\0".encode("utf-16le")
    return {name: (at, RETAIL_PROGRAM[name], data) for name, (at, data) in new.items()}


#: The game's own trades card as every build has it before this step: nfl2k5_b81_text_fit names the pick's year there, as trades.c does.
BENEATH_PROGRAM = {"code 0x21b702": "3d5c6ad777a88b7d2774888d3d9029c551189635e11a0c966e250e9375a01d14"}
#: hf811 (beta 81.1): the two pieces beta 81 / v0.10 shipped before the trades card named the club that gets (fill() and
#: clubs(), same size and place). They read "previous" and the build writes this revision over them in place.
PREVIOUS_PROGRAM = {"code 0x264234": "82c1c30acd841bd82d073b875e64ad74ad1417ffe2d7bc7e3bff234863ff9d3b",
                    "code 0x2ce8b0": "1ff72341bdcac97ed5d8498fb57ddc4caff24082a5c42bcd67a9f2772187d77a"}

#: nfl2k5_espn_cards: flag 0x40? then the scale 1, 1, room / width; the two far calls between them left out
CARDS_RULE = bytes.fromhex("f64374407505e9 680000803f680000803fd94358d874242451d91c24b83028aa00e8 31c0c3")


class _Program:
    """The disc's own executable: reads and writes PROGRAM, with the digest of each section it touches."""

    def __init__(self, stream):
        import os
        from . import nfl2k5_scorebug_ingame as ingame, platform_compat as io
        self.fd, self.io, self.edits, self.parts = stream.fileno(), io, _program(), {}
        entries, _ = ingame.layout.xc.parse_xdvdfs(self.fd, os.fstat(self.fd).st_size)
        start = entries["default.xbe"].byte_offset
        header = io.pread(self.fd, 0x1000, start)
        require(header[:4] == b"XBEH", "the disc has no readable default.xbe")
        base, count, table = (struct.unpack_from("<I", header, at)[0] for at in (0x104, 0x11C, 0x120))
        headers, sections = io.pread(self.fd, 0x38 * count, start + table - base), {}
        for name, (want, _retail, new) in self.edits.items():
            for index in range(count):
                _flags, va, _virtual, raw, length = struct.unpack_from("<5I", headers, 0x38 * index)
                if va <= want and want + len(new) <= va + length:
                    if index not in sections:
                        at = start + table - base + 0x38 * index + 0x24
                        sections[index] = dict(at=start + raw, body=bytearray(io.pread(self.fd, length, start + raw)), digest_at=at,
                                               digest=io.pread(self.fd, 20, at))
                    self.parts[name] = (sections[index], want - va, len(new))
                    break
            else:
                raise SportsCenterError(f"{name}: not in the executable's data")
        if self._cards_rule():                               # the ESPN cards' own way to a narrower text: neither ours to change nor to take back
            del self.edits["narrower"], self.parts["narrower"]

    def _cards_rule(self):
        """The call at "narrower" leads to the same rule in the penalty card's place (nfl2k5_espn_cards)."""
        section, at, _size = self.parts["narrower"]
        body, call = section["body"], struct.unpack_from("<i", section["body"], at)[0]
        rule = bytes(body[max(at + 4 + call, 0):][:45])
        return rule[:7] + rule[11:38] + rule[42:] == CARDS_RULE

    def bytes_of(self, name):
        section, at, size = self.parts[name]
        return bytes(section["body"][at:at + size])

    @staticmethod
    def _digest(section):
        return hashlib.sha1(struct.pack("<I", len(section["body"])) + section["body"]).digest()

    def states(self):
        good = {id(part[0]): self._digest(part[0]) == part[0]["digest"] for part in self.parts.values()}
        found = {}
        for name, (_at, retail, new) in self.edits.items():
            now = self.bytes_of(name)
            found[name] = ("foreign" if not good[id(self.parts[name][0])] else "applied" if now == new
                           else "retail" if sha(now) in (retail, BENEATH_PROGRAM.get(name))
                           else "previous" if sha(now) == PREVIOUS_PROGRAM.get(name) else "foreign")
        return found

    def write(self, name, data):
        section, at, size = self.parts[name]
        require(len(data) == size, f"{name}: wrong size")
        section["body"][at:at + size] = data
        section["digest"] = self._digest(section)
        for value, where in ((data, section["at"] + at), (section["digest"], section["digest_at"])):
            require(self.io.pwrite(self.fd, value, where) == len(value) and self.io.pread(self.fd, len(value), where) == value,
                    f"{name}: did not read back")


# ---- images ---------------------------------------------------------------------------------------------------------------------
STEP = "sportscenter_look"
TOSS = (346, 0x56050, 7968, "ef8fcf84791f9f613b63b59442af99a998f48664b2070c4689e3e96456d27f59")
DEFENDER = 0xe87a10, 0xe87a20, 0xe87a2c, 0xe87a48, 0xe8784c, 0xe878b4          # the game's words Tackles, Sacks, Interceptions, Fumbles Forced; one number whole, one with a point
RETAIL_PROGRAM = {
    "sleepers": "04fbd804c9ca1c1de9a5b27345aa1758097c8e0ec8c4edf1ff7b3a6dbd99fc72",
    "narrower": "26782d7417aa082661b858beffc0252caa37f31bf7c310cb09f56d108b57f8ba",
    "wild card 1": "e6b42540e90a8ad4f52ca7e8ee7414281657cff576a3e6d7580105c75757a066",
    "wild card 2": "e6b42540e90a8ad4f52ca7e8ee7414281657cff576a3e6d7580105c75757a066",
    "wild card 3": "e6b42540e90a8ad4f52ca7e8ee7414281657cff576a3e6d7580105c75757a066",
    "wild card round": "ee9db74d6489f8acc9ad8d27e38729f1a4a7c9a8de70bcadcfa08429a10fdbf4",
    "defender's numbers": "7e5b70274d84253716752bfb7f9baa09d50e176a00b2acb0a10ecae903cc48b1",
    "studio week": "72b803761f91fa72ddb0ad8f0cef58bd4573a60a6b479bd168cea18a67fa7488",
    "studio round 1": "da80b4b83a73effdb486c56bef4eec44fef11f51a427836c356dcd01f0832229",
    "studio round 2": "fb156f97bcb18c95674ff06a93c8bcf223f9fa3b7eec85e57fe41aa4c0ab0281",
    "studio round 3": "2279a78acde54693e9a393c56bc126b27a9e834d75ebe4436904dc559551495f",
    "studio round 4": "5ca0e3c1e8c3ffbc86e3ae52fdb90029b8a0578264dc1bd177fb7299f5c6aa60",
    "studio round 5": "6e4f607ff3dae96e805c3609252d145242e55a127d14ab3dffcd192c2d97d1ed",
    "offence yards": "19cdecd154cabeed6f9d3712ff28f90e015cf2837f94710751eb1d034d54857a",
    "offence yards of all": "19cdecd154cabeed6f9d3712ff28f90e015cf2837f94710751eb1d034d54857a",
    "wide studio": "aaee25d3cdd493b8d818ebe7594f59fcef1ded022be06748c1c5db0078714568",
    "wide preseason studio": "95c2c04a631e340ea4dc66fdd772d254e1f4fef7670af9f438b7a7ff0a95889d",
    "wide opening": "13434c6deaebbf79166e88126f3616a14a40b3e1299333b25532844097f3046c",
    "code 0x263e90": "3c92d567e62749b8aaf114a8d27b666e9fdfa24f190c4982c9363b38cfd50ed3",
    "code 0x264130": "975884684b8de500f7174ee36cd1432452eb0d46ccd1c4959a1dabd627564ace",
    "code 0x264234": "a09df5beeaf57ab8cfc8260c1a0df1b2c12f43b0c859c54b5aa4998d7d8a611d",
    "code 0x2ce1b0": "9315f043bfa7eb40d32612a004dec27674d54aac2564856df14dc187c388de66",
    "code 0x2ce300": "4de9d4b669812e1623b915c4952949324c92c8bd62f1a9da8be099115b4a8d96",
    "code 0x220ac0": "1b884240ab39db9bcb79d0f17f60df91657129939eb10ffb80617479daef4082",
    "code 0x220b30": "6fd57803d72988389bf982df6370c2d434b6f022f27b00e4387c2e82b3acc164",
    "code 0x220d86": "d5b268a8b2787f5ff4d74c281557865576eb15171af9d6ea43ec82565cb369a0",
    "code 0x220dd8": "e70ed0cd9f440230942e4db13d21937fc1d1fa6e2cf2e8cbaaef231fd7a11953",
    "code 0x220e8f": "8ac5dc7a18759d5320aca9ee6d01b91e14e6a55820c416ba5a0779329b9f8356",
    "code 0x21f060": "db9baea5bc42dcc4ef195b08814732dbb48d3843081c73bcc8bd98ce7e6874dc",
    "code 0x21f250": "4636fffac37302d580d7d50ae6d42a429471101cb6af912644ace6d2ae39d6d9",
    "code 0x15ef00": "a60d9e1868d6b5e227cdbb6012daf8d6597263b360973a348c4e109a7029b802",
    "code 0x15f020": "26bac2e298a53a6ac674625e50d137820e58ef20222c41d0090880c600dba7b1",
    "code 0x15f2e0": "6b4599711181bde4e9fbf25e7d26ad4a57339b5541afc4cba9dc1f424625226b",
    "code 0x15f790": "1d82bd54b508c6ccf0c3af5ee5d3caf74a84ca0fd4f6ff101ccd873d297976be",
    "code 0x15fb20": "d20a195b06dc1fe7b5873a7268e8aa5177fb8f3208afdbc03c461a02b118f835",
    "code 0x21b0e0": "6508510eb26af5d75f6d2e72f9e35bece8bc0bcde44157841d3e06100488f644",
    "code 0x21b450": "9b60310e481c15de6c3a09e16ab9f0356add0eed1f547da9068e4cdbdcd5b93e",
    "code 0x21b702": "833f210228eb91208a9bd32646abe76c5808c87592ae8458d6259b52f9efc77f",
    "code 0x2cd930": "eda9365a97d7ed63d0bbc8db0ea681436c2d90009d42fc0f4e3821d221fedb75",
    "code 0x2cdad0": "b9432cfeff95af22764c3d3cd80b39d205de96bc6b12fd74a8b53d8d90939d01",
    "code 0x2cdd20": "8dc02a4c9cff0506d36e724ddbbd7d5ba3246b963bc02137084d389c3295059d",
    "code 0x2cf9a0": "9b0be4091ccaedb5e4ae6e4e402fbbad35bf325a76ab77121d6c56d4718db1a6",
    "code 0x2ce780": "c688fb402e8798c5f0a3d88c01eabdd15b599788cb274faa38f1d5b161862dcd",
    "code 0x2ce8b0": "7ffc71721c46824c8e49d22a213de348d3de95aa729e3c1d4a7a2d4ff71b916f",
    "code 0x15ec40": "8332dc58df18b45f49f9f6673f2a1da5288e30fa8c04225f9de774635c92f5e6",
    "code 0x160780": "4f5431425c0d509cd7e841d9dbd03f62bb01820468996cd94f375d3166d9abd2",
    "code 0x160850": "e072b3bb481b29244cecffabfc8f0509e6b3715376cb7e32dd9a83109bc66c8b",
    "code 0x2208a0": "9e8357ed2d62a73098ee4d696dc0091341302a439f735efc7cd6351d20ef6c21",
    "code 0x1514c0": "40dc71afd6371d2ab73c4ef3890e463fa128b5212a71d2f2dc9ddad47f89ce74",
    "code 0x15f0e0": "bb033ac7a0ba40a20ee156133917428e9e04c1b0df9c4caef1404cbf06a48771",
    "code 0x151400": "9917b52b747b4b6d8fe0c8837c55e05da996da6409963d94e000375b95b7bb4b",
    "code 0x15bf41": "40f0d021fa824f3b40dc646f67479997734d273d9121690b6f042c512df3a838",
    "code 0x15bf65": "19f3c2045194c5d2e45451e3dfe6a203b5e240aec5a2400a92cdb425c3331137",
    "code 0x15bf85": "19f3c2045194c5d2e45451e3dfe6a203b5e240aec5a2400a92cdb425c3331137",
    "camera": "083bc6522cd5f34055bb622f4a2a769a2ab8b2cfa90874087fe257922d188605",
    "portraits kept": "e52d9c508c502347344d8c07ad91cbd6068afc75ff6292f062a09ca381c89e71",
    "logos kept": "dbc1b4c900ffe48d575b5da5c638040125f65db0fe3e24494b76ea986457d986",
    "awards end": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "code 0x28f650": "522ef49d133b5af66088ec68118619ed5d4fc0725d14301eb08adddddbafe2df",
    "code 0x28f750": "6461118c061d0acde907752def4938f511ed888f8b3ed5b55b4cc2f78bf59cf2",
    "loading": "35afab00c7e640e5935a5d3315d305771872de05e77756c8f26aa1a8298e1b83",
    "passer": "c4c4bc19bbb773336ca44ab9d360d4f6d376e68cc4d5a34eea2e6406744e628d",
    "passer 1": "40f0d021fa824f3b40dc646f67479997734d273d9121690b6f042c512df3a838",
    "passer 2": "40f0d021fa824f3b40dc646f67479997734d273d9121690b6f042c512df3a838",
    "passer 3": "e61d6a793b42951d4e466a18683567c9011cd840b03559c0cc9e94c761995098",
}
# SHA-256 of the ten cards: the original, the new ones on a 16:9 and on a 4:3 disc
PINS = (
    "eb1c9217e903986340af4b35656e9d04c0b2eaa0a969f60440a7ab51b8f2d2f1",
    "70d833b395d8f410ff6b508e54bcf295b1c58557522a4cb48e69aeebf22a693e",
    "bb6d90a13e389abff122be5ecd5d3598f58207159e67c48fef1755e071c78ca0",
)
#: The show's cards as a finished build leaves them before this step: the two header widths of nfl2k5_b81_text_fit, the helmets of
#: nfl2k5_espn_wipes_boards, both. The new cards replace these scenes whole and are made from the source disc's original ones.
BENEATH = (
    "fe5dfc47aa04c5274d21f986e163c7224c06151c1496da0daec0a7efeb334a56",
    "b784a49b28dbd3d0731762d3c63656172b7da3da50c921c2a083b4eda97d1c47",
    "fc95ba39de678f2f16d813285b188b01f7f075a55f961c3afd089cd71556122e",
)
#: our helmets (scene at HELMETS_AT), 16:9 and 4:3; nfl2k5_espn_wipes_boards takes them for its own
HELMETS_AT, HELMETS_SIZE = 0x54030, 79344
HELMETS_PINS = ("0971a296a9f6ebeea88feaa8b4dda60a1e145417acb90d7ad9038ccb5a7d2549", "a4a6261fc7296e05d08745c4ce0ecc95dffcd6127c603a1e83c133d7d769d2a6")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _image(path, **options):
    from . import nfl2k5_espn_wipes_boards as wipes
    return wipes._outer_image()(path, **options)


def _states(archive):
    """name -> (state, offset, bytes) of the scenes: the cards, the opening, the anchor's studio, a trophy."""
    found = {}
    for name, outer, at, size, pins in (("cards", OUTER, 0, REGION, PINS), ("opening", studio.OUTER, studio.OPENING_AT, studio.OPENING_SIZE, studio.OPENING_PINS),
                                        ("studio", studio.OUTER, 0, studio.SIZE, studio.PINS),
                                        ("trophy", studio.TROPHY_OUTER, studio.TROPHY_AT, studio.TROPHY_SIZE, studio.TROPHY_PINS)):
        entry = archive.entries[outer]
        require(entry.size >= at + size, f"the show's file is too short ({name})")
        span = archive.read(entry.virtual_offset + at, size)
        digest = sha(span)
        found[name] = ("retail" if digest == pins[0] or name == "cards" and digest in BENEATH else "applied" if digest in pins[1:] else "foreign", entry.virtual_offset + at, span)
    state, at, span = found["trophy"]
    if state == "retail" and _trophy_parts(archive) is None:                 # nothing to make the new one from: it stays
        found["trophy"] = ("foreign", at, span)
    return found


#: These hold only pictures and colours: on a disc of another mod they stay as they are, and the step says so.  The cards and the program
#: belong together, so there anything unexpected still refuses.
KEEPABLE = {"opening": "the opening", "studio": "the studio", "trophy": "the Rushing Title trophy"}


def _state(rows):
    """One state for the disc; a kept picture of another mod does not count."""
    return {row[0] for name, row in rows.items() if not (row[0] == "foreign" and name in KEEPABLE)}


def _trophy_parts(archive):
    """The football trophy's stand and the two men of the awards page, or None when the disc has others."""
    found = []
    for outer, at, size, pin in ((studio.TROPHY_OUTER, studio.STAND_AT, studio.TROPHY_SIZE, studio.STAND_PIN), (studio.MEN_OUTER, studio.MEN_AT, studio.MEN_SIZE, studio.MEN_PIN)):
        entry = archive.entries[outer]
        found.append(archive.read(entry.virtual_offset + at, size) if entry.size >= at + size else b"")
        if sha(found[-1]) != pin:
            return None
    return found


def _toss(*paths):
    """The original coin toss scene; the modern pop-ups lay it out anew, so the source disc is asked too."""
    outer, at, size, digest = TOSS
    for path in filter(None, paths):
        with _image(path) as archive:
            span = archive.read(archive.entries[outer].virtual_offset + at, size)
        if sha(span) == digest:
            return span
    raise SportsCenterError("the original coin toss scene is needed (the source disc)")


def image_status(path):
    """retail / applied / previous / mixed / foreign over the scenes and the program. "previous": everything this look's, but
    pieces of the program as beta 81 / v0.10 shipped them (apply_to_image writes this revision over them in place)."""
    with _image(path) as archive:
        states = _state(_states(archive))
    with open(path, "rb") as stream:
        states |= set(_Program(stream).states().values())
    if "foreign" in states:
        return "foreign"
    if states == {"applied", "previous"} or states == {"previous"}:
        return "previous"
    return states.pop() if len(states) == 1 else "mixed"


def _change(path, wanted, new_scene, new_program):
    """Bring every scene and the program to ``wanted``; anything unexpected refuses before the first byte is written."""
    with open(path, "r+b") as stream, _image(path, writable=True) as archive:
        program, states = _Program(stream), _states(archive)
        kept = [name for name, row in states.items() if row[0] == "foreign" and name in KEEPABLE]
        strange = [name for name, state in (*program.states().items(), *((name, row[0]) for name, row in states.items() if name not in kept)) if state == "foreign"]
        require(not strange, f"SportsCenter is neither the original nor this look ({', '.join(strange)}); rebuild from a supported source")
        parts = _trophy_parts(archive) if "trophy" not in kept and wanted == "applied" and states["trophy"][0] == "retail" else None
        plan = [(name, at, before, studio.compile_trophy(before, *parts) if name == "trophy" and parts else new_scene(name, before)) for name, (state, at, before) in states.items() if state != wanted and name not in kept]
        for name, _at, before, after in plan:
            require(len(after) == len(before) and sha(after) in PINS + studio.PINS + studio.OPENING_PINS + studio.TROPHY_PINS, f"{name}: the new scenes differ from their pins")
        old, written = {name: program.bytes_of(name) for name in program.parts}, []
        try:
            for name, at, before, after in plan:
                written.append((at, before))
                require(archive.write(at, after) == len(after) and archive.read(at, len(after)) == after, f"{name}: read-back differs")
            for name in program.parts:
                program.write(name, new_program(program, name))
        except BaseException:
            for at, before in reversed(written):
                archive.write(at, before)
            for name, data in old.items():
                program.write(name, data)
            raise
    require(image_status(path) == wanted, "SportsCenter failed its read-back")
    receipt = dict(step=STEP, state=wanted, scenes=list(SCENES), archive_growth=0)
    if kept:
        receipt["kept"] = kept
        receipt["user_notes"] = [f"SportsCenter: {' and '.join(KEEPABLE[name] for name in kept)} stayed as on your disc, because another mod changed {'it' if len(kept) == 1 else 'them'}."]
    return receipt


def apply_to_image(target, *, source=None, widescreen=True):
    """Build only: ``target`` is the caller's own output copy, ``source`` a disc with the original coin toss scene (needed only
    when the cards are still to be made: a v0.10 disc, whose cards are this look's already, updates without it)."""
    def cards_of(before):
        toss = _toss(target, source)
        for path in (None, target, source):
            if path is not None:
                with _image(path) as archive:
                    before = _states(archive)["cards"][2]
            if sha(before) == PINS[0]:
                return compile_region(before, toss, widescreen)
        raise SportsCenterError("the show's original cards are needed (the source disc)")
    return _change(target, "applied", lambda name, before: cards_of(before) if name == "cards" else
                   studio.compile_opening(before) if name == "opening" else studio.compile_studio(before),
                   lambda program, name: program.edits[name][2])


def revert_image(target, retail_source):
    """Exact restore from a retail source."""
    with _image(retail_source) as archive, open(retail_source, "rb") as stream:
        retail, source = _states(archive), _Program(stream)
    require({*source.states().values(), *(row[0] for row in retail.values())} == {"retail"}, "the source is not the original")
    return _change(target, "retail", lambda name, _before: retail[name][2], lambda _program, name: source.bytes_of(name))
