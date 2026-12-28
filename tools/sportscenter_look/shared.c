#include "pages.h"
#include "bar_small.h"                                      /* made by build.py from the menus' own bar_colors.h */

/* Texture `name` of the show's file `from`; hidden as long as it is not there. */
void FAST show(Material *it, const W *from, const W *name)
{
    U now = there(from, TXTR, name) ? find_picture(from, TXTR, name) : 0;
    it->picture = now;
    it->flags = (it->flags & ~1u) | !now;
}

int week_now(void)
{
    if (!*KEPT)
        *KEPT = ask_week() + 1;
    return *KEPT - 1;
}

/* Wins (0), losses (1) or ties (2): the game's count of one week, over the season's 17 or 18.  Its sums for the year (0xC7720, 0xC7750,
   0xC7780) go on into the playoffs, which are no part of a record. */
int FAST season_count(Club *of, int what)
{
    int n = 0, week = *(volatile B *)0x5151C4;
    while (week--)
        n += AT(0xC75A0 + 0x80 * what, int FAST (*)(Club *, int))(of, week);
    return n;
}

int FAST photo(Player *man) { return man && PORTRAIT(man) && PORTRAIT(man) != NO_PHOTO; }

/* The art code of one of the league's clubs (0-30, 37) or of a created team (51-85), else 99. */
static U FAST code_of(Club *club)
{
    const W *code = CODE(club);
    U at = (code[0] - '0') * 10 + code[1] - '0';
    return at < 31 || at == 37 || at - 51 < 35 ? at : 99;
}

/* C: the one colour of each club that carries white letters; G H V W see pages.h.  Another club keeps the game's colour. */
static U STD tint(int letter, Club *club, int number, const Cast *cast)
{
    U at = code_of(club), k;
    int second = 0, holder;
    const B *it;
    if (at == 99 || (letter == 'C' && at > 37)) {
        k = AT(0x6B410, U FAST (*)(Club *))(club);                                  /* a light one goes darker until white letters stand out */
        while (letter == 'C' && 3 * (k >> 16 & 255) + 6 * (k >> 8 & 255) + (k & 255) > 950)
            k -= k >> 3 & 0x1F1F1F;
        return k;
    }
    if (letter > 'H') {
        letter -= 'V' - 'G';
        k = code_of(cast->club(0));
        k = k == 37 ? 31 : k;
        second = number == 1 && at != 31 && at < 38 && k < 32 && bar_near[at == 37 ? 31 : at] >> k & 1 ? 2 : 0;
    }
    holder = letter == 'H';
    if (at > 37)
        it = created_colors[at - 51][holder];
    else {
        at = at == 37 ? 31 : at;
        it = letter == 'C' ? bands[at] : bar_colors[at][second + holder];
    }
    return 0xFF000000 | it[0] << 16 | it[1] << 8 | it[2];
}

int STD dress(Card *card, float passed, const Cast *cast)
{
    Scene *scene = card->scene;
    int left = scene->materials, missing = 0, soon = passed < 0;
    Material *it = scene->material;
    if (!soon)
        advance(scene, passed);
    for (; left--; it++) {
        W name[32];
        U args[2];
        int letter = it->name[0], number = it->name[1] - '0';
        const W *from = PORTRAITS;
        if (letter == 'M') {
            it->flags = (it->flags & ~1u) | (number != MARKED);
            continue;
        }
        if (letter == 'F')
            letter = cast->club(number) ? 'L' : 'P';
        if (letter == 'P') {
            Player *man = cast->man(number);
            args[0] = photo(man) ? PORTRAIT(man) : 0;
            format(name, AT(0xE6A3D0, W *), args);
        } else if (letter == 'L' || letter == 'C' || letter == 'G' || letter == 'H' || letter == 'V' || letter == 'W' || letter == 'S') {
            Club *club = cast->club(number);
            args[0] = (U)club;
            if (club && letter != 'L' && letter != 'S') {
                if (!soon) {
                    it->flags &= ~1u;
                    it->colour = tint(letter, club, number, cast);
                }
                continue;
            }
            from = LOGOS;
            if (club) {
                args[0] = (U)CODE(club);
                args[1] = LOGO_SET(club);
                format(name, letter == 'L' ? AT(0xE9D738, W *) : HELMET(number), args);
            }
        } else
            continue;
        if (!args[0])
            it->flags |= !soon;
        else if (!soon) {
            show(it, from, name);
            missing += it->flags & 1;
        } else if (there(from, TXTR, name))
            find_picture(from, TXTR, name);                                 /* starts the loading */
    }
    if (!soon && FRESH) {
        FRESH_FOR = FRESH == 1 ? 0 : FRESH_FOR + passed;
        FRESH = missing && FRESH_FOR < 1.5f ? 2 : 0;
    }
    return missing;
}

