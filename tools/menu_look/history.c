// Team History and its Box Score, two pages of our own from before this look (tools/nfl2k5_history_screen). Their program keeps
// every list, number and button. It draws itself into a book of words here, out of the picture, and only when something has
// changed; from the book the page is laid out new, so no word can differ from what the old page says.
#include "menu.h"
#include "positions.h"
extern const U history_calls[4];             // drawing of Team History, of Box Score, their 16 words of state, Box Score's page: put in by the build
extern void taking(U on);                    // pages.c: everything the game prints goes to history_word()
#define LIST ((volatile U *)history_calls[2])
enum { PAGE, CLUB, SCROLL, AWARD, FILTER, BOX_ROW, BOX_SLOT, BOX_SCROLL, SELECT = 9, VIEW, GROUP, BOOK };
enum { SEASONS, RECORDS, LEADERS, NFL_RECORDS, AWARDS, HALL };
#define SHOWN_ROWS 7
#define TOP 2                                // rows of the old page: summary, heads, seven lines, the note
#define NOTE 9
typedef struct { float x, y; U colour, align, team; W *s; } Old;
static struct { U seen[14], fresh, age, count, n, used; Old old[84]; W words[1500]; } book;

static U team_called(Text s) {               // by name or by letters
  for (U i = 0; i < 32; i++) {
    U t = V(0xe5786c + 4 * i);
    for (U k = 0x104; t && k < 0x10c; k += 4) {
      Text a = (Text)V(t + k), b = s;
      while (a && *a && ((*a ^ *b) & ~32) == 0) a++, b++;
      if (a && !*a && !*b && b != s) return t;
    }
  }
  return 0;
}
void history_word(const float *style, Text s) {
  U n = 0;
  while (s && s[n]) n++;
  if (!n || book.n >= sizeof book.old / sizeof *book.old || book.used + n + 3 > sizeof book.words / sizeof *book.words) return;
  Old *o = &book.old[book.n++];
  o->x = style[4]; o->y = style[5]; o->colour = ((const U *)style)[8]; o->align = ((const U *)style)[25]; o->s = book.words + book.used;
  // The menus say TEAM; two phrases read better short. No new word is longer than the old one.
  static const Text old[] = {u"CLUB", u"IS BEING PLAYED", u"EQUALLED"}, better[] = {u"TEAM", u"IN PROGRESS", u"TIED"};
  W *to = o->s;
  while (*s) {
    U k = 0, l = 0;
    for (; k < 3; k++) { for (l = 0; old[k][l] && s[l] == old[k][l]; l++); if (!old[k][l]) break; }
    if (k < 3) { to = put(to, better[k]); s += l; } else *to++ = *s++;
  }
  *to = 0;
  s = o->s;
  n = (U)(to - s);
  U cut = 0;                                 // a player's position at the end of "V. MILLER, OLB": the menus' word for it
  for (U i = 0; i + 2 < n; i++) if (s[i] == ',' && s[i + 1] == ' ') cut = i + 2;
  Text new = o->y < 385 ? position_renewed(o->s + cut) : 0;
  if (new) n = (U)(put(o->s + cut, new) - o->s);
  book.used += n + 1;
  o->team = n < 16 && o->y > 90 && o->y < 380 ? team_called(o->s) : 0;
}
static void ask(U *menu, U box) {
  book.n = book.used = 0;
  taking(1);
  ((void (FAST *)(U *))history_calls[box])(menu);
  taking(0);
}
static void read(U *menu, U box) {
  U same = !book.fresh, list = same;                     // the same picture, the same list with another line lit
  for (U i = 0; i < 14; i++) {
    if ((i == 13 ? box : LIST[i]) == book.seen[i]) continue;
    same = 0;
    if (i != SCROLL && i != SELECT) list = 0;
  }
  if (same && book.n && ++book.age < 120) return;
  // The old page draws its bars too. They go past the edge: a camera whose window lies beside everything.
  char a[0x2c0], b[0x2c0];
  U *was = (U *)(((U)a + 15) & ~15u), *aside = (U *)(((U)b + 15) & ~15u);
  float room[12], *w = (float *)(((U)room + 15) & ~15u);
  ((void (FAST *)(U *))0x2ad80)(was);
  for (U i = 0; i < 0x2b0 / 4; i++) aside[i] = was[i];
  for (U i = 0; i < 8; i++) w[i] = ((float *)was)[0x230 / 4 + i];
  w[0] += 1400; w[4] += 1400;
  ((void (FAST *)(U *, float *))0x2bad0)(aside, w);
  ((void (FAST *)(U *))0x2ac80)(aside);
  if (!box && !list) {         // how long the list is: the page itself brings a cursor that is too far down back to the end
    U at = LIST[SELECT], first = LIST[SCROLL];
    LIST[SELECT] = 1023;
    ask(menu, 0);
    book.count = LIST[SELECT] + 1;
    LIST[SELECT] = at; LIST[SCROLL] = first;
  }
  ask(menu, box);
  ((void (FAST *)(U *))0x2ac80)(was);
  book.fresh = book.age = 0;
  for (U i = 0; i < 14; i++) book.seen[i] = i == 13 ? box : LIST[i];       // as the old page has put the cursor right
}
static int row_of(const Old *o) { return o->y < 90 ? -1 : o->y > 385 ? 10 : (int)((o->y - 93) / 30 + .5f); }
static U colour_of(const Old *o) { return o->colour == 0xffc0c000 || o->colour == ~0u ? NOW : o->colour == 0xff909090 ? OVER : NORMAL; }
// The old page writes the letters a club had in that season. Where today's club of those letters is another one, no logo.
static U other_then(int r, Text s) {
  U year = 0;
  if (LIST[PAGE] % 6 == HALL) return 0;                  // a class is no season
  for (U i = 0; i < book.n; i++) {
    Text a = book.old[i].s;
    if (row_of(&book.old[i]) != r || (*a != '1' && *a != '2')) continue;
    U n = 0, k = 0;
    while (a[k] >= '0' && a[k] <= '9') n = n * 10 + a[k++] - '0';
    if (k == 4) year = n;
  }
  return year && (year < 1960 || (year < 1996 && same_word(s, u"BAL")) || (year < 2002 && same_word(s, u"HOU")));
}
// One line of the old page: x of 0 to 640 spread by k from `from` on, every word with the room up to the next one.
static void line(int r, float from, float k, float x0, float y, float h, U colour, float mark, U lit) {
  for (U i = 0; i < book.n; i++) {
    const Old *o = &book.old[i];
    if (row_of(o) != r) continue;
    float x = x0 + (o->x - from) * k, end = page_w - 104;
    for (U j = 0; j < book.n; j++) {
      const Old *p = &book.old[j];
      float at = x0 + (p->x - from) * k;
      if (j == i || row_of(p) != r || at <= x) continue;
      if (p->align == RIGHT) at -= text_width(p->s, h);
      if (at < end) end = at;
    }
    if (o->team && o->align == RIGHT && mark) logo(o->team, x - text_width(o->s, h) - 34, y, 42);       // over a column of numbers
    else if (o->team && mark > 0 && !other_then(r, o->s)) {
      if (lit) plate(x - 3, y - mark / 2 - 1, x + mark + 3, y + mark / 2 + 1, 5, 0xff1b1c1f);
      logo(o->team, x + mark / 2, y, mark); x += mark + 14;
    }
    text(x, y, o->s, h, o->align == LEFT ? end - x - 18 : 0, colour ? colour : colour_of(o), o->align);
  }
}
static Text at_row(int r) { for (U i = 0; i < book.n; i++) if (row_of(&book.old[i]) == r) return book.old[i].s; return 0; }
static U scores(void) { return V(0xe576a0) == 2 && !V(0xa83a10) && !((U (*)(void))0x64be0)() ? PAGE_TICKER : 0; }

