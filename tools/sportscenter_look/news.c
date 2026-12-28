/* The three cards of the news segments (free agents, re-signings, retirements, injuries, draft, rookies): one man 0x15EF00 / 0x15F2E0,
   a list 0x15EFF0 / 0x15F790, a man above a list 0x15F020 / 0x15FB20. */
#include "pages.h"

typedef struct { Player *man; Club *club; U value; } Row;
typedef void FAST (*Column)(Row *, W *);
typedef struct { W head[64]; Column value; } Named;
typedef struct { Card *card; Row row[1]; W title[64], kind[64], full[64], text[64], more[64]; } One;
typedef struct { Card *card; Row row[5]; W title[64], head[64]; Column value, right; int marked; } List;
typedef struct { Card *card; Row row[5]; W title[64]; Named column[5]; W label[64], text[64], full[64], more[64], last[64]; int marked; } Focus;
_Static_assert(__builtin_offsetof(One, more) == 0x210 && __builtin_offsetof(List, marked) == 0x148 && __builtin_offsetof(Focus, marked) == 0x5D4, "the game's cards");
#define PAGE (*AT(0xC39EC0, One **))                                        /* the card being shown, behind the words */

/* From 5 on: the club of a man without a photo. */
static Club *FAST clubs(int at) { Row *of = PAGE->row + at % 5; return PICTURED(of->man, at > 4) ? 0 : of->club; }
static Player *FAST men(int at) { return PAGE->row[at].man; }
static const Cast cast = {clubs, men};

static void FAST next(One *page, float passed)
{
    PAGE = page;
    if (page->card)
        dress(page->card, passed, &cast);
}

void FAST one_update(One *page, float passed) { MARKED = -1; next(page, passed); }
void FAST list_update(List *page, float passed) { MARKED = page->marked; next((One *)page, passed); }
void FAST focus_update(Focus *page, float passed) { MARKED = *AT(0xBD907C, int *) ? page->marked : -1; next((One *)page, passed); }

/* "Wide Receiver, Eagles" */
static void FAST place(Row *of)
{
    if (of->man && of->club)
        say("%s, %s", (U)role(of->man), (U)NICKNAME(of->club), 0);
    else if (of->man)
        copy(words, role(of->man));
}

/* In words: "1 years" becomes "1 year", "3.28m + 0k bonus" becomes "3.28m". */
static void tidy(void)
{
    W *at = words;
    for (; *at; at++)
        if (at[0] == '+' && at[2] == '0' && at[3] == 'k') {
            at[-1] = 0;
            break;
        }
    if (words[0] == '1' && words[1] == ' ' && (at[-1] | 32) == 's')
        at[-1] = 0;
}

/* What the three cards share: title, first name, name, position and club of the first man. */
static int FAST common(int at)
{
    Row *of = PAGE->row;
    if (at == 4) {
        if (phase() == 8 || phase() == 9)
            round_of(week_now());
        else
            say("%d Season", YEAR, 0, 0);
    } else if (at == 3)
        place(of);
    else if (at && of->man)
        copy(words, at == 1 ? of->man->first : last_name(of->man->last));
    return at - 5;
}

static void FAST college(Player *man)
{
    if (*(W ***)man)
        copy(words, **(W ***)man);
}

/* A man without a club: 0 "2027", 1 "NFL Draft"; before and after the draft "NFL", "Free Agent". */
static void FAST board(int row)
{
    int draft = (U)(phase() - 4) < 3;
    if (!PAGE->row->man || PAGE->row->club)
        return;
    if (!row && draft)
        say("%d", YEAR, 0, 0);
    else
        say(!row ? "NFL" : draft ? "NFL Draft" : "Free Agent", 0, 0, 0);
}

static const U one_ids[14] = {0xCDCDA10F, 0x100, 0x2C85F7DC, 0x110, 0x201, 0x6E00E797, 0xD463CEAB, 0xFF4E9D68, 0x140, 0x141, 0x142, 0x143, 0x202, 0x203};

static void FAST one_fill(int at)
{
    One *page = PAGE;
    Player *man = page->row->man;
    B *body = (B *)man;
    if (at > 11) {
        board(at - 12);
        return;
    }
    if (!at)
        copy(words, page->title);
    at = common(at);
    if ((U)at < 2 && (page->title[0] == 'D' || page->title[4] == 'P'))      /* "Draft Review", "Top Pick": always the first man */
        say(page->title[0] == 'D' ? at ? "Pick 1" : "Drafted" : at ? "Round 1" : "Projected", 0, 0, 0);
    else if (at == 0)
        copy(words, page->kind);
    else if (at == 1)
        copy(words, page->full[0] ? page->full : page->text);
    else if (at == 2)
        copy(words, page->more);
    if (at == 1 || at == 2)
        tidy();
    else if (at > 2 && man) {
        U years = *(U *)(body + 0x24) >> 8 & 0x1F;
        if (at == 3)
            college(man);
        else if (at == 4)
            say("%d'%d\"", body[0x2B] / 12, body[0x2B] % 12, 0);
        else if (at == 5)
            say("%d", body[0x2A] + 150, 0, 0);
        else if (at == 6)
            say(years > 1 ? "%d" : "Rookie", years, 0, 0);                    /* the game counts his first season as 1 */
    }
}

