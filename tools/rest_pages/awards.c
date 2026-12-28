// Awards: the four prime time players of every week, and the awards of the season. View, week and award are the
// game's own numbers and buttons; the men, clubs and lines come from its season record.
#include "rest.h"
#define VIEW V(0xcbfaf4)
#define AT V(0xcbfaf8)
#define WEEKS (*(volatile unsigned char *)0x5151c4)
#define LAST_WEEK (*(volatile unsigned char *)0x358799)            // the last one the game's own button reaches
#define NICK(t) ((Text)V((t) + 0x104))

static Text week_name(W *b, U w) { week_put(b, w); return b; }
static Text place(U man) { return spelled((Text)GAME1(0xe5fc0, man)); }
static void name(float x, float y, U man, float h, float room, U colour, U align) {      // LAST NAME large, his first above it
  W b[40] = {0};
  upper(b, (Text)V(man + 0x10), b + 38);
  text(x, y - h * .95f, b, h * .5f, room, NORMAL, align);
  upper(b, (Text)V(man + 0x14), b + 38);
  text(x, y, b, h, room, colour, align);
}

// The kinds of numbers the men of the week can have (0x357DA0).
static const struct { U id; Text one, many; } stat[] = {
  {3, u"ATTEMPT", u"ATTEMPTS"}, {4, u"COMPLETION", u"COMPLETIONS"}, {18, u"FUMBLE RECOVERED", u"FUMBLES RECOVERED"},
  {23, u"INTERCEPTION", u"INTERCEPTIONS"}, {24, u"KICK RETURN", u"KICK RETURNS"}, {35, u"PASS ATTEMPT", u"PASS ATTEMPTS"},
  {42, u"PUNT RETURN", u"PUNT RETURNS"}, {46, u"RECEPTION", u"RECEPTIONS"}, {50, u"TACKLE", u"TACKLES"},
  {59, u"INTERCEPTION TD", u"INTERCEPTION TDS"}, {60, u"KICK RETURN TD", u"KICK RETURN TDS"}, {61, u"FUMBLE TD", u"FUMBLE TDS"},
  {62, u"RECEIVING TD", u"RECEIVING TDS"}, {63, u"RUSHING TD", u"RUSHING TDS"}, {64, u"PASSING TD", u"PASSING TDS"},
  {65, u"PUNT RETURN TD", u"PUNT RETURN TDS"}, {75, u"KICK RETURN YARD", u"KICK RETURN YARDS"}, {76, u"PASSING YARD", u"PASSING YARDS"},
  {77, u"PUNT RETURN YARD", u"PUNT RETURN YARDS"}, {79, u"RECEIVING YARD", u"RECEIVING YARDS"}, {80, u"RUSHING YARD", u"RUSHING YARDS"},
  {184, u"SACK", u"SACKS"}, {199, u"FIELD GOAL ATTEMPT", u"FIELD GOAL ATTEMPTS"}, {200, u"FIELD GOAL", u"FIELD GOALS"}};
static U star(U w, U k) { return GAME2(0x116500, w, k); }
static U any(U w) { for (U k = 0; k < 4; k++) if (V(star(w, k))) return 1; return 0; }