void STD turn(Card **at, float passed, const Cast *cast)
{
    ((float *)at)[1] += passed;
    if (*at)
        dress(*at, passed, cast);
}

/* 1 to 4: the rounds after the season; the last three words are the game's own: "Championship", "Super Bowl", "Pro Bowl". */
const W *FAST round_name(int at)
{
    return at == 1 ? L"Wild Card" : at == 2 ? L"Divisional" : at == 3 ? AT(0xE6BC98, W *) : at == 4 ? AT(0xE8AFA8, W *) : AT(0xE8AFC0, W *);     /* the last with 17 weeks only */
}

void FAST round_of(int week)
{
    int at = week - LAST_WEEK;
    if (phase() > 8 && at > 0)
        copy(words, round_name(at));
    else if (!PRESEASON)
        say(AT(0xE8B9A0, W *), week + 1, 0, 0);
    else if ((at = preseason_week(week)))
        say("Preseason %d", at, 0, 0);                                      /* the holder has no room for "Week" */
    else
        copy(words, L"Hall of Fame");
}

/* The week on the studio's screen (called at 0x2CD64D and where the game named the rounds): one line, or two as "Wild Card / Weekend". */
void FAST studio_week(W *line)
{
    int week = week_now() + 1, round = week - LAST_WEEK - 1;
    if (phase() > 8 && round > 0) {
        copy(line, round_name(round));
        copy(line + 32, L"Weekend");
        return;
    }
    if (PRESEASON) {
        week = preseason_week(week - 1);
        copy(line, week ? AT(0xE6BC50, W *) : L"Hall of Fame");
        line -= 32;
    }
    if (week)
        format(line + 64, AT(0xE9D624, W *), &week);
    else
        copy(line + 64, L"Week");
}

const W *FAST role(Player *man)
{
    int at = ((B *)man)[0x35];
    return at == 7 ? L"Running Back" : at == 8 ? L"Fullback" : position(at);
}

void FAST write(Card *card, const U *ids, int count, void (FAST *fill)(int))
{
    int at, row;
    if (!card)                                                              /* the page has no card yet */
        return;
    draw_scene(card->scene);
    for (at = 0; at < card->texts; at++) {
        Text *text = card->text + at;
        words[0] = 0;
        for (row = 0; row < count; row++)
            if (text->source == ids[row]) {
                fill(row);
                break;
            }
        if (!count && text->source - OWN < 0x100)                           /* a fixed caption has a hash there, no number of ours */
            fill(text->source - OWN);
        if (text->source == 0x201 && !*words)                               /* the line along the bottom, unless the page knows better */
            say("%d Season", YEAR, 0, 0);
        draw_text(text, words);
    }
}

/* Only a number the text begins with: a count, never a year. */
void thousands(void)
{
    W *from = words, *end;
    while ((U)*from - '0' < 10)
        from++;
    if (from - words < 4)
        return;
    for (end = from; *end; end++)
        ;
    for (from -= 3; end >= from; end--)
        end[1] = *end;
    *from = ',';
}

void STD say(const void *form, U a, U b, U c)
{
    U args[3] = {a, b, c};
    W wide[48];
    const B *from = form;
    int k = 0;
    if (from[1]) {
        do
            wide[k] = from[k];
        while (from[k++]);
        form = wide;
    }
    format(words, form, args);
}

void FAST full_name(Player *man)
{
    if (man)
        say(AT(0xE6B9C2, W *), (U)man->first, (U)last_name(man->last), 0);      /* "%s %s" */
}
