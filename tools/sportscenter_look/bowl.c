/* The preview of the Super Bowl: 0x2CDAD0 (every frame) and 0x2CDD20 (drawing). */
#include "pages.h"
#define CARD (*AT(0xC8EAC0, Card **))
#define PASSED (*AT(0xC8EAC4, float *))
#define SIDES AT(0xC8EAC8, Club **)                                         /* visitors, home */
#define BEST AT(0xC8EAD0, Player **)
#define offence AT(0x2CDC60, int FAST (*)(Club *))
#define defence AT(0x2CDCC0, int FAST (*)(Club *))

/* 0 the home club, 1 the visitors, 2 3 the same where the best man has no photo. */
static Club *FAST clubs(int at) { return PICTURED(BEST[~at & 1], at > 1) ? 0 : SIDES[~at & 1]; }
static Player *FAST men(int at) { return BEST[!at]; }
static const Cast cast = {clubs, men};

int STD bowl_update(float passed)
{
    turn(&CARD, passed, &cast);
    return button(12) || talking() || PASSED < *AT(0x4E63A8, float *);
}

/* Two texts a line, home and visitors: name, record, place of the offence, of the defence, then the best man. */
static void FAST fill(int at)
{
    Club *of = SIDES[~at & 1];
    Player *man = BEST[~at & 1];
    int k;
    at >>= 1;
    if (!of || (at > 3 && !man))
        return;
    if (!at)
        copy(words, NICKNAME(of));
    else if (at == 1) {
        k = ties(of);
        say(k ? AT(0xE8B9BC, W *) : AT(0xE8B9B0, W *), wins(of), losses(of), k);
    } else if (at < 4) {
        k = (at == 2 ? offence : defence)(of);
        say(k / 10 == 1 || k % 10 > 3 || !(k % 10) ? "%dth" : k % 10 == 1 ? "%dst" : k % 10 == 2 ? "%dnd" : "%drd", k, 0, 0);
    } else if (at < 6)
        copy(words, at == 4 ? man->first : last_name(man->last));
    else if (at == 6)
        copy(words, role(man));
    else {
        k = ((B *)man)[0x2B];
        say("%d'%d\", %d pounds", k / 12, k % 12, ((B *)man)[0x2A] + 150);
    }
}

void bowl_draw(void)
{
    write(CARD, 0, 0, fill);
}
