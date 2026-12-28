/* The box score: 0x264130 (every frame) and 0x2641C0 (drawing). */
#include "pages.h"
#define GAME (*AT(0xC39ABC, int *))
#define CARD (*AT(0xC39AC4, Card **))
#define PASSED (*AT(0xC39AC0, float *))
#define SHORT (*AT(0xC39ED0, int *))
#define SAID (*AT(0xC39ECC, int *))

/* The running order of the show: 0x60 places of a kind and what it is about, how many there are, where it is. */
typedef struct { U kind; const int *what; } Segment;
#define STOPS (*AT(0xBD9058, int *))
#define AT_STOP (*AT(0xBD905C, int *))
#define BOX_SCORE 0x515760

static char *record(void) { return season() + 4 + GAME * 0x32C; }

/* The three best of the home club, then of the visitors. */
static Best *best(int at) { return (Best *)(record() + (at < 3 ? 0x1C : 0x7C - 0x30) + 16 * at); }

/* A game's clubs, their next opponents and records, the man of its note. */
typedef struct { int game; Club *club[2], *with[2]; int away[2], record[2][3]; Player *man; int side; } Kept;         /* side: 0 1 2, and 4 times the note's kind */
_Static_assert(sizeof(Kept) * 4 + 4 <= KEPT_WORDS * 4 - 4, "four games");
static Kept *kept(void);
static Club *FAST club(int side) { return kept()->club[side]; }

static int FAST score(int side) { return (side ? visitor_score : home_score)(week_now(), GAME); }

#define NOTE_TEXT ((W *)(record() + 0xFC))

static int FAST named(const W *name)
{
    const W *note = NOTE_TEXT;
    for (; *name; name++, note++)
        if (*name != *note)
            return 0;
    return *note == ':';
}

/* The man of the note, "Metcalf:|60 yard reception": the one the game's record points to, else (after a load) one of that name; *side: his
   club, or the club the note is about ("Titans:|7 points given away").  Without a note it is the winner's best man. */
#define NOTE_MAN (*(Player **)(record() + 0xF4))
static Player *FAST winners(int *side)
{
    *side = score(1) > score(0);
    return best(*side * 3)->man;
}
static Player *FAST find_noted(int *side)
{
    int at, sure;
    if (!*NOTE_TEXT)
        return winners(side);
    for (sure = 1; sure >= 0; sure--)
        for (*side = 0; *side < 2; ++*side) {
            Club *of = club(*side);
            for (at = 0; at < MEN(of); at++)
                if (named(last_name(of->man[at]->last)) && (!sure || of->man[at] == NOTE_MAN))
                    return of->man[at];
            if (named(NICKNAME(of)))
                return 0;
        }
    return 0;
}

/* The league's leaders in the game's notes have no minimum: a punter with four field goals stands first with 100%.  Its two categories by the
   attempt are asked for what the NFL asks: one field goal, 14 passes for every game of the club.  0 no such note, 1 too few: the note is left
   out, 2 field goals, 3 passer rating: told without the place, the game counts everybody in it. */
static int FAST season_of(Player *man, int field) { return (int)AT(0xCB240, float FAST (*)(Player *, int, int))(man, field, 11); }
static int FAST share(Player *man, const int *of)
{
    const W *at = NOTE_TEXT;
    int kind = 0, played = of[0] + of[1] + of[2], field = 0xC7;
    for (; *at; at++)
        if (*at == '%')
            kind = 2;
        else if (*at == 'Q' && at[1] == 'B')
            kind = 3;
    if (kind == 3)
        played *= 14, field = 0x23;
    return kind && (!man || season_of(man, field) < played) ? 1 : kind;
}

/* Next week's opponent; *where: 0 at home, 1 away. */
static Club *FAST opponent(Club *of, int *where)
{
    int week = week_now() + 1, many = games(week), at;
    for (at = 0; at < many; at++) {
        Club *host = home(week, at), *guest = visitor(week, at);
        *where = guest == of && many > 1;                                                                  /* one game: the Super Bowl, nobody is at home */
        if (host == of)
            return guest;
        if (guest == of)
            return host;
    }
    return 0;
}

static Kept *kept(void)
{
    Kept *it = (Kept *)(KEPT + 1);
    int side, k;
    for (side = 0; side < 4; side++, it++)
        if (it->game == GAME + 1)
            return it;
    it = (Kept *)(KEPT + 1) + (KEPT[KEPT_WORDS - 1]++ & 3);                  /* the card that stands and the three after it */
    {
        it->game = GAME + 1;                                                /* first: what follows asks for the clubs */
        for (side = 0; side < 2; side++) {
            Club *of = it->club[side] = (side ? visitor : home)(week_now(), GAME);
            it->with[side] = opponent(of, it->away + side);
            for (k = 0; k < 3; k++)
                it->record[side][k] = season_count(of, k);
        }
        it->man = find_noted(&it->side);
        side = share(it->man, it->record[it->side & 1]);
        if (side == 1)
            it->man = winners(&it->side);
        it->side += 4 * side;
    }
    return it;
}