// MyCareer's list opens the page as LEAGUE HISTORY, on the champions year by year. Its page record lies in the program's added
// part, ESPN.com's in the game's own.
static U from_career(const U *menu) { return menu[64] && menu[2 * menu[64] - 2] > 0x1000000; }
static void history(U *menu) {
  U on = LIST[PAGE] % 6, views = on == RECORDS || on == LEADERS || on == NFL_RECORDS;
  Page p = {on == NFL_RECORDS ? u"NFL RECORDS" : from_career(menu) ? u"LEAGUE HISTORY" : u"TEAM HISTORY", on < NFL_RECORDS ? V(0xe5786c + 4 * (LIST[CLUB] & 31)) : on == HALL && LIST[FILTER] ? V(0xe5786c + 4 * ((LIST[FILTER] - 1) & 31)) : 0,
            0, 0, PAGE_OWN_LIST | scores(), at_row(-1), 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, low = b.list.y1, cell = (x1 - x0) / 6, foot = low - 74, y = 236;
  glass(x0, 110, x1, 164, 0, 0);
  for (U i = 0, k = 0; i < book.n; i++) if (book.old[i].y > 385 && book.old[i].y < 400) {
    float x = x0 + cell * (float)k;
    Row look = row(x, x + cell, 110, 164, ROW_COMING, k++ == on);
    text(x + cell / 2, 137, book.old[i].s, 23, cell - 34, look.text, MIDDLE);
  }
  glass(x0, 176, x1, foot, 0, 0);
  line(0, 52, 2.72f, 104, 204, 24, 0, 0, 0);
  if (views) for (U i = 0; i < book.n; i++) {          // the list that is open
    const Old *o = &book.old[i];
    float x = 104 + (o->x - 52) * 2.72f;
    if (!row_of(o) && o->align == LEFT && colour_of(o) == NOW) fill(x, 223, x + text_width(o->s, 24), 226, ESPN_RED, ESPN_RED);
  }
  line(1, 52, 2.72f, 104, y + 10, 20, OVER, 0, 0);
  heads_line(x0, x1, y + 28);
  y += 32;
  float step = (foot - 8 - y) / SHOWN_ROWS;
  for (U r = 0; r < SHOWN_ROWS; r++, y += step) {
    if (!at_row(TOP + r)) break;
    U lit = r + LIST[SCROLL] == LIST[SELECT] && book.count;
    Row look = row(x0, x1, y, y + step, ROW_COMING, lit);
    line(TOP + r, 52, 2.72f, 104, y + step / 2, 28, lit ? look.text : 0, 46, lit);
    if (!lit && r) rule(x0 + 24, x1 - 24, y);
  }
  glass(x0, foot + 10, x1, low, 0, 0);
  if (at_row(NOTE)) { tick(x0 + 24, foot + 26, low - 16); text(x0 + 48, (foot + 10 + low) / 2, at_row(NOTE), 26, x1 - x0 - 480, NOW, LEFT); }
  U first = LIST[SCROLL], after = book.count > first + SHOWN_ROWS ? book.count - first - SHOWN_ROWS : 0;
  Body strip = b;
  strip.strip = (Area){x0 + 48, (foot + low) / 2 - 6, x1 - 24, low};
  more_rows(&strip, first, after);
  prompt(B_WHITE_BLACK, u"PAGE");
  prompt(B_TRIGGERS, on == NFL_RECORDS ? u"" : on == AWARDS ? u"AWARD" : u"TEAM");
  prompt(B_PAD, views ? u"SCROLL / CHANGE LIST" : u"SCROLL");
  prompt(B_B, u"BACK");
}
// Which number of a row of team stats is the better one: 1 the left, 2 the right, 0 where that is open to doubt or both are level.
static U better(int r) {
  static const Text more[] = {u"FIRST DOWNS", u"TOTAL YARDS", u"PASSING YARDS", u"RUSHING YARDS"}, less[] = {u"TURNOVERS", u"SACKS ALLOWED", u"PENALTIES"};
  const Old *v[2] = {0, 0};
  int way = 0, a[2][2] = {{0, 0}, {0, 0}};
  U n = 0;
  for (U i = 0; i < book.n; i++) {
    const Old *o = &book.old[i];
    if (row_of(o) != r) continue;
    for (U k = 0; k < 4; k++) if (same_word(o->s, more[k])) way = 1; else if (k < 3 && same_word(o->s, less[k])) way = -1;
    if (o->align == RIGHT && n < 2) v[n++] = o;
  }
  if (!way || n < 2) return 0;
  for (U k = 0; k < 2; k++) for (U i = 0, part = 0; v[k]->s[i]; i++) {       // "6-45": penalties and their yards
    U c = v[k]->s[i] - '0';
    if (c < 10) a[k][part] = a[k][part] * 10 + (int)c; else if (!part) part = 1; else return 0;
  }
  int first = (a[0][0] - a[1][0]) * way, second = (a[0][1] - a[1][1]) * way;
  return first >= 0 && second >= 0 && first + second ? 1 : first <= 0 && second <= 0 && first + second ? 2 : 0;
}
static void box_score(U *menu) {
  U cell = 17 * LIST[BOX_ROW] + LIST[BOX_SLOT], rows = 0;
  const unsigned char *g = (const unsigned char *)(0xe57c40 + 8 * cell), *points = (const unsigned char *)(0xe587f0 + 10 * cell);
  U team[] = {V(0xe5786c + 4 * (g[2] & 31)), V(0xe5786c + 4 * (g[1] & 31))};        // away on top, as the old page has it
  int won = 0;                                           // above 0 = the away club
  for (U i = 0; i < 5; i++) won += points[i + 5] - points[i];
  Page p = {u"BOX SCORE", won ? team[won < 0] : 0, 0, 0, PAGE_OWN_LIST | scores(), at_row(-1), 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, low = b.list.y1, y = 306;
  glass(x0, 110, x1, 290, won ? wing_colour(team[won < 0]) : 0, 0);           // the winner's light, where no number stands
  line(0, 60, 2.6f, 260, 134, 20, OVER, 0, 0);
  for (U k = 0; k < 2; k++) {
    float m = 182 + 66 * (float)k;
    logo(team[k], 150, m, 62);
    line(1 + k, 60, 2.6f, 260, m, 34, 0, 0, 0);
    text(398, m, (Text)V(team[k] + 0x104), 26, 310, OVER, LEFT);
  }
  glass(x0, y, x1, low, 0, 0);
  for (int r = 3; r < 10; r++) if (at_row(r)) rows = (U)r - 2;
  float step = (low - 40 - y - 12) / SHOWN_ROWS;
  y += 8;
  if (rows && !at_row(3)) {                              // no box of this game: the old page's two sentences
    float m = (y + low) / 2;
    for (int r = 3; r < 10; r++) if (at_row(r)) { text((x0 + x1) / 2, m - 24, at_row(r), 28, x1 - x0 - 120, r == (int)rows + 2 ? OVER : NORMAL, MIDDLE); m += 48; }
    rows = 0;
  }
  for (U r = 0; r < rows; r++, y += step) {
    if (r) rule(x0 + 24, x1 - 24, y);
    U best = better(3 + (int)r);
    for (U i = 0, k = 0; i < book.n; i++) if (row_of(&book.old[i]) == 3 + (int)r && book.old[i].align == RIGHT && best) book.old[i].colour = ++k == best ? ~0u : 0;
    line(3 + (int)r, 60, 2.74f, 104, y + step / 2, 26, 0, -1, 0);
  }
  if (at_row(10)) for (U i = 0; i < book.n; i++) if (book.old[i].y > 385 && book.old[i].y < 400) {
    U n[3] = {0}, k = 0;                                 // "8-14 OF 33"
    for (Text s = book.old[i].s; *s && k < 3; s++) {
      if (*s >= '0' && *s <= '9') n[k] = n[k] * 10 + *s - '0';
      else if (s[1] >= '0' && s[1] <= '9') k++;
    }
    float x = x1 - 34;
    if (n[1] < n[2]) { arrow(x, low - 22, 0, 1, OVER); x -= 28; }
    if (n[0] > 1) { arrow(x, low - 22, 0, -1, OVER); x -= 28; }
    text(x, low - 22, book.old[i].s, 20, 0, OVER, RIGHT);
    prompt(B_PAD, u"SCROLL");
  }
  prompt(B_B, u"BACK");
}
// In place of the pages' handler 0xF3DA0: buttons and everything else as before, the picture is ours.
U FAST history_step(U *menu, U message) {
  U box = menu[2 * menu[64]] == history_calls[3];
  if (message == 7 || message == 9) return 1;             // the old title bar and scene
  if (message != 8) {
    if (message == 1) {                                    // on the way in, behind the page's own start
      book.fresh = 1;
      if (!box && from_career(menu)) { LIST[PAGE] = AWARDS; LIST[AWARD] = 8; }
    }
    return ((U (FAST *)(U *, U))0xf3da0)(menu, message);
  }
  read(menu, box);
  if (box) box_score(menu); else history(menu);
  page_end();
  return 1;
}