void FAST one_draw(One *page)
{
    PAGE = page;
    write(page->card, one_ids, 14, one_fill);
}

static const U list_ids[22] = {
    0xCDCDA10F, 0x201, 0xDC52A4C3, 0xF77FF700, 0xEE64C641, 0xA1255086, 0xB83E61C7, 0x110, 0x111, 0x112, 0x113, 0x114,
    0xB4387ADA, 0x9F152919, 0x860E1858, 0xC94F8E9F, 0xD054BFDE, 0xF7F99399, 0xDCD4C05A, 0xC5CFF11B, 0x8A8E67DC, 0x9395569D,
};

static void FAST list_fill(int at)
{
    List *page = (List *)PAGE;
    Row *of = page->row + (at - 2) % 5;
    if (!at)
        copy(words, page->title);
    else if (at == 1)
        common(4);
    else if (!of->man)
        return;
    else if (at < 7)
        full_name(of->man);
    else if (at < 12)
        place(of);
    else {
        W *end;
        Column first = page->value, second = page->right;
        if (page->head[0] == 'R') {                                         /* the draft: his college, and under "RND" the round, which goes first here. Contracts have "Team". */
            if (at < 17) {
                say("Round ", 0, 0, 0);
                second(of, words + 6);
            } else
                first(of, words);
            return;
        }
        if (first)
            first(of, words);
        for (end = words; *end && *end != '/'; end++);
        if (at < 17) {                                                      /* "4 years / $40 million + $12 million bonus" goes on two lines */
            if (*end)
                end[-1] = 0;
        } else if (*end)
            copy(words, end + 2);
        else if (words[0] = 0, second)
            second(of, words);
        tidy();
    }
}

void FAST list_draw(List *page)
{
    PAGE = (One *)page;
    write(page->card, list_ids, 22, list_fill);
}

static const U focus_ids[26] = {
    0xCDCDA10F, 0x100, 0x2C85F7DC, 0x110, 0x201, 0x15841373, 0x3EA940B0, 0xCA7D8165,
    0xDC52A4C3, 0xF77FF700, 0xEE64C641, 0xA1255086, 0x111, 0x112, 0x113, 0x114,
    0xC814419E, 0xE339125D, 0xFA22231C, 0xB563B5DB, 0x151, 0x152, 0x153, 0x154, 0x202, 0x203,
};

static void FAST focus_fill(int at)
{
    Focus *page = (Focus *)PAGE;
    Row *of = page->row + 1 + (at & 3);
    if (at > 23) {
        board(at - 24);
        return;
    }
    if (!at)
        copy(words, page->title);
    if (at < 5)
        common(at);
    else if (at < 8) {
        int again = !page->full[0] && page->row->club && same(page->text, NICKNAME(page->row->club));      /* his club once more */
        if (at == 6 && again)
            college(page->row->man);
        else
            copy(words, at == 7 ? page->last : at == 6 || again ? page->more : page->full[0] ? page->full : page->text);
    }
    else if (!of->man)
        return;
    else if (at < 12)
        full_name(of->man);
    else if (at < 16)
        copy(words, role(of->man));
    else if (at < 20) {
        if (page->column[4].value)
            page->column[4].value(of, words);
    }
    else {                                                                 /* the card's number: "5 weeks", "projected round 3" */
        Named *by = page->column + (page->column[0].value == AT(0x15EDD0, Column) ? 3 : 0);
        W value[24];
        value[0] = 0;
        if (by->value)
            by->value(of, value);
        if (value[0] > '9')
            say("Out for the %s", (U)value, 0, 0);
        else if (value[0] && by->head[0] == 'P')                            /* "PICK", "PROJ RND" */
            say(by->head[1] == 'I' ? "Pick %s" : "Projected round %s", (U)value, 0, 0);
        else if (value[0]) {
            say("%s %s", (U)value, (U)by->head, 0);
            tidy();
        }
    }
}

void FAST focus_draw(Focus *page)
{
    PAGE = (One *)page;
    write(page->card, focus_ids, 26, focus_fill);
}
