"""Offers as the game itself opens them (0x323140, 0x347890), and its old page's own words for them (0x347090 ours, 0x346FD0 his)."""

import struct

SIGN, OFFER = 0x557B2C, 0x557DBC


def open_offer(m, man, kind, flag, club=None):
    rec = m.call(0x323140, ecx=man, edx=club or m.club, args=(flag, kind, 0, 0, 0), budget=20_000_000)
    if rec:
        m.call(0x347890, ecx=rec, budget=20_000_000)
        m.put(0xCB8C3C, 1)
        interest(m, rec)
    return rec


def interest(m, rec):
    """What 0x347210 does on every picture of the old page after a change: his interest, held between 0 and 99."""
    m.put(0xCB8C38, 0)
    m.call(0x3232A0, ecx=rec, edx=0xCB8C38, args=(0,), budget=20_000_000)
    v = m.get(0xCB8C38)
    m.put(0xCB8C38, 0 if v > 1 << 31 else min(v, 99))
    m.uc.mem_write(0xCB8C48, struct.pack("<f", m.get(0xCB8C38) / 30))
    return m.get(0xCB8C38)


def old_words(m):
    """The eight fields of the old page, by its own functions."""
    out = []
    for fn in (0x347090, 0x346FD0):
        for row in range(4):
            at = m.alloc(128)
            m.uc.mem_write(at, bytes(128))
            m.call(fn, ecx=0, edx=row, args=(at, 0, 0), budget=1_000_000)
            out.append(m.text_at(at).upper())
    return out


def free_agents(m):
    table = m.get(0xB72918)
    men = [m.get(table + 4) + 0x54 * i for i in range(m.get(table))]
    signed = {p for t in range(32) for p in m.roster(m.team(t))}
    free = [p for p in men if p not in signed and m.uc.mem_read(p + 0x35, 1)[0] < 17 and m.get(p + 0x24)]
    return sorted(free, key=lambda p: -m.uc.mem_read(p + 0x3B, 1)[0])


def cases(m):
    mine = m.roster(m.club)
    last = [p for p in mine if m.get(p + 0x24) & 15 == 1] or mine
    for name, page, man, kind, flag, row in (("sign", SIGN, last[0], 1, 0, 0), ("sign2", SIGN, last[-1], 1, 0, 2),
                                             ("rivals", OFFER, free_agents(m)[0], 4, 1, 3), ("rivals7", OFFER, free_agents(m)[40], 4, 1, 1)):
        rec = open_offer(m, man, kind, flag)
        if not rec:
            print(name, "no offer possible")
            continue
        if kind == 4:                                # two clubs bid the way the game writes a bid of its own
            for t in (5, 11):
                m.call(0x323140, ecx=man, edx=m.team(t), args=(1, 4, 0, 0, 0), budget=20_000_000)
        print(name, m.text_at(m.get(man + 0x10)), m.text_at(m.get(man + 0x14)), "|", " / ".join(old_words(m)))
        yield name, page, row