static void one_star(U w, U k, float x0, float x1, float y0, float y1) {
  U r = star(w, k), man = V(r), team = V(r + 4), light = team ? wing_colour(team) : 0;
  float face = x1 - x0 - 16, y = y0 + 8 + face + 74;            // square: the disc's portraits have 128 points a side and end at the neck
  W b[96];
  if (!man) { glass(x0, y0, x1, y1, 0, 0); Area a = {x0, y0, x1, y1}; empty(&a, u"NOT AWARDED"); return; }
  glass(x0, y0, x1, y1, light, 0);
  Area f = {x0 + 8, y0 + 8, x1 - 8, y0 + 8 + face};
  photo(&f, man, team);
  if (team) logo(team, x1 - 60, y - 14, 72);
  name(x0 + 26, y, man, 34, x1 - x0 - 142, NOW, LEFT);
  W *e = put(b, place(man));
  if (team) { e = put(e, u", "); upper(e, NICK(team), b + 90); }
  text(x0 + 26, y + 36, b, 18, x1 - x0 - 52, OVER, LEFT);
  // the numbers as the game writes them, the words in full (it says "7 completion" and "7 att")
  W line[5][64];
  Text words[5];
  U n = 0;
  for (U i = 0; i < 5; i++) {
    line[n][0] = 0;
    ((U (__attribute__((fastcall)) *)(W *, U, U, U))0x358640)(line[n], w, k, i);
    if (!line[n][0]) continue;
    W *q = line[n];
    while (*q && *q != ' ') q++;
    if (*q) *q++ = 0;
    U first = V(r + 8), id = V(i < first ? r + 0x10 + 8 * i : r + 0x30 + 8 * (i - first)), one = line[n][0] == '1' && !line[n][1];
    words[n] = 0;
    for (U j = 0; j < sizeof stat / sizeof *stat; j++) if (stat[j].id == id) words[n] = one ? stat[j].one : stat[j].many;
    if (!words[n]) { upper(q, q, line[n] + 62); words[n] = q; }
    n++;
  }
  float step = (y1 - 12 - y - 54) / (n < 3 ? 3 : (float)n), big = n < 5 ? 30 : 26;
  if (step > 54) step = 54;
  y += 54 + step / 2;
  for (U i = 0; i < n; i++, y += step) {
    float wide = text(x0 + 26, y, line[i], big, 150, i ? NORMAL : NOW, LEFT);
    text(x0 + 26 + wide + 14, y + big * .5f - 10, words[i], 20, x1 - x0 - 66 - wide, OVER, LEFT);
  }
}
static void primetime(const Body *b) {
  float x0 = b->list.x0, x1 = b->list.x1, y0 = b->list.y0, y1 = b->list.y1, low = y1 - 74;
  U last = LAST_WEEK, now = AT;
  // the whole season as one strip: where he is, which weeks have their men
  glass(x0, low + 14, x1, y1, 0, 0);
  float step = (x1 - x0 - 28) / (float)(last + 1), y = (low + 14 + y1) / 2;
  static const Text brief[] = {u"WC", u"DIV", u"CONF", u"SB", u"PB"};
  for (U w = 0; w <= last; w++) {
    float x = x0 + 14 + step * ((float)w + .5f);
    if (w == now) plate(x - step / 2 + 3, low + 22, x + step / 2 - 3, y1 - 8, 8, 0xfff4f5f7);
    U c = w == now ? INK : any(w) ? NORMAL : 0xff4c5159;
    if (w >= WEEKS && w - WEEKS < 5) text(x, y, brief[w - WEEKS], 18, step - 10, c, MIDDLE); else number(x, y, (int)w + 1, 20, c, MIDDLE);
  }
  if (!any(now)) {
    glass(x0, y0, x1, low, 0, 0);
    Area a = {x0, y0, x1, low};
    empty(&a, u"NO PRIMETIME PLAYERS FOR THIS WEEK YET");
    return;
  }
  float w = (x1 - x0 - 3 * 14) / 4;
  for (U k = 0; k < 4; k++) one_star(now, k, x0 + (w + 14) * (float)k, x0 + (w + 14) * (float)k + w, y0, low);
}

// Seven awards in the original game, eight with the Franchise History patch: Comeback Player of the Year is number 5 then, the last two
// move down. Count and lists come from the places in the game's own page that the patch turns to its longer lists.
#define PRIZES (*(volatile unsigned char *)0x358793 + 1u)
static const Text prizes[] = {u"MOST VALUABLE PLAYER", u"OFFENSIVE PLAYER OF THE YEAR", u"DEFENSIVE PLAYER OF THE YEAR",
  u"OFFENSIVE ROOKIE OF THE YEAR", u"DEFENSIVE ROOKIE OF THE YEAR", u"RUSHING TITLE", u"SUPER BOWL MVP"};