static Player *FAST noted(int *side)
{
    Kept *it = kept();
    *side = it->side & 3;
    return it->man;
}

/* 0 1 the clubs, 2 3 whom they meet next, 4 the club of the big play, 5 the same if the play's man has no photo, 6 to 11 the club of
   one of the six without a photo. */
static Club *FAST clubs(int number)
{
    int side;
    Player *man;
    if (number < 2)
        return club(number);
    if (number < 4) {
        Club *with = kept()->with[number & 1];
        return with ? with : club(number & 1);
    }
    if (number > 5) {
        man = best(number - 6)->man;
        return !man || pictured(man) ? 0 : club(number > 8);
    }
    man = noted(&side);
    return PICTURED(man, number == 5) || side > 1 ? 0 : club(side);
}

static Player *FAST men(int number)
{
    int side;
    return number < 6 ? best(number)->man : noted(&side);
}

static const Cast cast = {clubs, men};

/* A card's faces and clubs, before it comes. */
int FAST box_ahead(int game)
{
    int kept = GAME, at, missing = 0;
    GAME = game;
    for (at = 0; at < 7; at++)
        missing += want_man(men(at), clubs(at < 4 ? at : at < 6 ? 5 : 4));
    GAME = kept;
    return missing;
}

/* This card's pictures, and those of the two after the next: from the fourth card on the highlight behind them (26 MB) blocks every other load. */
static void STD __attribute__((noinline)) pictures(float passed)
{
    int ahead = AT_STOP + 2 + ((int)(PASSED * 30) & 1);
    const Segment *of = AT(0xBD8D58, const Segment *) + ahead;
    dress(CARD, passed, &cast);
    if (ahead < STOPS && of->kind == BOX_SCORE)
        box_ahead(*of->what);
}
int STD update(float passed)
{
    PASSED += passed;
    if (CARD)
        pictures(passed);
    if (SHORT && !(PASSED > *AT(0x4E63A8, float *)))
        return 1;
    if (talking() || button(12))
        return 1;
    if (SAID)
        return 0;
    SAID = 1;
    event(0xBE);
    return 1;
}

/* What a man did, the way it is written on air: "3 rec, 59 yds, TD" also where a disc has the short "3/59, TD". */
static void FAST stat_line(Best *it)
{
    if (it->man && (it->kind == 2 || it->kind == 3))
        say(it->kind == 2 ? "%d car, %d yds%s" : "%d rec, %d yds%s", it->more[0], it->a, AT(0x15C190, U FAST (*)(int))(it->more[1]));
    else
        line_of(it, 0, 0, words, 0x100);
}

/* The note behind its name, one line or two: "Won last 5|games" stands in one. */
static void FAST note_rest(int line)
{
    W *end = words, *last;
    note_line(record(), 0, 1, words);
    while (*end)
        end++;
    *end = ' ';
    note_line(record(), 0, 2, end + 1);
    for (last = end + 1; *last; last++)
        ;
    if (line == 1) {
        if (last - words > 26 || last == end + 1)
            *end = 0;
    } else if (last - words > 26)
        copy(words, end + 1);
    else
        words[0] = 0;
}

/* What a text asks for, by its place in this list. */
enum { NAME = 0, RECORD = 2, SCORE = 4, MAN = 6, LINE = 12, NOTE = 18, NEXT = 21, WEEK = 23, MORE = 24, AHEAD = 28, SOURCES = 29 };
static const U sources[SOURCES] = {
    0x51C7A33E, 0x265971CE, 0xD2BED25F, 0xAEDFF784, 0x66F7FE20, 0xAFE8F69F, 0x94E0A88A, 0xE8818D51, 0x758E6C27, 0x5DFFA035,
    0x219E85EE, 0xBC916498, 0xB6777618, 0x9D5A25DB, 0x8441149A, 0x19DE3BD2, 0x32F36811, 0x2BE85950, 0x3CF7ED06, 0x1C1F7936,
    0x37322AF5, 0x1E679C6C, 0x354ACFAF, 0xDA1380A8, 0x210, 0x211, 0x212, 0x213, 0x214,
};

static const char over[] = "%s: Season Over";

