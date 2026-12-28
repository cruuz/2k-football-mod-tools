/* Season awards, one page an award: 0x21F250 (every frame) and 0x21F330 (drawing). */
#include "pages.h"
#define CARD (*AT(0xAC220C, Card **))
#define PASSED (*AT(0xAC2214, float *))
#define AWARD (*AT(0xAC2210, int *))
#define NUMBERS AT(0xAC2218, W *)                                           /* five times 32 letters of label, 32 of value */
#define TROPHIES ((const W *)0xE92F50)

/* The game's answers for an award (EAX): the man, his club. */
static U FAST ask(U where)
{
    U answer = AWARD;
    __asm__("call *%1" : "+a"(answer), "+c"(where) : : "edx", "cc", "memory");
    return answer;
}

static Player *FAST men(int at) { (void)at; return (Player *)ask(0x21F170); }
/* 5: the club of a man without a photo. */
static Club *FAST clubs(int at) { return PICTURED(men(0), at > 4) ? 0 : (Club *)ask(0x21F1E0); }
static const Cast cast = {clubs, men};

/* 1: the winner comes as the game's own 3D man (man.c).  0 since 12/24: at real speed his uniform needs more than eight seconds, he was in time on
   none of six pages, and his files held up the photos.  The page shows the photo. */
#define LIVE_MAN 0
#define ON_STAGE (*AT(0xC39EC0, float *))                                   /* seconds since the man stands there; below 0: this page shows his photo */
#define STAYS (*AT(0xC39EBC, U *))                                          /* the award that is shown + 1 */

/* The pictures of this award or of the next one that has a man (not every number is given away): how many are on their way. */
int FAST award_ahead(int award)
{
    int kept = AWARD, missing = 0;
    for (; award < 7; award++) {
        Player *man;
        AWARD = award;
        man = men(0);
        if (man) {
            missing = want_man(man, clubs(0)) + want(TROPHIES, AT(0xAC2498, W **)[award], 0, 0);
            break;
        }
    }
    AWARD = kept;
    return missing;
}

/* The live man, with LIVE_MAN. */
static void STD coming(int award, int now)
{
    int kept = AWARD;
    for (; award < 7; award++) {
        AWARD = award;
        if (men(0)) {
            man_wanted(men(0), clubs(0), now);
            break;
        }
        if (now)
            break;
    }
    AWARD = kept;
}

/* After the last award. */
void awards_end(void)
{
    if (LIVE_MAN)
        man_stop();
    STAYS = 0;
}

static __attribute__((noinline)) void STD stage(float passed)
{
    if (STAYS != (U)AWARD + 1) {
        STAYS = AWARD + 1;
        ON_STAGE = PASSED = 0;
    }
    PASSED += passed;
    if (LIVE_MAN)
        coming(AWARD, 1);
    if (!LIVE_MAN)
        ON_STAGE = -1;
    else if (man_step(passed) && ON_STAGE >= 0)
        ON_STAGE += passed;
    else if (PASSED > 2)
        ON_STAGE = -1;                                                      /* one change of picture a page: too late means his photo */
    if (LIVE_MAN && PASSED > 1)
        coming(AWARD + 1, 0);
}

static __attribute__((noinline)) void FAST pictures(Scene *scene)
{
    Material *it = scene->material;
    int left = scene->materials;
    for (; left--; it++)
        if (it->name[0] == 'T')
            show(it, TROPHIES, AT(0xAC2498, W **)[AWARD]);
        else if (ON_STAGE >= 0 && (it->name[0] == 'P' || it->name[1] == '5'))
            it->flags |= 1;
}

int STD awards_update(float passed)
{
    stage(passed);
    if (CARD) {
        dress(CARD, passed, &cast);
        pictures(CARD->scene);
    }
    return button(12) || talking();
}

/* First name, name, award, then five labels and five values; the season. */
static const U ids[14] = {
    0x100, 0xDA453906, 0xD8D48689,
    0xEAE7239C, 0x454E6E56, 0x20295510, 0xC16DF383, 0xA40AC8C5, 0x35FCD549, 0x9A559883, 0xFF32A3C5, 0x1E760556, 0x7B113E10, 0x201,
};

static void FAST fill(int at)
{
    Player *man = men(0);
    if (!man)
        return;
    if (at == 13) {
        say("%d Season", YEAR, 0, 0);
        return;
    }
    copy(words, at == 0 ? man->first : at == 1 ? last_name(man->last) : at == 2 ? AT(0xAC2648, W **)[AWARD]
                : NUMBERS + (at < 8 ? 64 * (at - 3) : 64 * (at - 8) + 32));
    if (at > 7)
        thousands();
}

void awards_draw(void)
{
    write(CARD, ids, 14, fill);
    if (LIVE_MAN && ON_STAGE > 0) {                                                     /* he comes in from the left, a third of a second */
        static const float cut[4] = {0, 98, 800, 892};
        float away = ON_STAGE < .33f ? 1 - ON_STAGE * 3 : 0;
        man_draw(400 - 800 * away * away, 1130, 1000, cut);
    }
}
