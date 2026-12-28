/* The two helmets before a game's highlights: 0x2CE8B0 (begins), 0x2CE920 (every frame), 0x2CE9D0 (drawing). */
#include "pages.h"
#define CARD (*AT(0xC8EDA0, Card **))
#define WEEK (*AT(0xC8EDA8, int *))
#define PLAYED (*AT(0xC8EDAC, int *))
#define open_card AT(0x1602A0, Card *FAST (*)(const W *))

/* 0 1 home, visitors; 2 the home club when its helmet wears the mark on the other side only (22, Pittsburgh), for the mark on top; not with its
   first set, the shared picture (helm_h22_0, tools of the Loading Show) shows the mark since 12/24. */
static Club *FAST clubs(int side)
{
    Club *club = (side == 1 ? visitor : home)(WEEK, PLAYED);
    return side < 2 || (LOGO_SET(club) && *(U *)CODE(club) == ('2' | '2' << 16)) ? club : 0;
}
static const Cast cast = {clubs, 0};

void FAST wipe_begin(const int *what)
{
    AT(0x15F1F0, void FAST (*)(int))(1);
    WEEK = what[0];
    PLAYED = what[1];
    AT(0x15F130, void FAST (*)(int, int))(WEEK, PLAYED);
    CARD = open_card(AT(0xE9D970, W *));                                    /* "helmetbumper" */
    event(0xAE);
    AT(0x28F7C0, void STD (*)(float, float))(.5f, 0);
}

int STD wipe_update(float passed)
{
    if (!CARD)
        return 0;
    dress(CARD, passed, &cast);
    return button(12) || talking();
}

/* 0 1 the clubs (home, visitors), 4 the week, 5 the word between them: nobody is at home in the Super Bowl */
static void FAST fill(int at)
{
    if (at == 4)
        round_of(WEEK);
    else if (at == 5)
        copy(words, games(WEEK) > 1 ? AT(0xE63C5A, W *) : AT(0xEB2DE8, W *));   /* "AT", "VS", the tails of the game's own words */
    else if (at < 2)
        copy(words, NICKNAME(clubs(at)));
}

void wipe_draw(void)
{
    write(CARD, 0, 0, fill);
}

/* A game's highlights load (0x15DC39).  The game waits before a black picture with a box; here the helmets stay: the running order goes one
   part back, the waiting loop (0x14E070) draws the screen it gets in its sixth word, and its own window lies outside the picture.
   What it says and when it ends (0x14D410: nothing loads any more) are still set from the box when the show opened. */
void waiting(void)
{
    static const float away[4] = {3000, 3000, 1, 1};
    U *order = AT(0xBD8D58, U *), at = order[0xC1], begun = order[0xC2];
    order[0xC1] = at - 1;
    order[0xC2] = 1;
    AT(0x14E070, U FAST (*)(U, U, U, U, const float *, U, U, U, U, U, U, U))(0xE3C040, 0, *AT(0xBD7F90, U *), 0, away, 0, 0x14D780, *AT(0xA99884, U *), 0, -1, 0, 1);
    order[0xC1] = at;
    order[0xC2] = begun;
}
