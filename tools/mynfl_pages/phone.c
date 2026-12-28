// MyNFL draft, right stick down: the scouts' messages on a phone, in place of the 2004 organizer.
// Drawn over the draft room by the draft screen's own draw handler. Reads the game's suggestions, needs and scouting
// sentences; writes only the list of six the old page showed. Shared pieces: ../menu_look/menu.h.
#include "../menu_look/menu.h"
#include "spot.h"
#include "needs_shown.h"

#define B(a) (*(volatile unsigned char *)(a))
#define H(a) (*(volatile W *)(a))
#define F(a) (*(volatile float *)(a))
typedef U (FAST *F1)(U);
typedef U (FAST *F2)(U, U);
typedef float (FAST *R1)(U);
typedef float (FAST *R2)(U, U);
enum { VIEW = 0xc90a50, WANTED = 0xc90a54, PICK = 0xe3c0a4, ROUND = 0xe3c0a8, CLOCK = 0xe3c0ac, LIST = 0xc95c08, COUNT = 0xc95c20,
       CLUB = 0xe3c0a0, TABLE = 0xc94040, MENU = 0xc94488, ALL_CPU = 0xc94480, ROSTER = 0xb72918, PROSPECT = 0x10, TAKEN = 0x20 };

typedef struct { float x, y, z; } Point;
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
extern float write_label(const Point *, Text, const Style *);
extern void old_draw(void);                                  // what stood in the draft screen's draw slot
typedef struct { U key, team, picks, count, users, up, needs[3], men[6], ranks[6], shown, fresh, turn, next, age, asked, club, got, class[24], rounds[24]; } Phone;
Phone phone;

#define SX (640.f / page_w)
#define SY (448.f / 960)
// The same correction of the picture's brightness as in the core (measured there in the running game).
#define BLACK 0xff000000
#define BUBBLE 0xff292a2e
#define BLUE 0xff0a7aff
// The game's light letters with small letters, for the messages only.
static float light(float x, float y, Text s, float h, float room, U colour, U align) {
  Point p = {x * SX, y * SY, 20};
  Style st = {h / 15 * SY, room ? room * SX : 4000, lift(colour), align, 0, .896f * (SX / SY), 1, 11.5f};
  return s && *s ? write_label(&p, s, &st) / SX : 0;
}
static float light_width(Text s, float h) { return light(0, -400, s, h, 0, 0, LEFT); }

