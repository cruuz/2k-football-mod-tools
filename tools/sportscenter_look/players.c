/* Primetime players: 0x2CE300 (every frame) and 0x2CE4A0 (drawing).  All four of a list at once. */
#include "pages.h"
#define CARD (*AT(0xC8EAD8, Card **))
#define PASSED (*AT(0xC8EADC, float *))
#define LIST (*AT(0xC8EAE0, int *))

static Entry *FAST who(int at)
{
    static const Entry nobody;
    return at < entries(LIST) ? entry(LIST, at) : (Entry *)&nobody;
}

/* From 4 on: the club of a man without a photo. */
static Club *FAST clubs(int at) { return PICTURED(who(at & 3)->man, at > 3) ? 0 : who(at & 3)->club; }
static Player *FAST men(int at) { return who(at)->man; }
static const Cast cast = {clubs, men};

int STD players_update(float passed)
{
    PASSED += passed;
    if (CARD)
        dress(CARD, passed, &cast);
    return button(12) || talking() || PASSED < *AT(0x4E41A8, float *);
}

/* Words for what the game shortens or gets wrong ("22 completion", "1 fum rec"): its number of the thing, one, several.
   The first LONG are too long for large letters. */
#define LONG 6
static const struct { U what; const char *form; } things[] = {
    {0x18, "%d kick return%s"}, {0x2A, "%d punt return%s"}, {0x3C, "%d kick return TD%s"}, {0x41, "%d punt return TD%s"},
    {0x4B, "%d kick return yard%s"}, {0x4D, "%d punt return yard%s"},
    {0x12, "%d fumble%s rec."}, {0x17, "%d interception%s"}, {0x23, "%d attempt%s"}, {0x2E, "%d catch%s"}, {4, "%d completion%s"}, {3, "%d carr%s"},
};

typedef struct { U what; float many; } Thing;
static Thing *FAST thing(Entry *of, int row)
{
    int first = of->rest[0];
    return (Thing *)of + row + (row < first ? 2 : 6 - first);
}

/* Completions with the passes thrown right after them are one line, "22 of 31". */
static int FAST joined(Entry *of, int row, int rows) { return row + 1 < rows && thing(of, row)->what == 4 && thing(of, row + 1)->what == 0x23; }

/* Line `row` of a man; answers how many lines he has, 4 more if one of them is long. */
static int STD line(int man, int row)
{
    Entry *of = who(man);
    int at, k, lines = 0, more = 0, rows = of->rest[0] + of->rest[1];
    for (at = 0; at < rows; at++, lines++) {
        Thing *it = thing(of, at);
        int many = it->many, pair = joined(of, at, rows);
        if (lines == row)
            entry_line(words, LIST, man, at);
        for (k = 0; k < 12; k++)
            if (it->what == things[k].what) {
                if (k < LONG)
                    more = 4;
                if (lines == row)
                    say(things[k].form, many, (U)(many == 1 ? it->what == 3 ? L"y" : L"" : it->what == 3 ? L"ies" : it->what == 0x2E ? L"es" : L"s"), 0);
            }
        if (pair && lines == row)
            say("%d of %d", many, (int)thing(of, at + 1)->many, 0);
        at += pair;
    }
    return lines + more;
}

/* How his club's game ended. */
static void FAST result(Club *of)
{
    int week = week_now(), at;
    for (at = 0; at < games(week); at++) {
        int away = visitor(week, at) == of, own = (away ? visitor_score : home_score)(week, at), other = (away ? home_score : visitor_score)(week, at);
        if (away || home(week, at) == of) {
            say(own > other ? "%d-%d win over %s" : own < other ? "%d-%d loss to %s" : "%d-%d tie with %s", own, other,
                (U)NICKNAME((away ? home : visitor)(week, at)));
            return;
        }
    }
}

/* First names, names, positions, results; three large lines or five small ones a man. */
static const U ids[48] = {
    0x100, 0x101, 0x102, 0x103,
    0xDA453906, 0xF1686AC5, 0xE8735B84, 0xA732CD43,
    0x110, 0x111, 0x112, 0x113, 0x120, 0x121, 0x122, 0x123,
    0x130, 0x131, 0x132, 0x133, 0x134, 0x135, 0x136, 0x137, 0x138, 0x139, 0x13A, 0x13B,
    0x94D4DC7A, 0xBFF98FB9, 0xA6E2BEF8, 0xE9A3283F, 0xADAC713A, 0x868122F9, 0x9F9A13B8, 0xD0DB857F, 0xBA8415FA, 0x91A94639,
    0x88B27778, 0xC7F3E1BF, 0xDF5D2BBA, 0xF4707879, 0xED6B4938, 0xA22ADFFF, 0xC8754F7A, 0xE3581CB9, 0xFA432DF8, 0xB502BB3F,
};

static void FAST fill(int at)
{
    int number = at & 3, row = at / 4;
    Player *man = who(number)->man;
    if (!man)
        return;
    if (row < 2)
        copy(words, row ? last_name(man->last) : man->first);
    else if (row == 2)
        copy(words, role(man));
    else if (row == 3)
        result(who(number)->club);
    else if ((line(number, -1) < 4) == (row < 7))
        line(number, row < 7 ? row - 4 : row - 7);
}

void players_draw(void)
{
    write(CARD, ids, 48, fill);
}
