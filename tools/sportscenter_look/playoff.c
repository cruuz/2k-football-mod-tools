/* Playoff picture, one page a conference: 0x220B30 (every frame) and 0x220C50 (drawing). */
#include "pages.h"
#define CARD (*AT(0xC14388, Card **))
#define PASSED (*AT(0xC146A4, float *))
#define ORDER (*AT(0xC146A0, Club ***))                                     /* the page's eight clubs, best first */

static Club *FAST clubs(int at) { return ORDER[at]; }
static const Cast cast = {clubs, 0};

int STD playoff_update(float passed)
{
    PASSED += passed;
    if (CARD)
        dress(CARD, passed, &cast);
    return button(12) || talking() || PASSED < *AT(0x4E63A8, float *);
}

/* Eight rows of name, W, L, T and what the club has reached; the conference. */
static const U ids[41] = {
    0x9A236AF3, 0xB10E3930, 0xA8150871, 0xE7549EB6, 0xFE4FAFF7, 0xD562FC34, 0xCC79CD75, 0x4BE1D1BA,
    0x148FA4C0, 0x3FA2F703, 0x26B9C642, 0x69F85085, 0x70E361C4, 0x5BCE3207, 0x42D50346, 0xC54D1F89,
    0x7B416D5A, 0x506C3E99, 0x49770FD8, 0x0636991F, 0x1F2DA85E, 0x3400FB9D, 0x2D1BCADC, 0xAA83D613,
    0xD0207AEE, 0xFB0D292D, 0xE216186C, 0xAD578EAB, 0xB44CBFEA, 0x9F61EC29, 0x867ADD68, 0x01E2C1A7,
    0xC2FF8CC9, 0xE9D2DF0A, 0xF0C9EE4B, 0xBF88788C, 0xA69349CD, 0x8DBE1A0E, 0x94A52B4F, 0x133D3780, 0x200,
};

static void FAST fill(int at)
{
    int row = at & 7, column = at >> 3, seven = LAST_WEEK == 17;
    Club *club = ORDER[row];
    const void *what;
    if (column == 5)
        what = AT(0xC146B0, Club **) == ORDER ? "AFC" : "NFC";
    else if (!club)
        return;
    else if (!column)
        what = NICKNAME(club);
    else if (column < 4) {
        say(AT(0xE8B998, W *), season_count(club, column - 1), 0, 0);
        return;
    } else if (row >= 6 + seven)
        what = week_now() == LAST_WEEK ? AT(0xE87E18, W *) : AT(0xE87E44, W *); /* "Better Luck Next Year", "On The Bubble" */
    else if (MARK(club, 3))
        what = seven ? "#1 Seed / Bye" : AT(0xE87D9C, void *);
    else if (MARK(club, 2) && !seven)
        what = AT(0xE87DBC, W *);
    else if (MARK(club, 1))
        what = AT(0xE87DDC, W *);
    else if (MARK(club, 0))
        what = AT(0xE87DFC, W *);
    else
        return;
    say(what, 0, 0, 0);
}

void playoff_draw(void)
{
    write(CARD, ids, 41, fill);
}
