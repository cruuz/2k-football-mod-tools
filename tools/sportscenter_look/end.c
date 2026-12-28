/* The sign-off, what comes next week: 0x2CF9A0 (every frame) and 0x2CF9F0 (drawing). */
#include "pages.h"
#define CARD (*AT(0xC8EDB0, Card **))
#define STORY(row) (AT(0xC8EDB8, W *) + 0x82 * (row))                       /* three sentences of the game's own */
#define CITY(club) (*(W **)((char *)(club) + 0x138))
#define clubs_in_league AT(0xC6430, int (*)(void))
#define club_at AT(0xC4C50, Club *FAST (*)(int))
#define LONG 30                                                             /* longer sentences stand in two lines */

/* Where a name stands in a sentence, as a word of its own; else 999. */
static int FAST place_in(const W *story, const W *name)
{
    int at, k;
    if (*name)
        for (at = 0; story[at]; at++) {
            for (k = 0; name[k] && story[at + k] == name[k]; k++)
                ;
            if (!name[k] && (U)((story[at + k] | 32) - 'a') > 25)
                return at;
        }
    return 999;
}

/* The club a sentence names first.  Two clubs of one city: none. */
static Club *FAST find_club(int row)
{
    const W *story = STORY(row);
    int first = 999, k;
    Club *of = 0;
    for (k = 0; k < clubs_in_league(); k++) {
        Club *club = club_at(k);
        int at = place_in(story, NICKNAME(club)), city = place_in(story, CITY(club));
        if (city < at)
            at = city;
        if (at < first)
            first = at, of = club;
        else if (at < 999 && at == first)
            of = 0;
    }
    return of;
}

#define FOUND AT(0xC39EA0, Club **)                                         /* asked once, when the page comes */
static Club *FAST clubs(int row) { return FOUND[row]; }
static const Cast cast = {clubs, 0};

static void __attribute__((noinline)) find_clubs(void)
{
    int row;
    for (row = 0; FRESH == 1 && row < 3; row++)
        FOUND[row] = find_club(row);
}

int STD end_update(float passed)
{
    find_clubs();
    turn(&CARD, passed, &cast);
    return button(12) || talking();
}

/* Three texts a sentence: alone in the middle, or the upper and the lower half. */
static void FAST fill(int at)
{
    const W *story = STORY(at / 3);
    int length = 0, cut = 0, k;
    at %= 3;
    while (story[length])
        length++;
    if ((length <= LONG) != !at)
        return;
    if (at)
        for (k = 0; k < length; k++)                                        /* the space nearest to the middle */
            if (story[k] == ' ' && (2 * k < length || !cut || 2 * (k - length / 2) < length - 2 * cut))
                cut = k;
    if (at == 2)
        story += cut + 1;
    for (k = 0; story[k] && (at != 1 || k < cut); k++)
        words[k] = story[k];
    words[k] = 0;
}

/* The game counts on after the last week ("Players for Week 19"): from there on the round's name stands in the sentence. */
static __attribute__((noinline)) void FAST name_round(W *story)
{
    W *at;
    int n, k;
    for (at = story; *at; at++) {
        if (PRESEASON && at[0] == 'k' && at[1] == ' ' && (U)(at[2] - '1') < 9 && at[-5] != 'n') {       /* not "Preseason Week" yet; the next row, or the season's first week */
            n = week_now() + 1;
            at[-3] = 0;
            n = n < PRESEASON_WEEKS ? preseason_week(n) : 0;
            say("%s%s", (U)story, (U)(n ? L"Preseason Week " : L"Week "), 0);
            for (k = 0; words[k]; k++)
                ;
            words[k++] = '0' + (n ? n : 1);
            copy(words + k, at + 3);
            for (n = 0; (story[n] = words[n]); n++)
                ;
            return;
        }
        n = at[0] * 10 + at[1] - '0' * 11 - LAST_WEEK - 1;                  /* such weeks have two digits */
        if (at[-2] == 'k' && at[-1] == ' ' && (U)(at[1] - '0') < 10 && (U)(n - 1) < 4) {   /* "Week 2." has one */
            at[-5] = 0;
            say("%s%s Weekend%s", (U)story, (U)round_name(n), (U)(at + 2));
            for (n = 0; (story[n] = words[n]); n++)
                ;
        }
    }
}

void end_draw(void)
{
    int row;
    for (row = 0; row < 3; row++)
        name_round(STORY(row));
    write(CARD, 0, 0, fill);
}