extern void strip(U *);
static void corner(float x, float y, U c) {
  float p[] = {x * SX, y * SY, 30, 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(p);
}
static void end(void) { ((void (*)(void))0x2ca00)(); }

static const unsigned char turn[] = {0, 20, 38, 56, 71, 83, 92, 98, 100};       // 100 x sine, 0 to 90 degrees
// A plate with round corners; which = 1 top only, 3 all.
static void round_plate(float l, float t, float r, float b, float rad, U c, U which) {
  U mat[40];
  strip(mat);
  for (int i = 0; i < 18; i++) {
    int k = i < 9 ? i : 17 - i;
    float dx = rad * (1 - .01f * turn[k]), dy = rad * (1 - .01f * turn[8 - k]);
    if (i > 8 && !(which & 2)) dx = dy = 0;
    float y = i < 9 ? t + dy : b - dy;
    corner(l + dx, y, c);
    corner(r - dx, y, c);
  }
  end();
}

static U on_clock(void) { return ((U (*)(void))0x3254d0)(); }
static U person(U team) { return team ? ((F1)0xc4d50)(team) : 0; }
// Picks in the round that stands in ROUND: the call our compensatory picks answer when they are installed.
static U picks_in_round(void) { return ((U (*)(void))(0x325a5b + V(0x325a57)))(); }

static W *said(W *at, U code) {                    // in a sentence: a capital, then small letters
  Text s = position_long(code);
  for (U i = 0; s[i]; i++) *at++ = i && s[i] != ' ' ? s[i] | 32 : s[i];
  *at = 0;
  return at;
}

// Whose turn it is, which person picks next and how many picks before him. Looked up twice a second.
static void whose(void) {
  U round = V(ROUND), pick = V(PICK), turn = (round << 8 | pick) + 1, team = 0;
  if (phone.turn == turn && ++phone.age < 30) return;                      // a trade can move a pick at any time
  phone.turn = turn;
  phone.age = 0;
  phone.picks = phone.users = 0;
  for (int n = 0; n < 32; n++) phone.users += person(((F1)0xc4c50)(n)) != 0;
  for (; V(ROUND) < 7; phone.picks++) {
    team = on_clock();
    if (person(team)) break;
    team = 0;
    if (++V(PICK) >= picks_in_round()) { V(PICK) = 0; ++V(ROUND); }
  }
  phone.team = team;
  phone.club = team ? team : V(CLUB);                                      // no pick left: the club that is being led
  for (int n = 0; !person(phone.club) && n < 32; n++) if (person(((F1)0xc4c50)(n))) phone.club = ((F1)0xc4c50)(n);
  phone.next = V(ROUND) << 8 | V(PICK);
  V(ROUND) = round;
  V(PICK) = pick;
}
static void put_tenths(W *at, float v) {                   // GPA and jump, as the game writes them
  int n = (int)(v * 10 + .5f);
  at = put_number(at, n / 10);
  *at++ = '.'; *at++ = '0' + n % 10; *at = 0;
}
static W *put_time(W *at, int s);
// The three texts of every draft page's title line; the person's club that picks now or next comes back (0 = nobody does).
// left: ROUND 1, PICK 14. right: YOUR PICK 2:41, or DOLPHINS ON THE CLOCK 0:05. wait: YOU PICK IN 3, empty on the own pick.
U draft_words(W *left, W *right, W *wait) {
  *left = *right = *wait = 0;
  if (V(ROUND) > 6) return 0;
  whose();
  put_number(put(put_number(put(left, u"ROUND "), V(ROUND) + 1), u", PICK "), V(PICK) + 1);
  U mine = phone.team && !phone.picks, now = on_clock();
  W *e = mine ? put(right, u"YOUR PICK ") : put(put(right, now ? (Text)V(now + 0x104) : u""), u" ON THE CLOCK ");
  put_time(e, (int)F(CLOCK));
  if (!phone.team || mine) return phone.team;
  if (phone.picks == 1) put(wait, u"YOU PICK NEXT"); else put_number(put(wait, u"YOU PICK IN "), phone.picks);
  return phone.team;
}
// The right end of every draft page's title band: who picks now, his logo in his colour, the clock. After page().
// ---- the way through the draft ----------------------------------------------------------------------------------------
// The right stick leads from page to page; where to stands in the game's own list (0xAE31F0: up, down, left, right of every
// page, its own number = nowhere). The row under the title shows the four pages, the one that is open lit, and an arrow
// beside each one the stick reaches from here.
U draft_nav;                                                 // 1 while one of these pages is being drawn
static U way_to(U from, U to) {                              // 0 up, 1 down, 2 left, 3 right, 4 no way
  U d = 0;
  while (d < 4 && (from == to || V(0xae31f0 + 16 * from + 4 * d) != to)) d++;
  return d;
}
void draft_row(float x) {
  static const struct { U view; Text name; } stop[] = {{2, u"NEEDS"}, {0, u"PLAYER LIST"}, {3, u"SCOUTED"}, {4, u"TEXT SCOUTING"}};
  float y = 74;
  button(B_RIGHT_STICK, x, y, 26);
  x += 46;
  for (U i = 0; i < 4; i++) {
    U view = V(VIEW), d = way_to(view, stop[i].view);
    float w = text_width(stop[i].name, 17);
    if (stop[i].view == view) { capsule(x + w / 2 + 12, y, w + 28, 28, stop[i].name, 17); x += w + 44; continue; }
    if (d < 4 && d != 3) { arrow(x + 8, y, d == 2 ? -1 : 0, d == 1 ? 1 : d ? 0 : -1, NOW); x += 26; }
    x += text(x, y, stop[i].name, 17, 0, d < 4 ? NOW : 0xff6a7078, LEFT);
    if (d == 3) { arrow(x + 16, y, 1, 0, NOW); x += 26; }
    x += 24;
  }
}
void draft_head(void) {
  W round[32], clock[48], wait[24];
  U now = (draft_words(round, clock, wait), V(ROUND) < 7 ? on_clock() : 0);
  float x = page_w - 356;
  if (!now) return;
  logo(now, page_w - 140, 49, 88);
  holder(x, 0, 260, 40, now, round, 18);
  capsule(x, 68, 340, 40, clock, 19);
  if (*wait) text(x - 190, 50, wait, 20, 0, NORMAL, RIGHT);
}
// X, Y and START do the same on every draft page (X and Y only with our draft clock). Between page() and page_end().
void draft_buttons(void) {
  U clock = V(0x326dbd) != 0xfffffbbf, mine;
  whose();
  mine = phone.team && !phone.picks;
  prompt(B_X, clock && phone.team && !mine ? phone.users > 1 ? u"SIM TO NEXT USER PICK" : u"SIM TO MY PICK" : u"");
  prompt(B_Y, clock ? mine ? u"SIM MY PICK" : u"NEXT PICK" : u"");
  prompt(B_START, V(VIEW) == 1 ? u"" : u"SIM TO THE END");      // the board's own page has no START
  prompt(B_B, u"BACK");
}

// The six men for the person's own club at his own next pick. The game's own choice (0x31E0F0), without dice.
static void our_class(void);
static void ask(U key) {
  U round = V(ROUND), pick = V(PICK), team = 0, *old = (U *)LIST;
  phone.key = key;
  phone.asked = phone.team ^ phone.next;
  phone.count = 0;
  whose();
  if (!phone.team) our_class();
  team = phone.team;
  if (team) {                                      // asked for his pick, not for the one that runs
    V(ROUND) = phone.next >> 8;
    V(PICK) = phone.next & 255;
    needs_shown(team, V(ROUND), V(PICK), phone.needs);
    ((void (*)(void))0x324ea0)();
    for (int i = 0; i < 6; i++) {
      U man = ((F2)0x31e0f0)(team, 0);
      if (!man || !(B(man + 8) & PROSPECT) || B(man + 8) & TAKEN) break;      // nobody left: it hands back a man of the club
      B(man + 8) |= TAKEN;
      phone.men[phone.count++] = man;
    }
    ((void (*)(void))0x324ea0)();
  }
  V(ROUND) = round;
  V(PICK) = pick;
  for (U i = 0; i < 6; i++) {
    if (i >= phone.count) phone.men[i] = 0;
    old[i] = phone.men[i];
    phone.ranks[i] = 1;
  }
  V(COUNT) = phone.count;
  ((F1)0x174c70)(TABLE);
  // His place among everybody still there, by the value the player list is sorted by.
  U *r = (U *)V(ROSTER), man = r[1];
  float mark[6];
  for (U i = 0; i < phone.count; i++) mark[i] = ((R2)0x31d8f0)(phone.men[i], 0);
  for (U n = r[0]; n; n--, man += 0x54) {
    if (!(B(man + 8) & PROSPECT)) continue;
    float v = ((R2)0x31d8f0)(man, 0);
    for (U i = 0; i < phone.count; i++) phone.ranks[i] += v > mark[i];
  }
}

// The men the club has drafted this year, first round first, from the league's list of moves (newest first).
static void our_class(void) {
  U n = V(0xe3f06c), before = V(ROUND) << 10 | V(PICK), k = 0;
  for (U i = 0; i < 600 && k < 24; i++) {
    U r = 0xe3f070 + 12 * ((n + 599 - i) % 600), at = (V(r) >> 5 & 0xffff) << 10 | (V(r) >> 21 & 0x3ff);
    if ((V(r) & 31) != 4) continue;
    if (at >= before) break;                                   // last year's draft begins
    before = at;
    if (V(r + 8) == phone.club && V(r + 4)) { phone.class[k] = V(r + 4); phone.rounds[k++] = at; }
  }
  phone.got = k;
  for (U i = 0; i + i < k; i++) {                              // turned round
    U m = phone.class[i], at = phone.rounds[i], o = k - 1 - i;
    phone.class[i] = phone.class[o]; phone.rounds[i] = phone.rounds[o];
    phone.class[o] = m; phone.rounds[o] = at;
  }
}

static W *put_fixed(W *at, float v) {
  int n = (int)(v * 100 + .5f);
  at = put_number(at, n / 100);
  *at++ = '.'; *at++ = '0' + n / 10 % 10; *at++ = '0' + n % 10; *at = 0;
  return at;
}
static W *put_time(W *at, int s) {
  if (s < 0) s = 0;
  at = put_number(at, s / 60);
  *at++ = ':'; *at++ = '0' + s % 60 / 10; *at++ = '0' + s % 10;
  *at = 0;
  return at;
}
static Text school(U man) {
  U c = V(man);
  return c && V(c) ? (Text)V(c) : u"";
}

static void bubble(float x0, float y, float x1, float h, U c, U tail) {
  round_plate(x0, y, x1, y + h, 19, c, 3);
  if (!tail) return;
  static const signed char out[] = {2, 2, 1, 0, -2, -4, -7}, in[] = {20, 20, 20, 20, 19, 18, 12};      // the small curved tail
  float e = tail == LEFT ? x0 : x1, k = tail == LEFT ? 1 : -1;
  U mat[40];
  strip(mat);
  for (int i = 0; i < 7; i++) corner(e + k * out[i], y + h - 18 + 3 * i, c), corner(e + k * in[i], y + h - 18 + 3 * i, c);
  end();
}
static float message(float x, float y, Text s, U c, U side) {
  float w = light_width(s, 17.5f) + 40, x0 = side == LEFT ? x : x - w;
  bubble(x0, y, x0 + w, 42, c, side);
  light(x0 + 20, y + 21.5f, s, 17.5f, 0, NOW, LEFT);
  return y + 49;
}

static U same_spot(U a, U b) { return (a == 10 ? 11 : a) == (b == 10 ? 11 : b); }      // linebackers are one position here
static void device(float x0, float y0, U cursor) {
  float x1 = x0 + 630, a = x0 + 15, b = x1 - 15, t = y0 + 15, m = (a + b) / 2, y, cut = 834;      // the glass ends there
  W s[64];
  fill(x0 - 5, y0 + 160, x0, y0 + 196, 0xff3e4046, 0xff3e4046);
  fill(x0 - 5, y0 + 226, x0, y0 + 294, 0xff3e4046, 0xff3e4046);
  fill(x0 - 5, y0 + 310, x0, y0 + 378, 0xff3e4046, 0xff3e4046);
  fill(x1, y0 + 250, x1 + 5, y0 + 356, 0xff3e4046, 0xff3e4046);
  round_plate(x0 - 2, y0 - 2, x1 + 2, cut, 78, 0xff787b82, 1);
  round_plate(x0, y0, x1, cut, 76, 0xff2e2f34, 1);
  round_plate(x0 + 3, y0 + 3, x1 - 3, cut, 73, 0xff040405, 1);
  round_plate(a, t, b, cut, 61, BLACK, 1);
  // Status line: one minute per pick from eight in the evening on.
  int minute = 8 * 60 + (int)V(ROUND) * 32 + (int)V(PICK) + 1;
  put_number(s, (minute / 60 - 1) % 12 + 1);
  W *e = s;
  while (*e) e++;
  *e++ = ':'; *e++ = '0' + minute % 60 / 10; *e++ = '0' + minute % 10; *e = 0;
  light(a + 88, t + 31, s, 16.5f, 0, NOW, MIDDLE);
  light(a + 88.7f, t + 31, s, 16.5f, 0, NOW, MIDDLE);
  round_plate(m - 66, t + 13, m + 66, t + 50, 18, 0xff111113, 3);
  round_plate(m + 40, t + 25, m + 53, t + 38, 6.5f, 0xff1a1d2c, 3);
  for (int i = 0; i < 4; i++) plate(b - 134 + i * 7.3f, t + 32.5f - i * 3.4f, b - 129 + i * 7.3f, t + 38, 1, NOW);
  for (int k = 0; k < 2; k++) {                                // wireless: two arcs of five short bars
    static const signed char wing[] = {-10, -5, 0, 5, 10}, drop[] = {4, 1, 0, 1, 4};
    float z = k ? .62f : 1;
    for (int i = 0; i < 5; i++) fill(b - 86 + (wing[i] - 2.6f) * z, t + (k ? 30 : 23) + drop[i] * z, b - 86 + (wing[i] + 2.6f) * z, t + (k ? 33 : 26.4f) + drop[i] * z, NOW, NOW);
  }
  plate(b - 88.4f, t + 34, b - 83.6f, t + 38.4f, 2, NOW);
  round_plate(b - 62, t + 23.5f, b - 30, t + 39, 5, 0xff787a80, 3);
  round_plate(b - 60.4f, t + 25, b - 31.6f, t + 37.5f, 4, BLACK, 3);
  round_plate(b - 58.6f, t + 26.8f, b - 39, t + 35.7f, 2.5f, NOW, 3);
  fill(b - 28.4f, t + 28.5f, b - 26.2f, t + 34, 0xff787a80, 0xff787a80);
  // Who writes.
  y = t + 62;
  fill(a, y, b, y + 82, 0xff131416, 0xff131416);
  fill(a, y + 82, b, y + 83, 0xff303136, 0xff303136);
  U mat[40];
  strip(mat);
  corner(a + 36, y + 22, BLUE); corner(a + 39, y + 25, BLUE); corner(a + 24, y + 34, BLUE);
  corner(a + 30, y + 34, BLUE); corner(a + 36, y + 46, BLUE); corner(a + 39, y + 43, BLUE);
  end();
  round_plate(m - 26, y + 2, m + 26, y + 54, 26, club_colour(phone.club), 3);
  logo(phone.club, m, y + 28, 44);
  // "VIKINGS" from the roster, written as a contact's name.
  e = put(s, (Text)V(phone.club + 0x104));
  for (int i = 1; s[i]; i++) if (s[i] >= 'A' && s[i] <= 'Z' && s[i - 1] != ' ') s[i] += 32;
  put(e, u" Scouting");
  light(m, y + 69, s, 14.5f, 0, NOW, MIDDLE);
  y += 93;
  if (!phone.team) {                                           // no pick of ours to come: what the draft gave us
    y = message(b - 24, y, u"Do we pick again?", BLUE, RIGHT) + 1;
    y = message(a + 24, y, u"No, we have no picks left.", BUBBLE, LEFT);
    if (phone.got) y = message(a + 24, y, phone.got > 1 ? u"This is our class." : u"This is who we got.", BUBBLE, LEFT);
    // Two lines a man up to seven, one line from the eighth on; past the twelfth the last line counts the rest.
    U rows = phone.got < 7 ? 7 : phone.got < 12 ? phone.got : 12, one = rows > 7, last = phone.got > 12 ? 11 : phone.got;
    float pitch = (826 - y) / rows, gap = one ? 4 : 6;
    for (U i = 0; i < last; i++, y += pitch) {
      U man = phone.class[i];
      float m = one ? y + (pitch - gap) / 2 : y + 17;
      bubble(a + 24, y, b - 24, pitch - gap, BUBBLE, i + 1 == phone.got ? LEFT : 0);
      put_number(put(s, u"Round "), (phone.rounds[i] >> 10) + 1);
      text(a + 44, m, (Text)((F1)0x145be0)(man), 17.5f, b - a - (one ? 230 : 178), NOW, LEFT);
      text(one ? b - 126 : b - 44, m, spot(B(man + 0x35)), 17.5f, 0, NOW, RIGHT);
      light(b - 44, one ? m : y + 37, s, 14.5f, 0, 0xffb2b6be, RIGHT);
      if (!one) light(a + 44, y + 37, school(man), 14.5f, 330, 0xffb2b6be, LEFT);
    }
    if (last < phone.got) { put(put_number(put(s, u"And "), phone.got - last), u" more."); message(a + 24, y - 4, s, BUBBLE, LEFT); }
    return;
  }
  put(put_number(put(s, u"Who do you like at "), V(PICK) + phone.picks + 1), u"?");
  if (phone.picks) {                                           // the number of his own pick, over the end of a round too
    U n = V(PICK) + phone.picks, k = picks_in_round();
    if (n >= k) put(s, u"Who do you like next?");
  }
  y = message(b - 24, y, s, BLUE, RIGHT) + 1;
  if (!phone.count) { message(a + 24, y, u"Nobody is left on our board.", BUBBLE, LEFT); return; }
  put(said(s, phone.needs[0]), u" is our biggest need.");
  // The six are the game's own list, and that can leave the biggest need out. Then the scout says so, in a second line.
  U two = 1;
  for (U i = 0; i < phone.count; i++) if (same_spot(B(phone.men[i] + 0x35), phone.needs[0])) two = 0;
  if (two) {
    W more[40];
    for (e = s; *e; e++) ;
    e[-1] = ',';
    if (V(PICK) + phone.picks >= picks_in_round()) put(more, u"but we like these guys here.");
    else put(put_number(put(more, u"but we like these guys at "), V(PICK) + phone.picks + 1), u".");
    float w = light_width(s, 17.5f), v = light_width(more, 17.5f);
    bubble(a + 24, y, a + 64 + (w > v ? w : v), 64, BUBBLE, LEFT);
    light(a + 44, y + 21, s, 17.5f, 0, NOW, LEFT);
    light(a + 44, y + 44, more, 17.5f, 0, NOW, LEFT);
    y += 71;
  } else y = message(a + 24, y, s, BUBBLE, LEFT);
  float row = two ? 58 : 62, between = two ? 7 : 8;             // all six stay whole above the glass's end
  for (U i = 0; i < phone.count; i++) {
    U man = phone.men[i], on = i == cursor, sheet = on ? ((F1)0x31ce40)(man) : 0;
    Text note = sheet && H(sheet + 4) ? (Text)((F2)0x31d900)(man, 0) : 0;
    float h = row + (note ? 25 : 0), x = a + 24, r = b - 24;
    U ink = on ? INK : NOW, soft = on ? 0xff4a4e55 : 0xffb2b6be;
    bubble(x, y, r, h, on ? PAPER : BUBBLE, i + 1 == phone.count ? LEFT : 0);
    text(x + 20, y + 21, (Text)((F1)0x145be0)(man), 18.5f, r - x - 130, ink, LEFT);
    text(r - 20, y + 21, spot(B(man + 0x35)), 18.5f, 0, ink, RIGHT);
    light(x + 20, y + 44, school(man), 15.5f, 330, soft, LEFT);
    put_number(put(s, u"No. "), phone.ranks[i]);
    light(r - 20, y + 44, s, 15.5f, 0, soft, RIGHT);
    if (note) light(x + 20, y + 69, note, 15.5f, r - x - 40, INK, LEFT);
    y += h + between;
  }
}

static void fact(int at, Text head, Text value) {
  float x = at & 1 ? 1320 : 980, y = 556 + at / 2 * 62;
  text(x, y, head, 16, 0, OVER, LEFT);
  text(x + 282, y, value, 24, 170, NORMAL, RIGHT);
  if (!(at & 1)) rule(980, 1606, y + 31);
}
// at: his place in the draft (round and pick) once our picks are over, else 0 and his place on our board.
static void side(U man, U rank, U at) {
  W s[48];
  // The man as on the scorebar: his face at the lit end, his place on the club's board in holder and capsule.
  glass(952, 110, page_w - 72, 430, wing_colour(phone.club), 0);
  glass(952, 442, page_w - 72, 836, 0, 0);
  Area face = {976, 122, 1282, 428};
  U t = ((F2)0xe7170)(0xe6a3a0, man);
  extern void crest(U, float, float, float, float, U);
  if (t) crest(t, face.x0 * SX, face.x1 * SX, face.y0 * SY, face.y1 * SY, ~0u);
  holder(1456, 111, at ? 240 : 200, 44, phone.club, at ? u"OUR FIRST PICK" : u"OUR BOARD", 20);
  if (at) put_number(put(put_number(put(s, u"ROUND "), ((at - 1) >> 10) + 1), u", PICK "), ((at - 1) & 0x3ff) + 1);
  else put_number(put(s, u"NO. "), rank);
  capsule(1456, 196, at ? 270 : 160, 46, s, at ? 21 : 24);
  text(1456, 300, spot(B(man + 0x35)), 64, 320, NOW, MIDDLE);
  text(1456, 376, school(man), 24, 320, NORMAL, MIDDLE);
  text(980, 482, (Text)((F1)0x145be0)(man), 34, 380, NOW, LEFT);
  W *e = put_number(s, B(man + 0x2b) / 12);
  *e++ = '-';
  e = put_number(e, B(man + 0x2b) % 12);
  put(put_number(put(e, u", "), B(man + 0x2a) + 150), u" LB");
  text(1602, 484, s, 22, 0, NORMAL, RIGHT);
  rule(980, 1606, 522);
  put_fixed(s, ((R1)0x31d0e0)(man));
  fact(0, u"40 YARD", s);
  put_number(s, ((F1)0x31d110)(man));
  fact(1, u"BENCH", s);
  put_tenths(s, ((R1)0x31d180)(man));
  fact(2, u"JUMP", s);
  put_fixed(s, ((R1)0x31d210)(man));
  fact(3, u"SHUTTLE", s);
  put(put_number(s, ((F1)0x31d240)(man)), u" OF 5");
  fact(4, u"HANDS", s);
  put_tenths(s, ((R1)0x31d2d0)(man));
  fact(5, u"GPA", s);
  heading(980, 1606, 758, at ? u"OUR CLASS" : u"OUR NEEDS");
  float x = 980;
  if (at) {                                                    // how many at each position
    for (U code = 0; code < 17; code++) {
      U n = 0;
      for (U i = 0; i < phone.got; i++) n += B(phone.class[i] + 0x35) == code;
      if (!n || x > 1540) continue;
      x += number(x, 800, n, 22, NOW, LEFT) + 8;
      x += text(x, 800, spot(code), 22, 0, NORMAL, LEFT) + 30;
    }
    return;
  }
  for (int i = 0; i < 3; i++) {
    x += number(x, 800, i + 1, 16, OVER, LEFT) + 10;
    x += text(x, 800, spot(phone.needs[i]), 24, 0, NORMAL, LEFT) + 44;
  }
}

extern U draft_moment(U *);
extern void draft_board(U *), draft_needs(U *), draft_targets(U *, U);
extern void draft_list(U *, U);                              // ../roster_table/roster.c
#define LIST_MENU ((U *)0xc90a64)                            // the room's five lists have a menu record of their own each
void phone_draw(void) {
  U menu = V(MENU), key = V(ROUND) << 8 | V(PICK), live, scene = V(0xc90790);
  // Our pages hide the room, so nobody waits for its camera: the way to the next view is at its end at once.
  if (scene && F(scene + 4) < F(0xc90a5c)) F(scene + 4) = F(0xc90a5c);
  draft_nav = 0;
  if (menu && draft_moment((U *)menu)) { phone.fresh = 1; return; }
  if (menu && V(menu + 0x10c) && V(VIEW) < 4 && V(ROUND) < 7) {
    phone.shown = 0;
    whose();
    U mine = phone.team && !phone.picks;
    draft_nav = V(VIEW) != 1;                               // the board opens and closes by itself, the stick leads nowhere
    switch (V(VIEW)) {
      case 0: draft_list(LIST_MENU, mine); break;
      case 1: draft_board((U *)menu); break;
      case 2: draft_needs((U *)menu); break;
      default: draft_targets((U *)menu, mine);
    }
    draft_nav = 0;
    phone.fresh = 1;
    return;
  }
  if (V(VIEW) != 4 || !menu || V(ROUND) > 6) { phone.shown = 0; old_draw(); return; }
  if (!phone.shown) { phone.up = 0; phone.key = ~0u; }
  whose();
  if (key != phone.key || phone.asked != (phone.team ^ phone.next) || V(LIST) != phone.men[0]) ask(key);
  phone.shown = 1;
  if (phone.up < 12) phone.up++;
  live = V(menu + 0x10c);
  if (!phone.club || !live) { old_draw(); return; }

  U cursor = V(TABLE + 0xbc), mine = phone.team && !phone.picks, man;
  if (cursor >= phone.count) cursor = 0;
  man = phone.count ? phone.men[cursor] : 0;

  phone.fresh = 1;
  draft_nav = 1;
  Page p = {u"MyNFL DRAFT", phone.club, u" ", 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER, u"TEXT SCOUTING", 0, 0};
  Body b = page((U *)menu, &p);
  draft_head();
  float late = 12 - phone.up;
  glass(b.list.x0, b.list.y0, b.list.x1, b.list.y1, wing_colour(phone.club), wing_colour(phone.club));
  device(b.panel.x1 > b.panel.x0 ? 182 : 325, 122 + late * late * 5, cursor);
  if (man && b.panel.x1 > b.panel.x0) side(man, phone.ranks[cursor], 0);
  else if (!phone.team && phone.got && b.panel.x1 > b.panel.x0) side(phone.class[0], 0, phone.rounds[0] + 1);
  else if (b.panel.x1 > b.panel.x0) {             // nobody to show: the club alone
    glass(b.panel.x0, b.panel.y0, b.panel.x1, b.panel.y1, wing_colour(phone.club), 0);
    logo(phone.club, (b.panel.x0 + b.panel.x1) / 2, 472, 340);
  }
  draft_buttons();
  prompt(B_A, mine && man ? u"DRAFT" : u"");
  prompt(B_RIGHT_CLICK, man ? u"PLAYER CARD" : u"");
  if (phone.up < 12) in_front(1);                            // while the phone rises its last messages pass behind the buttons
  page_end();
  in_front(0);
  draft_nav = 0;
}

// The draft's old black strip (clock, round, last picks) is drawn behind every screen (0x1776A0). It keeps out of the
// picture the phone has just filled, and comes back with the next picture that has no phone.
U phone_covers(void) { U on = phone.fresh; phone.fresh = 0; return on; }
__asm__(".globl old_strip\nold_strip: call phone_covers\n test %eax, %eax\n jnz 1f\n call 0x64bf0\n jmp 0x1776a5\n1: ret\n");
