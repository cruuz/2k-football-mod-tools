/* The running order of the show, 0x28F650 (every frame): one place after the other, as in the original.  New: a place asks for the pictures of the
   next one while it stands, and stays until they are there, two seconds and a half at most.  A page never comes with empty photo fields. */
#include "pages.h"

typedef struct {
    void (*begin)(void);
    void (FAST *enter)(const int *);
    void (*leave)(void);
    int (STD *update)(float);
    void (*draw)(void), (*skip)(void);
} Page;
typedef struct { const Page *page; const int *what; } Place;
typedef struct { Place place[0x60]; int count, at, entered, fresh, skip; } List;
#define SHOW AT(0xBD8D58, List *)
#define TURN (*AT(0xC39EAC, U *))
#define HELD (*AT(0xC39EB8, float *))                                       /* how long the page has stayed beyond its time */

/* A picture of the file `from`: 0 it is there, 1 on its way (asked for herewith), 2 the file has none. */
static int STD __attribute__((noinline)) state(const W *from, const W *form, U a, U b)
{
    W name[32];
    U args[2] = {a, b};
    format(name, form, args);
    return !there(from, TXTR, name) ? 2 : !find_picture(from, TXTR, name);
}

int STD want(const W *from, const W *form, U a, U b) { return state(from, form, a, b) == 1; }

/* His photo can be shown now; until then the page shows his club's mark in its field. */
int FAST pictured(Player *man) { return photo(man) && !state(PORTRAITS, AT(0xE6A3D0, W *), PORTRAIT(man), 0); }

int FAST want_man(Player *man, Club *club)
{
    int missing = photo(man) && want(PORTRAITS, AT(0xE6A3D0, W *), PORTRAIT(man), 0);
    return missing + (club && want(LOGOS, AT(0xE9D738, W *), (U)CODE(club), LOGO_SET(club)));
}

/* The injuries (0x21E2E0) turn their own pages: 21 rows of man, club, value.  One row a frame. */
static void FAST __attribute__((noinline)) injured(void)
{
    Player **row = AT(0xC13C90, Player **) + 3 * (TURN++ % 21);
    if (*row)
        want_man(*row, (Club *)row[1]);
}

/* The pictures the page after this one of the list still waits for. */
static int FAST coming_up(List *of)
{
    int at = of->at, row, missing = 0;
    const Place *it = of->place + at;
    if (it->page == AT(0x50F79C, const Page *))
        injured();
    do {
        if (++at >= of->count)
            return of == SHOW ? 0 : coming_up(SHOW);
        it = of->place + at;
    } while (!it->page->draw);                                              /* places without a page: files that open and close, the highlights */
    if (it->page == AT(0x515760, const Page *))
        return box_ahead(*it->what);
    if (it->page == AT(0x52E260, const Page *))
        for (row = 0; row < 4 && row < entries((int)it->what); row++)
            missing += want_man(entry((int)it->what, row)->man, entry((int)it->what, row)->club);
    if (it->page == AT(0x52E290, const Page *))                             /* the helmets: week and game */
        for (row = 0; row < 2; row++) {
            Club *club = (row ? visitor : home)(it->what[0], it->what[1]);
            missing += want(LOGOS, HELMET(row), (U)CODE(club), LOGO_SET(club));
        }
    if (it->page == AT(0x50F860, const Page *))
        return award_ahead(0);
    if (it->page == AT(0x50F848, const Page *))
        return award_ahead((int)it->what);
    return missing;
}

/* Whether the page must stay for them. */
static int FAST __attribute__((noinline)) hold(List *of, const Page *page)
{
    return page->draw && HELD < 2.5f && coming_up(of);
}

static void FAST __attribute__((noinline)) begin(List *of)
{
    int row;
    if (of == SHOW)
        for (row = 0; row < KEPT_WORDS; row++)
            KEPT[row] = 0;
    for (row = 0; row < of->count; row++)
        if (of->place[row].page->begin)
            of->place[row].page->begin();
    of->fresh = 0;
}

static void FAST __attribute__((noinline)) enter(List *of, const Place *place)
{
    if (place->page->enter)
        place->page->enter(place->what);
    of->entered = 1;
    HELD = 0;
    if (of == SHOW)
        FRESH = 1;
}

int FAST step(List *of, float passed)
{
    int over = 1, missing;
    if (of->fresh)
        begin(of);
    while (of->at < of->count) {
        const Place *place = of->place + of->at;
        const Page *page = place->page;
        if (!of->entered)
            enter(of, place);
        missing = hold(of, page);
        if (of->skip && !missing) {
            if (page->skip)
                page->skip();
            of->skip = 0;
            over = 1;
        } else if (page->update) {
            over = !page->update(passed);
            if (missing && (over || of->skip)) {
                HELD += passed;
                over = 0;
            }
        }
        if (!over)
            break;
        if (page->leave)
            page->leave();
        of->at++;
        of->entered = 0;
        passed = 0;
    }
    return of->at < of->count;
}

/* A page that came without its pictures all the same (news that is put together only when its turn comes) waits behind the one before it: that one
   is drawn again, a second and a half at most (dress).  Only a page that leaves nothing behind can be drawn again. */
static void FAST __attribute__((noinline)) drawn(List *of)
{
    const Place *it = of->place + of->at;
    if (!of->entered)
        return;
    if (of == SHOW && FRESH == 2 && of->at && it[-1].page->draw && !it[-1].page->leave)
        it--;
    if (it->page->draw)
        it->page->draw();
}

void FAST step_draw(List *of) { drawn(of); }
