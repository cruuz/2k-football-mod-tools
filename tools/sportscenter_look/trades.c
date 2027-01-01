/* The biggest trade of the week: 0x21B450 (every frame) and 0x21B5F0 (drawing). */
#include "pages.h"
typedef struct { int man; U what; int year; } Item;                         /* a man, or a round and the season's number */
typedef struct { Club *club; Player *best; Item item[3]; int count; } Side; /* a club and what it GAVE (see below) */
#define SIDES AT(0xC12F70, Side *)
#define CARD (*AT(0xC12F60, Card **))
#define PASSED (*AT(0xC12F64, float *))

/* The game files each news row of a trade under the club the man or pick leaves (the trade executor 0x2BC670 posts the
   rows of its first side with the first club, those of its second side with the second; the ticker reads them so too).
   So side k holds what club k gave, and the other club gets it: half k shows side k's men and picks under the other
   club's name, logo and colour (hf811, beta 81.1: the card named the giver "gets").
   0 1 the clubs, 2 3 the same where no man with a photo stands for the trade. */
static Club *FAST clubs(int at) { return PICTURED(SIDES[at & 1].best, at > 1) ? 0 : SIDES[~at & 1].club; }
static Player *FAST men(int at) { return SIDES[at].best; }
static const Cast cast = {clubs, men};

int STD trades_update(float passed)
{
    turn(&CARD, passed, &cast);
    return button(12) || talking() || PASSED < *AT(0x4E63A8, float *);
}

/* 0 1 "Bills get" (the club that gets this half's men and picks), then what: three lines a side, then the small line below each. */
static void FAST fill(int at)
{
    Side *side = SIDES + (at & 1), *other = SIDES + (~at & 1);
    Item *of;
    int k;
    at >>= 1;
    __asm__ volatile(".fill 2, 1, 0x90");                                 /* this piece is as long as it was, so every other keeps its place */
    if (!side->club || !other->club)                                       /* a trade has two clubs: the one that gave, the one that gets */
        return;
    if (!at) {
        say("%s get", (U)NICKNAME(other->club), 0, 0);
        return;
    }
    k = (at - 1) % 3;
    if (k >= side->count)
        return;
    of = side->item + k;
    if (of->man && at < 4)
        full_name((Player *)of->what);
    else if (of->man)
        copy(words, role((Player *)of->what));
    else if (at < 4)
        /* year 0 = the draft at the end of this season, in the spring after it; the game's own line names the first season, in every season. */
        say("%d round %d pick", of->year + 1 + *AT(0xE576B8, int *) + *AT(0x21B6FE, int *), of->what, 0);
    else
        say("from the %s", (U)NICKNAME(side->club), 0, 0);
}

void trades_draw(void)
{
    write(CARD, 0, 0, fill);
}