static void FAST fill(int at)
{
    Club *of = club((at ^ (at >= NEXT)) & 1);
    int where, now = week_now(), after = now - LAST_WEEK;                     /* 0: the regular season's last week */
    if (at == AHEAD)                                                        /* over the last two lines: after the season and after the Super Bowl nobody has a next week */
        copy(words, phase() > 7 && !(after & ~4) ? AT(0xE87698, W *) : AT(0xE8B9D0, W *));       /* the game's own words: "Playoffs", "NEXT WEEK" */
    else if (at >= MORE) {                                                       /* the next two games of the week: winner, loser */
        int ahead = (at - MORE) / 2 + 1, game = GAME + ahead, all = games(now), a, b;
        if (ahead >= all)
            return;
        game -= game < all ? 0 : all;
        a = home_score(now, game);
        b = visitor_score(now, game);
        where = (b > a) ^ (at & 1);
        say("%s %d", (U)NICKNAME((where ? visitor : home)(now, game)), where ? b : a, 0);
    } else if (at < RECORD)
        copy(words, NICKNAME(of));
    else if (at < SCORE)
        {
        int *of_season = kept()->record[at & 1];
        say(of_season[2] ? AT(0xE8B9BC, W *) : AT(0xE8B9B0, W *), of_season[0], of_season[1], of_season[2]);
    }
    else if (at < MAN)
        say(AT(0xE8B998, W *), score(at & 1), 0, 0);
    else if (at < LINE)
        full_name(best(at - MAN)->man);
    else if (at < NOTE)
        stat_line(best(at - LINE));
    else if (at < NEXT) {
        Player *man = noted(&where);
        int kind = kept()->side >> 2;
        if (at == NOTE && man)
            full_name(man);
        else if (kind > 1) {
            if (at == NOTE + 2)
                return;
            if (kind == 2)
                say("%d of %d field goals", season_of(man, 0xC8), season_of(man, 0xC7), 0);
            else
                note_line(record(), 0, 1, words);
        } else if (*NOTE_TEXT && !kind) {
            if (at > NOTE)
                note_rest(at - NOTE);
            else
                note_line(record(), 0, 0, words);
            thousands();
            if (at == NOTE)
                for (W *end = words; *end; end++)
                    if (*end == ':')
                        *end = 0;
        } else if (at == NOTE + 1)
            stat_line(best(where * 3));
    } else if (at == WEEK)
        round_of(now);
    else {
        int side = (at ^ 1) & 1;
        Club *with = kept()->with[side];
        const void *form = 0;
        where = kept()->away[side];
        if (with)
            form = where ? AT(0xE8B938, W *) : AT(0xE8B924, W *);                                           /* "%s at %s", "%s vs. %s" */
        else if (PRESEASON && now + 1 == PRESEASON_WEEKS) {
            if (at == NEXT)
                copy(words, AT(0xE8B968, W *));                                                             /* "Season Begins" */
        } else if (phase() == 8 && !after)
            form = MARK(of, 3) ? "%s: #1 Seed" : MARK(of, 1) ? "%s: Division Title" : MARK(of, 0) ? "%s: Playoff Berth" : over;
        else if (phase() > 8)                                                                               /* the loser, or after the Super Bowl */
            form = (score(1) > score(0)) == ((at ^ 1) & 1) ? after > 3 ? "%s: Champions" : 0 : over;
        else if (games(now + 1))
            form = "%s: Bye";
        if (form)
            say(form, (U)NICKNAME(of), with ? (U)NICKNAME(with) : 0, 0);
    }
}

void draw(void)
{
    write(CARD, sources, SOURCES, fill);
}

/* The show's camera (called at 0x11AE8A) for a picture that fills 16:9: the word tells the widescreen code to cut nothing off. */
__asm__(".section .text.camera,\"ax\"\n.globl camera\ncamera: movl $0x45444956, 0x24C(%ecx)\n .byte 0xE9\n .long 0x2AC80 - . - 4\n.previous\n");

/* The opening and the anchor's studio (0x2CD690, 0x2CD83F) have cameras of their own. The menus' step cuts such a camera to 4:3 as long as
   no game is loaded (0xA83A10 is 0): during this one call one counts as loaded, and it is widened like a camera on the field. */
__asm__(".section .text.wide,\"ax\"\n.globl wide\nwide: incl 0xA83A10\n .byte 0xE8\n .long 0x2AC80 - . - 4\n decl 0xA83A10\n ret\n.previous\n");

/* A card's text wider than its room (EBX the text, inside the game's 0x151110): with flag 0x40 it gets narrower instead of losing letters.
   The ESPN cards bring the same rule; without them a score of two wide digits stood as three dots. */
__asm__(".section .text.narrow,\"ax\"\n.globl narrow\nnarrow: testb $0x40, 0x74(%ebx)\n .byte 0x0F, 0x84\n .long 0x30A60 - . - 4\n"
        " push $0x3F800000\n pushl (%esp)\n flds 0x58(%ebx)\n fdivs 0x24(%esp)\n push %ecx\n fstps (%esp)\n movl $0xAA2830, %eax\n"
        " .byte 0xE8\n .long 0x150850 - . - 4\n xorl %eax, %eax\n ret\n.previous\n");