static Text prize(U i) { return PRIZES < 8 || i < 5 ? prizes[i] : i == 5 ? u"COMEBACK PLAYER OF THE YEAR" : prizes[i - 1]; }
static U winner(U i, U *team) {
  U r = ((U (*)(void))V(V(0x35812a) + 4 * i))();
  *team = r ? V(r + 4) : 0;
  return r ? V(r) : 0;
}
// The bronze figure of an award: the game's own art out of the scene seasonAwards, which it loads with this page. Which one
// belongs to which award stands in its table (four materials for each, the first is the figure or its shadow).
extern void crest(U, float, float, float, float, U);
static int same(Text a, Text b) { while (*a && *a == *b) a++, b++; return *a == *b; }
static void trophy(U award, float mid, float foot, float h, U tint) {
  U object = ((U (FAST *)(U, U, Text))0x449e0)(0, 0x534b524d, u"seasonAwards"), scene = object ? V(object) : 0;
  if (!scene) return;
  for (U k = 0, m = V(scene + 0x20); k < V(scene + 0x1c); k++, m += 0x80) {
    U t = V(m + 0x30);
    if (!t || !same((Text)V(m), (Text)V(V(0x35856c) + 16 * award))) continue;
    float w = h * (float)(1 << (V(t + 12) >> 20 & 15)) / (float)(1 << (V(t + 12) >> 24 & 15)) / 2;
    crest(t, (mid - w + 5) * 640 / page_w, (mid + w + 5) * 640 / page_w, (foot - h + 5) * .466667f, (foot + 5) * .466667f, 0x90000000);
    crest(t, (mid - w) * 640 / page_w, (mid + w) * 640 / page_w, (foot - h) * .466667f, foot * .466667f, tint);
    return;
  }
}
extern void picture_part(U, float, float, float, float, U, float, float, float, float, float);
static U part(U c, U n) {                                             // n of 255 parts of a colour
  U v = 0xff000000;
  for (int i = 0; i < 24; i += 8) v |= ((c >> i & 255) * n / 255) << i;
  return v;
}
// The winners stay on the page until the next regular season begins (stage 8); the year has changed long before (seen in a
// season played through, stages 9 to 1 to 8). Until then they belong to the season before, and so must their numbers: the
// game's own page showed the new season's zeros beside them.
static U last_season(void) { return ((U (*)(void))0xc4bb0)() < 8; }
typedef struct { Text name; W number[14]; } Line;
static U season_lines(U man, U ago, Line *out) {        // 0x21F610, its own tables and conditions; period 11 = this season, 12 = the one before
  static const struct { U rows, n; } of[] = {{0xac24b8, 5}, {0xac25b8, 4}, {0, 0}, {0xac2568, 5}, {0xac25f8, 5}, {0xac25f8, 5}, {0xac25f8, 5}, {0xac2508, 6},
    {0xac2508, 6}, {0xac2568, 5}, {0xac25f8, 5}, {0xac25f8, 5}, {0, 0}, {0, 0}, {0, 0}, {0xac25f8, 5}, {0xac25f8, 5}};
  U at = *(const volatile unsigned char *)(man + 0x35), got = 0;
  if (at >= sizeof of / sizeof *of) return 0;
  for (U i = 0, r = of[at].rows; i < of[at].n && got < 5; i++, r += 16) {
    U id = V(r + 4);
    float v = ((float (FAST *)(U, U, U))0xcb240)(man, id, 11 + ago);
    if (id == 0xcf || id == 0xd7) v *= 100;
    if (V(r + 12) && !(v > 0)) continue;
    out[got].name = (Text)V(r);
    ((void (FAST *)(W *, U, Text, const void *))0x4a410)(out[got++].number, 14, (Text)V(r + 8), &v);
  }
  return got;
}
static void season(const Body *b) {
  float x0 = b->list.x0, x1 = b->list.x1, y0 = b->list.y0, y1 = b->list.y1, split = x0 + 560;
  U count = PRIZES, now = AT < count ? AT : 0, team, man;
  glass(x0, y0, split, y1, 0, 0);
  float h = (y1 - y0 - 16) / (float)count;
  for (U i = 0; i < count; i++) {
    float t = y0 + 8 + h * (float)i, m = t + h / 2;
    W n[48];
    man = winner(i, &team);
    if (i == now) plate(x0 + 8, t + 2, split - 8, t + h - 2, 10, 0xfff4f5f7);
    text(x0 + 30, m - 21, prize(i), 18, 400, i == now ? 0xff555a62 : OVER, LEFT);
    if (man) { W *e = upper(n, (Text)V(man + 0x10), n + 20); *e++ = ' '; upper(e, (Text)V(man + 0x14), n + 46); }
    text(x0 + 30, m + 14, man ? n : u"NOT DECIDED", 27, 400, i == now ? INK : man ? NORMAL : 0xff4c5159, LEFT);
    if (man && team) {
      if (i == now) plate(split - 98, m - 34, split - 24, m + 34, 8, 0xff15171a);
      logo(team, split - 61, m, 60);
    }
  }
  float l = split + 12, mid = (l + x1) / 2;
  man = winner(now, &team);
  if (!man) {
    glass(l, y0, x1, y1, 0, 0);
    holder_in(mid, y0 + 1, 460, 46, 0xffb00d12, prize(now), 21);
    trophy(now, mid, y0 + 480, 390, 0xffb0b0b0);
    Area a = {l, y0 + 500, x1, y1 - 40};
    empty(&a, now == count - 1 ? u"NAMED AFTER THE SUPER BOWL" : u"NAMED WHEN THE REGULAR SEASON ENDS");
    return;
  }
  // The card of SportsCenter's award page (branch job/b82-sportscenter): his team's mark above, the photo square below, 424 wide.
  float c0 = l + 4, c1 = c0 + 424, top = y0 + 2, line = y1 - 6, cut = line - 424, a0 = c1 + 14;
  glass(c0 - 2, top - 2, c1 + 2, line + 6, 0, 0);
  U ground = team ? wall_colour(team) : 0xff17376f, bright = ((ground >> 16 & 255) * 77 + (ground >> 8 & 255) * 150 + (ground & 255) * 29) >> 8;
  if (bright > 84) ground = part(ground, 84 * 255 / bright);         // silver and gold carry no white letters
  plate(c0, top, c1, line, 6, part(ground, 105));
  fill(c0, top + 60, c1, line, part(ground, 105), part(ground, 175));
  U face = GAME2(0xe7170, 0xe6a3a0, man);
  if (face) {
    if (team) big_logo(team, (c0 + c1) / 2, (top + cut) / 2, 270);
    picture_part(face, c0 * 640 / page_w, c1 * 640 / page_w, cut * .466667f, line * .466667f, ~0u, .005f, .995f, .005f, .995f, 20);
  } else if (team) big_logo(team, (c0 + c1) / 2, (top + line) / 2, 380);
  if (face) fill(c0, cut - 2, c1, cut, 0x8096999f, 0x8096999f);
  fill(c0, line, c1, line + 4, ESPN_RED, ESPN_RED);
  // the words
  glass(a0, top - 2, x1, line + 6, team ? part(ground, 200) : 0, 0);
  float w0 = a0 + 26, w1 = x1 - 24, end = w0 + 312;
  holder_in((a0 + x1) / 2, top - 1, 440, 46, 0xffb00d12, prize(now), 20);
  name(w0, top + 122, man, 50, w1 - w0, NOW, LEFT);
  W s[96], *e = put(s, place(man));
  if (team) { e = put(e, u", "); upper(e, NICK(team), s + 90); }
  text(w0, top + 168, s, 21, w1 - w0, NORMAL, LEFT);
  fill(w0, top + 196, w1, top + 199, ESPN_RED, ESPN_RED);
  // As high as the free place right of the numbers is wide enough for: at 400 the kneeling man and the two at the rush lay over the
  // numbers and stood out of the page (seen in the running game, 12/26).
  static const unsigned char high[] = {200, 170, 200, 112, 186, 200, 95, 200};      // the Comeback Player has the MVP's
  trophy(now, (end + w1) / 2 + 10, line - 22, 2 * (float)high[now < 5 ? now : now + 8 - count], ~0u);
  // his season in the game's own five lines: number large, what it is below
  Line line_[5];
  U n = season_lines(man, last_season(), line_);
  if (!n) return;
  float step = (line - 8 - top - 200) / 5, y = top + 200 + step / 2;
  for (U i = 0; i < n; i++) {
    W c[34];
    if (y > top + 200 + step) fill(w0, y - step / 2, end, y - step / 2 + 2, RULE, RULE);
    upper(c, line_[i].name, c + 32);
    float wide = text(end, y, line_[i].number, 44, 150, NOW, RIGHT);
    text(w0, y + 2, c, 21, end - w0 - wide - 16, NORMAL, LEFT);
    y += step;
  }
}

