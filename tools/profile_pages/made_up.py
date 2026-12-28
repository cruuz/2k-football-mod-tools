"""Made-up VIPs for the pictures and the tests: record(...) and history(...) give the two blocks of a save (0x1278 and 0x3E78 bytes).

No real person's save is part of the project. The sums hold as in the game: completions within attempts, zones add up.
"""
import random
import struct

NONE, PLAYED, MOST = "none", "played", "most"


def record(name, kind=PLAYED, seed=1):
    rnd, u = random.Random(seed), bytearray(0x1278)
    u[4:4 + 2 * len(name)] = name.encode("utf-16le")
    if kind == NONE:
        return bytes(u)
    put = lambda at, v: struct.pack_into("<f" if isinstance(v, float) else "<I", u, at, v)
    share = lambda a, b: float(a) / b if b else 0.0
    big = kind == MOST
    games = 999 if big else rnd.randrange(3, 60)
    won = rnd.randrange(games + 1)
    ties = min(games - won, rnd.randrange(3))
    for at, v in zip((0x1228, 0x122C, 0x1230), (won, games - won - ties, ties)):
        put(at, v)
    carries = [rnd.randrange(3, 9) * games for _ in range(4)]
    yards = [c * rnd.randrange(2, 7) + rnd.randrange(9) for c in carries]
    tried = [rnd.randrange(1, 6) * games for _ in range(9)]
    caught = [rnd.randrange(t + 1) for t in tried]
    if big:
        tried, caught = [99999] * 9, [99999] + [rnd.randrange(99999) for _ in range(8)]
    for i in range(4):
        put(0xFC4 + 4 * i, carries[i])
        put(0xFD4 + 4 * i, yards[i])
    for i in range(9):
        put(0xFF0 + 4 * i, tried[i])
        put(0x1020 + 4 * i, caught[i])
    a, c, r, ry, py = sum(tried), sum(caught), sum(carries), sum(yards), sum(caught) * 11
    tr, tp = games * 2 + rnd.randrange(9), games * 2 + rnd.randrange(9)
    if big:
        tr, tp, py = 12345, 12345, 1234567
    allowed = [games * rnd.randrange(60, 160), games * rnd.randrange(120, 300)]
    for at, v in {0xF10: 7 * (tr + tp) + 3 * games, 0xF14: ry + py, 0xF18: ry, 0xF1C: py, 0xF20: games * rnd.randrange(8, 38), 0xF24: sum(allowed),
                  0xF28: allowed[0], 0xF2C: allowed[1], 0xF34: r, 0xF38: share(ry, r), 0xF3C: a, 0xF40: c, 0xF44: share(c, a), 0xF48: tr,
                  0xF4C: tp, 0xFBC: r, 0xFC0: a + 2 * games}.items():
        put(at, v)
    for tries_at, tries in ((0xF70, 9 * games), (0xF7C, games)):
        made = rnd.randrange(tries + 1)
        put(tries_at, tries)
        put(tries_at + 4, made)
        put(tries_at + 8, share(made, tries))
    for at in (0xF88, 0xF98):
        fg, td = rnd.randrange(2 * games), rnd.randrange(3 * games)
        trips = fg + td + rnd.randrange(games)
        for k, v in enumerate((trips, fg, td, share(fg + td, trips))):
            put(at + 4 * k, v)
    return bytes(u)


def history(name, kind=PLAYED, seed=1):
    rnd, h = random.Random(seed + 1000), bytearray(0x3E78)
    h[0x14:0x14 + 2 * len(name)] = name.encode("utf-16le")
    if kind == NONE:
        return bytes(h)
    word = lambda at, v: struct.pack_into("<H", h, at, v)
    offense, defense = (65535, 65535) if kind == MOST else (rnd.randrange(300, 6000), rnd.randrange(300, 6000))
    word(0xDF6, offense)
    word(0xDFA, defense)
    for at, most in {0xDF8: offense, 0xDFC: defense, 0xE00: offense, 0xE02: defense, 0xE22: offense, 0xE20: defense}.items():
        word(at, rnd.randrange(most + 1))
    for at in range(0xE04, 0xE0A, 2):                                       # audible and motion counts
        word(at, rnd.randrange(offense // 4))
    for at in range(0xE0A, 0xE1A):                                          # pass rush moves: bytes
        h[at] = rnd.randrange(256)
    for at in range(0xE1A, 0xE2A, 2):
        if at not in (0xE20, 0xE22):
            word(at, 65535 if kind == MOST else rnd.randrange(500))
    for at in range(0xE3A, 0xE3A + 22, 2):                                  # hot routes
        word(at, rnd.randrange(60))
    for at in range(0xE6A, 0xE90, 2):                                       # shifts
        word(at, rnd.randrange(60000 if kind == MOST else 900))
    for at in range(0x10C2, 0x10C2 + 0x1000):                                # moves with the ball, by the kind of runner and place
        h[at] = rnd.randrange(256)
    return bytes(h)


LONGEST = "WWWWWWWWWWWW"                 # the game keeps twelve letters (0x1926B0)