void awards(U *menu) {
  W b[24], year[24];
  U first = VIEW == 0;
  put(put_number(year, (int)V(0x3204ad) - 11 + (int)V(0xe576b8) - (int)last_season()), u" SEASON");
  Page p = {first ? u"PRIMETIME PLAYERS" : u"NFL AWARDS", 0, first ? year : 0, 0, PAGE_OWN_LIST, first ? week_name(b, AT) : year, 0, 0};
  Body body = page(menu, &p);
  if (first) primetime(&body); else season(&body);
  prompt(B_TRIGGERS, first ? u"SEASON AWARDS" : u"PRIMETIME PLAYERS");
  prompt(B_PAD, first ? u"WEEK" : u"AWARD");
  prompt(B_B, u"BACK");
  page_end();
}
// The old page listened to the black and white button only; the pad does the same now.
void awards_keys(U *menu) {
  for (U c = 0; c < 8; c++) {
    if (!GAME2(0x709b0, c, 0)) continue;
    U held = ((U (__attribute__((fastcall)) *)(U *, U, U))0xf3720)(menu, c, 0) & ((U (__attribute__((fastcall)) *)(U *, U, U))0xf3780)(menu, c, 0);
    if (held & 0xa000000) GAME1(0x358780, 0);           // right, down: the next
    else if (held & 0x5000000) GAME1(0x3587b0, 0);
    else continue;
    return;
  }
}
